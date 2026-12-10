# INTRAGP-1 · build B (Claude, claude-r1-20261210)

Rule: batch_2026-12-10_b53_intragp.md + deep_2026-12-10/INTRADAY_GP.md section 5. The build agent could not
write .md files; Claude wrote this summary from its final message. All 11 rulings and tables are in
`results.json`. Features from INTRA-1's Codex build (blocks A-E), so the two batch-53 builds do not share one
feature implementation.

**Verdict: rejected at stage 0; no money computed.** Primary forecast pooled ZN IC 0.0125 (2014-18) and
0.0111 (2023-24); the gate needs >= 0.020 in both.

| Window | ZN primary | ZN ridge | ZN sign | ZN M2 | ZF primary | ZF M2 |
|---|---|---|---|---|---|---|
| 2014-18 | 0.0125 | 0.0030 | 0.0038 | 0.0321 | 0.0076 | 0.0290 |
| 2019-22 | 0.0270 | 0.0263 | 0.0160 | 0.0269 | 0.0304 | 0.0307 |
| 2023-24 | 0.0111 | 0.0027 | 0.0129 | 0.0141 | 0.0080 | 0.0131 |

ZN primary by year 2014-2024: .023 .013 .024 .008 .028 .047 .035 .022 -.018 .032 -.008. With the 14:25
decision included the gate numbers are 0.0125 / 0.0118 (same verdict). The difference from build A's pooled
2014-18 number comes from centring (build B does not centre the model z-scores) and the 14:25 slot; the two
forecasts correlate 0.996-0.998 in every year (checked by Claude). M2 reproduction of INTRA-1's 2016-18 ZN IC
exact. Seal: latest loaded 2024-12-31. Forecast parquet (not committed) sha256 4392ed50...
