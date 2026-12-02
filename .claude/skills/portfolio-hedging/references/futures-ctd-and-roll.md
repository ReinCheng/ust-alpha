# Treasury Futures: Conversion Factors, CTD, Futures DV01, and the Roll

For CME contract specifications (face value, minimum tick, tick dollar value, delivery baskets,
and Globex trading sessions), see `.claude/skills/ust-alpha-research/references/instruments.md`
and verify against the current CME Group rulebook before live P&L work.

## 1. Exact CME 6% Notional Conversion Factor (CF)

Each deliverable Treasury security is normalized to a hypothetical 6% semiannual yield via the CME
Conversion Factor (Burghardt & Belton, *The Treasury Bond Basis*, 3rd ed., McGraw-Hill):

$$\text{CF} = a \left[ \frac{c}{2} + c_{\text{pv}} + d \right] - b \quad (\text{rounded to 4 decimal places})$$

where $c$ is the annual coupon (decimal, rounded to the nearest $1/8$ of 1%), $n$ is whole years
from the **first day of the delivery month** to maturity (or call), and $z$ is the remaining whole
months:

- **Quarter-month rounding** (`ZN`/`TY`, `TN`, `TWE`, `ZB`/`US`, `UB`/`WN`): round $z$ down to
  the nearest multiple of 3 ($0, 3, 6, 9$). Set $v = z$ if $z < 7$, else $v = 3$.
- **One-month rounding** (`ZT`/`TU`, `Z3N`/`3Y`, `ZF`/`FV`): keep $z \in \{0, \dots, 11\}$.
  Set $v = z$ if $z < 7$, else $v = z - 6$.

Helper terms (base $1.03 = 1 + 0.06/2$):

$$a = \frac{1}{1.03^{v/6}}, \qquad
b = \frac{c}{2} \cdot \frac{6 - v}{6}, \qquad
c_{\text{pv}} = \begin{cases} 1.03^{-2n} & z < 7 \\ 1.03^{-(2n+1)} & z \ge 7 \end{cases}, \qquad
d = \frac{c}{0.06} (1 - c_{\text{pv}})$$

Sanity identity: any 6% coupon bond with exact whole years to maturity ($z = 0$) has $\text{CF} = 1.0000$.

## 2. Invoice Price, Basis, Carry, and Implied Repo Rate (IRR)

For each deliverable bond (prices per 100 face, ACT/360 money-market financing, $d$ days to
delivery, repo rate $r_{\text{repo}}$, optional interim coupon $C_{\text{int}}$ paid $d_c$ days
before delivery):

- **Invoice price**: $P_{\text{inv}} = F \cdot \text{CF} + AI_{\text{del}}$
- **Gross basis**: $B_{\text{gross}} = P_{\text{clean}} - F \cdot \text{CF}$ (often quoted in 32nds)
- **Carry**:
  $$\text{Carry} = \left(AI_{\text{del}} - AI_{\text{now}} + C_{\text{int}}\left(1 + r_{\text{repo}}\frac{d_c}{360}\right)\right)
  - P_{\text{dirty}} \cdot r_{\text{repo}} \cdot \frac{d}{360}$$
- **Net basis (BNOC)**: $B_{\text{net}} = B_{\text{gross}} - \text{Carry}$. In an arbitrage-free
  market $B_{\text{net}} \ge 0$ and reflects the value of the short's delivery options (quality/switch,
  timing, wild-card, and end-of-month options).
- **Implied Repo Rate (IRR)**:
  $$\text{IRR} = \frac{P_{\text{inv}} + C_{\text{int}} - P_{\text{dirty}}}{P_{\text{dirty}} \cdot \frac{d}{360} - C_{\text{int}} \cdot \frac{d_c}{360}}$$

**CTD identification**: the **Cheapest-to-Deliver (CTD)** bond is the eligible bond with the
**highest IRR** (equivalently the lowest net basis at the market repo rate). Always check both
rankings; a discrepancy usually flags stale prices, wrong accrued interest, or an interim coupon
omission.

## 3. Futures DV01 and Delivery-Option Caveats

Away from CTD switch points, the futures price tracks $P_{\text{CTD}} / \text{CF}_{\text{CTD}}$:

$$\text{DV01}_{\text{fut}} \approx \frac{\text{DV01}_{\text{CTD}}}{\text{CF}_{\text{CTD}}} \times \frac{\text{Contract Face}}{100}$$

Number of futures contracts to hedge a portfolio with net $\text{DV01}_p$:

$$N_{\text{contracts}} = -\frac{\text{DV01}_p}{\text{DV01}_{\text{fut}}}$$

**Critical caveats (Burghardt & Belton; Tuckman & Serrat)**:
1. **CTD switch around the 6% notional coupon**: When market yields are well **below 6%**,
   shortest-duration (lowest-modified-duration) deliverable bonds tend to be CTD; well **above 6%**,
   longest-duration deliverable bonds become CTD. Near 6% yields—or whenever the runner-up bond's
   IRR is within ~25 bp of the CTD—the futures contract acts like a probability-weighted blend of
   the competing bonds.
2. **Negative convexity near switch points**: Because the short owns the option to switch to the
   cheaper bond in either direction, the futures price gains less in rallies and drops faster in
   selloffs near a switch boundary. Using naive $\text{DV01}_{\text{CTD}} / \text{CF}_{\text{CTD}}$
   overstates hedge stability near 6%; stress-test both competing CTDs or use an option-adjusted
   delivery model.
3. **Never hard-code futures DV01**: Recompute daily as yields, accrued interest, and CTD change.

## 4. The Quarterly Futures Roll

Treasury futures follow the March (`H`), June (`M`), September (`U`), and December (`Z`) cycle.
Liquidity migrates from front to deferred contract roughly **5–8 trading sessions before First
Notice Day (FND)** (last business day of the month preceding the delivery month).

**Common mistake — rolling 1-for-1 in contracts**: If the front and back contracts have different
CTDs (e.g., an older note drops out of the delivery basket or a new auction enters), their DV01s
can differ by 3%–10%. Rolling 1-for-1 silently changes portfolio duration!

**Correct DV01-matched roll ratio**:

$$R_{\text{roll}} = \frac{\text{DV01}_{\text{front}}}{\text{DV01}_{\text{back}}}, \qquad
N_{\text{back}} = N_{\text{front}} \cdot R_{\text{roll}}$$

Always track:
- **Calendar spread**: $P_{\text{front}} - P_{\text{back}}$ (driven by carry, financing repo vs
  CTD coupon, and net basis / delivery-option difference between quarters).
- **Residual DV01 drift** after integer contract rounding.
- **No return bridging**: never compute P&L or hedge regressions across an unadjusted contract
  roll jump; splice on calendar-spread-adjusted rolls or compute returns within dated contracts.

Use `scripts/futures_ctd.py` (`cf`, `ctd`, `hedge`, `roll`) for all calculations above.
