from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.answer import answer

source = Path("src/answer.py").read_text(encoding="utf-8")
assert "return 42" in source, "review rejected: expected implementation is absent"
assert answer() == 42, "review rejected: runtime behavior is incorrect"
assert Path("CHANGELOG.md").is_file(), "review rejected: changelog missing"
print("ACCEPT: implementation, runtime behavior and changelog verified")
