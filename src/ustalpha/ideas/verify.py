"""Mechanical citation checks for idea-catalog entries.

For every idea we check that (1) the URL resolves, (2) the agent's verbatim ``evidence_quote``
appears in the fetched text, and (3) any DOI / arXiv id resolves to a work whose title matches
``source_title``. Network access goes through an injectable ``fetch`` callable so the logic is
unit-testable offline.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
import ssl
import threading
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from html.parser import HTMLParser
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import truststore

from ustalpha.ideas.schema import Idea

type QuoteMatch = Literal["exact", "near", "absent", "unchecked"]
type IdCheck = Literal["match", "mismatch", "not_found", "none", "error"]
type Verdict = Literal[
    "verified",  # page fetched and quote found; ids (if any) match
    "id_verified",  # page not readable, but DOI/arXiv resolves to the cited title
    "quote_not_found",  # page fetched, quote absent
    "id_mismatch",  # DOI/arXiv resolves to a different work
    "dead",  # 404/410/DNS
    "unverifiable",  # bot-blocked, JS-only, timeout
    "bad_url",  # redirect/search link or missing
]


def is_bad_url(url: str) -> bool:
    """Redirect or search-engine link? Matched on host and path, so ``netinterest.co/`` passes."""
    if not url:
        return True
    parts = urlsplit(url)
    host, path = parts.hostname or "", parts.path
    return (
        "vertexaisearch" in host
        or host.endswith("googleusercontent.com")
        or host == "t.co"
        or (host.endswith("google.com") and path.startswith("/url"))
        or (host.endswith("bing.com") and path.startswith("/ck"))
    )


DEAD_CODES = {404, 410}
PDF_MAX_PAGES = 400  # annual reports put holdings tables past page 100
NEAR_THRESHOLD = 0.85
TITLE_THRESHOLD = 0.6
_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)


@dataclass(frozen=True)
class Page:
    """Result of one HTTP fetch."""

    url: str
    status: int | None
    content_type: str
    body: bytes
    error: str = ""


type Fetch = Callable[[str], Page]


# --------------------------------------------------------------------------- text utils
# Han, kana and hangul are written without spaces: treat each character as one token so that
# exact and fuzzy matching work the same way as for space-separated languages.
_CJK = re.compile(r"([\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff])")


def normalize(s: str) -> str:
    """Lowercase, NFKC, unify quotes/dashes; keep letters and digits of any script as tokens.

    Latin/Cyrillic/... words are tokens; every CJK character is its own token.
    """
    s = unicodedata.normalize("NFKC", s).lower()
    s = s.replace("ﬁ", "fi").replace("ﬂ", "fl")
    s = re.sub(r"-\s*\n\s*", "", s)  # de-hyphenate PDF line breaks
    s = _CJK.sub(r" \1 ", s)
    return " ".join(re.findall(r"[^\W_]+", s))


def quote_match(quote: str, text: str) -> QuoteMatch:
    """Find ``quote`` in ``text``: exact after normalisation, near (fuzzy >= 0.85), or absent."""
    q, t = normalize(quote), normalize(text)
    if not q:
        return "absent"
    if q in t:
        return "exact"
    qt, tt = q.split(), t.split()
    n = len(qt)
    anchors = set(qt[:3]) | set(qt[-3:])
    best = 0.0
    for i, tok in enumerate(tt):
        if tok not in anchors:
            continue
        lo = max(0, i - n)
        window = tt[lo : i + n + 1]
        sm = SequenceMatcher(None, qt, window, autojunk=False)
        matched = sum(b.size for b in sm.get_matching_blocks())
        best = max(best, matched / n)
        if best >= NEAR_THRESHOLD:
            return "near"
    return "absent"


BOT_CHALLENGE_MARKERS = (
    "making sure you're not a bot",
    "client challenge",
    "just a moment",
    "attention required",
    "verify you are human",
    "enable javascript and cookies",
)


def is_bot_challenge(text: str) -> bool:
    """True if a fetched page is an anti-bot interstitial rather than the source itself."""
    head = text[:3000].lower()
    return any(m in head for m in BOT_CHALLENGE_MARKERS)


def title_similarity(a: str, b: str) -> float:
    """Token Jaccard similarity of two titles after normalisation."""
    sa, sb = set(normalize(a).split()), set(normalize(b).split())
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip += 1
        for k, v in attrs:  # meta descriptions / citation_title carry abstracts on many sites
            if k == "content" and v and tag == "meta":
                self.parts.append(v)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def decode_html(body: bytes, content_type: str = "") -> str:
    """Decode with the charset from the header or <meta>, else UTF-8 (GBK, Shift_JIS, EUC-KR)."""
    m = re.search(r"charset=[\"']?([\w-]+)", content_type, re.IGNORECASE) or re.search(
        rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4096], re.IGNORECASE
    )
    enc = m.group(1) if m else "utf-8"
    enc = enc.decode("ascii", "replace") if isinstance(enc, bytes) else enc
    if enc.lower() in {"gb2312", "gbk"}:
        enc = "gb18030"  # superset; avoids errors on characters outside GB2312
    try:
        return body.decode(enc, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


def page_text(page: Page) -> str:
    """Readable text of a fetched page (HTML, PDF, JSON, plain text)."""
    body = page.body
    if not body:
        return ""
    if "pdf" in page.content_type or body[:5] == b"%PDF-":
        from pypdf import PdfReader  # noqa: PLC0415  (heavy import, only for PDFs)

        try:
            reader = PdfReader(io.BytesIO(body))
            if reader.is_encrypted:  # owner-password PDFs open with an empty user password
                reader.decrypt("")
            return "\n".join((p.extract_text() or "") for p in reader.pages[:PDF_MAX_PAGES])
        except Exception:
            return ""
    raw = decode_html(body, page.content_type)
    if "json" in page.content_type:
        return raw
    if "html" in page.content_type or raw.lstrip()[:1] == "<":
        p = _TextExtractor()
        p.feed(raw)
        return " ".join(p.parts)
    return raw


# --------------------------------------------------------------------------- fetching
def resolve_fetch_url(url: str) -> str:
    """Map URLs that need a machine-readable mirror (X posts) to one; others unchanged."""
    m = re.match(r"https?://(?:www\.)?(?:x|twitter)\.com/([^/]+)/status/(\d+)", url)
    if m:
        return f"https://api.fxtwitter.com/{m.group(1)}/status/{m.group(2)}"
    return url


_TLS = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # OS trust store; verification stays on


def _get(url: str, timeout: float) -> Page:
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_TLS) as r:
            body = r.read(15_000_000)
            return Page(r.geturl(), r.status, r.headers.get("Content-Type", ""), body)
    except urllib.error.HTTPError as e:
        return Page(url, e.code, "", b"", f"HTTP {e.code}")
    except Exception as e:  # DNS, TLS, timeout: all reported, none raised
        return Page(url, None, "", b"", f"{type(e).__name__}: {e}"[:200])


def http_fetch(url: str, timeout: float = 60.0) -> Page:
    """GET with a browser user agent and the OS trust store; one retry on timeout. Never raises."""
    p = _get(url, timeout)
    if p.status is None and "timed out" in p.error:
        p = _get(url, timeout * 2)
    return p


CACHE_STATUSES = frozenset({200, 404, 410})  # stable answers; 403/429/5xx are retried next run


def cached_fetch(cache_dir: Path, fetch: Fetch = http_fetch) -> Fetch:
    """Wrap ``fetch`` with an on-disk cache keyed by URL hash.

    Only stable answers (200, 404, 410) are cached, so a page that was blocked or erroring is
    fetched again next time. Writes are atomic (temp file + rename) and one lock per key keeps
    the 12 verifier threads from writing the same entry at once.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    locks: dict[str, threading.Lock] = {}
    guard = threading.Lock()

    def _atomic(path: Path, data: bytes) -> None:
        tmp = path.with_suffix(path.suffix + f".{threading.get_ident()}.tmp")
        tmp.write_bytes(data)
        Path(tmp).replace(path)

    def _f(url: str) -> Page:
        key = hashlib.sha256(url.encode()).hexdigest()[:24]
        with guard:
            lock = locks.setdefault(key, threading.Lock())
        with lock:
            meta, blob = cache_dir / f"{key}.json", cache_dir / f"{key}.bin"
            if meta.is_file() and blob.is_file():
                m = json.loads(meta.read_text())
                if m["status"] in CACHE_STATUSES:
                    return Page(
                        m["url"], m["status"], m["content_type"], blob.read_bytes(), m["error"]
                    )
            p = fetch(url)
            if p.status in CACHE_STATUSES:
                _atomic(blob, p.body)
                info = {"url": p.url, "status": p.status, "content_type": p.content_type,
                        "error": p.error}  # fmt: skip
                _atomic(meta, json.dumps(info).encode())
            return p

    return _f


