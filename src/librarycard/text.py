"""Turning text into searchable words and passages, with exact positions kept."""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import pairwise

WORD = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)?")
HEADING = re.compile(r"^#{1,6}\s+(\S.*)$")
TARGET = 700
STOPWORDS = frozenset(
    "a about after all also am an and any are as at be been before being but by can could did do does doing down for "
    "from get had has have having he her hers him his how i if in into is it its just may me might more most must my "
    "no nor not of off on once only or other our out over own per she should so some such than that the their them "
    "then there these they this those through to too under until up us very was we were what when where which while "
    "who whom whose why will with would you your".split()
)


def stem(word: str) -> str:
    """A light English stemmer: enough to match 'invoices' with 'invoice', and easy to reason about."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    for ending in ("ing", "ed"):
        if len(word) > len(ending) + 3 and word.endswith(ending):
            base = word[: -len(ending)]
            if base[-1] == base[-2] and base[-1] not in "lsz":
                return base[:-1]
            return base.removesuffix("e")
    if len(word) > 4 and word.endswith(("sses", "shes", "ches", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    return word.removesuffix("e") if len(word) > 3 else word


def terms(text: str) -> list[str]:
    found = (match.group().lower().replace("\u2019", "'").removesuffix("'s") for match in WORD.finditer(text))
    return [stem(word) for word in found if word not in STOPWORDS]


@dataclass(frozen=True)
class Passage:
    start: int
    end: int
    heading: str


def split(text: str, breaks: list[int]) -> list[Passage]:
    """Cut text into passages at paragraph ends. A passage never crosses a page, and its position is exact."""
    passages: list[Passage] = []
    edges = [0, *breaks, len(text)]
    heading = ""
    for low, high in pairwise(edges):
        start: int | None = None
        end = low
        for block in re.finditer(r"\S(?:.|\n(?!\s*\n))*", text[low:high]):
            first, last = low + block.start(), low + block.start() + len(block.group().rstrip())
            title = HEADING.match(block.group().split("\n", 1)[0])
            if start is not None and (title or last - start > TARGET):
                passages.append(Passage(start, end, heading))
                start = None
            if title:
                heading = title.group(1).rstrip()[:200]
            while last - first > TARGET * 2:  # one very long paragraph
                cut = max(text.rfind(" ", first + TARGET, first + TARGET * 2), first + TARGET)
                passages.append(Passage(first if start is None else start, cut, heading))
                start, first = None, cut + (text[cut] == " ")
            start = first if start is None else start
            end = last
        if start is not None and end > start:
            passages.append(Passage(start, end, heading))
    return [item for item in passages if text[item.start : item.end].strip()]
