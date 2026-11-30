import json
import re
import shutil

import pytest
from pypdf import PdfReader

from shared import plain_words, sheets
from shared.catalog import DATA, Catalog
from shared.search import past_project_index, solution_index
from shared.config import _load

CATALOG = Catalog()


def test_catalog_has_eight_solutions_and_fifteen_past_projects():
    assert len(CATALOG.solutions) == 8 and len(CATALOG.past_projects) == 15
    with pytest.raises(KeyError):
        CATALOG.get("SOL-99")


@pytest.mark.parametrize("request_text,expected", [
    ("I have a restaurant and want customers to order food from our menu", "SOL-01"),
    ("I sell clothes and want people to buy my products online", "SOL-02"),
    ("Our school needs attendance and exam results that parents can check", "SOL-03"),
    ("Patients should book an appointment with the doctor at our clinic", "SOL-04"),
    ("My salon customers should book a haircut with their stylist", "SOL-05"),
    ("Guests want to book rooms at our guest house for some nights", "SOL-06"),
    ("At my grocery counter I need to print bills and know my stock", "SOL-07"),
    ("Our courier riders carry parcels and we want to track each delivery", "SOL-08"),
])
def test_search_returns_the_right_solution_with_its_id(request_text, expected):
    hits = solution_index(CATALOG).search(request_text)
    assert hits and hits[0].id == expected
    assert CATALOG.get(hits[0].id)


@pytest.mark.parametrize("request_text",
                         _load("../data/catalog/no_match.toml")["requests"])
def test_unrelated_requests_find_nothing(request_text):
    assert solution_index(CATALOG).search(request_text) == []


def test_past_project_search_finds_similar_work():
    hits = past_project_index(CATALOG.past_projects).search("show the live location of our rider on a map")
    assert hits[0].id == "PP-14"


@pytest.mark.parametrize("solution_id", sorted(CATALOG.solutions))
def test_every_sheet_passes_the_plain_words_checks(solution_id):
    assert sheets.check(CATALOG, solution_id) == []


@pytest.mark.parametrize("line", [
    "We connect the backend API to your server.",
    "This sentence goes on and on and on and on and on and on and on and on and on and on.",
    "Organizational administration necessitates comprehensive documentation capabilities.",
    "See www.example.test now.",
])
def test_the_checks_catch_bad_writing(line):
    assert plain_words.problems([line])


def test_sheet_is_built_with_all_five_sections(tmp_path):
    path = sheets.build(CATALOG, "SOL-01", tmp_path)
    pages = PdfReader(path).pages
    text = " ".join(p.extract_text() for p in pages)
    assert len(pages) <= 2 and "PKR 120,000" in text
    assert all(section in text for section in sheets.SECTIONS)
    assert b"/URI" not in path.read_bytes()
    assert path.read_bytes() == sheets.build(CATALOG, "SOL-01", tmp_path / "again").read_bytes()


def test_changed_words_are_refused_until_locked_again(tmp_path):
    shutil.copytree(DATA, tmp_path / "data")
    prices = tmp_path / "data" / "pricing.toml"
    prices.write_text(prices.read_text(encoding="utf-8").replace("120000", "1000"),
                      encoding="utf-8")
    changed = Catalog(tmp_path / "data")
    with pytest.raises(sheets.SheetError, match="locked"):
        sheets.build(changed, "SOL-01", tmp_path / "out")
    sheets.lock_all(changed, tmp_path / "lock.json")
    assert sheets.build(changed, "SOL-01", tmp_path / "out", tmp_path / "lock.json")
    assert len(json.loads((tmp_path / "lock.json").read_text())) == 8


def test_bad_price_data_is_refused(tmp_path):
    shutil.copytree(DATA, tmp_path / "data")
    prices = tmp_path / "data" / "pricing.toml"
    prices.write_text(prices.read_text(encoding="utf-8").replace(
        "risk_buffer_percent = 15", "risk_buffer_percent = 0"), encoding="utf-8")
    with pytest.raises(ValueError):
        Catalog(tmp_path / "data")


def test_the_lock_file_holds_only_fingerprints():
    """The secret scan skips this file, so nothing else may be in it."""
    text = sheets.LOCK_FILE.read_text(encoding="utf-8")
    pairs = json.loads(text, object_pairs_hook=list)
    assert [k for k, _ in pairs] == sorted(CATALOG.solutions)
    assert all(re.fullmatch(r"[0-9a-f]{64}", v) for _, v in pairs)
    assert pairs == [(i, sheets.fingerprint(CATALOG, i)) for i, _ in pairs]
