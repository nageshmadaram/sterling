"""Local read-only capture of an authorized Market Madddy reference page.

Stores response content, request/response clocks and parsed rows. Does not
submit trades, authenticate, bypass access controls, or use PHP output as
an input to the Sterling strategy. No background service is installed.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import gzip
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

URL = "https://marketmaddy.com/rgs1/ymad5new.php"
IST = ZoneInfo("Asia/Kolkata")
MAX_BODY = 2_000_000
MAX_DURATION = 8 * 3600
# Deliberately exclude cookies, authentication, arbitrary X-* headers and URLs
# containing query strings. Missing headers stay missing, not inferred misses.
CACHE_HEADER_NAMES = (
    "date", "age", "cache-control", "etag", "expires", "last-modified",
    "vary", "via", "x-cache", "x-cache-hits", "cf-cache-status", "cf-ray",
    "server", "content-type", "content-length", "content-encoding",
)
MAX_METADATA_VALUE = 512
SYMBOLS = set("""NIFTY BANKNIFTY SENSEX ABB ADANIENSOL ADANIENT ADANIGREEN
ADANIPORTS ASIANPAINT AXISBANK BAJAJFINSV BAJFINANCE BHARTIARTL BSE COFORGE
DLF EICHERMOT HAL HCLTECH HDFCBANK HINDALCO HINDZINC ICICIBANK INDUSINDBK
INFY JINDALSTEL JSWSTEEL LT M&M MARUTI MCX PAYTM RELIANCE SBIN SRF SUNPHARMA
SUPREMEIND TCS TECHM TITAN TVSMOTOR VOLTAS""".split())


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.rows = []
        self.text = []
        self.hidden = 0
        self.refresh = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        if tag == "meta":
            a = dict(attrs)
            if a.get("http-equiv", "").lower() == "refresh":
                self.refresh.append(a.get("content", ""))
        if tag == "tr":
            self.stack.append({"cells": [], "cell": None})
        if not self.stack:
            return
        row = self.stack[-1]
        if tag in ("td", "th"):
            if row["cell"] is not None:
                row["cells"].append("".join(row["cell"]).strip())
            row["cell"] = []
        elif tag in ("br", "p", "div") and row["cell"] is not None:
            row["cell"].append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)
        if not self.stack:
            return
        row = self.stack[-1]
        if tag in ("td", "th", "tr") and row["cell"] is not None:
            row["cells"].append("".join(row["cell"]).strip())
            row["cell"] = None
        if tag == "tr":
            self.rows.append(self.stack.pop()["cells"])

    def handle_data(self, text):
        if self.hidden:
            return
        self.text.append(text)
        if self.stack and self.stack[-1]["cell"] is not None:
            self.stack[-1]["cell"].append(text)


NUM = re.compile(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?")
CLOCK = re.compile(r"\b(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d\b")


def number(cell):
    found = NUM.search(cell)
    if not found:
        raise ValueError("Missing numeric cell")
    return float(found.group().replace(",", ""))


def parse(html):
    parser = TableParser()
    parser.feed(html)
    parser.close()
    rows, rejected, duplicate = {}, [], []
    for cells in parser.rows:
        if len(cells) != 8:
            continue
        sym = re.sub(r"^\s*\d+\s*\.\s*", "", cells[0]).strip().upper()
        if sym not in SYMBOLS:
            continue
        try:
            direction = re.search(r"\b(BUY|SELL)\b", cells[2], re.I)
            clock = CLOCK.search(cells[2])
            if direction is None or clock is None:
                raise ValueError("Missing direction or time")
            row = dict(symbol=sym, ltp=number(cells[1]),
                       direction=direction.group().upper(), signal_time=clock.group(),
                       entry=number(cells[3]), exit=number(cells[4]),
                       stoploss=number(cells[5]), raw_cells=cells)
            if sym in rows:
                duplicate.append(sym)
            rows[sym] = row
        except ValueError:
            rejected.append(sym)
    updated = re.findall(r"Updated\s*Time\s*:\s*([0-9:]+)", " ".join(parser.text), re.I)
    headers = sum([re.sub(r"\s+", " ", c).strip().lower() for c in cells]
                  == ["indices", "ltp", "signal", "entry", "exit", "stoploss", "ohl", "last signal"]
                  for cells in parser.rows)
    # Readable partial pages remain partial; absence is never an exit signal.
    readable = headers == 2 and bool(updated) and bool(rows) and not duplicate and not rejected
    return dict(layout_readable=bool(readable), rows=rows, count=len(rows), missing=sorted(SYMBOLS - rows.keys()),
                duplicates=sorted(set(duplicate)), rejected=sorted(set(rejected)),
                page_update_times=updated, meta_refresh=parser.refresh,
                complete=set(rows) == SYMBOLS and not duplicate and not rejected)


def clock():
    return datetime.now(IST).isoformat(timespec="milliseconds")


def response_metadata(response):
    """Bounded cache diagnostics only; do not persist the whole header map."""
    headers, truncated = {}, []
    for name in CACHE_HEADER_NAMES:
        values = response.headers.get_all(name, [])
        if not values:
            continue
        value = ", ".join(values)
        if len(value) > MAX_METADATA_VALUE:
            truncated.append(name)
        headers[name] = value[:MAX_METADATA_VALUE]
    final = urlparse(response.geturl())
    # Do not save query/fragment/userinfo even for same-host redirects.
    final_page = final._replace(netloc=final.hostname or "", query="", fragment="").geturl()
    return dict(metadata_schema=1, response_status=response.status,
                response_headers=headers, response_headers_truncated=truncated,
                response_page=final_page[:MAX_METADATA_VALUE])


class PageMetadata(HTMLParser):
    """Fingerprint markup structure, excluding changing prices and text."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.structure = hashlib.sha256()
        self.scripts = self.forms = self.inputs = self.selects = 0
        self.in_title = False
        self.title = ""

    def handle_starttag(self, tag, attrs):
        self.structure.update(json.dumps([tag, sorted(name for name, _ in attrs)],
                                         separators=(",", ":")).encode())
        self.scripts += tag == "script"
        self.forms += tag == "form"
        self.inputs += tag == "input"
        self.selects += tag == "select"
        if tag == "title":
            self.in_title = True

    def handle_endtag(self, tag):
        self.structure.update(("/" + tag).encode())
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title = (self.title + data)[:MAX_METADATA_VALUE]


