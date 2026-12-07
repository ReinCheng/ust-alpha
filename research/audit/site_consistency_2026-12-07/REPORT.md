# Public Website Consistency Audit (2026-12-07)

**Auditor:** Antigravity
**Date:** 2026-12-07
**Scope:** All 47 English pages (`website/`), all 47 Chinese pages (`website_zh/`), navigation and build configuration (`mkdocs.yml`, `website_zh/nav.tsv`, `website_zh/signals_zh.tsv`, `scripts/build_site.py`, `scripts/build_site_zh.py`), generated site inputs (`research/signals/registry.toml`, `research/signals/in_study.toml`, all 29 `research/signals/*/causal_map.toml`), and all 8 imported markdown documents rendered via `--8<-- "_gen/..."`.
**Sources of truth:** `research/book/ledger.md` (v1.1), `research/book/FORWARD_BOOK-1.md` (revised 2026-12-07), `research/BOOK_2026-12-07.md` (sections 1–7b), `research/signals/HOLDOUTS.md`, `research/signals/PROCESS.md`, `research/signals/registry.toml` (33 rows: 29 working papers + 4 anchor follow-ups), `research/signals/in_study.toml` (18 entries), `research/signals/pending_studies.toml`, all 38 `research/signals/*/decision.json` files, all 29 `research/signals/*/FINAL.md` files, `research/CONCLUSIONS.md`, `research/STRATEGY_2026-12-07.md`, `research/lit/gemini_app/README.md` (through DR#34), and `configs/holdouts.toml`.
**Privacy:** No desk cost figures or daily P&L series are reproduced in this report.

---

## Executive Summary

| Category | Count | Highest-impact issues |
|---|---:|---|
| Top-level / strategy / book / portfolio / process staleness | 23 | `website/portfolio/index.md` still says COMBO-1 is pending and lists FOMC-1 + EOM-1 + OFI-1b; `website/index.md` still says "One rule validated, two on watch plus one exploratory watch label"; `website/research/book.md` still keeps the withdrawn 3-SD drawdown rule, omits `FORWARD_BOOK-1.md`, and retains v1 `"51 studied sleeves"` / `"The book is now EOM-1 ZF and OPS-1 H1"` prose; `website/research/index.md` directly contradicts the imported `PROCESS.md` on the same page. |
| Imported docs & `in_study.toml` staleness | 12 | `in_study.toml` renders 16 already-rejected signals as `in study` and states `"Grok and Antigravity follow"` on all 17 signal entries (cancelled 2026-12-06); `docs/ROADMAP.md` and `research/signals/QUEUE.md` are frozen at 2026-12-03/04 (wrong verdicts, old USD 3k/day target, withdrawn ANN-1 pass). |
| Individual signal pages & `causal_map.toml` contradictions | 14 | `GK-112/causal_map.toml` still calls GK-112C `"on watch"`; `fomc-1.md` omits the 2026-12-06 Fable pooled review; `xa-1.md` and `XA-1/causal_map.toml` contradict the 2026-12-06 Fable correction (zero cross-asset lead-lag before costs); `zq-1.md` tables keep pre-correction net figures; `reb-1.md` / `xmom-1.md` / `registry.toml` still treat `EMR-1` as ongoing and `reb-1`/`xmom-1` holdouts as unread. |
| English vs. Chinese disagreements | 13 | `website_zh/findings.md:76` states the old `"每天 3k 美元"` target; `website_zh/signals/zq-1.md:25` abstract omits the half-tick correction (`−0.50` without noting `−0.75`); `website_zh/signals_zh.tsv` has 7 stale/contradictory Chinese summaries (calling `GK-112C` watch next to a `否决` badge, calling `REF-1` `"它就是月末效应（EOM-1）"`, omitting `OFI-1` closure and `EOM-1`/`ZQ-1` Fable updates, keeping `EMR-1` in present tense). All 47 `website_zh/*.md` `source_sha` hashes match current EN files, so `build_site_zh.py` emits zero staleness warnings. |
| Dead links, broken anchors, and ZH localization bugs | 3 | 1 broken anchor (`registry.toml:324` `signals/roll-2.md#rrev-1` missing in `website_zh/signals/roll-2.md`); 1 untranslated ZH nav item (`mkdocs.yml:202` single quotes bypass `build_site_zh.py:214` regex); 13 of 24 `registry.toml` `book` labels missing from `build_site_zh.py` `GEN_LABELS`. **Zero** dead local page/figure/paper/notebook/GitHub links. |

---

## 1. Stale Statements and Contradictions Against 2026-12-07 Sources of Truth

### 1.1 Home Page and Working Papers Index

1. **Wrong verdict tally on Home page (EN & ZH)**
   - **Location:** `website/index.md:30` and `website_zh/index.md:28`
   - **Stale text (EN):** `One rule validated, two on watch plus one exploratory watch label, the rest rejected.`
   - **Stale text (ZH):** `一条规则通过验证，两条观察，另有一条探索性的观察标记，其余否决。`
   - **Correct text:** Two rules validated thinly (`FOMC-1`, `OPS-1`), three on watch (`EOM-1`, plus `OFI-1` and `AUC-2` both closed with `use: none`, and `EQS-1` in study as `watch`), zero exploratory watch labels (`GK-112C` was corrected to `rejected` on 2026-12-06), and the remaining 28 registry entries rejected. Note that the auto-generated `_gen/ledger.md` immediately above line 30 already displays `2 validated / 3 on watch / 28 rejected`, directly contradicting this sentence on the same page.
   - **Source of truth:** `research/signals/registry.toml:24-32` (`GK-112C` rejected), `research/signals/registry.toml:92-99` (`FOMC-1` validated), `research/signals/OPS-1/decision.json` (`validated`), `research/signals/OFI-1/decision.json` (`watch`, `use: none`), `research/signals/AUC-2/decision.json` (`watch`, `use: none`), `research/signals/EQS-1/decision.json` (`watch`, `in study`).

2. **Overstated PDF and notebook coverage on Home page (EN & ZH)**
   - **Location:** `website/index.md:36-37` and `website_zh/index.md:32`
   - **Stale text (EN):** `Each paper has a web version with its equations and tables, a PDF typeset in LaTeX and a notebook that recomputes every number.`
   - **Stale text (ZH):** `每篇都有网页版（含公式和表格）、LaTeX 排版的 PDF（目前为英文）和可以重算全部数字的笔记本。`
   - **Correct text:** All 29 working papers have a web version; 11 of the 29 have a typeset LaTeX PDF (`website/papers/*.pdf`), and 7 of the 29 have a reproducibility notebook (`notebooks/06_*.ipynb` through `12_*.ipynb`).
   - **Source of truth:** `website/papers/` (11 PDFs) and `research/signals/registry.toml` (7 `notebook = ...` entries across 29 parent papers).

3. **Obsolete "four independent studies" process description on Home and Papers pages (EN & ZH)**
   - **Location:** `website/index.md:21, 43, 52`, `website_zh/index.md:20, 38, 45`, `website/signals/index.md:13`, `website_zh/signals/index.md:13`
   - **Stale text (EN):** `studied independently by four AI researchers` (`index.md:21`); `each becomes a working paper when its four studies, review and holdout are done` (`index.md:43`, `signals/index.md:13`); `Four independent studies. Codex, Grok, Antigravity and Claude implement the same plan in separate workspaces.` (`index.md:52`).
   - **Stale text (ZH):** `由四个 AI 研究员各自独立研究` (`index.md:20`); `四份研究、复核和留出样本检验做完后各自成为一篇工作论文` (`index.md:38`, `signals/index.md:13`); `四份独立研究。` (`index.md:45`).
   - **Correct text:** Early studies ran four independent implementations, but since 2026-12-06/07 studies use role-split builds (two independent builds by Claude and Codex, plus red-team review by Grok or Antigravity, with blind replication only when promoted), and rules rejected in development or validation close without running a holdout.
   - **Source of truth:** `research/signals/PROCESS.md:67-82, 117-120`.

### 1.2 Portfolio Page (`website/portfolio/index.md` & `website_zh/portfolio/index.md`)

4. **Severely stale status banner, pending COMBO-1 placeholder, and superseded optimizer design (EN & ZH)**
   - **Location:** `website/portfolio/index.md:4-8, 12-38, 44` and `website_zh/portfolio/index.md:8, 12-34, 39`
   - **Stale text (EN):** `One signal is validated (FOMC-1) and two are on watch (EOM-1, OFI-1b; AUC-1 was corrected to rejected on 2026-12-05)... the combined backtest (COMBO-1) appears here once it is run.` (`lines 4-8`); diagram & method (`lines 12-38`): `blend (IC-weighted ridge)` and mean-variance optimizer (`w* = (lambda Sigma)^-1 (mu - c)`); `*Pending: COMBO-1.*` (`line 44`).
   - **Stale text (ZH):** `一个信号已验证（FOMC-1），两个处于观察（EOM-1、OFI-1b；AUC-1 已于 2026-12-05 更正为否决）... 组合回测（COMBO-1）完成后会放在这里。` (`line 8`); `*待完成：COMBO-1。*` (`line 39`).
   - **Correct text:**
     - Signal status as of 2026-12-07: two validated thinly (`FOMC-1`, `OPS-1`), `EOM-1` on watch, `OFI-1b` and `AUC-2` closed with `use: none`, `EQS-1` in study as `watch`.
     - `COMBO-1` is already complete and frozen (`research/signals/COMBO-1/codex/REPLAY.md`, `SIZED.md`, `FORWARD.md`), and its numbers already appear on `website/findings.md:114-157`.
     - The active book design is now `research/BOOK_2026-12-07.md` + `research/book/ledger.md` (v1.1) + `research/book/FORWARD_BOOK-1.md`: equal-risk weighting with Schäfer-Strimmer shrunk correlations, **no expected-return / IC input** until 120 forward sessions exist, admitting **only `EOM-1` (ZN, H1)** (dev Sharpe +1.25 / val +0.99; one sleeve is not yet a multi-sleeve book, so BOOK-1 activates only when at least two sleeves qualify).
   - **Source of truth:** `research/book/ledger.md:7, 19-24`, `research/book/FORWARD_BOOK-1.md:19-46`, `research/BOOK_2026-12-07.md:78-88, 163-184`, `research/signals/OPS-1/decision.json`, `research/signals/OFI-1/decision.json`.

### 1.3 Book Page (`website/research/book.md` & `website_zh/research/book.md`)

5. **Withdrawn drawdown stop still listed as an active rule (EN & ZH)**
   - **Location:** `website/research/book.md:57-58` and `website_zh/research/book.md:35`
   - **Stale text (EN):** `and a book drawdown rule that halves size after a loss of three daily standard deviations.`
   - **Stale text (ZH):** `组合亏损达到三个日标准差时仓位减半。`
   - **Correct text:** The drawdown stop was withdrawn in the 2026-12-07 revision of the forward protocol before any forward data: `"Each sleeve keeps its own kill rule. No size, weight or sample is revised in response to P&L."`
   - **Source of truth:** `research/book/FORWARD_BOOK-1.md:13, 90`.

6. **Forward book protocol (`FORWARD_BOOK-1.md`) omitted and book test gate outdated (EN & ZH)**
   - **Location:** `website/research/book.md:45-50` and `website_zh/research/book.md:30`
   - **Stale text (EN):** `It passes at a net Sharpe of at least 1.0 with t of at least 2.0.`
   - **Stale text (ZH):** `净 Sharpe 至少 1.0 且 t 至少 2.0 才算通过。`
   - **Correct text:** Per `FORWARD_BOOK-1.md` (revised 2026-12-07), while only one sleeve (`EOM-1`) is admitted, there is no separate BOOK-1 ledger (it reads `COMBO-1`'s frozen 2027 `EOM-1` sleeve as monitoring only). BOOK-1 activates at the first calendar quarter start with at least two sleeves meeting the frozen joining rule (including holdout NW `t >= 2.0` for studies registered from 2026-12-07). Its decision gate is read at December reviews with at least 250 sessions since activation, requiring NW `t >= 2.0` on at least 500 sessions for `book validated` (and stopping if mean `<= 0` on at least 500 sessions).
   - **Source of truth:** `research/book/FORWARD_BOOK-1.md:19-46, 67, 85-90`.

7. **Step 1 still states `INTRA-1` as the per-contract intraday forecast layer (EN & ZH)**
   - **Location:** `website/research/book.md:54-55` and `website_zh/research/book.md:34`
   - **Stale text (EN):** `1. **Per contract, intraday:** all intraday signals on a contract go into one forecast (INTRA-1), so opposite trades net before they are sent and the cost is paid once.`
   - **Stale text (ZH):** `1. **同一合约、日内**：同一合约的所有日内信号合成一个预测（INTRA-1），相反方向的交易先抵消再下单，成本只付一次。`
   - **Correct text:** Closed on 2026-12-07: both `INTRA-1` and `INTRA-2` were rejected by their holdouts and neither enters the book (as acknowledged later on `book.md:76-79`, leaving Step 1 internally contradicted on the same page).
   - **Source of truth:** `research/BOOK_2026-12-07.md:115-117`, `research/signals/INTRA-1/FINAL.md`, `research/signals/HOLDOUTS.md:24, 34-35`.

8. **Stale "Honest expectation" pre-re-read & pre-DR#33/34 numbers (EN & ZH)**
   - **Location:** `website/research/book.md:83-85` and `website_zh/research/book.md:54`
   - **Stale text (EN):** `If the re-read finds four to six admissible sleeves at Sharpe 0.4-0.8, the first book is near Sharpe 1.0-1.9 before the new work lands. Reaching 2-3 needs roughly ten more sleeves from the forecast and event work.`
   - **Stale text (ZH):** `如果重新筛选能找到四到六个 Sharpe 0.4-0.8 的合格策略，新工作出来之前第一版组合的 Sharpe 大约 1.0-1.9。要到 2-3，还需要预测模型和事件研究再贡献大约十个策略。`
   - **Correct text:** The re-read is complete and admitted only 1 sleeve (`EOM-1`, dev Sharpe 1.25 / val 0.99); the forecast work (`INTRA-1`/`INTRA-2`) is closed with zero sleeves; and Deep Research #33/#34 estimate that thin US-rates sleeves cap around Sharpe 1.4–1.8 at best (with G10 government bond futures adding only ~0.1–0.2).
   - **Source of truth:** `research/book/ledger.md:7, 19-20`, `research/BOOK_2026-12-07.md:115-117, 163-184`, `research/lit/gemini_app/README.md:133-134`.

9. **Stale sleeve count (`51`) and present-tense v1/v1a book prose left unedited (EN & ZH)**
   - **Location:** `website/research/book.md:89, 102` and `website_zh/research/book.md:58, 60`
   - **Stale text (EN):** `We rebuilt the daily P&L of 51 studied sleeves` (`line 89`); `The book is now EOM-1 ZF and OPS-1 H1: Sharpe 1.77 in development and 1.30 in validation` (`line 102`).
   - **Stale text (ZH):** `我们重建了 51 个已研究策略的每日盈亏` (`line 58`); `现在组合是 EOM-1 ZF 加 OPS-1 H1：开发期 Sharpe 1.77，验证期 1.30` (`line 60`).
   - **Correct text:** Ledger v1.1 built **53** sleeves (and skipped 16 variants), and admits **only `EOM-1` (ZN, H1)** (dev Sharpe 1.25, val 0.99); the `EOM-1 ZF + OPS-1 H1` paragraph should be explicitly labelled superseded/past tense (and the v1.1 paragraph below should state the 53-sleeve count).
   - **Source of truth:** `research/book/ledger.md:7, 19-20, 71`, `research/BOOK_2026-12-07.md:163-184`.

10. **Slightly low per-unit return range for the best held sleeve (EN & ZH)**
    - **Location:** `website/research/book.md:13-14` and `website_zh/research/book.md:11`
    - **Stale text (EN):** `The best sleeves we hold earn 0.05-0.12 bp a session per unit.`
    - **Stale text (ZH):** `我们手上最好的策略每个单位每天只有 0.05-0.12 bp。`
    - **Correct text:** Under ledger v1.1, the sole admitted sleeve `EOM-1` earns `+0.1363` bp/session per unit in development and `+0.1222` bp/session in validation (and `+0.0532` bp/session in holdout).
    - **Source of truth:** `research/book/ledger.md:19-20, 24, 46-47`.

### 1.4 Where We Go Next (`website/research/next.md` & `website_zh/research/next.md`)

11. **Stale study count in lead paragraph (EN & ZH)**
    - **Location:** `website/research/next.md:3` and `website_zh/research/next.md:7`
    - **Stale text (EN):** `28 closed studies, 20 in progress`
    - **Stale text (ZH):** `28 个已结束研究、20 个进行中`
    - **Correct text:** As of 2026-12-07 end-of-day, `registry.toml` holds 29 working papers (33 registered rows including 4 follow-ups), and `in_study.toml` holds 18 entries of which 16 already have `verdict: "rejected"` in `decision.json`, 1 is `watch` (`EQS-1`), and 1 (`COMBO-1`) is frozen.
    - **Source of truth:** `research/signals/registry.toml` (29 parent papers / 33 rows), `research/signals/in_study.toml` (18 rows), and `research/signals/*/decision.json` (16 of the 17 signal entries in `in_study.toml` are `rejected`).

12. **Workstream 1 table gives pre-registration draft specs instead of actual closed `INTRA-1` specs (EN & ZH)**
    - **Location:** `website/research/next.md:30` and `website_zh/research/next.md:21`
    - **Stale text (EN):** `from about 40 causal inputs... trade only when the forecast is at least three times the round trip`
    - **Stale text (ZH):** `用约 40 个不看未来的输入... 只在预测值至少是来回成本三倍时交易`
    - **Correct text:** `INTRA-1` actually used **70** causal inputs and traded the **top tenth** of forecasts (`INTRA-2` used ~30 inputs and traded the stronger half), and Workstream 1 is closed (both `INTRA-1` and `INTRA-2` rejected on 2026-12-07).
    - **Source of truth:** `research/signals/INTRA-1/FINAL.md`, `research/signals/INTRA-2/FINAL.md`, `research/signals/HOLDOUTS.md:22-24`.

13. **Workstream 3 still proposes `GAMMA-1` option dealer gamma (EN & ZH)**
    - **Location:** `website/research/next.md:32` and `website_zh/research/next.md:23`
    - **Stale text (EN):** `GAMMA-1 option dealer gamma (fade moves when dealers are long gamma, follow when short)`
    - **Stale text (ZH):** `GAMMA-1 期权交易商 gamma（交易商做多 gamma 时反向、做空时顺势）`
    - **Correct text:** Deep Research #32 (`research/lit/gemini_app/gamma_2026-12-07.md`, indexed in `README.md:132`) concluded there is no direct evidence and no public data that signs Treasury option dealer gamma, repeating DR#18's finding; nothing was registered.
    - **Source of truth:** `research/lit/gemini_app/README.md:132`.

14. **Workstream 6 still proposes risk-equal sizing of `FOMC-1, EOM-1, OPS-1 and EQS-1` (EN & ZH)**
    - **Location:** `website/research/next.md:35` and `website_zh/research/next.md:26`
    - **Stale text (EN):** `Risk-equal sizing of FOMC-1, EOM-1, OPS-1 and EQS-1`
    - **Stale text (ZH):** `FOMC-1、EOM-1、OPS-1、EQS-1 按风险等权`
    - **Correct text:** Under ledger v1.1 (`research/book/ledger.md`), only `EOM-1` is admitted; `FOMC-1`, `OPS-1`, and `EQS-1` all failed the v1.1 admission rules. Also `front-end "Fed put"` in the same row was already registered as `FPUT-1` and rejected on 2026-12-07 (noted on `next.md:37-38`).
    - **Source of truth:** `research/book/ledger.md:7, 19-24, 68-120`, `research/signals/FPUT-1/decision.json`.

15. **Stale pre-holdout conditional "Honest expectation" section (EN & ZH)**
    - **Location:** `website/research/next.md:57-63` and `website_zh/research/next.md:41`
    - **Stale text (EN):** `The realistic book combines a forecast model that turns many weak predictors into a few well-paid trades a day... If the forecast model finds nothing out of sample on 2019-2022, that is itself a clear answer`
    - **Stale text (ZH):** `现实的组合是：一个把弱因子变成每天几笔高质量交易的预测模型... 如果预测模型在 2019-2022 上也找不到样本外的预测力，这本身就是清楚的答案`
    - **Correct text:** The forecast model already ran both holdouts and failed (`INTRA-2` failed holdout A; `INTRA-1` failed to pay cost on holdout A and failed IC confirmation on holdout B). The conditional already resolved in the negative on 2026-12-07.
    - **Source of truth:** `research/signals/HOLDOUTS.md:22-24, 31-35`, `research/BOOK_2026-12-07.md:115-117`.

### 1.5 Findings Page (`website/findings.md` & `website_zh/findings.md`)

16. **Stale working-paper count ("working papers 1-11") (EN & ZH)**
    - **Location:** `website/findings.md:19` and `website_zh/findings.md:19`
    - **Stale text (EN):** `eleven in working papers 1-11 and some thirty more on a fast track since 4 December`
    - **Stale text (ZH):** `11 篇已写成完整工作论文，12 月 4 日起又有约 30 个走快速通道`
    - **Correct text:** There are now 29 published working papers in `website/signals/` (not 11), plus 17 signal entries in `in_study.toml` (16 rejected, 1 watch).
    - **Source of truth:** `research/signals/registry.toml` (29 parent working papers), `research/signals/in_study.toml`.

17. **Section 3 omits ledger v1.1 and `FORWARD_BOOK-1.md`, and implies the old USD 3k/day target (EN & ZH)**
    - **Location:** `website/findings.md:105-157` (especially `line 155`) and `website_zh/findings.md:53-76` (especially `line 76`)
    - **Stale text (EN):** `The dollar target is reached only near 52k DV01` (`line 155`, where 52k DV01 earns USD 3,730/session — which clears the old USD 3k/day target, **not** the current USD 5k/day target).
    - **Stale text (ZH):** `要到每天 3k 美元，需要大约 52k DV01 的风险` (`line 76`).
    - **Correct text:** The desk target since `research/BOOK_2026-12-07.md:4` is **USD 5k a day** (not USD 3k/day); Section 3 should also cross-reference ledger v1.1 (`research/book/ledger.md`: only `EOM-1` admitted, dev Sharpe 1.25 / val 0.99, ~USD 367–409/day/unit, needing 12.2–13.6 units / USD 36.7k–40.9k DV01 for USD 5k/day) and `research/book/FORWARD_BOOK-1.md`.
    - **Source of truth:** `research/BOOK_2026-12-07.md:4`, `research/book/ledger.md:7, 19-20, 46-47`, `research/book/FORWARD_BOOK-1.md:19-46`.

18. **Section 4 still lists "option dealer gamma" as active work (EN & ZH)**
    - **Location:** `website/findings.md:177` and `website_zh/findings.md:82`
    - **Stale text (EN):** `option dealer gamma and trade-flow signals from the data we hold`
    - **Stale text (ZH):** `期权交易商 gamma 和成交流`
    - **Correct text:** Option dealer gamma was closed without registration after DR#32 (`research/lit/gemini_app/README.md:132`).
    - **Source of truth:** `research/lit/gemini_app/README.md:132`.

19. **Section 5 gives stale implementation count and lists completed blind studies as "under way" (EN)**
    - **Location:** `website/findings.md:185-186`
    - **Stale text (EN):** `Every study had at least three independent implementations (a fourth, blind, is under way for FOMC-1, ZQ-1 and SEAS-1)`
    - **Correct text:** Fast-track / role-split studies since 2026-12-04 have **two** independent implementations (contradicting `findings.md:20`'s `"two to four"`); and Antigravity's blind replications for `FOMC-1` and `ZQ-1` are already completed (`FOMC-1/FINAL.md:99`, `ZQ-1/FINAL.md:20, 61`, `website/signals/fomc-1.md:328-329`, `website/signals/zq-1.md:156-157`).
    - **Source of truth:** `research/signals/PROCESS.md:67-82, 117-120`, `research/signals/FOMC-1/FINAL.md:99`, `research/signals/ZQ-1/FINAL.md:20, 61`.

### 1.6 Research Process Page (`website/research/index.md` & `website_zh/research/index.md`)

20. **Page prose directly contradicts `research/signals/PROCESS.md` imported on the very same page (EN & ZH)**
    - **Location:** `website/research/index.md:3-18, 22-38` and `website_zh/research/index.md:7-22, 26-40`
    - **Stale text (EN):**
      - `lines 3-18`: Four-study-only diagram (`Codex / Grok / Gemini / Claude study` -> 3 revisions -> holdout).
      - `lines 27-35`: Obsolete G0–G6 gate table (`G1 predictive: IC ... NW t >= 3; same sign in >= 70% of months`, `G4 economics: ... 1.5x slippage stress: mean net bp per trade > 0 with t >= 2`, `G5: deflated Sharpe probability > 0.95 ... PBO < 0.3`).
      - `lines 37-38`: Obsolete 5-label decision scheme: ``Decisions: `reject` · `watch` ... · `research-pass` (G0-G4) · `combinable` (G0-G6) · `production-candidate` (combinable + at least 4 weeks of paper trading).``
    - **Stale text (ZH):** Exact Chinese translation of the same obsolete diagram, G0–G6 table, and 5-label scheme (`lines 7-22, 26-40`).
    - **Correct text:** `research/signals/PROCESS.md` (imported right between them on line 20 EN / line 24 ZH!) is binding: studies use role-split builds (`section 2`, `section 2a`), holdout validation from 2026-12-07 requires `NW t >= 2.0` (`section 4`), the status scheme is the 3-field `stage` / `verdict` (`rejected · watch · validated`) / `use` (`none · research benchmark · combination candidate · forward watch`) (`section 6`), and `"Nothing reaches live trading from this repository"` (`PROCESS.md:258`).
    - **Source of truth:** `research/signals/PROCESS.md:51-120, 221-222, 251-263`.

### 1.7 Imported Roadmap and Research Queue (`docs/ROADMAP.md` & `research/signals/QUEUE.md`)

21. **`docs/ROADMAP.md` (rendered on `website/research/roadmap.md` & `website_zh/research/roadmap.md`) is frozen at 2026-12-04**
    - **Location:** `docs/ROADMAP.md:5, 8-14, 20-24`
    - **Stale text:**
      - `line 5`: `earning about USD 3k a day on USD 3k DV01`
      - `lines 8-14`: `Where things stand (2026-12-04): One rule validated (FOMC-1 H1, thinly), two on watch (EOM-1, OFI-1b)... In study: STIR-1, ATT-1, REB-1, VOL-1, CARRY-1, XMOM-1 and COMBO-1`
      - `lines 20-24`: `then TSM-1 (L1), HLW-1 (L2), ANN-1 (L1)... Next: the same replay at larger book limits... then freeze`
    - **Correct text:** Target is USD 5k/day (`BOOK_2026-12-07.md:4`); all 9 named signals (`STIR-1`, `ATT-1`, `REB-1`, `VOL-1`, `CARRY-1`, `XMOM-1`, `TSM-1`, `HLW-1`, `ANN-1`) are closed & rejected (`decision.json`); `OPS-1` is validated thinly (`decision.json`); `OFI-1b` is closed with `use: none`; `COMBO-1` sized replay and freeze are already done; ledger v1.1 (`ledger.md`) admits only `EOM-1`.
    - **Source of truth:** `research/BOOK_2026-12-07.md:4`, `research/book/ledger.md:7`, `research/signals/*/decision.json`, `research/signals/COMBO-1/codex/SIZED.md`, `research/signals/COMBO-1/FORWARD.md`.

22. **`research/signals/QUEUE.md` (rendered on `website/signals/queue.md` & `website_zh/signals/queue.md`) carries outdated verdicts, old target, stale in-study list, and a withdrawn pass**
    - **Location:** `research/signals/QUEUE.md:16-18, 34, 35, 40, 43, 48-49, 57-73, 157-158`
    - **Stale text:**
      - `lines 16-18`: lists only `AUC-1`, `EOM-1`, `FOMC-1` as used holdouts (missing 9 subsequent holdout runs `#4`–`#11b` in `HOLDOUTS.md`).
      - `line 34`: `GK-112C, ride it: watch` (corrected to `rejected` 2026-12-06, `registry.toml:31`).
      - `line 35`: `AUC-1 ... Status: watch` (corrected to `rejected` 2026-12-05, `registry.toml:48`).
      - `line 40`: `OFI-1 ... Status: watch` (omits closed / `use: none` 2026-12-06, `OFI-1/decision.json`).
      - `line 43`: `REF-1 ... without month-end days nothing is left` (contradicts 2026-12-06 Fable correction: `+2.81 bp` above other month-end days in dev, `t 3.22`, gone after 2018; `registry.toml:200`).
      - `lines 48-49`: `USD 3k a day on USD 3k of DV01` (now USD 5k/day, `BOOK_2026-12-07.md:4`).
      - `lines 57-73`: `Status on 2026-12-03 (late): 10-15 are in study... 16-19 come next` (all 9 signals are closed & rejected).
      - `lines 157-158`: `corrected 2026-12-05, results audit M3: ... ANN-1 passes round 1 at t 1.54 and goes to L2` (withdrawn 2026-12-06; `ANN-1/FINAL.md:104-107` and `ANN-1/decision.json` explicitly note `QUEUE.md` still carries this withdrawn wording).
    - **Source of truth:** `research/signals/HOLDOUTS.md:12-24`, `research/signals/registry.toml`, `research/signals/ANN-1/FINAL.md:104-107`, `research/signals/ANN-1/decision.json`, `research/BOOK_2026-12-07.md:4`.

### 1.8 "Studies in Progress" Snippet (`research/signals/in_study.toml`)

Rendered on **four** pages: `website/index.md:46`, `website_zh/index.md:40`, `website/signals/index.md:16`, and `website_zh/signals/index.md:15` (every entry receives an `in study` / `研究中` badge from `scripts/build_site.py`).

23. **16 rejected signals still displayed as `in study` (EN & ZH)**
    - **Location:** `research/signals/in_study.toml:6-25, 36-174` (16 `[[study]]` blocks: `SEP-1`, `LIQ-1`, `PFD-1`, `SPK-1`, `MMOM-1`, `SEAS-3`, `OPX-1`, `PRE-1`, `SUP-1`, `POL-1`, `COI-1`, `VVR-1`, `TAIL-1`, `INTL-1`, `CYCLE-1`, `FLY-1`).
    - **Stale text:** Rendered under `"Studies in progress"` with badge `in study` / `研究中` (and `in_study.toml` is counted in `_gen/ledger.md` as `18 in study now`!).
    - **Correct text:** All 16 have `verdict: "rejected"`, `use: "none"` in their `decision.json` (dated 2026-12-04 to 2026-12-06), and since Grok/Antigravity L2 copies were cancelled on 2026-12-06 (`PROCESS.md:117-120`, `pending_studies.toml` empty), none of them has open research pending. Only `EQS-1` (`stage: "in study"`, `verdict: "watch"`, `use: "none"`) remains open for a forward/holdout decision, and `COMBO-1` is already frozen.
    - **Source of truth:** `research/signals/<ID>/decision.json` for all 16 IDs, `research/signals/pending_studies.toml` (all `pending = []`), `research/signals/PROCESS.md:117-120`.

24. **All 17 signal entries state `"Grok and Antigravity follow."` (EN & ZH)**
    - **Location:** `research/signals/in_study.toml:13-14, 23-24, 33-34, 43-44, 53-54, 63-64, 73-74, 83-84, 93-94, 103-104, 113-114, 123-124, 133-134, 143-144, 153-154, 163-164, 173-174`
    - **Stale text (EN):** `Grok and Antigravity follow.` (and for `EQS-1` line 33: `Grok and Antigravity study it next, then one run on the 2023-2026 holdout.`)
    - **Stale text (ZH):** `Grok 和 Antigravity 随后做。` (and for `EQS-1` line 34: `接下来 Grok 和 Antigravity 做，然后在 2023-2026 留出样本上跑一次。`)
    - **Correct text:** Grok and Antigravity L2 copies were cancelled on 2026-12-06 (`pending_studies.toml` has `pending = []` for every study); `HOLDOUTS.md:37` schedules no holdout run (`Next scheduled: none`), and `website/findings.md:167` states `EQS-1` starts a forward ledger in December 2026.
    - **Source of truth:** `research/signals/pending_studies.toml`, `research/signals/PROCESS.md:117-120`, `research/signals/HOLDOUTS.md:37`.

25. **`LIQ-1` entry still treats `ONI-1`'s holdout as unspent (EN & ZH)**
    - **Location:** `research/signals/in_study.toml:23-24`
    - **Stale text (EN):** `the holdout is ONI-1's unspent 2023-2026 window, computed once in ONI-1's holdout run... its holdout run will not compute LIQ-1.`
    - **Stale text (ZH):** `留出用 ONI-1 尚未用过的 2023-2026，在 ONI-1 的留出运行里一起算一次... 它的留出运行不再计算 LIQ-1。`
    - **Correct text:** `ONI-1`'s holdout already ran on 2026-12-06 and failed (`HOLDOUTS.md #7`, `-0.033 bp`, `t -0.22`), and `ONI-1/FINAL.md:88` reported the post-rejection `LIQ-1` delta (`-0.002 bp/session`).
    - **Source of truth:** `research/signals/HOLDOUTS.md:18`, `research/signals/ONI-1/FINAL.md:88`.

26. **`COMBO-1` entry omits the 2026-12-06 closure of `OFI-1b` and ledger v1.1 (EN & ZH)**
    - **Location:** `research/signals/in_study.toml:183-184`
    - **Stale text (EN & ZH):** Describes `COMBO-1` (`FOMC-1, EOM-1 and OFI-1b`) as an in-progress study frozen for 2027 without noting that `OFI-1b` was closed (`use: none`) on 2026-12-06 or that ledger v1.1 (`research/book/ledger.md`) and `FORWARD_BOOK-1.md` supersede it as the active book design.
    - **Source of truth:** `research/signals/OFI-1/decision.json`, `research/book/ledger.md:7`, `research/book/FORWARD_BOOK-1.md:19-46`.

### 1.9 Individual Signal Papers and `registry.toml`

27. **`FOMC-1` paper omits the 2026-12-06 Fable pooled review and still calls H1 `"a modest paper-trading sleeve"` (EN & ZH)**
    - **Location:** `website/signals/fomc-1.md:23-35, 318-319`, `website_zh/signals/fomc-1.md:25, 110`, `research/signals/registry.toml:100-101`
    - **Stale text (EN):** `Its practical role is a modest paper-trading sleeve, not a stand-alone book` (`fomc-1.md:318-319`); `registry.toml:101` still shows `updated = "2026-11-30"` without the pooled Fable figures.
    - **Stale text (ZH):** `H1 可作为模拟交易组合中的小策略继续跟踪。` (`website_zh/signals/fomc-1.md:110`).
    - **Correct text:** Add the 2026-12-06 Fable review findings from `FOMC-1/FINAL.md:105-123`: pooled over all 131 meetings (2010–2026), H1 earned `+12.86` price bps/meeting (`plain t 2.10`, `NW t 1.75`, ~USD 170–195/day, Sharpe 0.4–0.5 — well below the holdout-only USD 320 / Sharpe 0.73); from 2012 on, `+5.74` (`t 0.95`); its holdout `t 1.22` is below the expected maximum of seven noise holdouts (`HOLDOUTS.md:26-29`); ~120 forward meetings are needed to reach `t = 2`; `use` is `forward watch`, and `FOMC-1` is **not** admitted to ledger v1.1 (`ledger.md`).
    - **Source of truth:** `research/signals/FOMC-1/FINAL.md:105-123`, `research/signals/HOLDOUTS.md:26-29`, `research/book/ledger.md:7, 87`.

28. **`XA-1` paper contradicts the 2026-12-06 Fable correction (EN & ZH)**
    - **Location:** `website/signals/xa-1.md:27-28, 46, 49, 103-105, 139-143` and `website_zh/signals/xa-1.md:24, 62`
    - **Stale text (EN):** `so most of that edge is ZN's own five-minute reversal` (`line 27-28`, repeated `lines 49, 104, 140`); `Stock futures move first; Treasury futures catch up a little over the next minutes.` (`line 46`); `gold or the yen leading ZF over fifteen minutes` (`line 142`).
    - **Stale text (ZH):** `开发期每笔毛收益为 +0.026 收益率基点，主要来自 ZN 自身的短期反转` (`line 24`); `短时间内，ZN 自己往回走的幅度已能解释大部分优势` (`line 62`).
    - **Correct text:** Per the 2026-12-06 Fable review (`XA-1/FINAL.md:4-6, 42-46, 50-56`), there is **zero** cross-asset lead-lag even before costs: an equity-only rule earns `-0.001` bp in development (`t -0.2`) and `-0.014` in validation (`t -2.4`); the zero-beta ZN reversal accounts for `+0.023` of `+0.026` (all of the gross edge is ZN's own first-minute reversal on trade prints); and the round-2 gold/yen picks are ZF's own 15-minute reversal with a leader's name on it. (`registry.toml:216` was updated, but `xa-1.md` EN and ZH were not.)
    - **Source of truth:** `research/signals/XA-1/FINAL.md:4-6, 42-46, 50-56`, `research/signals/registry.toml:216`.

29. **`ZQ-1` tables and kill-criteria still display pre-correction quarter-tick net figures (EN & ZH)**
    - **Location:** `website/signals/zq-1.md:30-33, 151-154, 205-208` and `website_zh/signals/zq-1.md:25, 58-61`
    - **Stale text (EN):** Table 1 (`lines 151-154`) and Kill table (`lines 205-208`) show `−0.50 (−0.25)` dev, `+1.54 (0.09)` val, `−7.14` (2016–2018), `+1.79 (0.57)` H2 dev, `−15.29 (−1.11)` H2 val (while inline notes at `lines 33-35` and `110-113` state every net figure is `0.25 bp` lower).
    - **Stale text (ZH):** Abstract (`line 25`) states `−0.50` and `−15.29` with **no correction note at all**; Table (`lines 58-61`) also displays the pre-correction values.
    - **Correct text:** At the actual CME half-tick cost (`0.50 bp + $2.50 = 0.56 bp` instead of `0.31 bp`), every net figure is `0.25 bp` lower: H1 dev `−0.75 (t −0.37)`, H1 val `+1.29 (t 0.07)`, 2016–2018 `−7.39`, H2 dev `+1.54`, H2 val `−15.54` (as already reflected in `registry.toml:136-137` and `ZQ-1/causal_map.toml:59, 65`).
    - **Source of truth:** `research/signals/ZQ-1/FINAL.md`, `research/signals/registry.toml:133-137`, `research/signals/ZQ-1/causal_map.toml:59-65`.

30. **`REB-1` abstract and `registry.toml` still say `EMR-1` "continues" and `REB-1` holdout is "unread"**
    - **Location:** `website/signals/reb-1.md:31`, `research/signals/registry.toml:376`
    - **Stale text:** `leave its holdout unread; the month-end part of the mechanism continues as EMR-1.` (`reb-1.md:31`, contradicting `reb-1.md:142-144` on the same page); `The month-end part continues as EMR-1.` (`registry.toml:376`).
    - **Correct text:** `EMR-1` ran its one-time 2023–2026 holdout on 2026-12-07 and was **rejected** (`−0.597 bp`, `t −0.69`), and that run neighbour-exposed `REB-1`'s 2023–2026 holdout dates (`registry.toml:381`, `configs/holdouts.toml:494`, `website/signals/emr-1.md:258-259`).
    - **Source of truth:** `research/signals/EMR-1/FINAL.md`, `research/signals/HOLDOUTS.md:21`, `configs/holdouts.toml:494`, `research/signals/registry.toml:381`.

31. **`XMOM-1` abstract and data section treat `EMR-1` as ongoing and holdout as never read**
    - **Location:** `website/signals/xmom-1.md:30-31, 62-63`
    - **Stale text:** `is registered separately as EMR-1.` (`line 31`, present tense, contradicting `lines 139-140` on the same page); `The holdout, 2023-03-20 to 2026-11-20, was never read for any equity-conditioned statistic.` (`lines 62-63`).
    - **Correct text:** `EMR-1` was tested on the 2023-03..2026-10 month-ends on 2026-12-07 and rejected (`−0.597 bp`, `t −0.69`), neighbour-exposing `XMOM-1`'s 2023–2026 holdout (`configs/holdouts.toml:494`, `website/signals/emr-1.md:258-259`).
    - **Source of truth:** `research/signals/EMR-1/FINAL.md`, `research/signals/HOLDOUTS.md:21`, `configs/holdouts.toml:494`.

32. **`OPS-1` conclusion omits that H1 was also excluded from ledger v1.1**
    - **Location:** `website/signals/ops-1.md:299`
    - **Stale text:** `The long-end rule R1 leaves the book.`
    - **Correct text:** Following the Antigravity audit and ledger v1.1 (`research/book/ledger.md:7, 73, 92`), `OPS-1 H1` is also **not** admitted to the book (fails family-overlap once R1's UB pairs are excluded and fails validation single-year concentration after removing daily-announced March–April 2020 pairs); it remains a thin `validated` / `forward watch` rule tracked separately on buybacks.
    - **Source of truth:** `research/book/ledger.md:7, 73, 92`, `research/BOOK_2026-12-07.md:163-179`.

33. **`INTRA-1` paper lists v1a book streams (`EOM-1 ZF, OPS-1 H1, FOMC-1 H1`) as `"the book's streams"`**
    - **Location:** `website/signals/intra-1.md:296-297`
    - **Stale text:** `Daily P&L correlates −0.05 to +0.05 with the book's streams (EOM-1 ZF, OPS-1 H1, FOMC-1 H1).`
    - **Correct text:** Under ledger v1.1, the book has only one admitted stream (`EOM-1` on ZN); `EOM-1 ZF`, `OPS-1 H1`, and `FOMC-1 H1` were the pre-v1.1 / candidate streams tested for correlation.
    - **Source of truth:** `research/book/ledger.md:7, 19-24`.

34. **`SEAS-1` paper cites the old USD 3k/day book target**
    - **Location:** `website/signals/seas-1.md:236`
    - **Stale text:** `A once-a-day half-hour trade is also too slow for a book that needs about USD 3k a day`
    - **Correct text:** The book target since 2026-12-07 is **USD 5k a day** (`research/BOOK_2026-12-07.md:4`).
    - **Source of truth:** `research/BOOK_2026-12-07.md:4`.

### 1.10 Causal Maps (`research/signals/*/causal_map.toml`, rendered onto every signal page)

35. **`GK-112` causal map still states `GK-112C` is `"on watch"` (EN & ZH)**
    - **Location:** `research/signals/GK-112/causal_map.toml:59-60` (rendered onto `website/signals/gk-112.md` and `website_zh/signals/gk-112.md`)
    - **Stale text (EN):** `evidence = "t −3.86 / −1.03; riding the move (GK-112C) is on watch"`
    - **Stale text (ZH):** `evidence_zh = "t 值 −3.86 / −1.03；顺势版本（GK-112C）列为观察"`
    - **Correct text:** `GK-112C` was corrected from `watch` to `rejected` on 2026-12-06 (best development `t 1.43`, edge gone since 2020 outside 2022).
    - **Source of truth:** `research/signals/registry.toml:31-32`, `research/signals/GK-112/FINAL.md`.

36. **`XA-1` causal map still frames the mechanism as `"ZN catches up, a little"` (EN & ZH)**
    - **Location:** `research/signals/XA-1/causal_map.toml:35-38, 112-113` (rendered onto `website/signals/xa-1.md` and `website_zh/signals/xa-1.md`)
    - **Stale text (EN):** `title = "ZN catches up, a little"`; `driver = "ZN catches up with stocks"`
    - **Stale text (ZH):** `title_zh = "ZN 小幅追赶"`; `driver_zh = "ZN 追赶股市"`
    - **Correct text:** Per the 2026-12-06 Fable correction (`XA-1/FINAL.md:4-6, 50-56`), ZN does not catch up to stocks at 5 minutes (`equity-only` earns `-0.001 bp` dev / `-0.014 bp` val); the gross edge is ZN's own reversal.
    - **Source of truth:** `research/signals/XA-1/FINAL.md:4-6, 50-56`, `research/signals/registry.toml:216`.

37. **`OFI-1` causal map omits the 2026-12-06 Fable closure (`use: none`) (EN & ZH)**
    - **Location:** `research/signals/OFI-1/causal_map.toml:56-59`
    - **Stale text (EN & ZH):** Stage 5 ends at `Holdout t 0.84; a one-minute delay or a full tick of cost removes it` without noting `use: none` (closed 2026-12-06; `+0.006 bp/day` pooled after dev, `t 0.31`; lost in 2025-12..2026-11).
    - **Source of truth:** `research/signals/OFI-1/decision.json`, `research/signals/OFI-1/FINAL.md`, `research/signals/registry.toml:184`.

38. **`REB-1` and `XMOM-1` causal maps still describe `EMR-1` in the present tense (EN & ZH)**
    - **Location:** `research/signals/REB-1/causal_map.toml:60-61, 67-68` and `research/signals/XMOM-1/causal_map.toml:60-61`
    - **Stale text:** `verb = "continues as EMR-1"` / `"后续为 EMR-1"`, `evidence = "The effect is in equities; the month-end giveback is tested as EMR-1"` / `"效应在股票上；月末回吐另作 EMR-1 检验"`; `XMOM-1`: `verb = "spins off EMR-1"` / `"衍生出 EMR-1"`.
    - **Correct text:** `EMR-1` was tested on 2026-12-07 and rejected (`−0.597 bp`, `t −0.69`).
    - **Source of truth:** `research/signals/EMR-1/FINAL.md`, `research/signals/HOLDOUTS.md:21`.

---

## 2. Pages Whose English and Chinese Versions Disagree

Every `website_zh/*.md` file currently has a `source_sha` matching its corresponding `website/*.md` file (`0` stale `source_sha` hashes out of 47), which means `scripts/build_site_zh.py` emits no staleness banner even where the English and Chinese texts or generated summaries disagree.

### 2.1 Direct Numeric and Target Disagreements Between EN and ZH

| Page / Rendered Input | English (`website/` or `registry.toml`) | Chinese (`website_zh/`) | Assessment |
|---|---|---|---|
| **Findings** (`findings.md`) | `website/findings.md:155`: `"The dollar target is reached only near 52k DV01"` (does not print `3k` as target; also includes the full 1.5× cost stress column in the table on lines 148–153 and pooled Fable numbers `USD 320, 135, 93` / `Sharpe 0.73, 0.41, 0.56` on line 116). | `website_zh/findings.md:76`: `"要到每天 3k 美元，需要大约 52k DV01 的风险"` (explicitly names the obsolete **3k/day** target; omits the 1.5× cost stress column on lines 69–74 and omits Section 5). | **Disagreement + stale target:** ZH explicitly prints the obsolete `3k/day` target (now `5k/day` per `BOOK_2026-12-07.md:4`); both pages need updating to `5k/day` and ledger v1.1. |
| **ZQ-1** (`signals/zq-1.md`) | `website/signals/zq-1.md:30-35`: Abstract gives `−0.50` / `−15.29` and immediately adds the 2026-12-06 correction (`0.25 bp lower`, `development −0.75`). | `website_zh/signals/zq-1.md:25`: Abstract states `−0.50` and `−15.29` with **no mention** of the 2026-12-06 half-tick correction (`−0.75` is only mentioned later in body line 50). | **Numeric disagreement in abstracts:** A Chinese reader reading only the abstract sees `−0.50` instead of `−0.75`. |
| **Home & Papers cards/table — `GK-112C`** (`registry.toml:32` vs `signals_zh.tsv:3`) | `registry.toml:32`: `"Rejected 2026-12-06 (was watch; Fable review PASS): ... best t 1.43 after 48 variants"` | `website_zh/signals_zh.tsv:3`: `"探索性的后续研究（从未通过事先登记的门槛，观察只是探索性标记，2026-12-05 复核）..."` (omits `t 1.43`, `48 variants`, and the 2026-12-06 rejection). | **Verdict + numeric disagreement:** Chinese site renders a `否决` badge next to Chinese text calling it `观察`. |
| **Home & Papers cards/table — `REF-1`** (`registry.toml:200` vs `signals_zh.tsv:13`) | `registry.toml:200`: `"Not the month-end effect in disguise (corrected 2026-12-06, Fable review): until 2018 the day earned about 2.8 bp more than other month-end days (t 3.2); after 2018 nothing extra."` | `website_zh/signals_zh.tsv:13`: `"去掉月末的日子后什么都不剩：它就是月末效应（EOM-1）。"` (omits `+2.8 bp`, `t 3.2`). | **Direct factual & numeric contradiction:** ZH card/table states the exact opposite of both `registry.toml:200` and `website_zh/signals/ref-1.md:58`! |
| **Home & Papers cards/table — `EOM-1`** (`registry.toml:83` vs `signals_zh.tsv:6`) | `registry.toml:83`: adds 2026-12-06 Fable review (`KEEP`: pooled 196 months `+14.0` price bps, `t 4.0`, 60-month retirement rule, EOM-2 dropped). | `website_zh/signals_zh.tsv:6`: stops at `2022-2026 年留出样本为正但较弱（+5.9 bps，t 0.9）` (omits `196`, `+14.0`, `t 4.0`, `60`). | **Numeric omission / stale ZH summary.** |
| **Home & Papers cards/table — `OFI-1`** (`registry.toml:184` vs `signals_zh.tsv:12`) | `registry.toml:184`: adds 2026-12-06 Fable closure (`use: none`, closed; `+0.006 bp/day` across `1,892` post-dev sessions, `t 0.31`; lost in `2025-12..2026-11`). | `website_zh/signals_zh.tsv:12`: stops at `晚一分钟或一个最小价位的压力成本就让它消失` (omits `use: none`, `+0.006`, `1,892`, `t 0.31`). | **Substantive status + numeric omission on ZH Home/Papers pages.** |
| **Home & Papers cards/table — `ZQ-1`** (`registry.toml:133` vs `signals_zh.tsv:9`) | `registry.toml:133`: adds 2026-12-06 half-tick correction (`0.005 = 0.5 bp`, cost `0.56 bp` not `0.31`, no holdout run). | `website_zh/signals_zh.tsv:9`: omits the half-tick cost correction (`0.56` vs `0.31`) and holdout note completely. | **Numeric omission on ZH Home/Papers pages.** |
| **Home & Papers cards/table — `AUC-1b`, `FOMC-1 H2`, `VOL-1`** (`registry.toml:66, 117, 344` vs `signals_zh.tsv:5, 8, 22`) | `registry.toml` includes quantitative headlines (`AUC-1b`: `t 2.8 / 2.2`; `FOMC-1 H2`: `t 4.4 / -2.4`; `VOL-1`: `z >= +0.84`). | `website_zh/signals_zh.tsv:5, 8, 22` give abbreviated prose without those numbers. | Minor numeric omissions in ZH generated summaries. |

### 2.2 Non-Numeric Substantive Disagreements Between EN and ZH

1. **`website_zh/signals_zh.tsv:14` (`XA-1`) vs `registry.toml:216`:** ZH says `"主要来自 ZN 自身的短期反转"` ("mostly from ZN's own reversal"), whereas `registry.toml:216` was corrected to `"is ZN's own reversal, not a lead (the equity-only rule earns nothing before costs)"`.
2. **`website_zh/signals_zh.tsv:24` (`REB-1`) vs `EMR-1/FINAL.md`:** Both `registry.toml:376` and `signals_zh.tsv:24` (`"月末部分由 EMR-1 继续检验"`) still keep `EMR-1` in present tense, though `website_zh/signals/reb-1.md:53` already reports `EMR-1` was rejected on 2026-12-07.
3. **`website_zh/signals/roll-2.md` vs `website/signals/roll-2.md`:** The English page has a full `## 5 RREV-1: fading the pre-roll move {#rrev-1}` section (`lines 122–140`); the Chinese page omits the `RREV-1` section and anchor entirely (see Section 3.1).
4. **`website_zh/research/book.md:30` vs `website/research/book.md:48-50`:** The EN Book-test bullet states `"Every sleeve admitted so far has already used its historical holdout, so the current book is judged on its forward ledger only."` ZH omits that sentence from the Book-test bullet (`line 30`) and mentions it only at the end of the page (`line 62`).

---

## 3. Dead Links, Broken Anchors, and Build/Localization Bugs

### 3.1 Broken Anchor

- **Location:** `research/signals/registry.toml:324` (`RREV-1`: `page = "signals/roll-2.md#rrev-1"`) targeting `website_zh/signals/roll-2.md`
- **Issue:** `website/signals/roll-2.md:122` defines `## 5 RREV-1: fading the pre-roll move {#rrev-1}`, so the anchor works on the English site. `website_zh/signals/roll-2.md` has only `# 国债期货季度换月期间的日历价差压力`, `## 结果`, `## 学到了什么`, and `## 下一步` — there is no `RREV-1` heading and no `{#rrev-1}` anchor, so clicking `RREV-1` on the Chinese Home/Papers index jumps to a missing fragment.

### 3.2 Chinese Navigation Translation Bug

- **Location:** `mkdocs.yml:202` vs `scripts/build_site_zh.py:214` and `website_zh/nav.tsv:73`
- **Issue:** `mkdocs.yml:202` writes `- 'The book: many sleeves, one optimizer': research/book.md` using **single quotes**. `scripts/build_site_zh.py:214` matches nav labels with `r'^(\s*- )(?:"([^"]+)"|([^":]+?)):(.*)$'`, which handles double-quoted or unquoted keys but **not** single-quoted keys containing a colon. As a result, `website_zh/nav.tsv:73` (`The book: many sleeves, one optimizer	组合：多个策略，一个优化器`) never matches, and the Chinese navigation bar leaves this entry in English.
- **Fix:** Use double quotes in `mkdocs.yml:202` (`- "The book: many sleeves, one optimizer": research/book.md`) or support single quotes in `build_site_zh.py:214`.

### 3.3 Untranslated `book` Strings on the Chinese Site

- **Location:** `scripts/build_site_zh.py:92-122` (`GEN_LABELS`) vs `research/signals/registry.toml`
- **Issue:** 13 of the 24 distinct `book` strings in `registry.toml` have no entry in `GEN_LABELS` and therefore render in English inside the Chinese generated tables and cards:
  `A (intraday 15-30 min)`, `B (overnight)`, `C (one day)`, `C (one session)`, `C/D (days)`, `C/D (eight sessions)`, `C/D (five days)`, `D (one to five days)`, `D (one week)`, `D/E (weeks)`, `E (60 sessions)`, `E (a week to a month), STIR`, `E (one month)`.

### 3.4 Verified Clean Links

- **Local markdown links & raw HTML `href`/`src`:** 0 dead links across all 47 EN pages and all 47 ZH pages.
- **Imported doc relative links:** 0 dead relative links across all 8 documents in `scripts/build_site.py` `IMPORTS` (`docs/DATA_PLAN_STANDARD.md`, `docs/DATA_LAYOUT.md`, `docs/ROADMAP.md`, `research/pods/README.md`, `research/ideas/final/README.md`, `research/ideas/SCORECARD.md`, `research/signals/PROCESS.md`, `research/signals/QUEUE.md`).
- **Assets:** All 11 referenced PDFs exist in `website/papers/`; all 13 referenced notebooks exist in `notebooks/`; all referenced study figures and all 29 causal-map explainers have valid source files; all `mkdocs.yml` nav paths exist and all 47 EN pages are listed; 0 dead GitHub `blob/main/` or `tree/main/` links.

---

## 4. Checked Conventions That Are Not Contradictions

These items were verified so they are not misread as inconsistencies:

1. **`EOM-1` Sharpe in `eom-1.md` vs `ledger.md`:** `website/signals/eom-1.md:154-156` reports monthly-series Sharpes (`1.35` dev / `1.05` val / `0.49` holdout, `t 4.44 / 2.02 / 1.07`), whereas `research/book/ledger.md:19-20, 71, 185` reports daily-session Sharpes (`1.25` dev / `0.99` val / `0.49` holdout, `t 3.79 / 1.90 / 1.03`). The difference is monthly vs. daily aggregation frequency, not a numeric error.
2. **0.01 bp rounding in `OFI-1` and `AUC-1` vs `FINAL.md`:** `website/signals/ofi-1.md:26, 99` and `website_zh/signals/ofi-1.md:53` report H1 dev daily net as `−1.88` bp/day (`t −40.8`), matching `research/signals/OFI-1/claude/results.json` (`-1.8831`, `t -40.81`), whereas `OFI-1/FINAL.md:9` wrote `−1.89`. Likewise `website/signals/auc-1.md:30, 163, 248` and `website_zh/signals/auc-1.md:71` report dev control days as `−0.34` bp, matching `research/signals/AUC-1/claude/REPORT.md:17` (`-0.338`), whereas `AUC-1/FINAL.md:42` wrote `−0.33`. In both cases the website matches the underlying raw outputs.
3. **`TA-SCAN` combined setting count (`2,650`):** `website/research/screens.md:82` and `website_zh/research/screens.md:46` report `2,650` settings across waves 1 and 2, matching `research/signals/L0/batch_2026-12-07_ta2.md:42, 63`. (Note for the source doc: wave 1 was `512 × 5 = 2,560` across 5 contracts and wave 2 was `90 × 5 = 450` across 5 contracts, so the 5-contract total is `3,010`; `batch_2026-12-07_ta2.md` added 5-contract `2,560` + per-contract `90` = `2,650`.)
4. **`ZQ-1` causal map y-axis label:** `research/signals/ZQ-1/causal_map.toml:94-95` labels the development chart `"one tick + fees"`, which equals the corrected half-tick-per-side round-trip (`0.50 bp + $2.50 = 0.56 bp`).
5. **Source-doc note (`OPS-1/FINAL.md:69-71`, outside `website/`):** `research/signals/OPS-1/FINAL.md:70-71` still mentions the v1a book (`"EOM-1 ZF and OPS-1 H1, development Sharpe 1.77, validation 1.30"`), which was superseded the same day by ledger v1.1 (`EOM-1` only). Not a website bug, but worth updating so it does not propagate back onto `website/signals/ops-1.md`.

---

## 5. Verification Trail and Open Doubts

- **Automated checks run:** exact record counts across `registry.toml`, `in_study.toml`, `pending_studies.toml`, and all 38 `decision.json` files; SHA-1 blob verification of all 47 `website_zh/*.md` `source_sha` fields; full local link, HTML `href`/`src`, fragment anchor, PDF/notebook/figure source, and GitHub path verification; EN-vs-ZH numeric and sign extraction across all 47 page pairs, `signals_zh.tsv`, `in_study.toml`, and all 29 `causal_map.toml` files; site-wide stale-phrase scan; and direct disk line verification for every `file:line` cited above.
- **Open doubts:**
  1. `website/updates.md` (`_gen/updates.md`) is generated at build time from repository commit history (`scripts/build_site.py`); because this audit did not build the site or inspect git history, `_gen/updates.md` was not checked for generated content.
  2. External third-party URLs (academic papers, CME/Fed/BIS links) were not fetched over the network; only internal site links, anchors, assets, and GitHub `ReinCheng/ust-alpha` repo paths were checked locally.
  3. The 11 compiled PDFs in `website/papers/` are binary outputs of older working papers (`WP1`–`WP11`) and were not text-extracted; any post-build corrections applied only to `website/signals/*.md` (e.g., `GK-112C`, `AUC-1`, `ZQ-1`, `OFI-1`, `REF-1`) may also need PDF rebuilds if those PDFs predate 2026-12-06.
