from shared import output_checks


def test_bullets_without_full_stops_are_not_one_long_sentence():
    lines = ["What we understood", "- An online shop", "- To run a full online shop with card payments",
             "What we already have for you", "- Online shop", "- Show products with photos and prices."]
    assert "has a sentence that is too long" not in output_checks.problems(lines)


def test_a_really_long_line_is_still_refused():
    assert "has a sentence that is too long" in output_checks.problems(["- " + "word " * 30])