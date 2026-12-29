"""Shared test configuration.

The suite must run identically on a developer machine and in CI, where no
credentials exist. `src.utils.mongodb_client` calls `load_dotenv()` at import
time, so a local `.env` would otherwise silently supply `MONGODB_URI` and let a
test reach the real Atlas cluster — passing locally and failing in CI, which is
exactly how a leaked DB call stayed hidden until the first CI run.
"""

import pytest


@pytest.fixture(autouse=True)
def _no_database_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove MongoDB credentials from the environment for every test.

    Any test that accidentally reaches a real database now fails loudly with
    "MONGODB_URI environment variable is not set" instead of connecting. Mock
    `get_database` (or whatever calls it) rather than restoring this variable.
    """
    monkeypatch.delenv("MONGODB_URI", raising=False)
