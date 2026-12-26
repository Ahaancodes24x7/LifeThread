import base64
import os
import tempfile

# must run before the app is imported: isolated DB, dev mode (codes returned), fixed test key
_tmp = tempfile.mkdtemp(prefix="lifethread-test-")
os.environ["LIFETHREAD_DB"] = os.path.join(_tmp, "test.db")
os.environ["LIFETHREAD_CIRCLE_DB"] = os.path.join(_tmp, "circle.db")
os.environ["LIFETHREAD_DEV"] = "1"
os.environ["LIFETHREAD_DATA_KEY"] = base64.b64encode(b"k" * 32).decode()

import pytest  # noqa: E402

from app.db import conn, tx  # noqa: E402


@pytest.fixture(autouse=True)
def reset_limits():
    conn()
    with tx() as c:
        c.execute("DELETE FROM rate_events")
        c.execute("DELETE FROM otps")
    yield
