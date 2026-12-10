# INTRAGP-1 · build A (Claude, claude-r0-20261210)

Rule: batch_2026-12-10_b53_intragp.md + deep_2026-12-10/INTRADAY_GP.md section 5. The build agent could not
write .md files; Claude wrote this summary from its final message. All 13 rulings and tables are in
`results.json`.

**Verdict: rejected at stage 0; no money computed.** Primary forecast pooled ZN IC 0.0192 (2014-18) and
0.0142 (2023-24); the gate needs >= 0.020 in both.

| Arm | Target | 2014-18 | 2019-22 | 2023-24 |
|---|---|---|---|---|
| primary f | ZN | 0.0192 | 0.0214 | 0.0142 |
| S3 ridge | ZN | 0.0090 | 0.0136 | 0.0076 |
| S4 sign-ensemble | ZN | 0.0037 | 0.0163 | 0.0144 |
| S5 M2 | ZN | 0.0330 | 0.0260 | 0.0146 |
| primary f | ZF | 0.0144 | 0.0241 | 0.0104 |

ZN primary by year 2014-2024: .022 .017 .024 .007 .026 .048 .036 .022 -.018 .033 -.007. No arm reaches 0.020
in 2023-24 (best M2 0.0146); 2022 is negative for every arm; 2024 about zero. M2 reproduction of INTRA-1's
2016-18 ZN IC is exact. IC pooled over all 72 decisions including 14:25 (as INTRA-1). Seal: latest loaded
2024-12-31. Forecast parquet (not committed) f-only sha256 14bf50e1...; correlation with build B's forecast
0.996-0.998 in every year (checked by Claude).
