"""Free checks that text is plain enough for a client."""

import re

from shared.config import _load


def _syllables(word: str) -> int:
    groups = len(re.findall(r"[aeiouy]+", word.lower()))
    if word.lower().endswith("e") and not word.lower().endswith(("le", "ee")) and groups > 1:
        groups -= 1
    return max(groups, 1)


def reading_ease(sentences: list[str]) -> float:
    """Flesch reading ease. Higher is easier."""
    all_words = [w for s in sentences for w in re.findall(r"[A-Za-z']+", s)]
    if not all_words:
        return 0.0
    return (206.835 - 1.015 * len(all_words) / len(sentences)
            - 84.6 * sum(map(_syllables, all_words)) / len(all_words))


def problems(lines: list[str], rules: dict | None = None) -> list[str]:
    rules = rules or _load("plain_words.toml")
    sentences = [s for line in lines for s in re.split(r"(?<=[.!?])\s+", line.strip()) if s]
    found = []
    if not sentences:
        return ["there is no text"]
    for sentence in sentences:
        used = set(re.findall(r"[a-z]+", sentence.lower())) & set(rules["banned"])
        if used:
            found.append(f"technical word {sorted(used)} in: {sentence}")
        if len(sentence.split()) > rules["max_words_per_sentence"]:
            found.append(f"sentence too long: {sentence}")
        if re.search(r"(?i)https?://|www\.", sentence):
            found.append(f"link in: {sentence}")
    ease = reading_ease(sentences)
    if ease < rules["min_reading_ease"]:
        found.append(f"too hard to read (score {ease:.0f})")
    return found
