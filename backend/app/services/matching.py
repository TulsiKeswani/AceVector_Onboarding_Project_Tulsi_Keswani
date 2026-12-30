"""Finds the role or department a sheet means, and says when it is only a guess.

A wrong role gives someone the wrong 90-day plan, so a weak match is left for HR to choose.
"""

import re
import unicodedata
from collections.abc import Sequence
from difflib import SequenceMatcher
from typing import Literal

Match = Literal["exact", "guess", "none"]

ALIKE, CLEARLY_BEST, SHORT_WORD = 0.8, 0.05, 3
_SAME = {"sr": "senior", "jr": "junior"}
_NUMERALS = {"i": "1", "ii": "2", "iii": "3", "iv": "4"}
# These change who the job is for, so they must be the same on both sides.
_LEVELS = {
    "senior",
    "junior",
    "lead",
    "principal",
    "staff",
    "head",
    "chief",
    "director",
    "manager",
    "associate",
    "intern",
    "trainee",
}


def _words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKC", text).casefold()
    words = [_SAME.get(w, w) for w in re.findall(r"[^\W\d_]+[+#]*|\d+", plain)]
    if len(words) > 1:
        words[-1] = _NUMERALS.get(words[-1], words[-1])
    return words


def _initials(words: list[str]) -> str:
    letters = [w for w in words if not w.isdigit()]
    return "".join(w if w.isdigit() else w[0] for w in words) if len(letters) > 1 else ""


def _alike(ours: str, theirs: str) -> float:
    return SequenceMatcher(None, ours, theirs, autojunk=False).ratio()


def _score(wanted: list[str], known: list[str]) -> float:
    ours, theirs = "".join(wanted), "".join(known)
    if [w for w in wanted if w.isdigit()] != [w for w in known if w.isdigit()]:
        return 0  # "SDE 1" is never "SDE 2".
    if ours in (_initials(known), theirs) or theirs == _initials(wanted):
        return 1
    if _LEVELS & set(wanted) != _LEVELS & set(known):
        return 0
    # In a short word one letter changes the meaning, as in "HR" and "PR".
    for one, other in ((wanted, known), (known, wanted)):
        for word in one:
            if len(word) <= SHORT_WORD and all(_alike(word, o) < 0.6 for o in other):
                return 0
    return _alike(ours, theirs)


def best_match(
    wanted: str, known: Sequence[str], *, shortened: bool = False
) -> tuple[int | None, Match]:
    """The position of the best match. `shortened` also accepts "Tech" for "Technology"."""
    words = _words(wanted)
    if not words:
        return None, "none"
    joined, names = "".join(words), [_words(name) for name in known]
    same = [n for n, name in enumerate(names) if "".join(name) == joined]
    if len(same) == 1:
        return same[0], "exact"
    if shortened and len(joined) >= SHORT_WORD:
        starts = [n for n, name in enumerate(names) if "".join(name).startswith(joined)]
        if len(starts) == 1:
            return starts[0], "guess"
    ranked = sorted(((_score(words, name), n) for n, name in enumerate(names)), reverse=True)
    if not ranked or ranked[0][0] < ALIKE:
        return None, "none"
    if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < CLEARLY_BEST:
        return None, "none"  # Two are about as close, so neither is safe.
    return ranked[0][1], "guess"
