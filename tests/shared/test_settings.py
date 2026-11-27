import pytest

from shared.settings import load_settings


def test_works_with_no_env_file_and_no_keys(tmp_path):
    settings = load_settings(tmp_path / "missing", environ={})
    assert (settings.app_env, settings.llm_mode) == ("dev", "replay")


def test_environment_variable_wins_over_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("# note\nAPP_ENV=demo\n", encoding="utf-8")
    assert load_settings(env_file, environ={}).app_env == "demo"
    assert load_settings(env_file, environ={"APP_ENV": "test"}).app_env == "test"


def test_unknown_environment_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        load_settings(tmp_path / "missing", environ={"APP_ENV": "production"})
