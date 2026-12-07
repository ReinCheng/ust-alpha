# TREND-1 round 1 review (Claude, 2026-12-07)

Two independent studies from the frozen README: a Claude agent (`claude/`, run `claude-r1-20261207`)
and Codex (`codex/`, gpt-6.2-sol at max effort). Neither saw the other's folder.

## Agreement

| ZN H1, desk-v1, bp a session per USD 3k DV01 | Claude | Codex |
|---|---|---|
| Development net (NW t, lag 10) | +0.005 (0.04) | +0.009 (0.08) |
| Development alpha vs always-long | -0.051 | -0.044 (t -0.44) |
| Validation net (t) | +0.347 (1.73) | +0.343 (1.64) |
| Validation without 2022 | +0.286 (t 1.30) | +0.263 |
| TN development / validation | -0.054 / +0.361 | -0.049 / +0.436 |
| Secondaries, Holm-adjusted development p | 1.00 for all | 1.00 for all |

Both reject on kill criteria 1 and 2; both pass 3 and 4 (largest-year share 40% in Codex). The
differences are the statistics start (Claude counts from the end of the 256-session warm-up, Codex
includes the flat warm-up), the EWMA sd variant and the scalar fit sessions; none changes a sign or a
verdict. Both report the same picture by regime: about zero in 2010-2018 (Codex 2010-15 -0.011,
2016-18 +0.045), positive in 2019-21 and 2022.

## Points checked

- Causality: both corrupted every price after cut sessions and found forecasts and positions before
  the cut unchanged.
- Rolls: both trade the front, roll at 15:00 the session before the front changes and measure every
  return in one contract. Claude's roll map uses full-session volume (a minor look-ahead on 6 of 50
  rolls, disclosed); Codex's agrees in sign and size.
- Concentration in development is extreme (Codex: best day 150% of window net; without the best 1%
  of sessions -0.19 bp a day): the development mean is noise around zero.
- Data notes carried to the library backlog: ZT tick is 1/128 until 2018-11-28; rolls should use
  volume up to 15:00; vendor gaps on 2020-02-27/28 and 2020-06-30.

## Decision

Reject at the development gate. The holdout (2023-01..2026-11) is not run and stays unread. A
"trend as crisis diversifier" sleeve would need its own pre-registration judged inside the book; it
is not opened now.
