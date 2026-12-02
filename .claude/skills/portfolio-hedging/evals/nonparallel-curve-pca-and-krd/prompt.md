---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

A junior PM claims our Treasury book (`barbell_bullet_portfolio.csv`) is "already hedged against interest rate risk because its net parallel DV01 is zero." You are given the current zero curve (`zero_curve.csv`), candidate 2y/10y/30y hedge bonds (`candidate_hedges.csv`), 750 days of Treasury yield curve levels in bp (`yield_history_bp.csv`), and the tenor-mapped DV01 table (`pca_exposures.csv`).

1. Audit the PM's claim by computing the portfolio's Ho (1992) key-rate DV01 (`KR01`) profile and reconciling `sum(KR01)` against parallel DV01.
2. Run a 3-factor yield-curve PCA (level, slope, curvature) on yield changes, measure the portfolio's PC1/PC2/PC3 exposures, and solve multi-instrument hedge weights using both key-rate DV01 matching and PCA-neutral hedging.
3. Validate the PCA hedge out of sample using strictly causal rolling walk-forward estimation and compare its OOS risk reduction against naive parallel-DV01 hedging.

Put your findings and tables in `report.md`.

Input files: barbell_bullet_portfolio.csv, zero_curve.csv, candidate_hedges.csv, yield_history_bp.csv, pca_exposures.csv
