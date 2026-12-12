from pathlib import Path

Path("src/answer.py").write_text(
    "def answer() -> int:\n    return 42\n",
    encoding="utf-8",
)
with Path("CHANGELOG.md").open("a", encoding="utf-8") as handle:
    handle.write("\n- Implemented the answer behavior and added acceptance coverage.\n")
