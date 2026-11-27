from scripts.secret_scan import scan


def test_planted_key_is_caught(tmp_path):
    # built in two parts so this file does not trip the scanner itself
    fake_key = "AKIA" + "QWERTYUIOPASDFGH"
    (tmp_path / "leak.py").write_text(f'aws_key = "{fake_key}"\n', encoding="utf-8")
    assert scan(["leak.py"], cwd=tmp_path) != 0


def test_clean_file_passes(tmp_path):
    (tmp_path / "ok.py").write_text("total = 1 + 1\n", encoding="utf-8")
    assert scan(["ok.py"], cwd=tmp_path) == 0


def test_empty_scan_is_not_a_pass(tmp_path):
    assert scan([], cwd=tmp_path) != 0
