import io
import json

import pytest
from pypdf import PdfReader, PdfWriter

from ustalpha.ideas.schema import Idea, extract_jsonl, parse_ideas
from ustalpha.ideas.verify import (
    Page,
    cached_fetch,
    check_identifier,
    decode_html,
    is_bad_url,
    normalize,
    page_text,
    quote_match,
    resolve_fetch_url,
    title_similarity,
    verify_idea,
)

BASE = {
    "id": "CX-001",
    "title": "Pre-release drift",
    "category": "event_macro",
    "mechanism": "m",
    "signal_definition": "s",
    "horizon_min": "5-30",
    "instruments": ["ZN"],
    "trade_type": "duration",
    "data_needed": ["1m bars"],
    "data_access": "have_databento",
    "source_type": "journal",
    "source_title": "Order flow and bond prices",
    "authors": "A. Author",
    "year": 2020,
    "url": "https://example.org/paper",
    "doi_or_arxiv": "",
    "evidence_quote": "order flow predicts bond returns at short horizons",
    "read_level": "abstract",
    "reported_effect": "t=3",
    "evidence_grade": "A",
    "intraday_relevance": "direct",
    "costs_risks": "costs",
    "novel": True,
}
PAGE_TEXT = (
    "<html><head><meta name='description' content='Abstract here.'></head><body>"
    "<script>var x='order flow predicts bond returns at short horizons';</script>"
    "<p>We show that Order-flow predicts bond   returns at short horizons, "
    "with t-stats above three.</p>" + "<p>filler text sentence.</p>" * 40 + "</body></html>"
)


def idea(**kw: object) -> Idea:
    return Idea.model_validate({**BASE, **kw})


def fake_fetch(pages: dict[str, Page]):
    def f(url: str) -> Page:
        return pages.get(url, Page(url, 404, "", b"", "HTTP 404"))

    return f


def html(url: str, body: str = PAGE_TEXT) -> Page:
    return Page(url, 200, "text/html", body.encode())


def test_parse_reports_errors_never_drops_silently() -> None:
    bad = {**BASE, "id": "CX-002", "category": "astrology"}
    text = (
        "intro\n```jsonl\n" + json.dumps(BASE) + "\n" + json.dumps(bad) + "\n{oops\n```\n## Top 10"
    )
    ideas, errors = parse_ideas(text)
    assert [i.id for i in ideas] == ["CX-001"]
    assert [ln for ln, _ in errors] == [2, 3]


def test_extract_prefers_jsonl_fence() -> None:
    text = "```python\n{'a': 1}\n```\n```jsonl\n{\"b\": 2}\n```"
    assert extract_jsonl(text) == ['{"b": 2}']


def test_schema_rejects_unknown_field_and_bad_url() -> None:
    with pytest.raises(ValueError, match="extra"):
        idea(foo=1)
    with pytest.raises(ValueError, match="http"):
        idea(url="ftp://x")


def test_round6_pod_fields_default_and_validate() -> None:
    assert idea().pod_firms == []
    assert idea().attribution == ""
    pod = idea(pod_firms=["Citadel", "Millennium"], attribution="reported")
    assert pod.pod_firms == ["Citadel", "Millennium"]
    with pytest.raises(ValueError, match="attribution"):
        idea(attribution="rumoured")


def test_normalize_and_quote_match() -> None:
    assert normalize("Order-flow “predicts”\nbond") == "order flow predicts bond"
    text = "lorem ipsum order flow predicts bond returns at short horizons dolor"
    assert quote_match("Order flow predicts bond returns", text) == "exact"
    assert quote_match("order flow predicts the bond returns at short horizons", text) == "near"
    assert quote_match("dealers absorb inventory overnight", text) == "absent"


def test_quote_in_script_does_not_count_but_visible_text_does() -> None:
    fetch = fake_fetch({"https://example.org/paper": html("https://example.org/paper")})
    c = verify_idea(idea(), fetch)
    assert (c.verdict, c.quote) == ("verified", "exact")
    no_text = "<html><script>var q='order flow predicts bond returns';</script></html>"
    fetch = fake_fetch({"https://example.org/paper": html("https://example.org/paper", no_text)})
    assert verify_idea(idea(), fetch).verdict == "unverifiable"


def test_verdicts_dead_bad_url_quote_missing() -> None:
    assert verify_idea(idea(), fake_fetch({})).verdict == "dead"
    bad = idea(url="https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc")
    assert verify_idea(bad, fake_fetch({})).verdict == "bad_url"
    fetch = fake_fetch({"https://example.org/paper": html("https://example.org/paper")})
    assert verify_idea(idea(evidence_quote="something else entirely"), fetch).verdict == (
        "quote_not_found"
    )


