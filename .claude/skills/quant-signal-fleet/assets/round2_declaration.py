"""Literal Round-2 input for the protocol checker."""

SIGNAL_ID = "synthetic"
RESEARCHER = "lane-a"
FAMILY_ID = "synthetic-family"
SELECTION_RULE = {
    "window": "development",
    "direction": "max",
    "metric": "net_t",
    "tie_break": "variant_id_asc",
}
DECLARED_VARIANTS = (
    {"id": "a", "reason": "Parent specification", "spec": {"clock": "parent"}},
    {"id": "b", "reason": "One timing perturbation", "spec": {"clock": "later"}},
)
