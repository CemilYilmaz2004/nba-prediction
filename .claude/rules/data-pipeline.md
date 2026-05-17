---
description: Data pipeline and ML conventions
globs: "src/data/**/*.py,src/features/**/*.py,src/models/**/*.py"
---

# Data & ML Pipeline Rules

- Always validate DataFrame shape after merge/join/filter operations
- Log row counts before and after transformations
- Handle NaN explicitly — never assume clean data
- Use sklearn Pipelines for preprocessing chains
- Seed all random operations: `random_state=42`
- Save trained models with joblib, not pickle
- Feature engineering functions must be pure (no side effects)
- Rate-limit all nba_api calls (min 0.6s between requests)
- Store intermediate results in data/processed/ for debugging
- MongoDB operations must use try/except with pymongo.errors
