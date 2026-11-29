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
