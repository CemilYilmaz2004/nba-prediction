---
description: Python code style conventions
globs: "**/*.py"
---

# Python Style Rules

- Use type hints on all function signatures and return types
- Google-style docstrings on all public functions
- Use `pathlib.Path` over `os.path`
- Use f-strings over `.format()` or `%`
- Imports: stdlib → third-party → local, separated by blank lines
- Use `logging` module, never bare `print()` in src/ (notebooks are fine)
- Prefer list/dict comprehensions over manual loops when readable
- Max line length: 100 (set in `pyproject.toml`; was 88, raised to match the log-format and plotting call sites actually in the code)
- Use `if __name__ == "__main__":` guard in scripts

