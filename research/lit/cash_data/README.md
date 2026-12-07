# Cash Treasury, repo and basis data map (2026-12-07)

Grok (grok-4.7, xhigh) read vendor and official pages on 2026-12-07 for the data a cash RV, basis,
swap-spread or repo sleeve would need. No account, trial, terms gate or purchase. Cards:
[grok/cards.md](grok/cards.md); every URL opened: [grok/sources.md](grok/sources.md). Checked by
Claude for leaks and unsupported claims before intake.

What it says, in short:

- **Free now:** FINRA TRACE Treasury aggregates (weekly from 2019, daily from 2023), the TRACE
  on-the-run end-of-day trade file (from 2024-03-25, personal non-commercial use), H.15 yields,
  SOFR and TGCR (2018), the OFR cleared and tri-party repo monitor (2020), the current CME
  conversion-factor file, auction results (Fiscal Data, TreasuryDirect), Freddie Mac weekly
  mortgage rates.
- **Paid, price on quote:** BrokerTec tick history through CME DataMine (top of book and five-level
  depth from 2014-12-01, full order book from 2000 for 2y/5y/10y/30y), ICE swap-rate history, CME
  SOFR zero curves after May 2018. FINRA historic uncapped Treasury trades: USD 2,000 a year plus
  USD 2,000 set-up (from 2019, six-month delay). CME Term SOFR: USD 25 a month.
- **Not found anywhere public:** a CUSIP-level specials (repo) tape, CTD and implied-repo history,
  when-issued prices, a daily MBS duration series, delivery-notice history.

Consequence for the book: a cash-futures basis or cash RV sleeve needs either BrokerTec history
(quote from CME DataMine) or the desk's own cash marks; a repo-specials sleeve has no public data.
Purchases are the owner's decision.
