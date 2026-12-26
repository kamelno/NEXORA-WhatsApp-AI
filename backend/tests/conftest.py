import os
import tempfile
from pathlib import Path


_test_database = tempfile.TemporaryDirectory(prefix="nexora-tests-")
os.environ.setdefault(
    "DATABASE_URL",
    f"sqlite:///{Path(_test_database.name) / 'nexora.db'}",
)
