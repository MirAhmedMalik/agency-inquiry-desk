"""Free tests: the rough English check (spec: English only; the Input Guard judges language again).
Short telegraphic English must pass; long non-English text must fail."""

from services.front_desk.intake.text import looks_english

E01 = ("Hello, we run Fake Biryani House. We want customers to order food from their phones "
       "for pick-up and delivery, with our menu and photos.")
E02 = "Need food ordering app. Menu, photos, pickup, delivery, kitchen sees orders. Five branches."
ROMAN_SHORT = "mujhe ek app chahiye jis se hamare customers apne phone se khana order kar saken"
ROMAN_LONG = ("mujhe ek app chahiye jis se hamare customers apne phone se khana order kar saken aur "
              "hamari dukaan ka menu bhi dikhaye jahan log aasani se apna order de saken aur hum "
              "unko ghar tak pohancha saken")
URDU_SCRIPT = " ".join(["".join(chr(0x0627 + i) for i in range(5))] * 10)


def test_polite_english_passes():
    assert looks_english(E01)


def test_short_direct_english_passes():
    assert looks_english(E02)


def test_long_roman_urdu_is_stopped():
    assert not looks_english(ROMAN_LONG)


def test_urdu_script_is_stopped():
    assert not looks_english(URDU_SCRIPT)


def test_short_roman_urdu_passes_the_rough_check_by_design():
    # under 25 words the Input Guard (is_english) makes the language decision
    assert looks_english(ROMAN_SHORT)