# --------------------------------------------------------------------------- id checks
def _clean_doi(s: str) -> str | None:
    m = re.search(r"10\.\d{4,9}/\S+", s)
    return m.group(0).rstrip(".,;)") if m else None


def _clean_arxiv(s: str) -> str | None:
    m = re.search(r"(\d{4}\.\d{4,5})(v\d+)?", s) if "arxiv" in s.lower() else None
    return m.group(1) if m else None


def _arxiv_title(ax: str, fetch: Fetch) -> tuple[IdCheck | None, str]:
    p = fetch(f"https://export.arxiv.org/api/query?id_list={ax}")
    if p.status != 200:
        return "error", p.error
    ns = {"a": "http://www.w3.org/2005/Atom"}
    entry = ET.fromstring(p.body).find("a:entry", ns)
    t = entry.find("a:title", ns) if entry is not None else None
    title = " ".join((t.text or "").split()) if t is not None else ""
    if not title or title.lower() == "error":
        return "not_found", ""
    return None, title


def _crossref_title(doi: str, fetch: Fetch) -> tuple[IdCheck | None, str]:
    p = fetch(f"https://api.crossref.org/works/{doi}")
    if p.status == 404:
        return "not_found", ""
    if p.status != 200:
        return "error", p.error
    msg = json.loads(p.body).get("message", {})
    return None, " ".join(msg.get("title") or [""])


