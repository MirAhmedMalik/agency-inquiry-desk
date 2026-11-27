"""Search over the catalog and past projects, by shared words (BM25).

It returns IDs, so every result can be proved. It matches words, not meaning:
see REPORT_NOTES. An embedding model can replace _scores later.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass

from shared.catalog import Catalog

_STOP = set("a an and are as at be but by can do for from get have i in into is it like me my "
            "need needs of on or our please so system software tool that the their them they "
            "this to us want we who will with would you your app build make where see use using "
            "new time day people each one".split())


def words(text: str) -> list[str]:
    found = []
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in _STOP or len(word) < 3:
            continue
        for ending in ("ing", "es", "s"):  # a light way to match word forms
            if word.endswith(ending) and len(word) - len(ending) >= 3:
                word = word[:-len(ending)]
                break
        found.append(word)
    return found


@dataclass(frozen=True)
class Hit:
    id: str
    score: float
    shared_words: int


class Index:
    def __init__(self, documents: dict[str, str]):
        self.documents = {k: Counter(words(v)) for k, v in documents.items()}
        self.average = sum(sum(d.values()) for d in self.documents.values()) / len(documents)
        self.frequency = Counter(w for d in self.documents.values() for w in d)

    def search(self, query: str, limit: int = 3, min_shared: int = 2) -> list[Hit]:
        """Best first. Fewer than min_shared common words is not a match."""
        asked, total = set(words(query)), len(self.documents)
        hits = []
        for key, document in self.documents.items():
            shared = asked & document.keys()
            if len(shared) < min_shared:
                continue
            length = sum(document.values())
            score = sum(
                math.log(1 + (total - self.frequency[w] + 0.5) / (self.frequency[w] + 0.5))
                * document[w] * 2.5 / (document[w] + 1.5 * (0.25 + 0.75 * length / self.average))
                for w in shared)
            hits.append(Hit(key, score, len(shared)))
        return sorted(hits, key=lambda h: (-h.score, h.id))[:limit]


def solution_index(catalog: Catalog) -> Index:
    # "needs new work" is left out: those words describe what a solution cannot do
    return Index({s.id: " ".join([s.name, s.name, s.description, *s.can_do, s.search_words])
                  for s in catalog.solutions.values()})


def past_project_index(catalog: Catalog) -> Index:
    return Index({p.id: p.work for p in catalog.past_projects})
