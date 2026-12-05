import importlib.util

import pytest

from demsausage import settings


def load_settings() -> object:
    """Run settings.py again as a fresh module, so it reads the current environment."""
    spec = importlib.util.spec_from_file_location("settings_copy", settings.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("env_value", "expected"), [(None, "prefer"), ("require", "require")]
)
def test_db_sslmode_reaches_connection_options(monkeypatch, env_value, expected):
    if env_value is None:
        monkeypatch.delenv("DB_SSLMODE", raising=False)
    else:
        monkeypatch.setenv("DB_SSLMODE", env_value)

    assert load_settings().DATABASES["default"]["OPTIONS"]["sslmode"] == expected
