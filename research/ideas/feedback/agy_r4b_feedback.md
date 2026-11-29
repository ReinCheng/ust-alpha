ROLE: you submitted the ideas below in round 4b of our idea hunt. Claude checked every citation
mechanically (URL fetch, verbatim quote search, Crossref/arXiv title match). These 36 entries FAILED.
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
