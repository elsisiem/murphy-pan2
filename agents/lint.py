"""Cause-only lint: a FastPAN2 prompt must end at contact and never state the outcome."""
from __future__ import annotations

import re

# SCOPE §5 outcome words, with their inflections, plus a few outcome phrasings.
OUTCOME_WORDS = [
    "fall", "falls", "falling", "fell", "fallen",
    "spill", "spills", "spilling", "spilled", "spilt",
    "tip", "tips", "tipping", "tipped",
    "topple", "topples", "toppling", "toppled",
    "collapse", "collapses", "collapsing", "collapsed",
    "break", "breaks", "breaking", "broke", "broken",
    "shatter", "shatters", "shattering", "shattered",
    "crash", "crashes", "crashing", "crashed",
    "drop", "drops", "dropping", "dropped",
    "land", "lands", "landing", "landed",
    "tumble", "tumbles", "tumbling", "tumbled",
    "safely", "stays", "stay", "remains",
    "nothing happens", "knocks over", "knocked over", "knock over", "overturns",
]
CAMERA = "The camera stays where it is."
_pat = re.compile(r"\b(" + "|".join(re.escape(w) for w in sorted(OUTCOME_WORDS, key=len, reverse=True)) + r")\b", re.I)


def strip_camera(prompt: str) -> str:
    return re.sub(r"\s*the camera stays where it is\.?", " ", prompt or "", flags=re.I).strip()


def cause_only(prompt: str) -> tuple[bool, list]:
    """(ok, bad_words). The camera sentence is exempt."""
    bad = sorted({m.group(1).lower() for m in _pat.finditer(strip_camera(prompt))})
    return (not bad, bad)


def words(prompt: str) -> int:
    return len((prompt or "").split())


def with_camera(prompt: str) -> str:
    p = strip_camera(prompt).rstrip()
    if p and p[-1] not in ".!?":
        p += "."
    return f"{p} {CAMERA}"
