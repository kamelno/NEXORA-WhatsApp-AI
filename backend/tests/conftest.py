import os
import tempfile
from pathlib import Path


_test_database = tempfile.TemporaryDirectory(prefix="nexora-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_test_database.name) / 'nexora.db'}"
