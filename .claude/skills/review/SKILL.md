---
description: Review staged or recent changes like a senior developer
---

Review the following changes carefully:

!`git diff --cached --stat && echo "---FULL DIFF---" && git diff --cached`

If nothing is staged, review the working directory changes instead:
!`git diff --stat && echo "---FULL DIFF---" && git diff`

## Review Checklist
For each changed file, evaluate:
1. **Correctness** — Does the logic do what it should?
2. **Edge cases** — What inputs could break this?
3. **Data integrity** — Are DataFrame operations safe (nulls, dtypes, shapes)?
4. **Style** — Type hints, docstrings, naming conventions
5. **Performance** — Unnecessary loops, missing vectorization opportunities

Be specific. Reference line numbers. Suggest fixes only as hints, not full rewrites.
Rate overall: 🟢 Ship it / 🟡 Minor fixes / 🔴 Needs rework
