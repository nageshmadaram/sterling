"""Bounded read-only XMLTV adapter for iptv-org/epg-compatible guide files.

Accept a server-controlled output produced by iptv-org/epg (guide.xml[.gz]).
The project does NOT operate a public EPG API; no crawler runs on the app host.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import io
import os
import re
import time
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import zlib

import aiohttp
from app.services.media_health import PublicResolver

MAX_COMPRESSED = 12 * 1024 * 1024
MAX_XML = 64 * 1024 * 1024
MAX_PROGRAMMES = 150_000
CACHE_SECONDS = 6 * 3600
MAX_STALE_SECONDS = 24 * 3600
MAX_RETURNED = 40
_GUIDE = {"url": "", "at": 0.0, "channels": {}, "programmes": {}, "error": "", "retry_after": 0.0}
_LOCK = None

def configured_source() -> str:
    # Only an operator-controlled URL, never an arbitrary user-supplied address.
    value = os.getenv("STERLING_TV_EPG_URL", "https://m3u-edit.com/epg-source.php?file=IN1.xml.gz").strip()
    return "" if value.lower() in ("off", "none", "disabled") else value

def normalize(value: str) -> str:
    return re.sub(r"[^\w]+", "", (value or "").casefold(), flags=re.UNICODE)

def parse_date(value: str):
    value = (value or "").strip()
    match = re.fullmatch(r"(\d{12}|\d{14})(?:\s+([+-]\d{4}))?", value)
    if not match:
        return None
    digits, zone = match.groups()
    try:
        dt = datetime.strptime(digits, "%Y%m%d%H%M%S" if len(digits) == 14 else "%Y%m%d%H%M")
        if zone:
            sign = 1 if zone[0] == "+" else -1
            hours, minutes = int(zone[1:3]), int(zone[3:5])
            if hours > 14 or minutes > 59:
                return None
            tz = timezone(sign * timedelta(hours=hours, minutes=minutes))
        else:
            tz = timezone.utc  # XMLTV permits timezone omission; label as UTC.
        return dt.replace(tzinfo=tz).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None

def _text(element, tag):
    if element is None:
        return ""
    node = element.find(tag)
    return (node.text or "").strip()[:240] if node is not None else ""

def parse_xmltv(xml: bytes, now=None):
    """Streaming ET parse, bounded records, no DTD/entity expansion."""
    if re.search(br"<!\s*(?:DOCTYPE|ENTITY)\b", xml, flags=re.I):
        raise ValueError("XMLTV DTDs and entities are disabled")
    if len(xml) > MAX_XML:
        raise ValueError("XMLTV document exceeds size limit")
    now = now or datetime.now(timezone.utc)
    earliest = now - timedelta(hours=8)
    latest = now + timedelta(hours=72)
    channels, programmes = {}, defaultdict(list)
    seen = 0
    root = None
    for event, element in ET.iterparse(io.BytesIO(xml), events=("start", "end")):
        if event == "start":
            if root is None: root = element
            continue
        tag = element.tag
        if tag == "channel":
            channel_id = (element.get("id") or "").strip()[:160]
            if channel_id:
                names = [(node.text or "").strip()[:160] for node in element.findall("display-name")]
                channels[channel_id.casefold()] = [name for name in names if name]
            element.clear()
            if root is not None: root.clear()
        elif tag == "programme":
            seen += 1
            if seen > MAX_PROGRAMMES:
                raise ValueError("XMLTV programme count exceeds safety limit")
            channel_id = (element.get("channel") or "").strip().casefold()
            start = parse_date(element.get("start") or "")
            stop = parse_date(element.get("stop") or "")
            if channel_id and start and stop and stop > start and stop > earliest and start < latest:
                title = _text(element, "title")
                if title and len(programmes[channel_id]) < 100:
                    programmes[channel_id].append({
                        "title": title, "description": _text(element, "desc")[:240],
                        "start": start.isoformat(), "stop": stop.isoformat()
                    })
            element.clear()
            if root is not None: root.clear()
    for rows in programmes.values():
        rows.sort(key=lambda row: row["start"])
    return channels, dict(programmes)

def _expand_gzip(compressed: bytes):
    obj = zlib.decompressobj(16 + zlib.MAX_WBITS)
    parts, total = [], 0
    for offset in range(0, len(compressed), 65536):
        remain = MAX_XML + 1 - total
        if remain <= 0:
            raise ValueError("XMLTV decompression limit exceeded")
        piece = obj.decompress(compressed[offset:offset + 65536], remain)
        total += len(piece)
        parts.append(piece)
        if total > MAX_XML:
            raise ValueError("XMLTV decompression limit exceeded")
    tail = obj.flush(MAX_XML + 1 - total)
    if not obj.eof or total + len(tail) > MAX_XML:
        raise ValueError("Incomplete or oversized XMLTV gzip archive")
    return b"".join(parts) + tail

async def fetch_guide(url: str):
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password or
        parts.fragment or len(url) > 2048):
        raise ValueError("EPG source must be a public HTTPS URL")
    # Reject private IP literals and internal networks, including DNS rebinding.
    from app.services.media_health import public_url
    public_url(url)
    timeout = aiohttp.ClientTimeout(total=35, connect=8, sock_read=15)
    connector = aiohttp.TCPConnector(resolver=PublicResolver(), limit=1, use_dns_cache=False)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout, trust_env=False,
                                     auto_decompress=False) as session:
        async with session.get(url, allow_redirects=False, headers={"Accept":"application/xml,application/gzip,*/*"}) as response:
            if response.status != 200:
                raise ValueError("EPG source unavailable (HTTP " + str(response.status) + ")")
            if response.content_length and response.content_length > MAX_COMPRESSED:
                raise ValueError("EPG source is too large")
            data = bytearray()
            async for block in response.content.iter_chunked(65536):
                data.extend(block)
                if len(data) > MAX_COMPRESSED:
                    raise ValueError("EPG source exceeds download limit")
    raw = bytes(data)
    if raw.startswith(b"\x1f\x8b"):
        raw = await asyncio.to_thread(_expand_gzip, raw)
    return await asyncio.to_thread(parse_xmltv, raw)

async def snapshot():
    global _LOCK
    url = configured_source()
    if not url:
        return None
    now = time.time()
    if _GUIDE["url"] == url and (now < _GUIDE["retry_after"] or (_GUIDE["channels"] and now - _GUIDE["at"] < CACHE_SECONDS)):
        return _GUIDE
    if _LOCK is None:
        _LOCK = asyncio.Lock()
    async with _LOCK:
        now = time.time()
        if _GUIDE["url"] == url and (now < _GUIDE["retry_after"] or (_GUIDE["channels"] and now - _GUIDE["at"] < CACHE_SECONDS)):
            return _GUIDE
        try:
            channels, programmes = await fetch_guide(url)
            _GUIDE.update(url=url, at=time.time(), channels=channels,
                          programmes=programmes, error="", retry_after=0.0)
        except (ValueError, aiohttp.ClientError, asyncio.TimeoutError, ET.ParseError, OSError, zlib.error) as exc:
            # Bounded stale-while-error avoids an empty guide during short outages.
            if _GUIDE["url"] == url and now - _GUIDE["at"] < MAX_STALE_SECONDS and _GUIDE["at"]:
                _GUIDE["retry_after"] = now + 300
                _GUIDE["error"] = "Source temporarily unavailable; showing last successful guide."
            else:
                _GUIDE.update(url=url, at=now, channels={}, programmes={}, error="EPG feed unavailable.", retry_after=now + 300)
    return _GUIDE

def match_channel(channels: dict, channel_id: str, name: str):
    if channel_id:
        candidate = channel_id.strip().casefold()
        if candidate in channels:
            return candidate, "tvg-id"
    target = normalize(name)
    if not target or len(target) < 4:
        return None, None
    matches = [key for key, aliases in channels.items()
               if any(normalize(alias) == target for alias in aliases)]
    if len(matches) == 1:
        return matches[0], "exact-name"
    return None, None

async def guide_for(channel_id: str, name: str):
    feed = await snapshot()
    if feed is None:
        return {"status":"unconfigured","items":[],"message":"Configure a trusted XMLTV EPG source to see schedules."}
    if feed["error"] and not feed["channels"]:
        return {"status":"unavailable","items":[],"message":feed["error"]}
    matched, method = match_channel(feed["channels"], channel_id, name)
    if matched is None:
        return {"status":"unmatched","items":[],"message":"No verified programme match for this channel."}
    now = datetime.now(timezone.utc)
    items = [item for item in feed["programmes"].get(matched, [])
             if datetime.fromisoformat(item["stop"]) > now and
             datetime.fromisoformat(item["start"]) < now + timedelta(hours=48)][:MAX_RETURNED]
    return {"status":"ready" if items else "empty", "matched_id":matched,"match_method":method,
            "items":items, "message":feed["error"] or
            ("No upcoming programmes supplied." if not items else ""),
            "updated_at":datetime.fromtimestamp(feed["at"],timezone.utc).isoformat()}
