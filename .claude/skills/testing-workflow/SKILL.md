---
name: testing-workflow
description: Testing patterns for Python data science projects. Use when writing tests, creating fixtures, or debugging test failures.
---

# Testing Workflow

## Test Structure
- Use `pytest` with `tests/` mirroring `src/` structure
- Name test files `test_<module>.py`
- Name test functions `test_<behavior>_<scenario>`
- Use AAA pattern: Arrange → Act → Assert

## Fixtures & Test Data
- Use `pytest` fixtures for reusable test data
- Create small, representative DataFrames (5-10 rows max)
- Use `conftest.py` for shared fixtures
- Never hit real APIs in tests — use `unittest.mock.patch`
- Never connect to real MongoDB in tests — mock `pymongo.collection`

## What to Test
- Data transformation functions: input shape → output shape
- Feature engineering: known input → expected output
- Edge cases: empty DataFrame, all-NaN columns, single row
- Model pipeline: fit + predict doesn't crash (smoke test)

## Running Tests
```bash
python -m pytest tests/ -v              # all tests
python -m pytest tests/test_features.py  # specific file
python -m pytest -k "test_name"          # specific test
python -m pytest --tb=short              # shorter tracebacks
```

## After Writing Tests
Always run the full suite and report results before moving on.
