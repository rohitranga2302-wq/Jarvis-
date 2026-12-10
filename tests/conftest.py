import sys
import os
import tempfile
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory.store import set_db_path


@pytest.fixture
def temp_db():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    set_db_path(db_path)

    from memory.store import initialise

    initialise()

    yield

    set_db_path(None)
    if os.path.exists(db_path):
        os.unlink(db_path)
