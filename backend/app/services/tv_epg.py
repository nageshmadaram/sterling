"""Bounded read-only XMLTV adapter for the TV player's programme guide.

Guides come from a fixed, operator-controlled list of public XMLTV files whose
channel ids line up with the playlists the player ships with:

* iptv-epg.org (India) uses iptv-org channel ids (``TV9Telugu.in``), so the
  iptv-org playlists' ``tvg-id="TV9Telugu.in@SD"`` matches once the feed
  suffix is dropped.
* i.mjh.nz Pluto / Samsung TV Plus / Plex guides use the same ids as those
  playlists' ``tvg-id``.
* epgshare01 (India, UK, UAE) uses its own ids ('abn.andhra.jyothi.in'), so it
  is matched by name: exact, HD-insensitive, then spelling-tolerant
  ('Jyoti'/'Jyothi') with trailing language/format words dropped ('6 TV Telugu'
  -> '6 TV'). A name is only trusted when it identifies exactly one channel.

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
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET
import zlib

import aiohttp

MAX_COMPRESSED = 12 * 1024 * 1024
MAX_XML = 64 * 1024 * 1024
MAX_PROGRAMMES = 150_000
MAX_REDIRECTS = 3
CACHE_SECONDS = 6 * 3600
MAX_STALE_SECONDS = 24 * 3600
RETRY_SECONDS = 300
MAX_RETURNED = 40
# Gap fillers some providers emit instead of a schedule (iptv-epg.org: "No Data").
PLACEHOLDER_TITLES = frozenset(("no data", "no information", "no info", "to be announced", "tba"))
DEFAULT_SOURCES = (
    "https://iptv-epg.org/files/epg-in.xml.gz",
    # Same India listings m3u-edit republishes, without its bot challenge.
    "https://epgshare01.online/epgshare01/epg_ripper_IN1.xml.gz",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/us.xml.gz",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/SamsungTVPlus/us.xml.gz",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/Plex/us.xml.gz",
    # Global news / Free-TV coverage (UK) and Middle East, which carries many Indian feeds.
    "https://epgshare01.online/epgshare01/epg_ripper_UK1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_AE1.xml.gz",
)
# One state record per source URL; see _empty_state().
_SOURCES: dict = {}
_LOCK = None
_REFRESH = None

def configured_sources() -> list:
    """Only operator-controlled URLs (comma separated), never user input."""
    value = os.getenv("STERLING_TV_EPG_URL", "").strip()
    if value.lower() in ("off", "none", "disabled"):
        return []
    urls = [part.strip() for part in value.split(",") if part.strip()] if value else list(DEFAULT_SOURCES)
    return list(dict.fromkeys(urls))[:8]

def configured_source() -> str:
    sources = configured_sources()
    return sources[0] if sources else ""

def normalize(value: str) -> str:
    return re.sub(r"[^\w]+", "", (value or "").casefold(), flags=re.UNICODE)

def _strip_hd(value: str) -> str:
    return value[:-2] if value.endswith("hd") and len(value) > 5 else value

def guide_name(value: str) -> str:
    """Guide display names carry provider decoration: 'IN - Aaj Tak', 'Aaj Tak HD.in'."""
    value = re.sub(r"^\s*[A-Z]{2,3}\s*[-:|]\s+", "", value or "")
    value = re.sub(r"\.[a-z]{2}\s*$", "", value)
    return normalize(value)

def channel_name(value: str) -> str:
    """Playlist names carry stream decoration: 'TV9 Telugu (720p) [Geo-blocked]'."""
    return normalize(re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", value or ""))

def skeleton(value: str) -> str:
    """Spelling-tolerant key: 'abnandhrajyothi' and 'abnandhrajyoti' agree.

    Drops 'h' and vowels (keeping a leading vowel and every digit) and collapses
    repeats, so transliteration variants of Indian channel names line up.
    """
    if not value:
        return ""
    head, rest = value[0], value[1:].replace("h", "")
    rest = re.sub(r"[aeiouy]", "", rest)
    return re.sub(r"(.)\1+", r"\1", head + rest)

def strip_generic(value: str) -> str:
    """'6tvtelugu' -> '6tv', '4tvnews' -> '4tv': trailing language/format words only."""
    stripped = value
    while True:
        shorter = re.sub(r"(telugu|tamil|hindi|kannada|malayalam|marathi|bengali|bangla|gujarati|"
                         r"punjabi|odia|india|news|live|channel|hd|sd)$", "", stripped)
        if shorter == stripped or len(shorter) < 3:
            break
        stripped = shorter
    return stripped if stripped != value and (len(stripped) >= 4 or re.search(r"\d", stripped)) else ""

def base_id(channel_id: str) -> str:
    """iptv-org playlists suffix the feed: 'TV9Telugu.in@SD' is guide id 'TV9Telugu.in'."""
    return (channel_id or "").strip().split("@", 1)[0].strip().casefold()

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
    # An external DOCTYPE reference ('<!DOCTYPE tv SYSTEM "xmltv.dtd">') is
    # never fetched by expat; only an internal subset can declare entities.
    if re.search(br"<!\s*ENTITY\b|<!\s*DOCTYPE[^>\[]*\[", xml, flags=re.I):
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
                if title and title.casefold() not in PLACEHOLDER_TITLES and len(programmes[channel_id]) < 100:
                    programmes[channel_id].append({
                        "title": title, "description": _text(element, "desc")[:240],
                        "start": start.isoformat(), "stop": stop.isoformat()
                    })
            element.clear()
            if root is not None: root.clear()
    for rows in programmes.values():
        rows.sort(key=lambda row: row["start"])
    return channels, dict(programmes)

def name_index(channels: dict, programmes: dict):
    """Exact, HD-insensitive and spelling-tolerant name indexes over listed channels."""
    exact, loose, fuzzy = defaultdict(set), defaultdict(set), defaultdict(set)
    for key, aliases in channels.items():
        if not programmes.get(key):
            continue
        for alias in aliases:
            name = guide_name(alias)
            if len(name) >= 3:
                exact[name].add(key)
                loose[_strip_hd(name)].add(key)
                fuzzy[skeleton(_strip_hd(name))].add(key)
    return dict(exact), dict(loose), dict(fuzzy)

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

def _check_url(url: str):
    from app.services.media_health import public_url
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password or
        parts.fragment or len(url) > 2048):
        raise ValueError("EPG source must be a public HTTPS URL")
    # Reject private IP literals; PublicResolver also rejects private DNS answers.
    public_url(url)

def _decode(raw: bytes):
    if raw.startswith(b"\x1f\x8b"):
        raw = _expand_gzip(raw)
    return parse_xmltv(raw)

async def fetch_guide(url: str):
    from app.services.media_health import PublicResolver
    _check_url(url)
    timeout = aiohttp.ClientTimeout(total=60, connect=8, sock_read=20)
    connector = aiohttp.TCPConnector(resolver=PublicResolver(), limit=2, use_dns_cache=False)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout, trust_env=False,
                                     auto_decompress=False) as session:
        target = url
        for _ in range(MAX_REDIRECTS + 1):
            async with session.get(target, allow_redirects=False,
                                   headers={"Accept": "application/xml,application/gzip,*/*"}) as response:
                if response.status in (301, 302, 303, 307, 308):
                    # Each hop is re-validated, so a redirect cannot reach a private host.
                    target = urljoin(target, response.headers.get("Location", ""))
                    _check_url(target)
                    continue
                if response.status != 200:
                    raise ValueError("EPG source unavailable (HTTP " + str(response.status) + ")")
                if response.content_length and response.content_length > MAX_COMPRESSED:
                    raise ValueError("EPG source is too large")
                data = bytearray()
                async for block in response.content.iter_chunked(65536):
                    data.extend(block)
                    if len(data) > MAX_COMPRESSED:
                        raise ValueError("EPG source exceeds download limit")
                break
        else:
            raise ValueError("EPG source redirected too many times")
    raw = bytes(data)
    if not raw[:64].lstrip(b"\xef\xbb\xbf \t\r\n").startswith((b"<", b"\x1f\x8b")):
        # e.g. an HTML bot challenge served with HTTP 200.
        raise ValueError("EPG source did not return XMLTV")
    return await asyncio.to_thread(_decode, raw)

def _empty_state():
    return {"at": 0.0, "channels": {}, "programmes": {}, "exact": {}, "loose": {}, "fuzzy": {},
            "error": "", "retry_after": 0.0}

def _due(state: dict, now: float) -> bool:
    return now >= state["retry_after"] and (not state["channels"] or now - state["at"] >= CACHE_SECONDS)

async def _refresh_one(url: str):
    state = _SOURCES.setdefault(url, _empty_state())
    now = time.time()
    try:
        channels, programmes = await fetch_guide(url)
        if not channels:
            raise ValueError("EPG source listed no channels")
        exact, loose, fuzzy = name_index(channels, programmes)
        state.update(at=time.time(), channels=channels, programmes=programmes, exact=exact,
                     loose=loose, fuzzy=fuzzy, error="", retry_after=0.0)
    except (ValueError, aiohttp.ClientError, asyncio.TimeoutError, ET.ParseError, OSError, zlib.error) as exc:
        # Bounded stale-while-error avoids an empty guide during short outages.
        if state["at"] and now - state["at"] < MAX_STALE_SECONDS:
            state["error"] = "Source temporarily unavailable; showing last successful guide."
        else:
            state.update(_empty_state())
            state["error"] = "EPG feed unavailable: " + str(exc)[:160]
        state["retry_after"] = now + RETRY_SECONDS

async def _refresh(urls: list):
    global _LOCK
    if _LOCK is None:
        _LOCK = asyncio.Lock()
    async with _LOCK:
        now = time.time()
        due = [url for url in urls if _due(_SOURCES.setdefault(url, _empty_state()), now)]
        if due:
            await asyncio.gather(*(_refresh_one(url) for url in due))

async def snapshot():
    """Loaded sources in priority order, or None when the guide is disabled.

    The first load is awaited; later refreshes run in the background while the
    previous listings keep serving (stale-while-revalidate).
    """
    global _REFRESH
    urls = configured_sources()
    if not urls:
        return None
    now = time.time()
    states = [_SOURCES.setdefault(url, _empty_state()) for url in urls]
    if any(_due(state, now) for state in states):
        if not any(state["channels"] for state in states):
            await _refresh(urls)
        elif _REFRESH is None or _REFRESH.done():
            _REFRESH = asyncio.create_task(_refresh(urls))
    return [(url, _SOURCES[url]) for url in urls]

def warm():
    """Start the first download in the background so the first viewer does not wait."""
    global _REFRESH
    if configured_sources() and (_REFRESH is None or _REFRESH.done()):
        _REFRESH = asyncio.get_running_loop().create_task(_refresh(configured_sources()))

def match_channel(channels: dict, channel_id: str, name: str, programmes=None):
    """Single-source match: tvg-id (feed suffix ignored), then a unique exact name."""
    if channel_id:
        for candidate in dict.fromkeys((channel_id.strip().casefold(), base_id(channel_id))):
            if candidate and candidate in channels and (programmes is None or programmes.get(candidate)):
                return candidate, "tvg-id"
    target = channel_name(name)
    if not target or len(target) < 4:
        return None, None
    matches = [key for key, aliases in channels.items()
               if (programmes is None or programmes.get(key)) and
               any(guide_name(alias) == target for alias in aliases)]
    if len(matches) == 1:
        return matches[0], "exact-name"
    return None, None

def match_sources(sources: list, channel_id: str, name: str):
    """Across sources (priority order): every tvg-id first, then unique names.

    Returns (url, state, guide id, method). Names are only trusted when they
    identify exactly one listed channel in a source; nothing is guessed.
    """
    ids = [key for key in dict.fromkeys((channel_id.strip().casefold(), base_id(channel_id))) if key]
    for url, state in sources:
        for key in ids:
            if state["programmes"].get(key):
                return url, state, key, "tvg-id"
    target = channel_name(name)
    # 'TV9Telugu.in@SD' doubles as a name ('tv9telugu') when the title is decorated.
    from_id = normalize(re.sub(r"\.[a-z]{2}$", "", base_id(channel_id)))
    names = [value for value in dict.fromkeys((target, from_id)) if len(value) >= 4]
    def probes(index, value):
        if index == "exact":
            return [value]
        if index == "loose":
            return [_strip_hd(value)]
        # Spelling-tolerant, then without trailing language/format words.
        bare = strip_generic(_strip_hd(value))
        return [key for key in dict.fromkeys((skeleton(_strip_hd(value)), skeleton(bare) if bare else "")) if len(key) >= 3]
    for index, method in (("exact", "exact-name"), ("loose", "name"), ("fuzzy", "fuzzy-name")):
        for value in names:
            for probe in probes(index, value):
                for url, state in sources:
                    keys = state.get(index, {}).get(probe, ())
                    if len(keys) == 1:
                        return url, state, next(iter(keys)), method
    return None, None, None, None

async def guide_for(channel_id: str, name: str):
    sources = await snapshot()
    if sources is None:
        return {"status":"unconfigured","items":[],"message":"Configure a trusted XMLTV EPG source to see schedules."}
    loaded = [(url, state) for url, state in sources if state["channels"]]
    if not loaded:
        if any(state["error"] for _, state in sources):
            return {"status":"unavailable","items":[],"message":"Programme guide sources are unavailable. Try again shortly."}
        return {"status":"loading","items":[],"message":"Programme guide is loading. Try again shortly."}
    url, state, matched, method = match_sources(loaded, channel_id, name)
    if matched is None:
        return {"status":"unmatched","items":[],"message":"No programme guide is published for this channel."}
    now = datetime.now(timezone.utc)
    items = [item for item in state["programmes"].get(matched, [])
             if datetime.fromisoformat(item["stop"]) > now and
             datetime.fromisoformat(item["start"]) < now + timedelta(hours=48)][:MAX_RETURNED]
    return {"status":"ready" if items else "empty", "matched_id":matched,"match_method":method,
            "source":urlsplit(url).hostname or "", "items":items, "message":state["error"] or
            ("No upcoming programmes supplied." if not items else ""),
            "updated_at":datetime.fromtimestamp(state["at"],timezone.utc).isoformat()}
