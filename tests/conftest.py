from __future__ import annotations

import pytest

from truetrace.config import settings
from truetrace.database import initialize_database
from truetrace.services import seed_demo


@pytest.fixture(autouse=True)
def isolated_data_directory(tmp_path):
    original = settings.data_dir
    object.__setattr__(settings, "data_dir", tmp_path)
    settings.ensure_directories()
    initialize_database()
    seed_demo()
    yield
    object.__setattr__(settings, "data_dir", original)


@pytest.fixture
def demo_case_id():
    return seed_demo()

