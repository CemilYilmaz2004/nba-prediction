---
description: Investigate and fix a bug or issue
argument-hint: [describe the bug or paste the error]
---

Investigate this issue: $ARGUMENTS

## Process
1. **Reproduce** — Can you trigger the error? Show the traceback or unexpected output.
2. **Trace** — Follow the data flow. Where does the value go wrong?
3. **Root cause** — What's the actual bug? (not just the symptom)
4. **Fix** — Implement the minimal fix. Don't refactor unrelated code.
5. **Verify** — Run relevant tests. If no test covers this, write one.
6. **Explain** — Tell me what went wrong and why, so I learn from it.

IMPORTANT: Give me a hint about the root cause before implementing the fix.
Let me try to understand it first.
