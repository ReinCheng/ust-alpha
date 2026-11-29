NOTE FROM CLAUDE: this covers BOTH of your round-4 briefs (4a then 4b). 41 of 66 and 36 of 65 failed.
Most failures are URLs that do not exist (404, including CME pages that return 403 to robots but
404 in a browser, and Stack Exchange question ids that do not exist or are about something else).
These were checked by hand in a browser or via the public API, so "the site blocks robots" is not the
explanation. For each id: FIX only with a URL your search actually returns in THIS run and a quote you
can see on that page; otherwise RETRACT. A second failed citation counts against you on the scorecard.

ROLE: you submitted the ideas below in round 4a of our idea hunt. Claude checked every citation
mechanically (URL fetch, verbatim quote search, Crossref/arXiv title match). These 41 entries FAILED.
You are accountable for each one.

For EACH id below do exactly one of:
- FIX: re-open the real source, then output the corrected full JSON object with the SAME id
  (correct url, a quote copied verbatim from that url, correct doi/arXiv, honest read_level and grade);
- RETRACT: if you cannot find a source that supports the idea, retract it.

Do not add new ideas. Do not change ids. Never invent a source to save an idea; a retraction is
fine, a second failed citation is recorded as a failure on your scorecard.

OUTPUT FORMAT (exactly):
1. one ```jsonl block with the corrected objects (same schema as your original round, attached contract);
2. one line `RETRACT: <id>, <id>, ...` (or `RETRACT: none`);
3. one line per id: `<id>: <what was wrong and what you changed>`.

FAILURES

- GM-137 [dead] Sponsored-Repo vs CFTC Leveraged-Short Basis Crowding Divergence
  url: https://www.federalreserve.gov/econres/notes/feds-notes/recent-developments-in-hedge-funds-treasury-futures-and-repo-positions-is-the-basis-trade-back-20230830.html
  doi_or_arxiv: -
  your quote: "The cash-futures basis trade is an arbitrage trade that involves a short Treasury futures position"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-139 [dead] SOMA Ownership Share & 90%/25% Fed Securities-Lending Cap as CUSIP Specialness Predictor
  url: https://www.federalreserve.gov/econres/feds/files/201460pap.pdf
  doi_or_arxiv: -
  your quote: "We find an economically and statistically significant scarcity premium."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-141 [dead] CME Invoice Swap Spread Portfolio-Margin Offset Flow Preference
  url: https://www.cmegroup.com/education/articles-and-reports/invoice-swaps-margin-efficiencies-at-cme-clearing.html
  doi_or_arxiv: -
  your quote: "An Invoice swap is a spread-trade consisting of a long (short) Treasury futures contract"
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: CME returns 403 to scripts but the page is 404 Page not found in a browser 2026-11-29)
- GM-142 [dead] End-of-Month (EOM) Delivery Option Mispricing in the Final 7 Business Days After LTD
  url: https://www.cmegroup.com/education/courses/introduction-to-treasuries/treasury-futures-delivery-options-basis-spreads-and-delivery-tails.html
  doi_or_arxiv: -
  your quote: "The End of Month option and the Wild Card option exist because"
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: CME returns 403 to scripts but the page is 404 Page not found in a browser 2026-11-29)
- GM-143 [unverifiable] Wildcard Afternoon Window (14:00–18:00 CT) Cash-Selloff Delivery-Notice Trigger
  url: https://www.cmegroup.com/content/dam/cmegroup/education/articles-and-reports/treasury-futures-delivery-options-basis-spreads-and-delivery-tails.pdf
  doi_or_arxiv: -
  your quote: "Through this combination of circumstances, the Wild Card interval arises on any (regular) business day afternoon"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-144 [unverifiable] DV01-Weighted Inter-Commodity Treasury Futures Curve Spreads (NOB / TUT / FYT / BOB)
  url: https://www.cmegroup.com/content/dam/cmegroup/education/articles-and-reports/yield-curve-spread-trades-opportunities-and-applications.pdf
  doi_or_arxiv: -
  your quote: "A yield curve spread is the yield differential between two different maturities of a bond issuer"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-145 [dead] 20-Year TWE Narrow Deliverable Basket Concentration & Orphan-Sector Basis
  url: https://www.cmegroup.com/markets/interest-rates/cang/20-year-us-treasury-bond.html
  doi_or_arxiv: -
  your quote: "A more precise hedge for 20-year Treasury exposure."
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: CME returns 403 to scripts but the page is 404 Page not found in a browser 2026-11-29)
- GM-146 [dead] OFR Cleared-Repo Share Monitor for Basis-Trade Funding Fragility
  url: https://www.financialresearch.gov/briefs/2026/03/03/hedge-fund-participation-in-cleared-repo/
  doi_or_arxiv: -
  your quote: "several other hedge fund trades pair a derivative contract with a repo position, like the cash-futures basis trade."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-147 [quote_not_found] CME–FICC Cross-Margining Offset Compressing Equilibrium Net Basis
  url: https://www.dtcc.com/ustclearing/access-central-clearing
  doi_or_arxiv: -
  your quote: "The CME-FICC cross-margining framework offsets exposures across cash Treasuries, repo and rate futures"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-148 [dead] SEC Treasury Central Clearing Mandate Transition Flow (Dec 2026 Cash / Jun 2027 Repo)
  url: https://www.dtcc.com/news/2025/march/25/dtccs-ficc-now-live-with-new-treasury-clearing
  doi_or_arxiv: -
  your quote: "While the SEC extended the deadlines for mandatory clearing of covered U.S. Treasury cash activity and repo activity"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-149 [dead] End-User Customer Cross-Margining Go-Live (July 2026) Basis-Capacity Shock
  url: https://www.marketsmedia.com/marex-executes-first-customer-cross-margin-treasury-trade/
  doi_or_arxiv: -
  your quote: "Clients can now cross-margin U.S. Treasury futures"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-150 [dead] CLOB-Executed Eris SOFR Swap Futures vs CME Treasury Futures Invoice Spread
  url: https://www.erisfutures.com/trading-swap-spreads-futures-primer-eristreasury-swap-spreads
  doi_or_arxiv: -
  your quote: "managing swap spreads will be critical for dealer desks, asset managers and hedge funds."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-151 [dead] Futures-Only Invoice Spread vs Cleared OTC Swap Spread Execution Arbitrage
  url: https://www.clarusft.com/whats-the-deal-with-invoice-spreads-and-how-active-are-they/
  doi_or_arxiv: -
  your quote: "a very cost effective play on invoice spreads whereby both legs are futures"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-156 [unverifiable] eSLR Bank-Regulation Reform Catalyst for SOFR Swap-Spread Widening
  url: https://www.bloomberg.com/professional/insights/fixed-income/swap-spread-incremental-widening-may-continue/
  doi_or_arxiv: -
  your quote: "shifts in bank regulations, swap spreads based on the secured overnight financing rate (SOFR) could widen further"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-157 [unverifiable] Double-Old 30-Year Bond Persistent Cheapness vs On-the-Run 30-Year Roll
  url: https://www.bloomberg.com/professional/insights/fixed-income/swap-spread-incremental-widening-may-continue/
  doi_or_arxiv: -
  your quote: "The double-old 30-year bond has been trading about 1-bp cheap to the on-the-run bond since September 2024"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-158 [quote_not_found] 20-Year Sector Structural Hump Cheapness & 10s20s30s Butterfly Carry
  url: https://www.treasury.gov/resource-center/data-chart-center/quarterly-refunding/Documents/Minutes-October-2019-TBAC.pdf
  doi_or_arxiv: -
  your quote: "the hump that developed in the curve during that period"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-164 [quote_not_found] Cross-Contract CTD Split Turning the Bond Futures Roll Into an ASW Curve RV Trade
  url: https://creditfrommacrotomicro.substack.com/p/the-bond-futures-roll
  doi_or_arxiv: -
  your quote: "The different CTDs on the Bund transform the roll into an ASW curve RV trade."
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-165 [dead] Deeply Negative Swap Spread (-39 bp) as Real-Time Dealer Balance-Sheet Capacity Barometer
  url: https://realinvestmentadvice.substack.com/p/the-swap-market-says-treasury-and
  doi_or_arxiv: -
  your quote: "A swap spread is the fixed rate on an interest rate swap minus the Treasury yield of the same maturity."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-168 [dead] Systemic Basis-Trade Crowding Convexity Tail Filter (Macro Podcast Desk View)
  url: https://www.toptradersunplugged.com/the-hidden-risks-beneath-the-treasury-market-ft-mark-rzepczynski
  doi_or_arxiv: -
  your quote: "And the number one trade is the basis trade."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-169 [dead] Dual-Sided Roll-Activity Spikes in Treasury Futures Implied Repo Time Series
  url: https://quant.stackexchange.com/questions/83427/plotting-treasury-futures-implied-repo-over-time-what-should-the-time-series-loo
  doi_or_arxiv: -
  your quote: "Is it normal for the implied repo time series to have spikes/volatility like this"
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: question 83427 does not exist on quant.SE (API returns no item))
- GM-170 [quote_not_found] Persistent Negative Implied-Minus-Term Repo Wedge as Delivery-Option & Specialness Gauge
  url: https://quant.stackexchange.com/questions/41443/difference-between-implied-repo-and-term-repo-always-negative
  doi_or_arxiv: -
  your quote: "Bond futures and the cheapest to deliver are affected by things such as coupon level"
  problem: page fetched, but your evidence_quote does not appear in it. (detail: Claude checked by hand: question 41443 is 'Return on a CDS portfolio', not the cited implied-repo question)
- GM-171 [dead] Spline Boundary Leakage Filter When Extrapolating Long-End Zero Curves
  url: https://quant.stackexchange.com/questions/72982
  doi_or_arxiv: -
  your quote: "the new long term rate changes the spline between the zeros at t−1 and t."
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: question 72982 does not exist on quant.SE (API returns no item))
- GM-172 [unverifiable] Retail/Futures-Desk NOB (10s30s) Steepener & Flattener Flow Proxy
  url: https://www.reddit.com/r/options/comments/9a5uwt/question_about_nob_spread/
  doi_or_arxiv: -
  your quote: "A NOB steepener is betting that the yield curve, when looking at the 10-year and 30-year points, will steepen"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: no readable text (blocked/JS))
- GM-176 [dead] Rateslib Multi-Curve SOFR Solver for Simultaneous Swap-Spread & Futures Key-Rate Risk
  url: https://rateslib.readthedocs.io/en/latest/cookbook/sofr_curve.html
  doi_or_arxiv: -
  your quote: "exemplifying how a SOFR curve, which might otherwise be bootstrapped, can be constructed in rateslib"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-177 [unverifiable] QuantLib-Python Treasury Futures CTD & Implied-Repo Valuation Pipeline
  url: https://blog.gouthamanbalaraman.com/valuing-treasury-futures-using-quantlib-python/
  doi_or_arxiv: -
  your quote: "Build the treasury curve out of the treasury securities"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: URLError: <urlopen error [Errno 8] nodename nor servname provided, or not known>)
- GM-178 [dead] Central-Bank vs Debt-Agency Purchase Asymmetry (4x) & Repo-Lending Relief (ECB Bund Transfer)
  url: https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp3259~93a386121f.en.pdf
  doi_or_arxiv: -
  your quote: "Our evidence suggests that DFA interventions helped mitigate scarcity-induced specialness."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-179 [dead] Canadian CGB Basis-Trade Crowding ($51B/Month) as Cross-Market Global Basis Spillover Signal
  url: https://www.bankofcanada.ca/2024/06/staff-analytical-note-2024-10/
  doi_or_arxiv: -
  your quote: "In April 2024, monthly trading volumes in the basis trade totalled $51 billion."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-180 [dead] 2-5-10 Futures Butterfly Curvature Isolation (Montréal Exchange / CME Transfer)
  url: https://www.m-x.ca/f_publications_en/Understanding_2-5-10_Butterfly_Trades_in_Futures.pdf
  doi_or_arxiv: -
  your quote: "A 2-5-10 butterfly trade is a fixed income trade that is designed to benefit from changes in the curvature"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-181 [dead] Cash-Settled Basket Futures (ASX ACGB) vs Physical-Delivery CTD Futures (CME UST) Option-Value Contrast
  url: https://www.asx.com.au/markets/trade-our-derivatives-market/overview/interest-rate-derivatives/3-and-10-year-treasury-bonds-futures-and-options
  doi_or_arxiv: -
  your quote: "3 and 10 Year Treasury Bond Futures are cash settled against the average price of a basket"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-182 [dead] Short-Dated Collateral Repo Specialness Peak During Tightening Cycles (BoE Gilt Transfer)
  url: https://www.bankofengland.co.uk/research/bank-blogs/2024/how-has-the-changing-cash-collateral-backdrop-affected-repo-markets
  doi_or_arxiv: -
  your quote: "This 'specialness' was particularly acute for short-dated collateral bonds since the start of the tightening cycle."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-185 [dead] Quantile-on-Quantile Asymmetric Yield-Curve Slope Regime Model (Turkish Sovereign Transfer)
  url: https://dergipark.org.tr/tr/pub/ueyd/issue/79880/1348914
  doi_or_arxiv: -
  your quote: "Quantile-on-Quantile Regresyon Yöntemi ile elde edilen bulgular, dağılımın asimetrik etkilerini diğer yöntemlere göre daha belirgin olarak ortaya koyabilmektedir."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-186 [quote_not_found] Parametric NSS vs Spline Squared Pricing-Error Residuals on Sovereign Curves (NBP Poland Transfer)
  url: https://bankandcredit.nbp.pl/fulltext?id=1055
  doi_or_arxiv: -
  your quote: "Znajomość tej struktury umożliwia m.in. szacowanie ryzyka kredytowego czy wycenę instrumentów pochodnych na stopę procentową."
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-187 [dead] Dutch Pension-Contract Transition Anticipation Steepening Global 10s30s Curves (DNB Transfer)
  url: https://www.dnb.nl/actueel/nieuwsbrief/nieuwsbrief-2025/nieuwe-pensioencontract-ook-van-belang-voor-internationale-rentemarkten/
  doi_or_arxiv: -
  your quote: "In het eerste deel van 2025 is de 30-jaars rente al harder gestegen dan de 10-jaars rente."
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: DNB 403 to scripts; 404 Pagina niet gevonden in a browser 2026-11-29)
- GM-188 [dead] Concentrated Ownership & Low Liquidity Shock-Amplification Filter (DNB Bund-Tantrum Transfer)
  url: https://www.dnb.nl/nieuws-en-publicaties/nieuws/2016/illiquiditeit-versterkt-marktschokken/
  doi_or_arxiv: -
  your quote: "obligaties met lage marktliquiditeit en geconcentreerd houderschap onderhevig aan grotere prijsvolatiliteit dan andere obligaties"
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: DNB 403 to scripts; 404 Pagina niet gevonden in a browser 2026-11-29)
- GM-189 [dead] Debt-Office Standing Repo Facility Usage as Direct Collateral-Scarcity Signal (Riksgälden Transfer)
  url: https://www.riksgalden.se/globalassets/dokument/finansiell-stabilitet/riksgaldskommentarer/2023/2023-1-tva-artionden-med-riksgaldens-repofacilitet.pdf
  doi_or_arxiv: -
  your quote: "en brist som ökat volymerna i Riksgäldens repofacilitet."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-190 [dead] QT Reserve Drainage Causing Intermittent Money-Market & FX-Derivative Rate Spikes (Riksbank 2026 Transfer)
  url: https://www.riksbank.se/sv/press-och-publicerat/rapporter/finansiell-stabilitet/2026/finansiell-stabilitet-20261/
  doi_or_arxiv: -
  your quote: "vilket under enstaka dagar har tagit sig uttryck i tillfälligt högre räntenivåer på penningmarknaden, särskilt i valutaderivat."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-191 [quote_not_found] Discrete-Maturity Zero-Coupon NSS Interpolation Residuals (Bank of Israel Transfer)
  url: https://www.boi.org.il/publications/research-papers/31535/
  doi_or_arxiv: -
  your quote: "בספרות המקצועית מקובל לחשב עקום תשואות על בסיס איגרות חוב נטולות קופונים"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-192 [quote_not_found] Curve-Inversion Long-End Reinvestment Lock-In Demand Conditioner (Arabic Market Transfer)
  url: https://www.argaam.com/ar/article/articledetail/id/1606822
  doi_or_arxiv: -
  your quote: "أما عندما يهبط عائد الأجل الأطول دون الأقصر، فهذا ما يسمى بـ "انقلاب المنحنى""
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-193 [quote_not_found] Central-Bank OMO Liquidity & Fiscal-Borrowing Term-Structure Pressure (RBI Hindi Bulletin Transfer)
  url: https://www.rbi.org.in/Scripts/Hindi/BS_ViewBulletin.aspx?Id=21557
  doi_or_arxiv: -
  your quote: "सरकारी प्रतिभूतियों की खरीद/बिक्री के माध्यम से वित्तीय प्रणाली में चलनिधि की स्थिति को बदलते हैं।"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-195 [dead] Hypothetical-Bond Futures Price-Limit Dislocation & Institutional Participation Transfer (HNX Vietnam)
  url: https://hnx.vn/vi-vn/phai-sinh-thong-tin-cong-bo-chi-tiet.html?l=742780655
  doi_or_arxiv: -
  your quote: "HĐTL TPCP có tài sản cơ sở là TPCP "giả định" có kỳ hạn 5 năm"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-196 [dead] Five-Dimensional Quantity-Based CUSIP Liquidity Composite Filter (ThaiBMA 2025 Transfer)
  url: https://www.thaibma.or.th/EN/News/Blog/2025/280825.aspx
  doi_or_arxiv: -
  your quote: "ตราสารหนี้ภาครัฐ (ตราสารหนี้ที่ออกโดยรัฐบาลและธปท.) มีสภาพคล่องสูงกว่าตราสารหนี้ภาคเอกชนในทุกมิติของตัวชี้วัด"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)

===== BRIEF 4b FAILURES =====

- GM-230 [dead] SOFRWatch Implied FOMC Path vs Live SR1/SR3 Dislocation
  url: https://www.cmegroup.com/education/articles-and-reports/cme-sofrwatch-tool-methodology.html
  doi_or_arxiv: -
  your quote: "visualize the potential impacts of the Federal Open Markets Committee (FOMC) decisions on the expected prices of SOFR futures."
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: CME 403 to scripts; 404 Page Not Found in a browser 2026-11-29)
- GM-231 [dead] 1:1 SR1-ZQ Inter-Commodity Spread (SERFF) Month-End Turn Basis
  url: https://www.cmegroup.com/trading/interest-rates/intercommodity-spreads.html
  doi_or_arxiv: -
  your quote: "1-Month SOFR vs. Fed Funds | 1:1 | SR1Z3-ZQZ3 | SERFF"
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: CME 403 to scripts; 404 Page Not Found in a browser 2026-11-29)
- GM-232 [dead] SOFR Packs-and-Bundles Butterfly Convexity Trade (Whites-Reds-Greens)
  url: https://www.cmegroup.com/education/articles-and-reports/using-sofr-packs-and-bundles-in-convexity-trades.html
  doi_or_arxiv: -
  your quote: "Spread trading of packs is now similar to that of single contracts. Butterfly trading of packs is also supported."
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: CME 403 to scripts; 404 Page Not Found in a browser 2026-11-29)
- GM-233 [dead] Ultra 10-Year (UXY/TN) Belly Skew vs Declining ATM CVOL Catalyst Divergence
  url: https://www.cmegroup.com/insights/articles/2025/treasury-options-skew-june-2025.html
  doi_or_arxiv: -
  your quote: "Implied volatility in options on Treasury futures has drifted lower since April, but the skew—particularly in the belly"
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: CME 403 to scripts; 404 Page Not Found in a browser 2026-11-29)
- GM-234 [quote_not_found] Real-Time Reserve Demand Elasticity (RDE) Regime Switch for Front-End STIR
  url: https://www.newyorkfed.org/research/reserve-demand-elasticity
  doi_or_arxiv: -
  your quote: "the slope of the reserve demand curve: it shows by how many basis points the spread between"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-237 [dead] Macro-Finance Risk-Premium Bias in Deferred Fed Funds Futures (ZQ)
  url: https://www.federalreserve.gov/econres/notes/feds-notes/a-simple-macro-finance-measure-of-risk-premia-in-fed-funds-futures-20190108.htm
  doi_or_arxiv: -
  your quote: "Term premia can contaminate the policy expectations that we derive from Fed Funds Futures while assuming risk neutrality."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-242 [quote_not_found] FICC DVP vs GCF Repo Percentile Dispersion (10th-90th Tail) Collateral Scarcity Signal
  url: https://www.financialresearch.gov/briefs/2021/09/27/negative-rates-in-bilateral-repo-markets/
  doi_or_arxiv: -
  your quote: "beginning in early 2021, rates in both DVP and GCF began to decline, with DVP rates generally falling below GCF"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-243 [dead] Collateral-Eligibility Segmentation in Repo Intermediation (MMF vs Dealer Flexibility)
  url: https://www.financialresearch.gov/briefs/2024/ofr-brief-24-07-repo-market-intermediation
  doi_or_arxiv: -
  your quote: "the cash lenders that dealers provide collateral to are often constrained by the securities they are willing to take."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-244 [dead] Synthetic T-Bill + Futures Replication Overvaluation vs Cash Coupons
  url: https://www.financialresearch.gov/working-papers/files/OFRwp-21-01_Hedge_Funds_and_the_Treasury_Cash-Futures_Disconnect.pdf
  doi_or_arxiv: -
  your quote: "a replicating portfolio of Treasury bills and futures has been overvalued relative to Treasury notes and bonds"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-246 [dead] Sponsored Cleared Repo MMF-to-Hedge-Fund Link as Funding-Tightness Accelerator
  url: https://www.bis.org/publ/qtrpdf/r_qt2312h.pdf
  doi_or_arxiv: -
  your quote: "sponsored repo connects MMFs and hedge funds (HFs), and how the link grows stronger when HFs bet on Treasuries"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-247 [dead] GENIUS Act 93-Day Maturity Cutoff Structural Bill Bid (3M vs 6M Bill Steepener)
  url: https://home.treasury.gov/news/press-releases/jy3205
  doi_or_arxiv: -
  your quote: "Treasury bills, notes, or bonds with a remaining maturity of 93 days or less"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-249 [dead] DTCC GCF Repo Index (Treasury vs Agency MBS Spread) Collateral Stress Signal
  url: https://www.dtcc.com/clearing-services/ficc-gsd/gcf-repo-index
  doi_or_arxiv: -
  your quote: "tracks the average daily interest rate paid for the most-traded GCF Repo contracts for U.S. Treasury and mortgage-backed securities"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-250 [dead] Eris SOFR Swap Futures vs CME Treasury Futures DV01-Neutral Invoice Spread
  url: https://www.erisfutures.com/hedge-ratios
  doi_or_arxiv: -
  your quote: "indicative hedge ratios for delta neutral contract amounts of Eris SOFR Swap Futures and CME Treasury Futures"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-251 [dead] OTC Swaption-Derived MOVE Index vs Exchange Treasury-Futures Implied Vol Gap
  url: https://www.ice.com/marketdata/reports/125
  doi_or_arxiv: -
  your quote: "measures U.S. bond market yield volatility by tracking a basket of over the counter options on U.S. interest rate swaps."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-253 [dead] Systematic Forecaster Short-Rate Underprediction Ahead of Yield-Curve Inversions
  url: https://www.clevelandfed.org/publications/economic-commentary/2018/ec-201813-can-yield-curve-inversions-be-predicted
  doi_or_arxiv: -
  your quote: "These failures were largely driven by failures to predict the magnitude of the rise in short-term interest rates."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-254 [dead] Intraday Multi-Factor OIS Decomposition of Central Bank Statements vs Pressers
  url: https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2281~1bf482329b.pdf
  doi_or_arxiv: -
  your quote: "Table 5: Estimated effects of monetary policy surprises on OIS rates, 01/2002-12/2007."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-255 [dead] BOJ LSAP & Forward-Guidance Shocks Transmit via Term Premia into USTs
  url: https://www.imf.org/en/Publications/WP/Issues/2025/11/07/Macroeconomic-Effects-and-Spillovers-from-Bank-of-Japan-Unconventional-Monetary-Policy-569438
  doi_or_arxiv: -
  your quote: "Spillovers from BOJ LSAP shocks seem to transmit through term premia, and the strength of spillovers is strongest"
  problem: URL returns 404/410 or the host does not exist. (detail: Claude checked by hand: IMF 403 to scripts; redirects to the IMF 404 page in a browser 2026-11-29)
- GM-266 [quote_not_found] Volatile SOFR-EFFR Spread Spikes as Dealer Collateral-vs-Liquidity Imbalance Signal
  url: https://capitalwars.substack.com/p/trouble-in-repo
  doi_or_arxiv: -
  your quote: "Evidence the now volatile spread between SOFR rates and Fed funds."
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-267 [dead] SOFR Prints Above Fed Funds Target Ceiling as QT-End & Funding-Stress Trigger
  url: https://bespokepremium.substack.com/p/the-rapid-evaporation-of-liquidity
  doi_or_arxiv: -
  your quote: "there have been four different days when SOFR printed above the Fed Funds target range ceiling."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-268 [dead] MBS Convexity Hedging Spillover into the Futures Leg of the Treasury Cash-Futures Basis
  url: https://breakoutinvestors.substack.com/p/florianse-finds-no-171
  doi_or_arxiv: -
  your quote: "connecting two things that rarely get discussed together: the Treasury cash-futures basis and mortgage convexity."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-269 [dead] Tenor-Differentiated TGA Cash Drain (Bills vs Coupons Liquidity Absorption)
  url: https://johncomiskey.substack.com/p/treasury-issuance-is-what-really-matters
  doi_or_arxiv: -
  your quote: "When Treasury raises cash for the TGA by issuing debt, they trade a UST in exchange for someone's reserves/deposits."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-273 [dead] Long-Dated OTM Payer Swaption Convexity Tail Hedge vs Linear Futures Duration
  url: https://www.simplify.us/protecting-portfolios-against-rising-rates-with-interest-rate-swaptions
  doi_or_arxiv: -
  your quote: "an optimized interest rate hedge that utilizes long-dated over the counter (OTC) swaption contracts."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-275 [quote_not_found] Piecewise-Flat FOMC Meeting-Jump Curve Bootstrapping for ZQ/SOFR OIS Residuals
  url: https://quant.stackexchange.com/questions/79017/constructing-the-fedfunds-yield-curve-with-jumps-at-fomc-meetings
  doi_or_arxiv: -
  your quote: "When constructing the FedFunds yield curve I want to define the curve based on two separate interpolation schemes."
  problem: page fetched, but your evidence_quote does not appear in it. (detail: Claude checked by hand: question 79017 is about a futures-options vol surface; not the cited Fed Funds curve question)
- GM-276 [unverifiable] Mid-Curve Swaption / SOFR Option Forward-Vol Implied Curve-Correlation RV
  url: https://www.reddit.com/r/quant/comments/xt9n39/volatility_of_a_mid_curve_swaption/
  doi_or_arxiv: -
  your quote: "finding the volatility is based on the correlation between the volatility of a 10m5y and a 10m10y"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: no readable text (blocked/JS))
- GM-279 [dead] QuantLib Python CTD & Conversion-Factor Valuation Engine for Treasury Futures Basis
  url: https://gouthamanbalaraman.com/blog/valuing-treasury-futures-using-quantlib-python.html
  doi_or_arxiv: -
  your quote: "Provides an introduction to valuation of treasury futures contract in QuantLib Python."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-281 [dead] Bond Mutual-Fund Flow & Risk-Perception Feedback Around Monetary-Policy Rate Shifts
  url: https://dergipark.org.tr/tr/pub/tojioss/issue/87747/1630137
  doi_or_arxiv: -
  your quote: "borçlanma araçları yatırım fonlarının fiyatlarının faiz oranındaki artış karşısında azalması beklenmektedir."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-282 [quote_not_found] Maturity-Decaying Interbank Term-Rate Pass-Through After Central Bank Policy Moves
  url: https://www.nbp.pl/publikacje/materialy-i-studia/zeszyt-nr-272/
  doi_or_arxiv: -
  your quote: "reakcja stawek WIBOR na zmiany podstawowej stopy procentowej NBP była największa w przypadku najkrótszych rynkowych stóp procentowych"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-283 [quote_not_found] Asymmetric Bank Deposit-Funding Pass-Through Lag from Overnight Money-Market Rates
  url: https://www.obserwatorfinansowy.pl/tematyka/makroekonomia/trendy-gospodarcze/od-stopy-rynku-pienieznego-do-oprocentowania-detalicznego-depozytow-i-kredytow-w-polsce-analiza-na-danych-mikro/
  doi_or_arxiv: -
  your quote: "Władze monetarne decydując o wysokości stopy procentowej banku centralnego pośrednio, poprzez stopy rynku międzybankowego"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-286 [dead] Survey vs Market-Implied Rate-Expectation Wedge as Front-End Repricing Signal
  url: https://www.riksbank.se/sv/press-och-publicerat/aktuellt/ekonomiska-kommentarer/2022/bostadspriser-och-ranteforvantningar/
  doi_or_arxiv: -
  your quote: "såväl enkätundersökningar som finansmarknadsdata visar att förväntningarna om framtida räntor har stigit – både på kort och längre sikt."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-288 [quote_not_found] IBOR-to-Overnight-RFR (Telbor to SHIR) Derivatives Cutover Basis Dislocation
  url: https://www.boi.org.il/publications/pressreleases/2725/
  doi_or_arxiv: -
  your quote: "מעתה והלאה ריבית ה-SHIR –שיר, תחליף את ריבית התלבור ותשמש כבסיס לעסקאות בנגזרים."
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-289 [quote_not_found] Synchronized Open-Market Liquidity Operations vs Primary T-Bill Auction Clearing Spread
  url: https://www.cbe.org.eg/ar/auctions/egp-t-bills
  doi_or_arxiv: -
  your quote: "يعقد البنك المركزي المصري عطاءات بصورة دورية لعمليات السوق المفتوح. كما يقوم بإجراء عطاءات لإصدارات الخزانة"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-290 [quote_not_found] Variable-Rate Reverse Repo (VRRR) Bid-to-Notified Oversubscription Ratio as Excess-Cash Signal
  url: https://www.rbi.org.in/Scripts/Hindi/PressReleaseDisplay.aspx?prid=58988
  doi_or_arxiv: -
  your quote: "अधिसूचित राशि (₹ करोड़ में), 25,000। प्राप्त प्रस्तावों की कुल राशि (₹ करोड़ में), 48,040।"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-291 [quote_not_found] Collateralized Repo Market Deepening Reducing Unsecured-to-Secured Overnight Spread
  url: https://www.bi.go.id/en/publikasi/ruang-media/news-release/Pages/sp_23118.aspx
  doi_or_arxiv: -
  your quote: "instrumen repo memiliki fitur kolateral dalam memenuhi kebutuhan dana jangka pendek."
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-292 [dead] Central-Bank T-Bill Drainage Acceleration Triggered by Deep Overnight Interbank Rate Drop
  url: https://cafef.vn/lai-suat-lien-ngan-hang-giam-sau-nhanhh-tang-luong-tin-phieu-phat-hanh-len-20000-ty-trong-phien-3010-20231030172605047.chn
  doi_or_arxiv: -
  your quote: "Lãi suất liên ngân hàng giảm sâu, NHNN tăng lượng tín phiếu phát hành lên 20.000 tỷ trong phiên 30/10"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-293 [quote_not_found] Foreign Sovereign-Bond Flow Dislocation and Panic-Trade Yield Cascade
  url: https://www.pier.or.th/abridged/2016/08/04/
  doi_or_arxiv: -
  your quote: "ขนาดของเงินลงทุนที่สูงสามารถทำให้อัตราผลตอบแทนพันธบัตร (bond yield) เบี่ยงเบนไปจากระดับที่ควรจะเป็นตามปัจจัยพื้นฐานได้อย่างมาก"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-294 [dead] Private-Repo Overnight Benchmark (THOR) vs FX-Implied Swap Rate (THBFIX) Spread
  url: https://www.bot.or.th/th/financial-markets/financial-market-development/reference-interest-rates/thor.html
  doi_or_arxiv: -
  your quote: "THOR เป็นอัตราดอกเบี้ยอ้างอิงตลาดซื้อคืนพันธบัตรภาคเอกชนระยะข้ามคืนระหว่างธนาคาร ซึ่งถูกพัฒนาขึ้นเพื่อใช้ในตลาดการเงินทดแทนอัตราดอกเบี้ย THBFIX ในระยะยาว"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
