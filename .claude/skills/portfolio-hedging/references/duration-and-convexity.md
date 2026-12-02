# Bond Duration, DV01, Convexity, and Curve/Butterfly Weights

## 1. Bond Pricing Conventions

For a fixed-coupon bond with annual coupon rate $c$ (decimal), payment frequency $f$ (US Treasury
notes/bonds: $f = 2$, semiannual), face value $F$, and remaining time to maturity $T > 0$ (in years):

- Number of remaining coupon payments: $n = \lceil f T \rceil$.
- Fraction of a coupon period until the next coupon: $w = f T - (n - 1) \in (0, 1]$.
- Payment times in periods: $t_k = w + (k - 1)$ for $k = 1, \dots, n$.
- Cash flows: $CF_k = F c / f$ for $k < n$ and $CF_n = F (1 + c / f)$.

Given yield-to-maturity $y$ (annual decimal, compounded $f$ times per year):

$$P_{\text{dirty}}(y) = \sum_{k=1}^{n} \frac{CF_k}{(1 + y / f)^{t_k}}, \qquad
AI = F \cdot \frac{c}{f} \cdot (1 - w), \qquad
P_{\text{clean}} = P_{\text{dirty}} - AI$$

Always compute risk metrics (`DV01`, modified duration, convexity) from the **dirty (full) price**
$P_{\text{dirty}}$, because market P&L accrues on full invoice value.

## 2. Duration, DV01, and Convexity

- **Macaulay duration** (years; Macaulay 1938): cash-flow-weighted average time to receipt:
  $$D_{\text{mac}} = \frac{1}{P_{\text{dirty}}} \sum_{k=1}^{n} \frac{t_k}{f} \cdot \frac{CF_k}{(1 + y/f)^{t_k}}$$
- **Modified duration** (years): negative relative first derivative with respect to yield:
  $$D_{\text{mod}} = -\frac{1}{P_{\text{dirty}}} \frac{d P_{\text{dirty}}}{d y} = \frac{D_{\text{mac}}}{1 + y / f}$$
- **DV01 / PV01** (`dv01_usd`, dollars per 1 bp = $10^{-4}$ yield decline; positive for a long bond):
  $$\text{DV01}_{\text{analytical}} = P_{\text{dirty}} \cdot D_{\text{mod}} \cdot 10^{-4}$$
- **Analytical convexity** ($\text{years}^2$):
  $$C = \frac{1}{P_{\text{dirty}} (1 + y/f)^2} \sum_{k=1}^{n} \frac{t_k (t_k + 1)}{f^2} \cdot \frac{CF_k}{(1 + y/f)^{t_k}}, \qquad
  C_{\$} = P_{\text{dirty}} \cdot C$$
- **Effective (bump-and-revalue) DV01 and convexity** (bump $\Delta y = 1\text{ bp} = 10^{-4}$):
  $$\text{DV01}_{\text{eff}} = \frac{P(y - \Delta y) - P(y + \Delta y)}{2}, \qquad
  C_{\text{eff}} = \frac{P(y - \Delta y) + P(y + \Delta y) - 2 P(y)}{P(y)(\Delta y)^2}$$

Effective measures match analytical derivatives to $O(\Delta y^2)$ for option-free bonds and extend
to callable bonds, MBS, and curve-shocked portfolios where cash flows depend on rates.

## 3. Taylor Expansion and Convexity Slippage

For a parallel yield shock $\Delta y$ (decimal; $\Delta y_{\text{bp}} = 10^4 \Delta y$):

$$\Delta P \approx -\text{DV01} \cdot \Delta y_{\text{bp}} + \frac{1}{2} C_{\$} (\Delta y)^2$$

- Long option-free bonds have **positive convexity** ($C > 0$): duration-only hedges understate
  gains on rallies and overstate losses on selloffs.
- A barbell (e.g., 2y + 30y) has far higher convexity than a DV01-matched 10y bullet because
  convexity scales roughly with $T^2$ while duration scales with $T$. Shorting convexity earns
  carry in calm markets and bleeds rapidly during large rate moves ("convexity bleed").

## 4. Portfolio Aggregation and Immunization

For a portfolio of bonds with signed face values $F_i$ and dirty market values $V_i$:

- Total dirty market value: $V_p = \sum_i V_i$
- Portfolio net DV01: $\text{DV01}_p = \sum_i \text{DV01}_i$ (strictly additive)
- Portfolio dollar convexity: $C_{\$,p} = \sum_i C_{\$,i}$ (strictly additive)
- Market-value-weighted duration and convexity (when $V_p \ne 0$):
  $D_{\text{mod},p} = \sum_i (V_i / V_p) D_{\text{mod},i}$ and $C_p = \sum_i (V_i / V_p) C_i$.
  **Caution**: For long/short or zero-cost books ($V_p \approx 0$), weighted-average duration is
  meaningless; work exclusively in dollar risk (`dv01_usd`, `dollar_convexity_usd`).

**Redington (1952) and Fisher-Weil (1971) immunization**: to immunize a liability stream against
small parallel shifts, match present value ($V_A = V_L$), match dollar duration
($\text{DV01}_A = \text{DV01}_L$), and ensure asset convexity exceeds liability convexity
($C_{\$,A} > C_{\$,L}$). Reitano (1992) showed that excess convexity can still lose money under
non-parallel twists—always check key-rate DV01 (`references/key-rate-and-pca.md`).

## 5. DV01-Neutral Curve and Butterfly Weights

- **2-leg curve trade (steepener / flattener)** with target leg risk $D_{\text{target}}$:
  $$n_{\text{short}} = +\frac{D_{\text{target}}}{\text{DV01}_{\text{short}}}, \qquad
  n_{\text{long}} = -\frac{D_{\text{target}}}{\text{DV01}_{\text{long}}}, \qquad
  \text{Net DV01} = 0$$
- **3-leg butterfly (short wing $s$, belly $b$, long wing $l$)**:
  - **50/50 DV01-neutral fly** (long belly $+D_b$, short wings):
    $x_s = -0.5 D_b$, $x_l = -0.5 D_b$. Net parallel DV01 is zero, **but** empirical PC2 (slope)
    exposure is generally non-zero because short-end yields are more volatile than long-end yields
    (or vice versa across regimes).
  - **PC1 + PC2 neutral (regression-weighted) fly**: given factor loadings $(L_{1,j}, L_{2,j})$ for
    each leg $j \in \{s, b, l\}$, solve the $2 \times 2$ linear system for wing DV01s $(x_s, x_l)$:
    $$L_{1,s} x_s + L_{1,l} x_l = -L_{1,b} D_b, \qquad L_{2,s} x_s + L_{2,l} x_l = -L_{2,b} D_b$$
    This removes directional level and steepening drift so the fly isolates pure curvature.

Use `scripts/bond_risk.py` (`bond`, `portfolio`, `curve`, `butterfly`) for all computations above.
