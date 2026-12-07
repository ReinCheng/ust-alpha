import gzip
import io
import json
from datetime import date, time
from email.message import Message
from pathlib import Path
from typing import Any
from urllib.error import HTTPError

import numpy as np
import pandas as pd
import pytest

from ustalpha.data import funding as fd


def _utc(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def _days(*values: str) -> pd.Series:
    return pd.Series(pd.to_datetime(list(values), utc=True))


def test_ny_to_utc_handles_daylight_saving() -> None:
    out = fd.ny_to_utc(_days("2026-01-15", "2026-07-15"), time(12, 15))
    assert list(out) == [_utc("2026-01-15 17:15"), _utc("2026-07-15 16:15")]


def test_business_days_skip_holidays_and_closures() -> None:
    out = fd.business_days_after(_days("2026-11-25", "2018-12-04", "2026-12-04"), 1)
    assert list(out) == list(pd.to_datetime(["2026-11-27", "2018-12-06", "2026-12-07"]))
    two = fd.business_days_after(_days("2026-11-25"), 2)
    assert two.iloc[0] == pd.Timestamp("2026-11-30")
    with pytest.raises(ValueError, match="at least 1"):
        fd.business_days_after(_days("2026-11-25"), 0)


def _seclending_payload() -> dict[str, Any]:
    return {
        "seclending": {
            "operations": [
                {
                    "operationId": "SL 011526 25",
                    "operationType": "Securities Lending",
                    "auctionStatus": "Results",
                    "operationDate": "2026-01-15",
                    "settlementDate": "2026-01-15",
                    "maturityDate": "2026-01-16",
                    "releaseTime": "12:00",
                    "closeTime": "12:15",
                    "lastUpdated": "2026-01-15 12:15:40",
                    "totalParAmtSubmitted": 30_000_000,
                    "totalParAmtAccepted": 25_000_000,
                    "details": [
                        {
                            "cusip": "91282CAA9",
                            "securityDescription": "T 01.000 01/15/30",
                            "parAmtSubmitted": 20_000_000,
                            "parAmtAccepted": 15_000_000,
                            "weightedAverageRate": 0.35,
                            "somaHoldings": 1_000_000_000,
                            "theoAvailToBorrow": 900_000_000,
                            "actualAvailToBorrow": 880_000_000,
                            "outstandingLoans": 20_000_000,
                        },
                        {
                            "cusip": "91282CBB7",
                            "securityDescription": "T 02.000 01/15/32",
                            "parAmtSubmitted": 10_000_000,
                            "parAmtAccepted": 10_000_000,
                            "weightedAverageRate": '"N/A"',
                            "somaHoldings": "NA",
                            "theoAvailToBorrow": 0,
                            "actualAvailToBorrow": 0,
                            "outstandingLoans": 0,
                        },
                    ],
                },
                {
                    "operationId": "SL 061599 1",
                    "operationType": "Securities Lending",
                    "operationDate": "1999-06-15",
                    "closeTime": "12:30",
                    "lastUpdated": "2006-12-08 19:15:00",
                    "totalParAmtSubmitted": 1,
                    "totalParAmtAccepted": 1,
                    "details": [],
                },
                {
                    "operationId": "EX 011626 1",
                    "operationType": "Extensions",
                    "operationDate": "2026-01-16",
                    "lastUpdated": "2026-01-20 06:00:09",
                    "totalParAmtExtended": 5_000_000,
                    "details": [
                        {
                            "cusip": "91282CAA9",
                            "securityDescription": "T 01.000 01/15/30",
                            "parAmtExtended": 5_000_000,
                        }
                    ],
                },
            ]
        }
    }


def test_parse_seclending_units_keys_and_release_times() -> None:
    tables = fd.parse_seclending(_seclending_payload())
    ops = tables.operations.set_index("operation_id")
    # 12:15 close + 5 minutes, in January (UTC-5).
    assert ops.loc["SL 011526 25", "available_at"] == _utc("2026-01-15 17:20")
    # The 2006 archive stamp is a backfill and is ignored.
    assert ops.loc["SL 061599 1", "available_at"] == _utc("1999-06-15 16:35")
    # Extension: next business day (Monday 2026-01-19 is MLK day) 06:00, then the same-week stamp.
    assert ops.loc["EX 011626 1", "available_at"] == _utc("2026-01-20 11:00:09")
    details = tables.details
    assert list(details["cusip"]) == ["91282CAA9", "91282CBB7", "91282CAA9"]
    assert details["wavg_fee_bp"].iloc[0] == pytest.approx(35.0)
    assert np.isnan(details["wavg_fee_bp"].iloc[1])
    assert np.isnan(details["soma_holdings_usd"].iloc[1])
    assert np.isnan(details["wavg_rate_pct"].iloc[2])
    assert details["par_extended_usd"].iloc[2] == 5_000_000
    assert (details["available_at"].iloc[:2] == _utc("2026-01-15 17:20")).all()
    assert not details.duplicated(["operation_id", "cusip", "detail_seq"]).any()
    assert set(details["detail_seq"]) == {0}


def test_parse_seclending_rejects_bad_payloads() -> None:
    with pytest.raises(ValueError, match="not a seclending"):
        fd.parse_seclending({"refRates": []})
    payload = _seclending_payload()
    ops = payload["seclending"]["operations"]
    ops.append(ops[0])
    with pytest.raises(ValueError, match="repeats an operation id"):
        fd.parse_seclending(payload)


def _rates_payload() -> dict[str, Any]:
    return {
        "refRates": [
            {
                "effectiveDate": "2026-11-25",
                "type": "SOFR",
                "percentRate": 3.93,
                "percentPercentile1": "NA",
                "percentPercentile25": 3.91,
                "percentPercentile75": 3.99,
                "percentPercentile99": 4.02,
                "volumeInBillions": 3298,
                "revisionIndicator": "",
            },
            {
                "effectiveDate": "2026-11-25",
                "type": "EFFR",
                "percentRate": 3.89,
                "targetRateFrom": 3.75,
                "targetRateTo": 4.0,
                "volumeInBillions": 96,
                "revisionIndicator": "",
            },
            {
                "effectiveDate": "2026-11-27",
                "type": "SOFRAI",
                "average30day": 3.93536,
                "index": 1.26979852,
                "revisionIndicator": "",
            },
            {
                "effectiveDate": "2026-07-02",
                "type": "TGCR",
                "percentRate": 3.5,
                "revisionIndicator": "r",
            },
        ]
    }


def test_parse_reference_rates_release_and_revision() -> None:
    frame = fd.parse_reference_rates(_rates_payload()).set_index("rate_type")
    # Thanksgiving 2026-11-26: published Friday 2026-11-27, 08:00 and 09:00 New York (UTC-5).
    assert frame.loc["SOFR", "available_at"] == _utc("2026-11-27 13:00")
    assert frame.loc["EFFR", "available_at"] == _utc("2026-11-27 14:00")
    # Revised rows are dated at the 14:30 revision (2026-07-03 is the observed holiday).
    assert frame.loc["TGCR", "available_at"] == _utc("2026-07-06 18:30")
    # SOFR averages and index are dated by their publication day.
    assert frame.loc["SOFRAI", "available_at"] == _utc("2026-11-27 13:00")
    assert frame.loc["SOFRAI", "sofr_index"] == pytest.approx(1.26979852)
    assert np.isnan(frame.loc["SOFR", "p01_pct"])
    assert frame.loc["SOFR", "volume_usd_bn"] == 3298
    assert frame.loc["EFFR", "target_to_pct"] == 4.0


def test_rates_publish_on_the_next_observation_of_the_same_series() -> None:
    payload = {
        "refRates": [
            {"effectiveDate": "2026-04-02", "type": "SOFR", "percentRate": 3.6},
            {"effectiveDate": "2026-04-06", "type": "SOFR", "percentRate": 3.61},
            {"effectiveDate": "2026-04-02", "type": "EFFR", "percentRate": 3.6},
            {"effectiveDate": "2026-04-03", "type": "EFFR", "percentRate": 3.6},
        ]
    }
    frame = fd.parse_reference_rates(payload)
    by_key = frame.set_index(["rate_type", frame["date"].dt.strftime("%m-%d")])["available_at"]
    # Good Friday: no SOFR, so Thursday's SOFR is published Monday; EFFR the next morning.
    assert by_key[("SOFR", "04-02")] == _utc("2026-04-06 12:00")
    assert by_key[("EFFR", "04-02")] == _utc("2026-04-03 13:00")
    assert by_key[("EFFR", "04-03")] == _utc("2026-04-06 13:00")


def test_parse_reference_rates_rejects_duplicates_and_unknown_types() -> None:
    payload = _rates_payload()
    payload["refRates"].append(payload["refRates"][0])
    with pytest.raises(ValueError, match="repeats"):
        fd.parse_reference_rates(payload)
    bad = {"refRates": [{"effectiveDate": "2026-11-25", "type": "XYZ", "percentRate": 1.0}]}
    with pytest.raises(ValueError, match="no publication time"):
        fd.parse_reference_rates(bad)


def test_parse_primary_dealer_flags_breaks_and_release() -> None:
    text = (
        '"As Of Date","Time Series","Value (millions)"\n'
        '"2026-11-18","PDPOSGST-TOT","1234"\n'
        '"2026-11-18","PDPOSMBS-TOT","*"\n'
        '"2026-11-25","PDPOSGST-TOT","-56"\n'
        '"2013-03-27","PDOLDSERIES","N/A"\n'
    )
    breaks = {"2026-11-18": "SBN2024", "2026-11-25": "SBN2024", "2013-03-27": "SBP2013"}
    frame = fd.parse_primary_dealer(text, breaks, {"PDPOSGST-TOT": "UST positions"})
    assert list(frame["asof_date"].dt.strftime("%Y-%m-%d")) == [
        "2013-03-27",
        "2026-11-18",
        "2026-11-18",
        "2026-11-25",
    ]
    assert list(frame["value_flag"]) == ["N/A", "", "*", ""]
    assert frame["value_usd_mn"].iloc[1] == 1234
    assert np.isnan(frame["value_usd_mn"].iloc[2])
    assert frame["series_break"].iloc[0] == "SBP2013"
    assert frame["description"].iloc[1] == "UST positions"
    assert pd.isna(frame["description"].iloc[2])
    # 2026-11-18 + 8 days = Thanksgiving Thursday -> Friday; 2026-11-25 -> Thursday 2026-12-03.
    assert frame["available_at"].iloc[1] == _utc("2026-11-27 21:15")
    assert frame["available_at"].iloc[3] == _utc("2026-12-03 21:15")
    assert (frame["available_at"] > frame["asof_date"] + pd.Timedelta(days=8)).all()


def test_parse_primary_dealer_rejects_bad_input() -> None:
    with pytest.raises(ValueError, match="header"):
        fd.parse_primary_dealer("a,b,c\n", {})
    text = '"As Of Date","Time Series","Value (millions)"\n"2026-11-18","X","1"\n'
    with pytest.raises(ValueError, match="without a series break"):
        fd.parse_primary_dealer(text, {})


def test_split_ofr_mnemonic() -> None:
    assert fd.split_ofr_mnemonic("REPO-GCF_AR_T-P") == ("GCF", "average_rate", "T", "preliminary")
    assert fd.split_ofr_mnemonic("REPO-TRIV1_TV_B830-F") == (
        "TRIV1",
        "transaction_volume",
        "B830",
        "final",
    )
    for bad in ("MMF-X_AR_T-P", "REPO-GCF_XX_T-P", "REPO-GCF_AR_T-Q", "REPO-GCF-AR"):
        with pytest.raises(ValueError, match="unexpected OFR"):
            fd.split_ofr_mnemonic(bad)


def _ofr_series(points: list[list[Any]], unit: str) -> dict[str, Any]:
    return {
        "timeseries": {"aggregation": points},
        "metadata": {
            "description": {"name": "n", "description": "d", "vintage": "v"},
            "unit": {"name": unit, "type": "t"},
            "schedule": {"start_date": "2018-05-07", "last_update": "2026-12-04 15:07:55"},
        },
    }


def test_parse_ofr_dataset_release_rules() -> None:
    payload = {
        "timeseries": {
            "REPO-GCF_AR_T-P": _ofr_series([["2026-11-20", 3.9], ["2026-11-23", None]], "Percent"),
            "REPO-TRI_TV_T-P": _ofr_series([["2026-11-20", 1.0e12]], "USD"),
            "REPO-DVP_AR_TOT-F": _ofr_series([["2026-02-15", 4.1]], "Percent"),
        }
    }
    tables = fd.parse_ofr_dataset(payload)
    values = tables.observations.set_index("mnemonic")
    assert len(values) == 3  # the null observation is dropped
    # Friday 2026-11-20: GCF next business day 15:00 New York; tri-party two business days.
    assert values.loc["REPO-GCF_AR_T-P", "available_at"] == _utc("2026-11-23 20:00")
    assert values.loc["REPO-TRI_TV_T-P", "available_at"] == _utc("2026-11-24 20:00")
    # Final Q1 2026 value: start of Q4 2026, midnight New York (UTC-4).
    assert values.loc["REPO-DVP_AR_TOT-F", "available_at"] == _utc("2026-10-01 04:00")
    assert values.loc["REPO-GCF_AR_T-P", "rate_pct"] == 3.9
    assert np.isnan(values.loc["REPO-GCF_AR_T-P", "volume_usd"])
    assert values.loc["REPO-TRI_TV_T-P", "volume_usd"] == 1.0e12
    assert set(tables.metadata["mnemonic"]) == set(payload["timeseries"])


def test_parse_ofr_dataset_rejects_wrong_units() -> None:
    payload = {"timeseries": {"REPO-GCF_AR_T-P": _ofr_series([["2026-11-20", 3.9]], "USD")}}
    with pytest.raises(ValueError, match="units"):
        fd.parse_ofr_dataset(payload)
    with pytest.raises(ValueError, match="not an OFR"):
        fd.parse_ofr_dataset({})


def test_fred_parse_and_tips_table() -> None:
    t5 = fd.parse_fred_csv("observation_date,T5YIE\n2026-11-25,2.30\n2026-11-26,.\n", "T5YIE")
    t10 = fd.parse_fred_csv("observation_date,T10YIE\n2026-11-25,2.35\n2026-11-27,2.36\n", "T10YIE")
    assert len(t5) == 1
    table = fd.build_tips_table({"T5YIE": t5, "T10YIE": t10})
    assert list(table.columns) == ["date", "t5yie_pct", "t10yie_pct", "available_at"]
    assert len(table) == 2
    assert table["available_at"].iloc[0] == _utc("2026-11-27 21:15")
    with pytest.raises(ValueError, match="unexpected FRED header"):
        fd.parse_fred_csv("observation_date,DFII10\n", "T5YIE")


def test_forward_5y5y_matches_fred_formula() -> None:
    out = fd.forward_5y5y_pct(pd.Series([2.0]), pd.Series([2.5]))
    expected = ((1.025**10 / 1.02**5) ** 0.2 - 1) * 100
    assert out.iloc[0] == pytest.approx(expected)
    assert out.iloc[0] == pytest.approx(3.0, abs=0.01)


def test_write_and_read_table_by_year(tmp_path: Path) -> None:
    frame = pd.DataFrame(
        {"date": pd.to_datetime(["2025-12-31", "2026-01-02"], utc=True), "x_pct": [1.0, 2.0]}
    )
    target = tmp_path / "t"
    fd.write_table(frame, target, by_year="date")
    fd.write_table(frame, target, by_year="date")  # idempotent rebuild
    assert sorted(p.name for p in target.iterdir()) == ["year=2025", "year=2026"]
    back = fd.read_table(target).sort_values("date", ignore_index=True)
    pd.testing.assert_frame_equal(back, frame, check_dtype=False)
    single = tmp_path / "s.parquet"
    fd.write_table(frame, single)
    assert len(fd.read_table(single)) == 2
    with pytest.raises(FileNotFoundError, match="fetch_"):
        fd.read_table(tmp_path / "missing")


def test_save_raw_gzip_and_manifest(tmp_path: Path) -> None:
    path = tmp_path / "src" / "x.json.gz"
    fd.save_raw(path, b'{"a": 1}', url="https://example.invalid/x")
    assert gzip.decompress(path.read_bytes()) == b'{"a": 1}'
    assert fd.read_raw(path) == b'{"a": 1}'
    record = json.loads((tmp_path / "src" / "manifest.jsonl").read_text().splitlines()[0])
    assert record["bytes"] == 8
    assert record["path"] == "x.json.gz"


class _Response(io.BytesIO):
    def __init__(self, body: bytes, encoding: str = "") -> None:
        super().__init__(body)
        self.headers = Message()
        if encoding:
            self.headers["Content-Encoding"] = encoding


def test_polite_client_retries_then_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    waits: list[float] = []
    answers: list[Any] = [
        HTTPError("u", 503, "busy", Message(), None),
        _Response(gzip.compress(b"ok"), "gzip"),
        HTTPError("u", 403, "forbidden", Message(), None),
    ]

    def fake_urlopen(request: Any, **_: Any) -> Any:
        calls.append(request.full_url)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(fd, "urlopen", fake_urlopen)
    monkeypatch.setattr(fd, "sleep", waits.append)
    client = fd.PoliteClient(min_interval_s=0.0, backoff_s=1.0)
    assert client.get("https://example.invalid/a") == b"ok"
    assert waits == [1.0]
    with pytest.raises(fd.SourceRefusedError, match="HTTP 403"):
        client.get("https://example.invalid/b")
    assert len(calls) == 3


def test_release_times_are_after_observation_dates() -> None:
    rates = fd.parse_reference_rates(_rates_payload())
    next_day = rates.loc[rates["rate_type"].ne("SOFRAI")]
    assert (next_day["available_at"] > next_day["date"] + pd.Timedelta(days=1)).all()
    tables = fd.parse_seclending(_seclending_payload())
    ops = tables.operations
    assert (ops["available_at"] > ops["operation_date"] + pd.Timedelta(hours=12)).all()
    tips = fd.build_tips_table(
        {"DFII10": pd.DataFrame({"date": _days("2026-12-04"), "value": [1.0]})}
    )
    assert tips["available_at"].iloc[0] == _utc("2026-12-07 21:15")
    assert date(2026, 12, 7) == tips["available_at"].iloc[0].date()


def test_readers_filter_built_tables(tmp_path: Path) -> None:
    tables = fd.parse_seclending(_seclending_payload())
    fd.write_table(tables.details, tmp_path / "sl" / "details", by_year="operation_date")
    fd.write_table(tables.operations, tmp_path / "sl" / "operations", by_year="operation_date")
    lending = fd.seclending_details(date(2026, 1, 1), date(2026, 12, 31), root=tmp_path / "sl")
    assert list(lending["cusip"]) == ["91282CAA9", "91282CBB7"]
    assert len(fd.seclending_details(root=tmp_path / "sl", lending_only=False)) == 3
    assert len(fd.seclending_operations(root=tmp_path / "sl")) == 3

    fd.write_table(fd.parse_reference_rates(_rates_payload()), tmp_path / "rates", by_year="date")
    sofr = fd.reference_rates(["SOFR"], start=date(2026, 11, 1), root=tmp_path / "rates")
    assert list(sofr["rate_type"]) == ["SOFR"]

    payload = {
        "timeseries": {
            "REPO-GCF_AR_T-P": _ofr_series([["2026-11-20", 3.9]], "Percent"),
            "REPO-GCF_AR_T-F": _ofr_series([["2026-11-20", 3.9]], "Percent"),
        }
    }
    fd.write_table(fd.parse_ofr_dataset(payload).observations, tmp_path / "ofr", by_year="date")
    assert list(fd.ofr_repo("final", root=tmp_path / "ofr")["mnemonic"]) == ["REPO-GCF_AR_T-F"]
    with pytest.raises(ValueError, match="vintage"):
        fd.ofr_repo("revised", root=tmp_path / "ofr")

    text = (
        '"As Of Date","Time Series","Value (millions)"\n'
        '"2026-11-18","A","1"\n"2026-11-18","B","2"\n'
    )
    fd.write_table(
        fd.parse_primary_dealer(text, {"2026-11-18": "SBN2024"}), tmp_path / "pd.parquet"
    )
    assert list(fd.primary_dealer(["B"], path=tmp_path / "pd.parquet")["value_usd_mn"]) == [2.0]

    tips = fd.build_tips_table(
        {"DFII10": pd.DataFrame({"date": _days("2026-12-04"), "value": [1.0]})}
    )
    fd.write_table(tips, tmp_path / "tips", by_year="date")
    assert list(fd.tips_breakevens(tmp_path / "tips")["dfii10_pct"]) == [1.0]
