"""TA-SCAN: technical-analysis rules on bars of Treasury futures (L0 batch 7).

Modules: ``bars`` (one-minute to B-minute bars per contract and session), ``indicators`` (causal
textbook indicators), ``signals`` (entry/exit state helpers), ``engine`` (fills, trading window,
quiet windows, costs), ``stats`` (Newey-West, Romano-Wolf, SPA, BH) and the rule families.
The interface for family modules is ``research/signals/L0/claude/ta_scan/INTERFACE.md``.
"""