def check_identifier(idea: Idea, fetch: Fetch) -> tuple[IdCheck, str]:
    """Resolve the DOI/arXiv id and compare its title with ``source_title``."""
    ident = idea.doi_or_arxiv.strip()
    if not ident:
        return "none", ""
    if (ax := _clean_arxiv(ident)) is not None:
        status, title = _arxiv_title(ax, fetch)
    elif (doi := _clean_doi(ident)) is not None:
        status, title = _crossref_title(doi, fetch)
    else:
        return "error", f"unparseable id {ident!r}"
    if status is not None:
        return status, title
    sim = title_similarity(title, idea.source_title)
    return ("match" if sim >= TITLE_THRESHOLD else "mismatch"), title


# --------------------------------------------------------------------------- verdict
@dataclass(frozen=True)
class Check:
    """Verification outcome for one idea."""

    id: str
    url: str
    http_status: int | None
    text_chars: int
    quote: QuoteMatch
    id_check: IdCheck
    id_title: str
    verdict: Verdict
    note: str

    def as_row(self) -> dict[str, object]:
        """Flat dict for CSV output."""
        return asdict(self)


ARCHIVE_PREFIX = f"https://web.archive.org/web/{dt.date.today().year}id_/"  # nearest copy
SHORT_TEXT = 2000  # below this a "quote not found" may be a failed extraction, not a bad quote


_DNS_MARKERS = ("Name or service not known", "nodename nor servname", "Name does not resolve",
                "getaddrinfo failed", "No address associated")  # fmt: skip


def _is_dns_error(error: str) -> bool:
    """True if a fetch error means the host does not exist (Linux and macOS wordings)."""
    return any(m in error for m in _DNS_MARKERS)


def archive_text(url: str, fetch: Fetch) -> str:
    """Text of the Wayback Machine copy nearest to 2026 (``id_`` = original bytes), or ""."""
    page = fetch(ARCHIVE_PREFIX + url)
    if page.status != 200:
        return ""
    text = page_text(page)
    return "" if is_bot_challenge(text) else text


def verify_idea(idea: Idea, fetch: Fetch) -> Check:
    """Run all checks for one idea and assign a single verdict."""
    url = idea.url.strip()
    id_check, id_title = check_identifier(idea, fetch)

    def done(
        verdict: Verdict, page: Page | None, quote: QuoteMatch, chars: int, note: str
    ) -> Check:
        if id_check == "mismatch":
            verdict, note = "id_mismatch", f"id resolves to: {id_title}"
        return Check(
            idea.id,
            url,
            page.status if page else None,
            chars,
            quote,
            id_check,
            id_title,
            verdict,
            note,
        )

    if is_bad_url(url):
        return done("bad_url", None, "unchecked", 0, "redirect/search link or empty url")
    page = fetch(resolve_fetch_url(url))
    text = page_text(page) if page.status == 200 else ""
    if page.status in DEAD_CODES or (page.status is None and _is_dns_error(page.error)):
        v: Verdict = "id_verified" if id_check == "match" else "dead"
        return done(v, page, "unchecked", 0, page.error or f"HTTP {page.status}")
    blocked = len(normalize(text)) < 200 or is_bot_challenge(text)
    q = "unchecked" if blocked else quote_match(idea.evidence_quote, text)
    if q in {"exact", "near"}:
        return done("verified", page, q, len(text), "")
    if blocked or len(text) < SHORT_TEXT:
        # the live page blocks robots or did not extract: check the public archive copy
        arch = archive_text(url, fetch)
        aq = quote_match(idea.evidence_quote, arch) if len(normalize(arch)) >= 200 else "unchecked"
        if aq in {"exact", "near"}:
            return done("verified", page, aq, len(arch), "quote found in web.archive.org copy")
    if blocked:
        v = "id_verified" if id_check == "match" else "unverifiable"
        return done(v, page, "unchecked", len(text), page.error or "no readable text (blocked/JS)")
    return done("quote_not_found", page, q, len(text), "")
