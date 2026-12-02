# <Question and active protected window>

Describe the full fixed rule and its registered decision policy. Keep the plan, protected
mount, registry and results in the custodian's restricted workspace.

```toml
registry_id = "<Canonical custody ID>"
ledger = "<Absolute shared claim directory>"
protected_root = "<Absolute protected mount>"
profile = "<primary or followup>"
rule = "<Full rule including unit, marks, decision cost and eligibility>"
verdict = "<Registered thresholds and ordered kills>"
diagnostics = "<Frozen stress, placebo and other side-only checks>"
outputs = "<Private runner outputs and public aggregate approval route>"

[registration]
path = "<Relative path to Markdown registration>"
sha256 = "<Authorized registration digest>"
original_sha256 = "<Original registration digest>"

[registry]
path = "<Relative path to custody registry>"
sha256 = "<Approved registry digest>"

[snapshot]
path = "<Relative path to the snapshot manifest>"
sha256 = "<Verified snapshot digest>"

[qualification]
path = "<Relative path to eligibility receipt>"
sha256 = "<Approved qualification digest>"

[replay]
path = "<Relative path to blind replay receipt>"
sha256 = "<Approved replay digest>"

[protected_inputs]
"<Relative input name>" = "<Trusted inventory digest>"
```
