# Verification log for worker research outputs

Rule: worker output is untrusted until checked. One entry per verification pass.

## 2026-11-27 — academic_evidence_map.md (Grok 4.7 high, v2)
- 29 cited URLs fetched: 18 HTTP 200; 9 HTTP 403 (doi.org / SSRN bot-blocking); 1 HTTP 404 (Goldreich personal-page PDF); 1 timeout (St. Louis Fed DOI).
- All 8 DOIs resolved via Crossref API, title/authors/year match: Brandt-Kavajecz-Underwood 2007 (fut.20275), Pasquariello-Vega 2007 (rfs/hhm034), Lou-Yan-Zhang 2013 (rfs/hht034), Ederington-Lee 1993, Green 2004, Brandt-Kavajecz 2004, Lucca-Moench 2015 (jofi.12196), Neely-Mizrach 2005 (wp.2005.070).
- NY Fed SR1188 (Fleming-Liu-Nguyen 2026), FEDS Note Nov 2025 (Dobrev et al.), Liberty Street Sep 2024 (Dyer-Fleming-Shachar) confirmed live.
- NOT verified: SSRN 7601879 (Soebhag-Verwijmeren-Martinetti 2026, month-end duration) — SSRN blocks automated fetch. Effect size 1.19bp is a claim.

## 2026-11-27 — practitioner_rv_and_data.md (Gemini 4 Neon High, v2)
- 56 URLs: 43 HTTP 200; 11 opaque Google `vertexaisearch` grounding redirects (403, cannot be resolved; underlying pages unknown); 2 API root URLs (404 expected).
- All 8 arXiv IDs match cited titles: 2309.00638, 2401.10722, 2405.18594, 2501.08822, 2502.09172, 2502.15757, 2512.11273, 2609.38765.
- Independently confirmed by web search: Barth et al. FEDS Note 2025-10-15 "The Cross-Border Trail of the Treasury Basis Trade"; Monin FEDS Note 2026-06-22 "Decomposing Hedge Funds' U.S. Treasury Exposures" (basis trade ≈ $830bn Sep 2025); Glicoes et al. FEDS Note 2024-03-08; Cont-Cucuringu-Zhang 2023, Quantitative Finance 23(10):1373-1393 (lagged cross-asset OFI improves short-horizon forecasts, decays fast); BIS QR Dec 2025 Sushko-Todorov.
- Material fact confirmed: Bloomberg moved USD fixed-income index pricing from 15:00 to 16:00 ET on 14 Jan 2021 (NISA note; Bloomberg tracker fact sheet; Liberty Street "Treasury Trading at the Close", Sep 2026). Membership determination moved to 2 business days before month-end with a 2-day lockout (Bloomberg announcement, 24 Sep 2024). → month-end signals must use the 16:00 strike post-2021 and split samples at 2021-01-14.

## Archived (below model floor)
- `archive/academic_evidence_map_v1_grok-unpinned.md` — Grok effort not pinned.
- `archive/practitioner_rv_and_data_v1_hydrogen.md` — Gemini 4 Hydrogen.
