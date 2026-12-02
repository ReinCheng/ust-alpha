import importlib.util
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "scan_secrets.py"
spec = importlib.util.spec_from_file_location("scan_secrets", SCRIPT)
assert spec is not None
assert spec.loader is not None
scan_secrets = importlib.util.module_from_spec(spec)
sys.modules["scan_secrets"] = scan_secrets
spec.loader.exec_module(scan_secrets)


def test_flags_keys_and_ignores_clean_text(tmp_path: Path) -> None:
    f = tmp_path / "a.txt"
    key = "db-" + "A1b2C3d4" * 4
    f.write_text(f"ok line\nDATABENTO_API_KEY={key}\napi_key = 'abcdefghijklmnopqrstuv'\n")
    assert scan_secrets.scan(f) == [2, 3]
    g = tmp_path / "b.txt"
    g.write_text("DATABENTO_API_KEY is read from the environment\nkey = os.environ.get('K')\n")
    assert scan_secrets.scan(g) == []


def test_repo_is_clean() -> None:
    files = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout
    hits = [(f, n) for f in files.split() for n in scan_secrets.scan(Path(f))]
    assert hits == []


def test_flags_home_paths_in_text_and_notebooks(tmp_path: Path) -> None:
    home = "/" + "Users/someone/Desktop/x.csv"  # built at runtime so this file stays clean
    md = tmp_path / "a.md"
    md.write_text(f"see file://{home}\nok ~/Desktop/x.csv\n")
    nb = tmp_path / "b.ipynb"
    nb.write_text('{"outputs": ["' + home + '"]}')
    assert scan_secrets.scan(md) == [1]
    assert scan_secrets.scan(nb) == [1]


def test_words_starting_with_sk_are_not_keys() -> None:
    """A URL slug like skill-quant-execution-microstructure is not an API key."""
    slug = "https://skills.sh/q/skill-quant-execution-microstructure/x"
    assert not any(p.search(slug) for p in scan_secrets.PATTERNS)
    fake = "sk-" + "a" * 40  # secret-scan: ignore
    assert any(p.search(fake) for p in scan_secrets.PATTERNS)
