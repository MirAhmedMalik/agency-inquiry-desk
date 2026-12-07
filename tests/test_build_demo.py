"""The demo page builds from saved results only and shows no secret."""

from scripts import build_demo


def test_demo_page_builds_from_saved_results(tmp_path):
    out = tmp_path / "journey.html"
    build_demo.main(["--out", str(out), "--tests", "1"])
    page = out.read_text(encoding="utf-8")
    assert "__DATA__" not in page and "Chai Corner" in page
    assert page.count("</script>") == 2


def test_demo_page_holds_no_key(tmp_path):
    out = tmp_path / "journey.html"
    build_demo.main(["--out", str(out)])
    page = out.read_text(encoding="utf-8")
    env = build_demo.ROOT / ".env"
    lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    for line in lines:
        name, _, value = line.partition("=")
        if "KEY" in name.upper() and len(value.strip()) > 8:
            assert value.strip() not in page