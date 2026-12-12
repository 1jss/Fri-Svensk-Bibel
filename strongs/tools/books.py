#!/usr/bin/env python3
"""Book names and reference parsing for the independent Strong's tool.

This module is deliberately self-contained. It does not import the translation
workflow in ``scripts/``. The alias table is a snapshot of the names the editor
uses, so the tool can be run without the rest of the project being importable.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Book:
    number: int
    name: str
    swedish_name: str
    chapters: dict[int, tuple[int, ...]]


# Common Swedish and English short forms. The FSB metadata uses legacy German
# ``bname`` values, so these aliases matter for a usable command line.
COMMON_ALIASES: dict[int, tuple[str, ...]] = {
    1: ("1 mos", "1 mose", "första moseboken", "genesis", "gen"),
    2: ("2 mos", "2 mose", "andra moseboken", "exodus", "ex"),
    3: ("3 mos", "3 mose", "tredje moseboken", "leviticus", "lev"),
    4: ("4 mos", "4 mose", "fjärde moseboken", "numeri", "num"),
    5: ("5 mos", "5 mose", "femte moseboken", "deuteronomium", "deut"),
    6: ("jos", "josua", "josuaboken"),
    7: ("dom", "domarboken", "judges"),
    8: ("rut", "rut bok"),
    9: ("1 sam", "1 samuel", "första samuelsboken"),
    10: ("2 sam", "2 samuel", "andra samuelsboken"),
    11: ("1 kon", "1 konungaboken", "första konungaboken", "1 kings", "1 kgs"),
    12: ("2 kon", "2 konungaboken", "andra konungaboken", "2 kings", "2 kgs"),
    13: ("1 kron", "1 krön", "första krönikeboken", "1 chronicles"),
    14: ("2 kron", "2 krön", "andra krönikeboken", "2 chronicles"),
    15: ("esra", "esraboken"),
    16: ("neh", "nehemja", "nehemjaboken"),
    17: ("est", "ester", "esterboken"),
    18: ("job", "jobb"),
    19: ("ps", "psa", "psalm", "psalmerna", "psaltaren"),
    20: ("ordspr", "ordspråk", "ordspråksboken", "proverbs"),
    21: ("pred", "predikaren", "ecclesiastes"),
    22: ("högl", "höga visan", "song of songs"),
    23: ("esa", "jes", "jesaja", "isaiah", "isa"),
    24: ("jer", "jeremia", "jeremiaboken"),
    25: ("klag", "klagomål", "klagovisorna", "lamentations"),
    26: ("hes", "hesekiel", "ezekiel"),
    27: ("dan", "daniel", "danielsboken"),
    28: ("hos", "hosea"),
    29: ("joel", "joels bok"),
    30: ("amos", "amos bok"),
    31: ("ob", "obadja"),
    32: ("jona", "jonah"),
    33: ("mik", "mika"),
    34: ("nah", "nahum"),
    35: ("hab", "habackuk"),
    36: ("sef", "sefanja"),
    37: ("hagg", "haggai"),
    38: ("sak", "sakarja"),
    39: ("mal", "malaki"),
    40: ("matt", "matteus", "matteusevangeliet", "matthäus", "matthew"),
    41: ("mark", "markus", "markusevangeliet"),
    42: ("luk", "lukas", "lukasevangeliet", "luke"),
    43: ("joh", "johannes", "johannesevangeliet", "john"),
    44: ("apg", "apostlagärningarna", "apostlagärningar", "acts"),
    45: ("rom", "romarbrevet", "romarna", "romerska", "romer"),
    46: ("1 kor", "1kor", "1 korinthierbrevet", "1 korintierbrevet", "första korintierbrevet"),
    47: ("2 kor", "2kor", "2 korinthierbrevet", "2 korintierbrevet", "andra korintierbrevet"),
    48: ("gal", "galaterbrevet", "galaterna"),
    49: ("ef", "efesierbrevet", "efesierna", "epheserbrevet"),
    50: ("fil", "filipperbrevet", "filipperna"),
    51: ("kol", "kolosserbrevet", "kolosserna"),
    52: ("1 tess", "1thess", "1 tessalonikerbrevet", "första tessalonikerbrevet"),
    53: ("2 tess", "2thess", "2 tessalonikerbrevet", "andra tessalonikerbrevet"),
    54: ("1 tim", "1tim", "1 timoteusbrevet", "första timoteusbrevet"),
    55: ("2 tim", "2tim", "2 timoteusbrevet", "andra timoteusbrevet"),
    56: ("tit", "titusbrevet", "brevet till titus"),
    57: ("filem", "filemon", "filemonbrevet", "brevet till filemon", "philemon"),
    58: ("hebr", "hebréerbrevet", "hebreerbrevet", "hebréerna"),
    59: ("jak", "jakobsbrevet", "jakob"),
    60: ("1 pet", "1pet", "första petrusbrevet"),
    61: ("2 pet", "2pet", "andra petrusbrevet"),
    62: ("1 joh", "1joh", "första johannesbrevet"),
    63: ("2 joh", "2joh", "andra johannesbrevet"),
    64: ("3 joh", "3joh", "tredje johannesbrevet"),
    65: ("jud", "judas", "judasbrevet"),
    66: ("upp", "uppenbarelseboken", "uppenbarelsen", "offenbarung", "revelation"),
}


def normalize_name(value: str) -> str:
    """Normalize a book name for lookup (case, accents, punctuation)."""
    value = value.strip().lower()
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = value.replace("ø", "o").replace("æ", "ae").replace("ß", "ss")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def build_aliases(
    books: dict[int, Book],
    osis_to_bnumber: dict[str, int],
) -> dict[str, int]:
    aliases: dict[str, int] = {}
    for number, book in books.items():
        aliases[str(number)] = number
        for raw in (book.name, book.swedish_name):
            alias = normalize_name(raw)
            if alias:
                aliases[alias] = number
    for osis_name, number in osis_to_bnumber.items():
        aliases[normalize_name(osis_name)] = int(number)
    for number, names in COMMON_ALIASES.items():
        for name in names:
            aliases[normalize_name(name)] = number
    return aliases


def short_book_name(number: int) -> str:
    """Return a short, stable label such as ``Matt`` or ``1 Mos``."""
    names = COMMON_ALIASES.get(number)
    if names:
        return names[0].title()
    return str(number)


def resolve_book(aliases: dict[str, int], raw: str) -> int:
    key = normalize_name(raw)
    if key in aliases:
        return aliases[key]
    if key.isdigit() and int(key) in aliases.values():
        return int(key)
    import difflib

    suggestions = difflib.get_close_matches(key, aliases, n=3, cutoff=0.55)
    hint = ""
    if suggestions:
        hint = " Menade du: " + ", ".join(repr(name) for name in suggestions) + "?"
    raise ValueError(f"okänd bibelbok: {raw!r}.{hint}")


_VERSE_REFERENCE = re.compile(r"^(.*\S)\s+(\d+):(\d+)$")
_VERSE_RANGE_REFERENCE = re.compile(
    r"^(.*\S)\s+(\d+):(\d+)\s*[-\u2013]\s*(\d+)$"
)
_CHAPTER_REFERENCE = re.compile(r"^(.*\S)\s+(\d+)$")


def split_verse_reference(value: str) -> tuple[str, int, int]:
    """Split ``Matt 1:1`` or ``1 Johannes 3:5`` into book, chapter, verse."""
    match = _VERSE_REFERENCE.match(value.strip())
    if not match:
        raise ValueError(
            f"kunde inte läsa versreferensen {value!r}; använd t.ex. 'Matt 1:1'"
        )
    return match.group(1).strip(), int(match.group(2)), int(match.group(3))


def is_verse_range(value: str) -> bool:
    """Return True when ``value`` uses the ``Matt 1:9-12`` range syntax."""
    return _VERSE_RANGE_REFERENCE.match(value.strip()) is not None


def split_verse_range(value: str) -> tuple[str, int, int, int]:
    """Split ``Matt 1:9-12`` (or en-dash) into book, chapter, first, last."""
    match = _VERSE_RANGE_REFERENCE.match(value.strip())
    if not match:
        raise ValueError(
            f"kunde inte läsa versintervallet {value!r}; "
            "använd t.ex. 'Matt 1:9-12'"
        )
    return (
        match.group(1).strip(),
        int(match.group(2)),
        int(match.group(3)),
        int(match.group(4)),
    )


def split_chapter_reference(value: str) -> tuple[str, int]:
    """Split ``Matt 1`` or ``1 Johannes 3`` into book and chapter."""
    match = _CHAPTER_REFERENCE.match(value.strip())
    if not match:
        raise ValueError(
            f"kunde inte läsa kapitelreferensen {value!r}; använd t.ex. 'Matt 1'"
        )
    return match.group(1).strip(), int(match.group(2))