def page_metadata(html, *, body_bytes, charset, parsed):
    page = PageMetadata()
    page.feed(html)
    page.close()
    return dict(body_bytes=body_bytes, charset=charset,
                title=" ".join(page.title.split()),
                structure_sha256=page.structure.hexdigest(), script_count=page.scripts,
                form_count=page.forms, input_count=page.inputs, select_count=page.selects,
                page_update_times=parsed["page_update_times"][:8],
                meta_refresh=[v[:MAX_METADATA_VALUE] for v in parsed["meta_refresh"][:8]])


def capture(output):
    started = clock()
    request = Request(URL, headers={"User-Agent": "Sterling-Reference-Research/1.0",
                                    "Accept": "text/html"})
    with urlopen(request, timeout=15) as response:
        if urlparse(response.geturl()).hostname != urlparse(URL).hostname:
            raise ValueError("Unexpected redirect; authentication/access must be resolved manually")
        content = response.read(MAX_BODY + 1)
        if len(content) > MAX_BODY:
            raise ValueError("Response exceeded bounded size")
        received = clock()
        charset = response.headers.get_content_charset() or "utf-8"
        date_header = response.headers.get("Date")
        metadata = response_metadata(response)
    digest = hashlib.sha256(content).hexdigest()
    raw = output / "raw" / (digest + ".html.gz")
    raw.parent.mkdir(mode=0o700, exist_ok=True)
    if not raw.exists():
        with gzip.open(raw, "wb") as f:
            f.write(content)
    html = content.decode(charset, errors="replace")
    parsed = parse(html)
    return dict(request_started=started, response_received=received,
                response_date=date_header, content_sha256=digest, **parsed, **metadata,
                page_metadata=page_metadata(html, body_bytes=len(content),
                                            charset=charset, parsed=parsed))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--duration", type=int, default=0,
                    help="0 means one request; otherwise bounded capture seconds")
    ap.add_argument("--interval", type=int, default=30)
    ap.add_argument("--authorized", action="store_true",
                    help="Confirm automated access to the reference page is permitted")
    args = ap.parse_args()
    if not args.authorized:
        ap.error("Confirm that automated access is permitted before capturing")
    if not 0 <= args.duration <= MAX_DURATION or args.interval < 15:
        ap.error("Duration must be 0..28800 seconds and interval at least 15 seconds")
    args.output.mkdir(parents=True, mode=0o700, exist_ok=True)
    deadline = time.monotonic() + args.duration
    good = failed = 0
    with (args.output / "snapshots.jsonl").open("a", encoding="utf-8") as log:
        while True:
            try:
                result = capture(args.output)
                log.write(json.dumps(result, allow_nan=False) + "\n")
                log.flush()
                print(result["response_received"], "ROWS=", result["count"],
                      "COMPLETE=", result["complete"],
                      "UPDATED=", result["page_update_times"],
                      "META_REFRESH=", result["meta_refresh"], flush=True)
                if not result["complete"]:
                    print("MISSING=", result["missing"], "REJECTED=", result["rejected"],
                          "DUPLICATES=", result["duplicates"], flush=True)
                    raise SystemExit("STOP: Reference layout or access unverified; raw response retained")
                good += 1
            except HTTPError as exc:
                log.write(json.dumps({"response_received": clock(), "http_error": exc.code}) + "\n")
                log.flush()
                raise SystemExit(f"STOP: HTTP {exc.code}; do not bypass the source restriction")
            except (OSError, ValueError, LookupError) as exc:
                failed += 1
                log.write(json.dumps({"response_received": clock(),
                                      "error": type(exc).__name__}) + "\n")
                log.flush()
                raise SystemExit(f"STOP: {type(exc).__name__}; inspect connectivity or source layout")
            if args.duration == 0 or time.monotonic() + args.interval > deadline:
                break
            time.sleep(args.interval)
    print(f"CAPTURE_COMPLETE snapshots={good} failures={failed}")


if __name__ == "__main__":
    main()