def test_doi_mismatch_overrides_verified() -> None:
    cr = json.dumps({"message": {"title": ["A totally different topic in biology"]}})
    fetch = fake_fetch(
        {
            "https://example.org/paper": html("https://example.org/paper"),
            "https://api.crossref.org/works/10.1000/xyz": Page(
                "", 200, "application/json", cr.encode()
            ),
        }
    )
    c = verify_idea(idea(doi_or_arxiv="doi:10.1000/xyz."), fetch)
    assert c.id_check == "mismatch"
    assert c.verdict == "id_mismatch"


def test_arxiv_match_rescues_blocked_page() -> None:
    atom = (
        '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Order flow and\n bond prices'
        "</title></entry></feed>"
    )
    fetch = fake_fetch(
        {
            "https://example.org/paper": Page("", 403, "", b"", "HTTP 403"),
            "https://export.arxiv.org/api/query?id_list=2401.10722": Page(
                "", 200, "application/atom+xml", atom.encode()
            ),
        }
    )
    i = idea(doi_or_arxiv="arXiv:2401.10722v2")
    assert check_identifier(i, fetch)[0] == "match"
    assert verify_idea(i, fetch).verdict == "id_verified"


def test_x_status_uses_mirror_and_titles() -> None:
    assert resolve_fetch_url("https://x.com/someone/status/123?s=20") == (
        "https://api.fxtwitter.com/someone/status/123"
    )
    assert resolve_fetch_url("https://example.org/a") == "https://example.org/a"
    assert title_similarity("Order Flow and Bond Prices", "order flow and bond prices") == 1.0


def test_bot_challenge_page_is_unverifiable_not_a_failure() -> None:
    challenge = (
        "<html><title>Making sure you're not a bot!</title><body>" + "x y z " * 400 + "</body>"
    )
    fetch = fake_fetch({"https://example.org/paper": html("https://example.org/paper", challenge)})
    assert verify_idea(idea(), fetch).verdict == "unverifiable"


def test_normalize_keeps_cjk_and_matches_quotes() -> None:
    assert normalize("国债期货 T2509") == "国 债 期 货 t2509"
    assert quote_match("日内策略", "这是国债期货的日内策略研究") == "exact"
    assert quote_match("債券先物の日中取引", "長期国債先物の日中取引について") == "near"


def test_decode_html_uses_meta_charset() -> None:
    body = '<html><meta charset="gbk"><p>国债期货</p></html>'.encode("gbk")
    assert "国债期货" in decode_html(body)


def test_blocked_page_verified_via_archive_copy() -> None:
    url = BASE["url"]
    pages = {
        url: Page(url, 403, "", b"", "HTTP 403"),
        "https://web.archive.org/web/2026id_/" + url: html("archive"),
    }
    c = verify_idea(idea(), fake_fetch(pages))
    assert c.verdict == "verified"
    assert "archive" in c.note


def test_blocked_page_without_archive_stays_unverifiable() -> None:
    url = BASE["url"]
    c = verify_idea(idea(), fake_fetch({url: Page(url, 403, "", b"", "HTTP 403")}))
    assert c.verdict == "unverifiable"


def test_long_page_without_quote_does_not_use_archive() -> None:
    url = BASE["url"]
    other = "<p>" + "unrelated text " * 400 + "</p>"
    pages = {url: html(url, other), "https://web.archive.org/web/2026id_/" + url: html("a")}
    assert verify_idea(idea(), fake_fetch(pages)).verdict == "quote_not_found"


def test_cache_keeps_only_stable_answers(tmp_path) -> None:
    calls: list[str] = []

    def fetch(url: str) -> Page:
        calls.append(url)
        return Page(url, 403 if "blocked" in url else 200, "text/html", b"<p>x</p>")

    f = cached_fetch(tmp_path, fetch)
    f("https://a.org/ok")
    f("https://a.org/ok")
    f("https://a.org/blocked")
    f("https://a.org/blocked")
    assert calls == ["https://a.org/ok", "https://a.org/blocked", "https://a.org/blocked"]
    assert not list(tmp_path.glob("*.tmp"))


def test_bad_url_matches_host_not_substring() -> None:
    assert is_bad_url("https://t.co/abc")
    assert is_bad_url("https://www.google.com/url?q=x")
    assert is_bad_url("https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc")
    assert is_bad_url("")
    assert not is_bad_url("https://www.netinterest.co/p/peak-pod")
    assert not is_bad_url("https://www.google.com/search/about")


def test_aes_encrypted_pdf_is_opened() -> None:
    w = PdfWriter()
    w.add_blank_page(width=72, height=72)
    w.encrypt(user_password="", owner_password="owner", algorithm="AES-256")
    buf = io.BytesIO()
    w.write(buf)
    body = buf.getvalue()
    assert PdfReader(io.BytesIO(body)).is_encrypted
    assert page_text(Page("https://x.org/a.pdf", 200, "application/pdf", body)) == ""
