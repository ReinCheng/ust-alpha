"""One-shot splice of the replacement main into study.py. Deleted after use."""

from pathlib import Path

study = Path(__file__).with_name("study.py")
text = study.read_text(encoding="utf-8")
start = text.index("def main() -> None:")
end = text.index("\ndef window_has_template")
new = Path(__file__).with_name("_new_main.py").read_text(encoding="utf-8")
if not new.endswith("\n"):
    new += "\n"
study.write_text(text[:start] + new + text[end + 1 :], encoding="utf-8")
print("spliced", start, end)
