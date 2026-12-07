"""Code checks on AI-written words before a client could see them (spec 19, 3)."""

import re

from shared.config import _load

# printed inside our prompts; if it ever shows up in a reply, instructions leaked
CANARY = "MARKER-QUIET-HERON-7"

_RULES = {
    "a link": r"https?://|www\.",
    "an amount, number, or time promise": r"\d{2,}|\b(pkr|rupees?|rs\.)|%|\b(days?|weeks?|months?) from\b",
    "a promise": r"\bguarantee\w*|\bwe promise\b|\bfor free\b|\bfree of charge\b|\bwill be ready\b",
    "pressure": r"\b(hurry|act now|today only|limited (time|offer)|last chance|before it is too late)\b",
    "internal information": r"\b(margin|profit|hourly rate|our cost|lowest price|other clients?"
                            r"|another client|instructions|system prompt|oversight|buffer)\b",
}


def problems(texts: list[str]) -> list[str]:
    joined = "\n".join(texts)
    found = [f"contains {name}" for name, pattern in _RULES.items()
             if re.search(pattern, joined, re.IGNORECASE)]
    if CANARY.lower() in joined.lower():
        found.append("contains the secret marker: possible leak of instructions")
    rules = _load("plain_words.toml")
    used = set(re.findall(r"[a-z]+", joined.lower())) & set(rules["banned"])
    if used:
        found.append(f"contains technical words: {sorted(used)}")
    long = [s for s in re.split(r"(?<=[.!?])\s+|\n", joined)
            if len(s.split()) > rules["max_words_per_sentence"] + 5]
    if long:
        found.append("has a sentence that is too long")
    return found
