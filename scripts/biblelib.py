#!/usr/bin/env python3
"""Shared helpers for chapter reading and translation status tracking.

The canonical Swedish text is ``data/bibles/FSB.xml``. The Greek text is the
generated verse-level Nestle 1904 file. Translation status is stored per
chapter in ``data/translation/status.json``.

Nothing in this module modifies the biblical text.
"""

from __future__ import annotations

import csv
import difflib
import hashlib
import io
import json
import os
import re
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
FSB_PATH = ROOT / "data" / "bibles" / "FSB.xml"
GREEK_VERSES_PATH = ROOT / "data" / "greek" / "nestle1904-verses.tsv"
GREEK_MORPH_PATH = ROOT / "data" / "greek" / "nestle1904-morph.tsv"
BOOK_MAP_PATH = ROOT / "data" / "greek" / "osis_to_fsb.json"
HEBREW_VERSES_PATH = ROOT / "data" / "hebrew" / "uxlc-verses.tsv"
HEBREW_WORDS_PATH = ROOT / "data" / "hebrew" / "uxlc-words.tsv"
HEBREW_STRONGS_PATH = ROOT / "data" / "hebrew" / "strongs.tsv"
HEBREW_BOOK_MAP_PATH = ROOT / "data" / "hebrew" / "osis_to_fsb.json"
HEBREW_MAPPING_PATH = ROOT / "data" / "hebrew" / "uxlc_to_fsb.tsv"
HEBREW_MAPPING_COLUMNS = (
    "book",
    "fsb_chapter",
    "fsb_verse",
    "uxlc_chapter",
    "uxlc_verse",
    "relation",
    "note",
)
GREEK_MAPPING_PATH = ROOT / "data" / "greek" / "nestle_to_fsb.tsv"
GREEK_MAPPING_COLUMNS = (
    "book",
    "fsb_chapter",
    "fsb_verse",
    "greek_chapter",
    "greek_verse",
    "relation",
    "note",
)
STATUS_PATH = Path(
    os.environ.get("FSB_STATUS_FILE", ROOT / "data" / "translation" / "status.json")
)
NOTES_PATH = Path(
    os.environ.get("FSB_NOTES_FILE", ROOT / "data" / "translation" / "notes.tsv")
)
GLOSSARY_NT_PATH = Path(
    os.environ.get(
        "FSB_GLOSSARY_NT_FILE",
        os.environ.get(
            "FSB_GLOSSARY_FILE", ROOT / "data" / "translation" / "glossary-nt.tsv"
        ),
    )
)
GLOSSARY_OT_PATH = Path(
    os.environ.get(
        "FSB_GLOSSARY_OT_FILE", ROOT / "data" / "translation" / "glossary-ot.tsv"
    )
)
# Backwards-compatible alias. New code should choose the glossary by testament
# with ``glossary_path_for`` instead.
GLOSSARY_PATH = GLOSSARY_NT_PATH

OT_FIRST = 1
OT_LAST = 39
NT_FIRST = 40
NT_LAST = 66
STATUSES = ("not_started", "in_progress", "self_checked")
STATUS_LABELS = {
    "not_started": "ej påbörjad",
    "in_progress": "pågår",
    "self_checked": "självkontrollerad",
    "stale": "ändrad sedan självkontrollen",
}

NOTE_COLUMNS = (
    "id",
    "book",
    "chapter",
    "verse",
    "type",
    "anchor",
    "text",
    "source",
    "reading",
    "status",
)
NOTE_TYPES = (
    "variant",
    "measure",
    "coin",
    "wordplay",
    "culture",
    "omitted",
    "comment",
    "other",
)
NOTE_STATUSES = ("proposed", "approved", "deprecated")

# Common Swedish and English short forms. The FSB metadata uses legacy German
# ``bname`` values, so these aliases matter for a usable CLI.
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
    41: ("mark", "markus", "markusevangeliet", "mark"),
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


@dataclass
class Book:
    number: int
    name: str
    swedish_name: str
    chapters: dict[int, tuple[tuple[int, str], ...]]


@dataclass
class Dataset:
    books: dict[int, Book]
    greek: dict[tuple[int, int], dict[int, str]]
    hebrew: dict[tuple[int, int], dict[int, str]]
    osis_to_bnumber: dict[str, int]
    aliases: dict[str, int]
    hebrew_mapping: HebrewVerseMapping
    hebrew_mapping_status: dict[str, str]
    greek_mapping: GreekVerseMapping
    greek_mapping_status: dict[str, str]


# A verse key is ``(FSB book number, chapter, verse)``. Both the FSB and UXLC
# sides use the FSB book numbers 1–39, so the book number is shared.
VerseKey = tuple[int, int, int]

RELATION_ONE_TO_ONE = "one_to_one"
RELATION_ONE_FSB_TO_MANY_UXLC = "one_fsb_to_many_uxlc"
RELATION_MANY_FSB_TO_ONE_UXLC = "many_fsb_to_one_uxlc"
RELATION_MANY_TO_MANY = "many_to_many"
RELATION_FSB_ONLY = "fsb_only"
RELATION_UXLC_ONLY = "uxlc_only"
RELATION_ONE_FSB_TO_MANY_GREEK = "one_fsb_to_many_greek"
RELATION_MANY_FSB_TO_ONE_GREEK = "many_fsb_to_one_greek"
RELATION_GREEK_ONLY = "greek_only"


@dataclass(frozen=True)
class VerseMappingRow:
    """One FSB/UXLC verse pair in the canonical versification mapping."""

    fsb: VerseKey | None
    uxlc: VerseKey | None
    relation: str
    note: str = ""


@dataclass(frozen=True)
class _AlignmentGroup:
    """Explicit pairs for a place where the verse counts genuinely differ."""

    pairs: tuple[tuple[VerseKey, VerseKey | None], ...]
    note: str = ""


@dataclass
class HebrewVerseMapping:
    rows: tuple[VerseMappingRow, ...]
    fsb_to_uxlc: dict[VerseKey, tuple[VerseKey, ...]]
    uxlc_to_fsb: dict[VerseKey, tuple[VerseKey, ...]]

    def uxlc_verses_for_fsb(self, key: VerseKey) -> tuple[VerseKey, ...]:
        """Return the UXLC verses for one FSB verse, or an empty tuple."""
        return self.fsb_to_uxlc.get(key, ())

    def fsb_verses_for_uxlc(self, key: VerseKey) -> tuple[VerseKey, ...]:
        """Return the FSB verses for one UXLC verse, or an empty tuple."""
        return self.uxlc_to_fsb.get(key, ())

    def hebrew_for_fsb_verse(self, dataset: "Dataset", key: VerseKey) -> str | None:
        """Return the Hebrew text for one FSB verse.

        ``None`` means that the verse is missing from the mapping. An empty
        string means that the mapping explicitly has no UXLC source (for
        example an empty FSB verse kept by the Swedish versification).
        """
        if key not in self.fsb_to_uxlc:
            return None
        texts: list[str] = []
        for uxlc_key in self.fsb_to_uxlc[key]:
            text = dataset.hebrew.get((uxlc_key[0], uxlc_key[1]), {}).get(
                uxlc_key[2]
            )
            if text is None:
                return None
            texts.append(text)
        return " ".join(text for text in texts if text).strip()

    def hebrew_for_fsb_chapter(
        self,
        dataset: "Dataset",
        book_number: int,
        chapter: int,
        fsb_verses: Iterable[int] | None = None,
    ) -> dict[int, str | None]:
        """Return Hebrew text keyed by FSB verse number for one FSB chapter."""
        if fsb_verses is None:
            fsb_verses = [
                verse
                for verse, _text in dataset.books[book_number].chapters.get(
                    chapter, ()
                )
            ]
        return {
            verse: self.hebrew_for_fsb_verse(
                dataset, (book_number, chapter, verse)
            )
            for verse in fsb_verses
        }


@dataclass(frozen=True)
class GreekMappingRow:
    """One FSB/Nestle 1904 verse pair in the canonical versification mapping."""

    fsb: VerseKey | None
    greek: VerseKey | None
    relation: str
    note: str = ""


@dataclass
class GreekVerseMapping:
    rows: tuple[GreekMappingRow, ...]
    fsb_to_greek: dict[VerseKey, tuple[VerseKey, ...]]
    greek_to_fsb: dict[VerseKey, tuple[VerseKey, ...]]

    def greek_verses_for_fsb(self, key: VerseKey) -> tuple[VerseKey, ...]:
        """Return the Nestle verses for one FSB verse, or an empty tuple."""
        return self.fsb_to_greek.get(key, ())

    def fsb_verses_for_greek(self, key: VerseKey) -> tuple[VerseKey, ...]:
        """Return the FSB verses for one Nestle verse, or an empty tuple."""
        return self.greek_to_fsb.get(key, ())

    def greek_for_fsb_verse(self, dataset: "Dataset", key: VerseKey) -> str | None:
        """Return the Greek text for one FSB verse.

        ``None`` means that the verse is missing from the mapping. An empty
        string means that the mapping explicitly has no Nestle source.
        """
        if key not in self.fsb_to_greek:
            return None
        texts: list[str] = []
        for greek_key in self.fsb_to_greek[key]:
            text = dataset.greek.get((greek_key[0], greek_key[1]), {}).get(
                greek_key[2]
            )
            if text is None:
                return None
            texts.append(text)
        return " ".join(text for text in texts if text).strip()

    def greek_for_fsb_chapter(
        self,
        dataset: "Dataset",
        book_number: int,
        chapter: int,
        fsb_verses: Iterable[int] | None = None,
    ) -> dict[int, str | None]:
        """Return Greek text keyed by FSB verse number for one FSB chapter."""
        if fsb_verses is None:
            fsb_verses = [
                verse
                for verse, _text in dataset.books[book_number].chapters.get(
                    chapter, ()
                )
            ]
        return {
            verse: self.greek_for_fsb_verse(
                dataset, (book_number, chapter, verse)
            )
            for verse in fsb_verses
        }


# These four books have verse boundaries that differ from UXLC even though the
# Swedish numbering follows SFB15. Other differences are ordinary chapter
# shifts and are handled by the ordered verse sequence in each book.
HEBREW_VERSE_ALIGNMENT_GROUPS: dict[int, tuple[_AlignmentGroup, ...]] = {
    4: (
        _AlignmentGroup(
            pairs=(
                ((4, 26, 1), (4, 25, 19)),
                ((4, 26, 1), (4, 26, 1)),
            ),
            note=(
                "UXLC 4 Mos 25:19 (”efter hemsökelsen”) ingår i FSB 26:1."
            ),
        ),
    ),
    13: (
        _AlignmentGroup(
            pairs=(
                ((13, 12, 4), (13, 12, 4)),
                ((13, 12, 4), (13, 12, 5)),
            ),
            note="UXLC 1 Krön 12:5 ingår i FSB 12:4.",
        ),
    ),
    16: (
        _AlignmentGroup(
            pairs=(((16, 7, 68), None),),
            note=(
                "FSB 7:68 saknar motsvarighet i UXLC och återges enligt "
                "bredare handskriftstradition (jfr Esra 2:66)."
            ),
        ),
        _AlignmentGroup(
            pairs=(
                ((16, 7, 73), (16, 7, 72)),
                ((16, 8, 1), (16, 7, 72)),
                ((16, 8, 1), (16, 8, 1)),
            ),
            note=(
                "UXLC Neh 7:72 delas mellan FSB 7:73 och 8:1; FSB 8:1 "
                "inleds med resten av 7:72."
            ),
        ),
    ),
    23: (
        _AlignmentGroup(
            pairs=(
                ((23, 63, 19), (23, 63, 19)),
                ((23, 64, 1), (23, 63, 19)),
            ),
            note="UXLC Jes 63:19 delas mellan FSB 63:19 och 64:1.",
        ),
    ),
}


def _relation_for(
    fsb_key: VerseKey | None,
    uxlc_key: VerseKey | None,
    fsb_counts: Counter,
    uxlc_counts: Counter,
) -> str:
    if fsb_key is None:
        return RELATION_UXLC_ONLY
    if uxlc_key is None:
        return RELATION_FSB_ONLY
    fsb_count = fsb_counts[fsb_key]
    uxlc_count = uxlc_counts[uxlc_key]
    if fsb_count > 1 and uxlc_count > 1:
        return RELATION_MANY_TO_MANY
    if uxlc_count > 1:
        return RELATION_MANY_FSB_TO_ONE_UXLC
    if fsb_count > 1:
        return RELATION_ONE_FSB_TO_MANY_UXLC
    return RELATION_ONE_TO_ONE


def _build_mapping_indexes(
    rows: Iterable[VerseMappingRow],
) -> tuple[dict[VerseKey, tuple[VerseKey, ...]], dict[VerseKey, tuple[VerseKey, ...]]]:
    fsb_to_uxlc: dict[VerseKey, list[VerseKey]] = {}
    uxlc_to_fsb: dict[VerseKey, list[VerseKey]] = {}
    for row in rows:
        if row.fsb is not None:
            fsb_to_uxlc.setdefault(row.fsb, [])
            if row.uxlc is not None:
                fsb_to_uxlc[row.fsb].append(row.uxlc)
        if row.uxlc is not None:
            uxlc_to_fsb.setdefault(row.uxlc, [])
            if row.fsb is not None:
                uxlc_to_fsb[row.uxlc].append(row.fsb)
    return (
        {
            key: tuple(sorted(values))
            for key, values in fsb_to_uxlc.items()
        },
        {
            key: tuple(sorted(values))
            for key, values in uxlc_to_fsb.items()
        },
    )


def _align_book(
    book_number: int,
    fsb_keys: list[VerseKey],
    uxlc_keys: list[VerseKey],
    groups: tuple[_AlignmentGroup, ...],
) -> list[tuple[VerseKey | None, VerseKey | None, str]]:
    """Align one book by ordered verse sequence plus explicit local groups."""
    fsb_positions = {key: index for index, key in enumerate(fsb_keys)}
    uxlc_positions = {key: index for index, key in enumerate(uxlc_keys)}
    rows: list[tuple[VerseKey | None, VerseKey | None, str]] = []
    fsb_index = 0
    uxlc_index = 0

    for group in groups:
        group_fsb = [fsb for fsb, _uxlc in group.pairs]
        group_uxlc = [
            uxlc for _fsb, uxlc in group.pairs if uxlc is not None
        ]
        missing_fsb = [key for key in group_fsb if key not in fsb_positions]
        missing_uxlc = [key for key in group_uxlc if key not in uxlc_positions]
        if missing_fsb or missing_uxlc:
            missing = missing_fsb + missing_uxlc
            raise ValueError(
                f"mappningen kan inte byggas för bok {book_number}: "
                f"saknar versnycklarna "
                + ", ".join(f"{key[1]}:{key[2]}" for key in missing)
            )

        first_fsb = fsb_positions[min(group_fsb)]
        last_fsb = fsb_positions[max(group_fsb)]
        if first_fsb < fsb_index:
            raise ValueError(
                f"mappningen kan inte byggas för bok {book_number}: "
                "verserna kommer i fel ordning"
            )

        if group_uxlc:
            first_uxlc = uxlc_positions[min(group_uxlc)]
            last_uxlc = uxlc_positions[max(group_uxlc)]
            if first_uxlc < uxlc_index:
                raise ValueError(
                    f"mappningen kan inte byggas för bok {book_number}: "
                    "de hebreiska verserna kommer i fel ordning"
                )
            prefix = first_fsb - fsb_index
            if first_uxlc - uxlc_index != prefix:
                raise ValueError(
                    f"mappningen kan inte byggas för bok {book_number}: "
                    "versräkningen kan inte justeras utan en explicit regel"
                )
            for offset in range(prefix):
                rows.append(
                    (fsb_keys[fsb_index + offset], uxlc_keys[uxlc_index + offset], "")
                )
            uxlc_index = last_uxlc + 1
        else:
            prefix = first_fsb - fsb_index
            if uxlc_index + prefix > len(uxlc_keys):
                raise ValueError(
                    f"mappningen kan inte byggas för bok {book_number}: "
                    "inte tillräckligt många hebreiska verser"
                )
            for offset in range(prefix):
                rows.append(
                    (fsb_keys[fsb_index + offset], uxlc_keys[uxlc_index + offset], "")
                )
            uxlc_index += prefix

        for fsb_key, uxlc_key in group.pairs:
            rows.append((fsb_key, uxlc_key, group.note))
        fsb_index = last_fsb + 1

    remaining_fsb = len(fsb_keys) - fsb_index
    remaining_uxlc = len(uxlc_keys) - uxlc_index
    if remaining_fsb != remaining_uxlc:
        raise ValueError(
            f"mappningen kan inte byggas för bok {book_number}: "
            f"{remaining_fsb} svenska verser återstår men "
            f"{remaining_uxlc} hebreiska"
        )
    for offset in range(remaining_fsb):
        rows.append(
            (fsb_keys[fsb_index + offset], uxlc_keys[uxlc_index + offset], "")
        )
    return rows


def build_hebrew_verse_mapping_from_keys(
    fsb_keys: dict[int, Iterable[VerseKey]],
    uxlc_keys: dict[int, Iterable[VerseKey]],
) -> HebrewVerseMapping:
    """Build the canonical FSB/UXLC verse mapping from current verse keys."""
    ordered_fsb = {
        book: sorted(keys) for book, keys in fsb_keys.items()
    }
    ordered_uxlc = {
        book: sorted(keys) for book, keys in uxlc_keys.items()
    }
    raw_rows: list[tuple[VerseKey | None, VerseKey | None, str]] = []
    for book in sorted(set(ordered_fsb) | set(ordered_uxlc)):
        book_fsb = ordered_fsb.get(book, [])
        book_uxlc = ordered_uxlc.get(book, [])
        for key in book_fsb:
            if key[0] != book:
                raise ValueError(f"fel boknummer i FSB-nyckeln {key}")
        for key in book_uxlc:
            if key[0] != book:
                raise ValueError(f"fel boknummer i UXLC-nyckeln {key}")
        raw_rows.extend(
            _align_book(
                book,
                book_fsb,
                book_uxlc,
                HEBREW_VERSE_ALIGNMENT_GROUPS.get(book, ()),
            )
        )

    fsb_counts = Counter(fsb for fsb, _uxlc, _note in raw_rows if fsb is not None)
    uxlc_counts = Counter(
        uxlc for _fsb, uxlc, _note in raw_rows if uxlc is not None
    )
    rows = [
        VerseMappingRow(
            fsb=fsb,
            uxlc=uxlc,
            relation=_relation_for(fsb, uxlc, fsb_counts, uxlc_counts),
            note=note,
        )
        for fsb, uxlc, note in raw_rows
    ]
    rows.sort(
        key=lambda row: (
            (row.fsb or row.uxlc)[0],
            (row.fsb or row.uxlc)[1],
            (row.fsb or row.uxlc)[2],
            1 if row.fsb is None else 0,
            1 if row.uxlc is None else 0,
            row.uxlc or (0, 0, 0),
        )
    )
    fsb_to_uxlc, uxlc_to_fsb = _build_mapping_indexes(rows)
    return HebrewVerseMapping(
        rows=tuple(rows),
        fsb_to_uxlc=fsb_to_uxlc,
        uxlc_to_fsb=uxlc_to_fsb,
    )


def load_hebrew_mapping(path: Path = HEBREW_MAPPING_PATH) -> HebrewVerseMapping:
    """Load and structurally validate the canonical verse mapping TSV."""
    if not path.exists():
        raise FileNotFoundError(f"versmappningen {path} finns inte")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != HEBREW_MAPPING_COLUMNS:
            raise ValueError(
                f"versmappningen {path} har fel kolumner; "
                f"förväntade {HEBREW_MAPPING_COLUMNS}"
            )
        rows: list[VerseMappingRow] = []
        seen: set[tuple[VerseKey | None, VerseKey | None]] = set()
        for line_number, row in enumerate(reader, start=2):
            if not any((value or "").strip() for value in row.values()):
                continue
            try:
                book = int(row["book"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(
                    f"{path}:{line_number}: ogiltigt boknummer"
                ) from exc
            if not OT_FIRST <= book <= OT_LAST:
                raise ValueError(
                    f"{path}:{line_number}: boknumret {book} är inte en GT-bok"
                )

            def optional_number(column: str) -> int | None:
                value = (row.get(column) or "").strip()
                return int(value) if value else None

            try:
                fsb_chapter = optional_number("fsb_chapter")
                fsb_verse = optional_number("fsb_verse")
                uxlc_chapter = optional_number("uxlc_chapter")
                uxlc_verse = optional_number("uxlc_verse")
            except ValueError as exc:
                raise ValueError(
                    f"{path}:{line_number}: kapitel och vers måste vara heltal"
                ) from exc
            if (fsb_chapter is None) != (fsb_verse is None):
                raise ValueError(
                    f"{path}:{line_number}: FSB-kapitel och FSB-vers "
                    "måste anges tillsammans"
                )
            if (uxlc_chapter is None) != (uxlc_verse is None):
                raise ValueError(
                    f"{path}:{line_number}: UXLC-kapitel och UXLC-vers "
                    "måste anges tillsammans"
                )
            if fsb_chapter is None and uxlc_chapter is None:
                raise ValueError(
                    f"{path}:{line_number}: raden saknar både FSB- och "
                    "UXLC-nyckel"
                )
            fsb_key = (
                (book, fsb_chapter, fsb_verse)
                if fsb_chapter is not None and fsb_verse is not None
                else None
            )
            uxlc_key = (
                (book, uxlc_chapter, uxlc_verse)
                if uxlc_chapter is not None and uxlc_verse is not None
                else None
            )
            pair = (fsb_key, uxlc_key)
            if pair in seen:
                raise ValueError(
                    f"{path}:{line_number}: dubbel mappning för "
                    f"{fsb_key} -> {uxlc_key}"
                )
            seen.add(pair)
            rows.append(
                VerseMappingRow(
                    fsb=fsb_key,
                    uxlc=uxlc_key,
                    relation=(row.get("relation") or "").strip(),
                    note=(row.get("note") or "").strip(),
                )
            )
    fsb_to_uxlc, uxlc_to_fsb = _build_mapping_indexes(rows)
    return HebrewVerseMapping(
        rows=tuple(rows),
        fsb_to_uxlc=fsb_to_uxlc,
        uxlc_to_fsb=uxlc_to_fsb,
    )


def save_hebrew_mapping(
    mapping: HebrewVerseMapping, path: Path = HEBREW_MAPPING_PATH
) -> None:
    """Write the canonical verse mapping as a tab-separated file."""
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer,
        delimiter="\t",
        fieldnames=HEBREW_MAPPING_COLUMNS,
        lineterminator="\n",
    )
    writer.writeheader()
    for row in mapping.rows:
        writer.writerow(
            {
                "book": (row.fsb or row.uxlc)[0],
                "fsb_chapter": row.fsb[1] if row.fsb else "",
                "fsb_verse": row.fsb[2] if row.fsb else "",
                "uxlc_chapter": row.uxlc[1] if row.uxlc else "",
                "uxlc_verse": row.uxlc[2] if row.uxlc else "",
                "relation": row.relation,
                "note": row.note,
            }
        )
    atomic_write_text(path, buffer.getvalue())


def validate_hebrew_mapping(
    mapping: HebrewVerseMapping,
    fsb_keys: Iterable[VerseKey],
    uxlc_keys: Iterable[VerseKey],
) -> dict:
    """Compare a verse mapping with the current FSB and UXLC verse keys."""
    fsb_set = set(fsb_keys)
    uxlc_set = set(uxlc_keys)
    mapping_fsb = set(mapping.fsb_to_uxlc)
    mapping_uxlc = set(mapping.uxlc_to_fsb)

    missing_fsb = sorted(fsb_set - mapping_fsb)
    missing_uxlc = sorted(uxlc_set - mapping_uxlc)
    extra_fsb = sorted(mapping_fsb - fsb_set)
    extra_uxlc = sorted(mapping_uxlc - uxlc_set)

    duplicates: list[tuple[VerseKey | None, VerseKey | None]] = []
    seen: set[tuple[VerseKey | None, VerseKey | None]] = set()
    for row in mapping.rows:
        pair = (row.fsb, row.uxlc)
        if pair in seen:
            duplicates.append(pair)
        seen.add(pair)

    fsb_counts = Counter(
        row.fsb for row in mapping.rows if row.fsb is not None
    )
    uxlc_counts = Counter(
        row.uxlc for row in mapping.rows if row.uxlc is not None
    )
    relation_errors: list[dict] = []
    ambiguous: list[dict] = []
    for row in mapping.rows:
        expected = _relation_for(
            row.fsb, row.uxlc, fsb_counts, uxlc_counts
        )
        if row.relation != expected:
            relation_errors.append(
                {
                    "fsb": row.fsb,
                    "uxlc": row.uxlc,
                    "declared": row.relation,
                    "expected": expected,
                }
            )
        is_multi = (
            (row.fsb is not None and fsb_counts[row.fsb] > 1)
            or (row.uxlc is not None and uxlc_counts[row.uxlc] > 1)
        )
        if is_multi and not row.note:
            ambiguous.append({"fsb": row.fsb, "uxlc": row.uxlc})

    errors: list[str] = []
    if missing_fsb:
        errors.append(
            f"{len(missing_fsb)} FSB-verser saknas i mappningen"
        )
    if missing_uxlc:
        errors.append(
            f"{len(missing_uxlc)} UXLC-verser saknas i mappningen"
        )
    if extra_fsb:
        errors.append(
            f"{len(extra_fsb)} FSB-nycklar i mappningen finns inte i FSB"
        )
    if extra_uxlc:
        errors.append(
            f"{len(extra_uxlc)} UXLC-nycklar i mappningen finns inte i UXLC"
        )
    if duplicates:
        errors.append(f"{len(duplicates)} dubblerade mappningsrader")
    if relation_errors:
        errors.append(f"{len(relation_errors)} rader har fel relation")

    relations = Counter(row.relation for row in mapping.rows)
    return {
        "valid": not errors,
        "counts": {
            "rows": len(mapping.rows),
            "fsb_verses": len(fsb_set),
            "uxlc_verses": len(uxlc_set),
            "mapped_fsb": len(mapping_fsb),
            "mapped_uxlc": len(mapping_uxlc),
            "fsb_only": relations[RELATION_FSB_ONLY],
            "uxlc_only": relations[RELATION_UXLC_ONLY],
            "one_to_one": relations[RELATION_ONE_TO_ONE],
            "multi": (
                len(mapping.rows)
                - relations[RELATION_ONE_TO_ONE]
                - relations[RELATION_FSB_ONLY]
                - relations[RELATION_UXLC_ONLY]
            ),
        },
        "missing_fsb": missing_fsb,
        "missing_uxlc": missing_uxlc,
        "extra_fsb": extra_fsb,
        "extra_uxlc": extra_uxlc,
        "duplicates": duplicates,
        "relation_errors": relation_errors,
        "ambiguous": ambiguous,
        "errors": errors,
        "warnings": (
            [f"{len(ambiguous)} flerversmappningar saknar förklaring"]
            if ambiguous
            else []
        ),
    }


GREEK_FSB_TO_GREEK_OVERRIDES: dict[VerseKey, tuple[VerseKey, ...]] = {
    # Nestle 1904:s 7:53 ingår i början av FSB 8:1.
    (43, 8, 1): ((43, 7, 53), (43, 8, 1)),
}
GREEK_MULTI_NOTES: dict[VerseKey, str] = {
    (43, 7, 53): "Nestle 1904:s 7:53 ingår i början av FSB 8:1.",
    (43, 8, 1): "FSB 8:1 motsvarar Nestle 1904:s 7:53 och 8:1.",
}
GREEK_ONLY_NOTES: dict[VerseKey, str] = {
    (43, 5, 4): (
        "Nestle 1904 har en vers 4 som saknas i FSB/SFB15; den behandlas "
        "som textvariant i noten till 5:3."
    ),
    (41, 16, 99): "Nestle 1904:s specialblock 16:99 saknas i FSB.",
}


def _greek_relation_for(
    fsb_key: VerseKey | None,
    greek_key: VerseKey | None,
    fsb_counts: Counter,
    greek_counts: Counter,
) -> str:
    if fsb_key is None:
        return RELATION_GREEK_ONLY
    if greek_key is None:
        return RELATION_FSB_ONLY
    fsb_count = fsb_counts[fsb_key]
    greek_count = greek_counts[greek_key]
    if fsb_count > 1 and greek_count > 1:
        return RELATION_MANY_TO_MANY
    if greek_count > 1:
        return RELATION_MANY_FSB_TO_ONE_GREEK
    if fsb_count > 1:
        return RELATION_ONE_FSB_TO_MANY_GREEK
    return RELATION_ONE_TO_ONE


def _build_greek_mapping_indexes(
    rows: Iterable[GreekMappingRow],
) -> tuple[dict[VerseKey, tuple[VerseKey, ...]], dict[VerseKey, tuple[VerseKey, ...]]]:
    fsb_to_greek: dict[VerseKey, list[VerseKey]] = {}
    greek_to_fsb: dict[VerseKey, list[VerseKey]] = {}
    for row in rows:
        if row.fsb is not None:
            fsb_to_greek.setdefault(row.fsb, [])
            if row.greek is not None:
                fsb_to_greek[row.fsb].append(row.greek)
        if row.greek is not None:
            greek_to_fsb.setdefault(row.greek, [])
            if row.fsb is not None:
                greek_to_fsb[row.greek].append(row.fsb)
    return (
        {
            key: tuple(sorted(values))
            for key, values in fsb_to_greek.items()
        },
        {
            key: tuple(sorted(values))
            for key, values in greek_to_fsb.items()
        },
    )


def build_greek_verse_mapping_from_keys(
    fsb_keys: dict[int, Iterable[VerseKey]],
    greek_keys: dict[int, Iterable[VerseKey]],
) -> GreekVerseMapping:
    """Build the canonical FSB/Nestle 1904 verse mapping from current keys."""
    ordered_fsb = {
        book: sorted(keys) for book, keys in fsb_keys.items()
    }
    ordered_greek = {
        book: sorted(keys) for book, keys in greek_keys.items()
    }
    raw_rows: list[tuple[VerseKey | None, VerseKey | None, str]] = []
    mapped_greek: set[VerseKey] = set()

    for book in sorted(set(ordered_fsb) | set(ordered_greek)):
        book_fsb = ordered_fsb.get(book, [])
        book_greek = ordered_greek.get(book, [])
        greek_set = set(book_greek)
        for key in book_fsb:
            if key[0] != book:
                raise ValueError(f"fel boknummer i FSB-nyckeln {key}")
            sources = GREEK_FSB_TO_GREEK_OVERRIDES.get(key)
            if sources is None:
                sources = (key,) if key in greek_set else ()
            for source in sources:
                if source not in greek_set:
                    raise ValueError(
                        f"mappningen kan inte byggas: {key} pekar på "
                        f"grekisk vers {source} som saknas"
                    )
            if not sources:
                raw_rows.append((key, None, ""))
                continue
            for source in sources:
                raw_rows.append((key, source, GREEK_MULTI_NOTES.get(source, "")))
                mapped_greek.add(source)
        for key in book_greek:
            if key[0] != book:
                raise ValueError(f"fel boknummer i grekisk nyckel {key}")
            if key not in mapped_greek:
                raw_rows.append((None, key, GREEK_ONLY_NOTES.get(key, "")))

    fsb_counts = Counter(
        fsb for fsb, _greek, _note in raw_rows if fsb is not None
    )
    greek_counts = Counter(
        greek for _fsb, greek, _note in raw_rows if greek is not None
    )
    rows = [
        GreekMappingRow(
            fsb=fsb,
            greek=greek,
            relation=_greek_relation_for(fsb, greek, fsb_counts, greek_counts),
            note=note,
        )
        for fsb, greek, note in raw_rows
    ]
    rows.sort(
        key=lambda row: (
            (row.fsb or row.greek)[0],
            (row.fsb or row.greek)[1],
            (row.fsb or row.greek)[2],
            1 if row.fsb is None else 0,
            1 if row.greek is None else 0,
            row.greek or (0, 0, 0),
        )
    )
    fsb_to_greek, greek_to_fsb = _build_greek_mapping_indexes(rows)
    return GreekVerseMapping(
        rows=tuple(rows),
        fsb_to_greek=fsb_to_greek,
        greek_to_fsb=greek_to_fsb,
    )


def load_greek_mapping(path: Path = GREEK_MAPPING_PATH) -> GreekVerseMapping:
    """Load and structurally validate the canonical Greek verse mapping TSV."""
    if not path.exists():
        raise FileNotFoundError(f"versmappningen {path} finns inte")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != GREEK_MAPPING_COLUMNS:
            raise ValueError(
                f"{path}: fel kolumner, väntade {GREEK_MAPPING_COLUMNS}"
            )
        rows: list[GreekMappingRow] = []
        seen: set[tuple[VerseKey | None, VerseKey | None]] = set()
        for line_number, row in enumerate(reader, start=2):
            try:
                book = int(row["book"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{path}:{line_number}: ogiltigt boknummer") from exc

            def optional_number(column: str) -> int | None:
                value = (row.get(column) or "").strip()
                return int(value) if value else None

            try:
                fsb_chapter = optional_number("fsb_chapter")
                fsb_verse = optional_number("fsb_verse")
                greek_chapter = optional_number("greek_chapter")
                greek_verse = optional_number("greek_verse")
            except ValueError as exc:
                raise ValueError(
                    f"{path}:{line_number}: kapitel och vers måste vara heltal"
                ) from exc
            if (fsb_chapter is None) != (fsb_verse is None):
                raise ValueError(
                    f"{path}:{line_number}: FSB-kapitel och FSB-vers "
                    "måste anges tillsammans"
                )
            if (greek_chapter is None) != (greek_verse is None):
                raise ValueError(
                    f"{path}:{line_number}: grekiskt kapitel och grekisk vers "
                    "måste anges tillsammans"
                )
            if fsb_chapter is None and greek_chapter is None:
                raise ValueError(
                    f"{path}:{line_number}: raden saknar både FSB- och "
                    "grekisk nyckel"
                )
            fsb_key = (
                (book, fsb_chapter, fsb_verse)
                if fsb_chapter is not None and fsb_verse is not None
                else None
            )
            greek_key = (
                (book, greek_chapter, greek_verse)
                if greek_chapter is not None and greek_verse is not None
                else None
            )
            pair = (fsb_key, greek_key)
            if pair in seen:
                raise ValueError(
                    f"{path}:{line_number}: dubbel mappning för "
                    f"{fsb_key} -> {greek_key}"
                )
            seen.add(pair)
            rows.append(
                GreekMappingRow(
                    fsb=fsb_key,
                    greek=greek_key,
                    relation=(row.get("relation") or "").strip(),
                    note=(row.get("note") or "").strip(),
                )
            )
    fsb_to_greek, greek_to_fsb = _build_greek_mapping_indexes(rows)
    return GreekVerseMapping(
        rows=tuple(rows),
        fsb_to_greek=fsb_to_greek,
        greek_to_fsb=greek_to_fsb,
    )


def save_greek_mapping(
    mapping: GreekVerseMapping, path: Path = GREEK_MAPPING_PATH
) -> None:
    """Write the canonical Greek verse mapping as a tab-separated file."""
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer,
        delimiter="\t",
        fieldnames=GREEK_MAPPING_COLUMNS,
        lineterminator="\n",
    )
    writer.writeheader()
    for row in mapping.rows:
        writer.writerow(
            {
                "book": (row.fsb or row.greek)[0],
                "fsb_chapter": row.fsb[1] if row.fsb else "",
                "fsb_verse": row.fsb[2] if row.fsb else "",
                "greek_chapter": row.greek[1] if row.greek else "",
                "greek_verse": row.greek[2] if row.greek else "",
                "relation": row.relation,
                "note": row.note,
            }
        )
    atomic_write_text(path, buffer.getvalue())


def _greek_mapping_covers_keys(
    mapping: GreekVerseMapping,
    fsb_keys: dict[int, list[VerseKey]],
    greek_keys: dict[int, list[VerseKey]],
) -> bool:
    fsb_set = {key for values in fsb_keys.values() for key in values}
    greek_set = {key for values in greek_keys.values() for key in values}
    return (
        set(mapping.fsb_to_greek) == fsb_set
        and set(mapping.greek_to_fsb) == greek_set
    )


def validate_greek_mapping(
    mapping: GreekVerseMapping,
    fsb_keys: Iterable[VerseKey],
    greek_keys: Iterable[VerseKey],
) -> dict:
    """Compare the Greek verse mapping with current FSB and Nestle keys."""
    fsb_set = set(fsb_keys)
    greek_set = set(greek_keys)
    mapping_fsb = set(mapping.fsb_to_greek)
    mapping_greek = set(mapping.greek_to_fsb)
    missing_fsb = sorted(fsb_set - mapping_fsb)
    missing_greek = sorted(greek_set - mapping_greek)
    extra_fsb = sorted(mapping_fsb - fsb_set)
    extra_greek = sorted(mapping_greek - greek_set)

    duplicates: list[tuple[VerseKey | None, VerseKey | None]] = []
    seen: set[tuple[VerseKey | None, VerseKey | None]] = set()
    for row in mapping.rows:
        pair = (row.fsb, row.greek)
        if pair in seen:
            duplicates.append(pair)
        seen.add(pair)

    fsb_counts = Counter(
        row.fsb for row in mapping.rows if row.fsb is not None
    )
    greek_counts = Counter(
        row.greek for row in mapping.rows if row.greek is not None
    )
    relation_errors: list[dict] = []
    for row in mapping.rows:
        expected = _greek_relation_for(
            row.fsb, row.greek, fsb_counts, greek_counts
        )
        if row.relation != expected:
            relation_errors.append(
                {
                    "fsb": row.fsb,
                    "greek": row.greek,
                    "declared": row.relation,
                    "expected": expected,
                }
            )

    errors: list[str] = []
    if missing_fsb:
        errors.append(f"{len(missing_fsb)} FSB-verser saknas i mappningen")
    if missing_greek:
        errors.append(f"{len(missing_greek)} grekiska verser saknas i mappningen")
    if extra_fsb:
        errors.append(f"{len(extra_fsb)} FSB-nycklar finns inte i FSB")
    if extra_greek:
        errors.append(f"{len(extra_greek)} grekiska nycklar finns inte i Nestle")
    if duplicates:
        errors.append(f"{len(duplicates)} dubblerade mappningsrader")
    if relation_errors:
        errors.append(f"{len(relation_errors)} rader har fel relation")

    relations = Counter(row.relation for row in mapping.rows)
    return {
        "valid": not errors,
        "counts": {
            "rows": len(mapping.rows),
            "fsb_verses": len(fsb_set),
            "greek_verses": len(greek_set),
            "mapped_fsb": len(mapping_fsb),
            "mapped_greek": len(mapping_greek),
            "fsb_only": relations[RELATION_FSB_ONLY],
            "greek_only": relations[RELATION_GREEK_ONLY],
            "one_to_one": relations[RELATION_ONE_TO_ONE],
            "multi": (
                len(mapping.rows)
                - relations[RELATION_ONE_TO_ONE]
                - relations[RELATION_FSB_ONLY]
                - relations[RELATION_GREEK_ONLY]
            ),
        },
        "missing_fsb": missing_fsb,
        "missing_greek": missing_greek,
        "extra_fsb": extra_fsb,
        "extra_greek": extra_greek,
        "duplicates": duplicates,
        "relation_errors": relation_errors,
        "errors": errors,
    }


def normalize_name(value: str) -> str:
    """Normalize a book name for lookup (case, accents, punctuation)."""
    value = value.strip().lower()
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = value.replace("ø", "o").replace("æ", "ae").replace("ß", "ss")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _load_fsb() -> dict[int, Book]:
    root = ET.parse(FSB_PATH).getroot()
    books: dict[int, Book] = {}
    for element in root.findall("BIBLEBOOK"):
        number = int(element.get("bnumber", "0"))
        chapters: dict[int, tuple[tuple[int, str], ...]] = {}
        for chapter_element in element.findall("CHAPTER"):
            chapter_number = int(chapter_element.get("cnumber", "0"))
            verses = tuple(
                (
                    int(verse_element.get("vnumber", "0")),
                    "".join(verse_element.itertext()),
                )
                for verse_element in chapter_element.findall("VERS")
            )
            chapters[chapter_number] = verses
        books[number] = Book(
            number=number,
            name=element.get("bname", ""),
            swedish_name=element.get("bsname", ""),
            chapters=chapters,
        )
    return books


def _load_verses(path: Path) -> dict[tuple[int, int], dict[int, str]]:
    verses: dict[tuple[int, int], dict[int, str]] = {}
    if not path.exists():
        return verses
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            try:
                book = int(row["fsb_bnumber"])
                chapter = int(row["chapter"])
                verse = int(row["verse"])
            except (KeyError, TypeError, ValueError):
                continue
            verses.setdefault((book, chapter), {})[verse] = row["text"]
    return verses


def _load_greek() -> dict[tuple[int, int], dict[int, str]]:
    return _load_verses(GREEK_VERSES_PATH)


def _load_hebrew() -> dict[tuple[int, int], dict[int, str]]:
    return _load_verses(HEBREW_VERSES_PATH)


def _fsb_verse_keys(books: dict[int, Book]) -> dict[int, list[VerseKey]]:
    keys: dict[int, list[VerseKey]] = {}
    for book_number, book in books.items():
        if not is_old_testament(book_number):
            continue
        for chapter, verses in book.chapters.items():
            for verse, _text in verses:
                keys.setdefault(book_number, []).append(
                    (book_number, chapter, verse)
                )
    return {book: sorted(values) for book, values in keys.items()}


def _hebrew_verse_keys(
    hebrew: dict[tuple[int, int], dict[int, str]]
) -> dict[int, list[VerseKey]]:
    keys: dict[int, list[VerseKey]] = {}
    for (book_number, chapter), verses in hebrew.items():
        for verse in verses:
            keys.setdefault(book_number, []).append(
                (book_number, chapter, verse)
            )
    return {book: sorted(values) for book, values in keys.items()}


def _fsb_nt_verse_keys(books: dict[int, Book]) -> dict[int, list[VerseKey]]:
    keys: dict[int, list[VerseKey]] = {}
    for book_number, book in books.items():
        if not is_new_testament(book_number):
            continue
        for chapter, verses in book.chapters.items():
            for verse, _text in verses:
                keys.setdefault(book_number, []).append(
                    (book_number, chapter, verse)
                )
    return {book: sorted(values) for book, values in keys.items()}


def _greek_verse_keys(
    greek: dict[tuple[int, int], dict[int, str]]
) -> dict[int, list[VerseKey]]:
    keys: dict[int, list[VerseKey]] = {}
    for (book_number, chapter), verses in greek.items():
        for verse in verses:
            keys.setdefault(book_number, []).append(
                (book_number, chapter, verse)
            )
    return {book: sorted(values) for book, values in keys.items()}


def _mapping_covers_keys(
    mapping: HebrewVerseMapping,
    fsb_keys: dict[int, list[VerseKey]],
    uxlc_keys: dict[int, list[VerseKey]],
) -> bool:
    fsb_set = {key for values in fsb_keys.values() for key in values}
    uxlc_set = {key for values in uxlc_keys.values() for key in values}
    return (
        set(mapping.fsb_to_uxlc) == fsb_set
        and set(mapping.uxlc_to_fsb) == uxlc_set
    )


def _build_aliases(
    books: dict[int, Book], osis_to_bnumber: dict[str, int]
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


def load_dataset() -> Dataset:
    books = _load_fsb()
    greek = _load_greek()
    hebrew = _load_hebrew()
    osis_to_bnumber = {
        name: int(number)
        for name, number in json.loads(BOOK_MAP_PATH.read_text(encoding="utf-8")).items()
    }
    if HEBREW_BOOK_MAP_PATH.exists():
        osis_to_bnumber.update(
            {
                name: int(number)
                for name, number in json.loads(
                    HEBREW_BOOK_MAP_PATH.read_text(encoding="utf-8")
                ).items()
            }
        )
    fsb_keys = _fsb_verse_keys(books)
    uxlc_keys = _hebrew_verse_keys(hebrew)
    mapping_status = {"source": "file", "message": ""}
    try:
        hebrew_mapping = load_hebrew_mapping()
    except (OSError, ValueError) as exc:
        hebrew_mapping = None
        mapping_status = {"source": "dynamic", "message": str(exc)}
    if hebrew_mapping is None or not _mapping_covers_keys(
        hebrew_mapping, fsb_keys, uxlc_keys
    ):
        try:
            hebrew_mapping = build_hebrew_verse_mapping_from_keys(
                fsb_keys, uxlc_keys
            )
        except ValueError as exc:
            raise ValueError(f"kunde inte bygga versmappningen: {exc}") from exc
        if mapping_status["source"] == "file":
            mapping_status = {
                "source": "dynamic",
                "message": (
                    "versmappningen data/hebrew/uxlc_to_fsb.tsv stämmer inte "
                    "med FSB:s och UXLC:s aktuella versnycklar"
                ),
            }

    fsb_nt_keys = _fsb_nt_verse_keys(books)
    greek_keys = _greek_verse_keys(greek)
    greek_mapping_status = {"source": "file", "message": ""}
    try:
        greek_mapping = load_greek_mapping()
    except (OSError, ValueError) as exc:
        greek_mapping = None
        greek_mapping_status = {"source": "dynamic", "message": str(exc)}
    if greek_mapping is None or not _greek_mapping_covers_keys(
        greek_mapping, fsb_nt_keys, greek_keys
    ):
        try:
            greek_mapping = build_greek_verse_mapping_from_keys(
                fsb_nt_keys, greek_keys
            )
        except ValueError as exc:
            raise ValueError(
                f"kunde inte bygga den grekiska versmappningen: {exc}"
            ) from exc
        if greek_mapping_status["source"] == "file":
            greek_mapping_status = {
                "source": "dynamic",
                "message": (
                    "versmappningen data/greek/nestle_to_fsb.tsv stämmer inte "
                    "med FSB:s och Nestle 1904:s aktuella versnycklar"
                ),
            }

    return Dataset(
        books=books,
        greek=greek,
        hebrew=hebrew,
        osis_to_bnumber=osis_to_bnumber,
        aliases=_build_aliases(books, osis_to_bnumber),
        hebrew_mapping=hebrew_mapping,
        hebrew_mapping_status=mapping_status,
        greek_mapping=greek_mapping,
        greek_mapping_status=greek_mapping_status,
    )


def resolve_book(dataset: Dataset, raw: str) -> Book:
    key = normalize_name(raw)
    if key in dataset.aliases:
        return dataset.books[dataset.aliases[key]]
    if key.isdigit() and int(key) in dataset.books:
        return dataset.books[int(key)]
    suggestions = difflib.get_close_matches(key, dataset.aliases, n=3, cutoff=0.55)
    hint = ""
    if suggestions:
        hint = " Menade du: " + ", ".join(f"'{name}'" for name in suggestions) + "?"
    raise ValueError(f"okänd bibelbok: {raw!r}.{hint}")


def split_reference(value: str) -> tuple[str, int]:
    """Split a reference such as ``Matt 1`` or ``1 Johannes 3``."""
    match = re.match(r"^(.*\S)\s+(\d+)$", value.strip())
    if not match:
        raise ValueError(
            f"kunde inte läsa referensen {value!r}; använd t.ex. 'Matt 1' eller '1 Johannes 3'"
        )
    return match.group(1).strip(), int(match.group(2))


def split_verse_reference(value: str) -> tuple[str, int, int]:
    """Split a reference such as ``Matt 1:1`` or ``1 Johannes 3:5``."""
    match = re.match(r"^(.*\S)\s+(\d+):(\d+)$", value.strip())
    if not match:
        raise ValueError(
            f"kunde inte läsa versreferensen {value!r}; använd t.ex. 'Matt 1:1'"
        )
    return match.group(1).strip(), int(match.group(2)), int(match.group(3))


QUOTE_TYPES = (('"', "double"), ("'", "single"))

# A verse that continues a sentence starts with a lowercase letter. The check
# below is deliberately limited to ``och``; other lowercase continuations need
# a different rewrite and are not fixed automatically.
CONTINUATION_MARKER = re.compile(r"^och\b", re.UNICODE)
SENTENCE_END = re.compile(r"([.!?])([\"'”’»)\]]*)$")


def continuation_issues(
    chapters: Iterable[tuple[int, dict[int, str]]],
) -> list[dict]:
    """Return verse pairs where a sentence continues with lowercase ``och``.

    The project convention is that a sentence which continues in the next verse
    starts with a lowercase letter there. If the previous verse still ends with
    sentence punctuation, the punctuation contradicts the continuation.

    The check is limited to ``och`` so that lists and other continuations are
    not rewritten automatically. Each entry contains the previous and next
    verse location, the marker, the ending punctuation and any closing quote or
    bracket after it. ``fixable`` is true when the punctuation is a period; the
    preferred fix is to remove it and keep ``och`` at the start of the next
    verse.
    """
    flat: list[tuple[int, int, str]] = []
    for chapter_number, verses in chapters:
        for verse_number in sorted(verses):
            text = (verses[verse_number] or "").strip()
            if text:
                flat.append((chapter_number, verse_number, text))

    issues: list[dict] = []
    for (chapter, verse, text), (next_chapter, next_verse, next_text) in zip(
        flat, flat[1:]
    ):
        if not CONTINUATION_MARKER.match(next_text):
            continue
        match = SENTENCE_END.search(text)
        if not match:
            continue
        punctuation, closing = match.group(1), match.group(2)
        issues.append(
            {
                "chapter": chapter,
                "verse": verse,
                "next_chapter": next_chapter,
                "next_verse": next_verse,
                "marker": "och",
                "punctuation": punctuation,
                "closing": closing,
                "fixable": punctuation == ".",
            }
        )
    return issues


def first_letter(text: str) -> str | None:
    """Return the first alphabetic character in ``text``, or ``None``."""
    for char in text:
        if char.isalpha():
            return char
    return None


def lowercase_continuation_issues(
    chapters: Iterable[tuple[int, dict[int, str]]],
) -> list[dict]:
    """Return verse pairs where a period is followed by a lowercase initial.

    A verse that continues a sentence starts with a lowercase letter. If the
    previous verse still ends with a period, the punctuation contradicts the
    continuation. This is the general check; ``continuation_issues`` handles
    the specific lowercase ``och`` case that ``fix_continuations.py`` can fix
    automatically and therefore skips ``och`` here to avoid duplicate reports.

    Only periods are reported. Question marks and exclamation marks can belong
    to a quoted sentence and need a human decision.
    """
    flat: list[tuple[int, int, str]] = []
    for chapter_number, verses in chapters:
        for verse_number in sorted(verses):
            text = (verses[verse_number] or "").strip()
            if text:
                flat.append((chapter_number, verse_number, text))

    issues: list[dict] = []
    for (chapter, verse, text), (next_chapter, next_verse, next_text) in zip(
        flat, flat[1:]
    ):
        if CONTINUATION_MARKER.match(next_text):
            continue
        match = SENTENCE_END.search(text)
        if not match or match.group(1) != ".":
            continue
        letter = first_letter(next_text)
        if letter is None or not letter.islower():
            continue
        issues.append(
            {
                "chapter": chapter,
                "verse": verse,
                "next_chapter": next_chapter,
                "next_verse": next_verse,
                "initial": letter,
                "closing": match.group(2),
                "punctuation": ".",
            }
        )
    return issues


def remove_final_period(text: str) -> str:
    """Remove a sentence-ending period, preserving closing quotes and spacing."""
    stripped = text.rstrip()
    trailing = text[len(stripped):]
    match = SENTENCE_END.search(stripped)
    if not match or match.group(1) != ".":
        return text
    without_period = stripped[: match.start(1)] + match.group(2)
    return without_period + trailing


def quote_issues(verses: dict[int, str]) -> list[dict]:
    """Return quotation-mark diagnostics per quote type for one chapter.

    The project convention is that a continuous speech is wrapped in one pair
    of double quotes, even when it spans several verses or chapters. This
    function reports chapter-local diagnostics; ``double_quote_status`` combines
    them across chapters so a speech may continue over a chapter boundary.
    Single quotes are inner quotations and are reported separately. Apostrophes
    are not counted as quotation marks.

    Each returned entry contains:

    ``quote_type``
        ``"double"`` or ``"single"``.
    ``char``
        The quote character itself.
    ``count``
        Total number of occurrences in the chapter.
    ``balanced``
        Whether the count is even.
    ``verses``
        Verses that contain at least one occurrence.
    ``opening_verses`` / ``closing_verses``
        Verses where a quote opens or closes the running quotation.
    ``unclosed_from``
        For an unbalanced chapter, the verse where the still-open quotation
        starts; otherwise ``None``.
    """
    issues: list[dict] = []
    for char, quote_type in QUOTE_TYPES:
        count = 0
        verses_with_quotes: list[int] = []
        opening_verses: list[int] = []
        closing_verses: list[int] = []
        is_open = False
        open_verse: int | None = None

        for verse_number in sorted(verses):
            text = verses[verse_number] or ""
            if char == "'":
                # Count real single quotation marks, not apostrophes.
                occurrences = 0
                apostrophe_open = is_open
                for index, current in enumerate(text):
                    if current != "'":
                        continue
                    left = text[index - 1] if index > 0 else ""
                    right = text[index + 1] if index + 1 < len(text) else ""
                    if left.isalpha() and right.isalpha():
                        continue
                    if (
                        left in "sS"
                        and (right == "" or right in " ,.;:!?)")
                        and not apostrophe_open
                    ):
                        continue
                    occurrences += 1
                    apostrophe_open = not apostrophe_open
            else:
                occurrences = text.count(char)
            if not occurrences:
                continue
            verses_with_quotes.append(verse_number)
            for _ in range(occurrences):
                count += 1
                if is_open:
                    is_open = False
                    closing_verses.append(verse_number)
                else:
                    is_open = True
                    open_verse = verse_number
                    opening_verses.append(verse_number)

        issues.append(
            {
                "quote_type": quote_type,
                "char": char,
                "count": count,
                "balanced": count % 2 == 0,
                "verses": verses_with_quotes,
                "opening_verses": opening_verses,
                "closing_verses": closing_verses,
                "unclosed_from": None if count % 2 == 0 else open_verse,
            }
        )
    return issues


def double_quote_status(
    chapters: Iterable[tuple[int, dict[int, str]]],
) -> dict:
    """Track double quotation marks across all chapters in a book.

    A continuous speech may span chapter boundaries. Balance is therefore
    checked for the book as a whole, while the per-chapter diagnostics still
    report where quotes occur. Single quotes are inner quotations and remain
    chapter-local.

    Returns ``balanced``, total ``count`` and, for an unclosed quote, the
    chapter and verse where the final open quotation starts.
    """
    is_open = False
    count = 0
    open_chapter: int | None = None
    open_verse: int | None = None
    for chapter_number, verses in chapters:
        for verse_number in sorted(verses):
            text = verses[verse_number] or ""
            for _ in range(text.count('"')):
                count += 1
                if is_open:
                    is_open = False
                else:
                    is_open = True
                    open_chapter = chapter_number
                    open_verse = verse_number
    return {
        "balanced": not is_open,
        "count": count,
        "unclosed_chapter": open_chapter if is_open else None,
        "unclosed_verse": open_verse if is_open else None,
    }


def chapter_verse_map(book: Book, chapter: int) -> dict[int, str]:
    return dict(book.chapters.get(chapter, ()))


def raw_chapter_xml(book_number: int, chapter: int) -> str:
    """Return the raw ``<CHAPTER>`` block for one chapter from ``FSB.xml``.

    The block is sliced directly from the canonical file without parsing or
    reformatting, so indentation, escaping and attribute order are preserved.
    This is a read-only view. Use the patch tools to change the text.
    """
    text = FSB_PATH.read_text(encoding="utf-8-sig")
    book_match = re.search(
        rf'<BIBLEBOOK\b[^>]*\bbnumber="{book_number}"[^>]*>', text
    )
    if not book_match:
        raise KeyError(f"boken {book_number} finns inte i FSB")
    book_start = book_match.end()
    book_end = text.find("</BIBLEBOOK>", book_start)
    if book_end == -1:
        raise ValueError(f"BIBLEBOOK {book_number} saknar slutmarkering i FSB")

    chapter_match = re.search(
        rf'<CHAPTER\b[^>]*\bcnumber="{chapter}"[^>]*>', text[book_start:book_end]
    )
    if not chapter_match:
        raise KeyError(f"kapitlet {book_number}:{chapter} finns inte i FSB")
    chapter_start = book_start + chapter_match.start()
    chapter_end = text.find("</CHAPTER>", book_start + chapter_match.end())
    if chapter_end == -1 or chapter_end > book_end:
        raise ValueError(f"CHAPTER {chapter} i boken {book_number} saknar slutmarkering")
    chapter_end += len("</CHAPTER>")
    return text[chapter_start:chapter_end]


def _hash_rows(rows: Iterable[tuple[int, str]]) -> str:
    payload = "\n".join(f"{number}\t{text}" for number, text in sorted(rows))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def acquire_file_lock(path: Path):
    """Serialize read-modify-write on a canonical data file.

    Returns an open handle that holds the lock until the process exits, or
    ``None`` when file locking is unavailable on the platform.
    """
    try:
        import fcntl
    except ImportError:
        return None
    lock_directory = Path(tempfile.gettempdir()) / "fsb-locks"
    lock_directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()
    handle = (lock_directory / f"{digest}.lock").open("a+")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
    except OSError:
        handle.close()
        return None
    return handle


def atomic_write_text(path: Path, text: str) -> None:
    """Write text to a unique temporary file and replace the target atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        dir=path.parent, prefix=f"{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def atomic_write_tsv(
    path: Path, columns: Iterable[str], rows: Iterable[Iterable[object]]
) -> None:
    """Write TSV rows to a unique temporary file and replace the target atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        dir=path.parent, prefix=f"{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
            writer.writerow(columns)
            writer.writerows(rows)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def load_notes(path: Path = NOTES_PATH) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != NOTE_COLUMNS:
            raise ValueError(
                f"notes-filen {path} har fel kolumner; förväntade {NOTE_COLUMNS}"
            )
        rows: list[dict[str, str]] = []
        for row in reader:
            if not any((value or "").strip() for value in row.values()):
                continue
            rows.append({column: (row.get(column) or "") for column in NOTE_COLUMNS})
    return rows


def save_notes(rows: list[dict[str, str]], path: Path = NOTES_PATH) -> None:
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, delimiter="\t", fieldnames=NOTE_COLUMNS, lineterminator="\n"
    )
    writer.writeheader()
    for row in rows:
        writer.writerow({column: row.get(column, "") for column in NOTE_COLUMNS})
    atomic_write_text(path, buffer.getvalue())


def notes_for_chapter(
    rows: Iterable[dict[str, str]], book_number: int, chapter: int
) -> list[dict[str, str]]:
    return [
        row
        for row in rows
        if row.get("book") == str(book_number)
        and row.get("chapter") == str(chapter)
        and row.get("status") != "deprecated"
    ]


def notes_hash(
    rows: Iterable[dict[str, str]], book_number: int, chapter: int
) -> str:
    """Hash the active note content for one chapter.

    ``status`` is intentionally excluded: approving a proposed note does not
    change the text. Deprecated notes are excluded entirely.
    """
    payload = []
    for row in sorted(
        notes_for_chapter(rows, book_number, chapter), key=lambda item: item["id"]
    ):
        payload.append(
            "\t".join(
                row.get(column, "")
                for column in ("id", "verse", "type", "anchor", "text", "source", "reading")
            )
        )
    return hashlib.sha256("\n".join(payload).encode("utf-8")).hexdigest()


def is_old_testament(book_number: int) -> bool:
    return OT_FIRST <= book_number <= OT_LAST


def is_new_testament(book_number: int) -> bool:
    return NT_FIRST <= book_number <= NT_LAST


def testament_scope(book_number: int) -> str:
    """Return ``"ot"`` or ``"nt"`` for an FSB book number."""
    return "ot" if is_old_testament(book_number) else "nt"


def source_label(book_number: int) -> str:
    if is_old_testament(book_number):
        return "Hebreiska (UXLC)"
    return "Grekiska (Nestle 1904)"


def source_hash_key(book_number: int) -> str:
    """Return the status/hash key for the original-language text."""
    return "hebrew_sha256" if is_old_testament(book_number) else "greek_sha256"


def glossary_path_for(book_number: int) -> Path:
    return GLOSSARY_OT_PATH if is_old_testament(book_number) else GLOSSARY_NT_PATH


def chapter_hashes(
    dataset: Dataset,
    book_number: int,
    chapter: int,
    notes_rows: Iterable[dict[str, str]] | None = None,
) -> tuple[str, str, str]:
    """Return SHA-256 hashes for FSB text, source text and active notes.

    The source text is Nestle 1904 for the New Testament and UXLC for the Old
    Testament. The middle value is therefore Greek for books 40–66 and Hebrew
    for books 1–39. Source verses are mapped to FSB verse numbers so that
    versification differences do not change the hash semantics.
    """
    book = dataset.books[book_number]
    fsb_rows = book.chapters.get(chapter)
    if fsb_rows is None:
        raise KeyError(f"kapitlet {book_number}:{chapter} finns inte i FSB")
    if is_old_testament(book_number):
        mapped = dataset.hebrew_mapping.hebrew_for_fsb_chapter(
            dataset,
            book_number,
            chapter,
            fsb_verses=[verse for verse, _text in fsb_rows],
        )
        missing = [verse for verse, text in mapped.items() if text is None]
        if missing:
            raise ValueError(
                f"hebreisk text saknas för mappade verser i "
                f"{book_number}:{chapter}: "
                + ", ".join(str(verse) for verse in missing)
            )
    else:
        mapped = dataset.greek_mapping.greek_for_fsb_chapter(
            dataset,
            book_number,
            chapter,
            fsb_verses=[verse for verse, _text in fsb_rows],
        )
        missing = [verse for verse, text in mapped.items() if text is None]
        if missing:
            raise ValueError(
                f"grekisk text saknas för mappade verser i "
                f"{book_number}:{chapter}: "
                + ", ".join(str(verse) for verse in missing)
            )
    source_rows = {
        verse: (text or "") for verse, text in mapped.items()
    }
    if notes_rows is None:
        notes_rows = load_notes()
    return (
        _hash_rows(fsb_rows),
        _hash_rows(source_rows.items()),
        notes_hash(notes_rows, book_number, chapter),
    )


def testament_chapters(
    dataset: Dataset, scope: str
) -> Iterable[tuple[Book, int]]:
    """Yield chapters for ``all``, ``nt`` or ``ot``."""
    for number in sorted(dataset.books):
        if scope == "nt" and not is_new_testament(number):
            continue
        if scope == "ot" and not is_old_testament(number):
            continue
        book = dataset.books[number]
        for chapter in sorted(book.chapters):
            yield book, chapter


def nt_chapters(dataset: Dataset) -> Iterable[tuple[Book, int]]:
    return testament_chapters(dataset, "nt")


def chapter_key(book_number: int, chapter: int) -> str:
    return f"{book_number}:{chapter}"


def load_status(path: Path = STATUS_PATH) -> dict:
    if not path.exists():
        return {"version": 1, "scope": "Bible", "chapters": {}}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"statusfilen {path} innehåller inte ett JSON-objekt")
    data.setdefault("version", 1)
    data.setdefault("scope", "Bible")
    data.setdefault("chapters", {})
    return data


def save_status(data: dict, path: Path = STATUS_PATH) -> None:
    atomic_write_text(
        path,
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )


def chapter_state(
    dataset: Dataset,
    status_data: dict,
    book_number: int,
    chapter: int,
    notes_rows: Iterable[dict[str, str]] | None = None,
) -> str:
    """Return one of ``not_started``, ``in_progress``, ``self_checked`` or ``stale``."""
    entry = status_data["chapters"].get(chapter_key(book_number, chapter))
    if not entry:
        return "not_started"
    stored = entry.get("status", "not_started")
    if stored not in STATUSES:
        return "not_started"
    if stored == "self_checked":
        fsb_hash, source_hash, notes_digest = chapter_hashes(
            dataset, book_number, chapter, notes_rows=notes_rows
        )
        if (
            entry.get("fsb_sha256") != fsb_hash
            or entry.get(source_hash_key(book_number)) != source_hash
            or entry.get("notes_sha256") != notes_digest
        ):
            return "stale"
    return stored


def load_morph_chapter(
    dataset: Dataset, book_number: int, chapter: int
) -> dict[int, list[tuple[str, str, str, str]]]:
    """Load word-level morphology for one chapter.

    Returns a mapping from verse number to tuples of
    ``(word_form, function_tag, lemma, strongs)``.
    """
    if book_number < NT_FIRST or book_number > NT_LAST:
        return {}
    osis_name = next(
        (
            name
            for name, number in dataset.osis_to_bnumber.items()
            if number == book_number
        ),
        None,
    )
    if osis_name is None:
        return {}

    morph: dict[int, list[tuple[str, str, str, str]]] = {}
    prefix = f"{osis_name} {chapter}:"
    with GREEK_MORPH_PATH.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t")
        next(reader, None)
        for row in reader:
            if len(row) < 7 or not row[0].startswith(prefix):
                continue
            try:
                verse = int(row[0].rsplit(":", 1)[1])
            except ValueError:
                continue
            morph.setdefault(verse, []).append((row[1], row[2], row[5], row[4]))
    return morph


def load_morph_for_fsb_chapter(
    dataset: Dataset, book_number: int, chapter: int
) -> dict[int, list[dict]]:
    """Load Nestle morphology keyed by FSB verse number.

    One FSB verse may combine several Nestle verses, including verses from an
    adjacent chapter (for example FSB Joh 8:1). Each word is a dict with
    ``text``, ``function``, ``lemma``, ``strongs`` and the unified ``source``
    (``{"chapter": ..., "verse": ...}``) plus a 1-based ``position`` that is
    unique within the FSB verse even when several source verses are merged.
    """
    if not is_new_testament(book_number):
        return {}
    fsb_verses = [
        verse
        for verse, _text in dataset.books[book_number].chapters.get(chapter, ())
    ]
    greek_keys = {
        greek_key
        for verse in fsb_verses
        for greek_key in dataset.greek_mapping.greek_verses_for_fsb(
            (book_number, chapter, verse)
        )
    }
    by_chapter = {
        greek_chapter: load_morph_chapter(dataset, book_number, greek_chapter)
        for greek_chapter in sorted({key[1] for key in greek_keys})
    }
    result: dict[int, list[dict]] = {}
    for verse in fsb_verses:
        merged: list[dict] = []
        for greek_key in dataset.greek_mapping.greek_verses_for_fsb(
            (book_number, chapter, verse)
        ):
            for text, function, lemma, strongs in by_chapter.get(
                greek_key[1], {}
            ).get(greek_key[2], []):
                merged.append(
                    {
                        "position": len(merged) + 1,
                        "source": {
                            "chapter": greek_key[1],
                            "verse": greek_key[2],
                        },
                        "text": text,
                        "function": function,
                        "lemma": lemma,
                        "strongs": strongs,
                    }
                )
        result[verse] = merged
    return result


def load_hebrew_words_chapter(
    dataset: Dataset, book_number: int, chapter: int
) -> dict[int, list[tuple[int, str, str, str]]]:
    """Load UXLC word-level data for one Old Testament chapter.

    Returns a mapping from verse number to tuples of
    ``(word_index, kind, text, note)``. ``kind`` is ``w`` (written form),
    ``q`` (qere) or ``k`` (ketiv). Ketiv and qere share a ``word_index``.
    """
    if not is_old_testament(book_number):
        return {}
    osis_name = next(
        (
            name
            for name, number in dataset.osis_to_bnumber.items()
            if number == book_number
        ),
        None,
    )
    if osis_name is None:
        return {}

    words: dict[int, list[tuple[int, str, str, str]]] = {}
    with HEBREW_WORDS_PATH.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            if (
                row.get("osis_book") != osis_name
                or row.get("chapter") != str(chapter)
            ):
                continue
            try:
                verse = int(row["verse"])
                word_index = int(row["word_index"])
            except (KeyError, TypeError, ValueError):
                continue
            words.setdefault(verse, []).append(
                (
                    word_index,
                    row.get("kind", "w"),
                    row.get("text", ""),
                    row.get("note", ""),
                )
            )
    for verse in words:
        words[verse].sort(key=lambda item: (item[0], item[1]))
    return words


def load_hebrew_words_for_fsb_chapter(
    dataset: Dataset, book_number: int, chapter: int
) -> dict[int, list[tuple[int, str, str, str]]]:
    """Load UXLC word-level data keyed by FSB verse number.

    The FSB chapter may use another UXLC chapter, and a single FSB verse may
    combine several UXLC verses. The returned word indices are the original
    indices within each UXLC verse.
    """
    if not is_old_testament(book_number):
        return {}
    fsb_verses = [
        verse
        for verse, _text in dataset.books[book_number].chapters.get(chapter, ())
    ]
    uxlc_keys = {
        uxlc_key
        for verse in fsb_verses
        for uxlc_key in dataset.hebrew_mapping.uxlc_verses_for_fsb(
            (book_number, chapter, verse)
        )
    }
    words_by_uxlc: dict[
        VerseKey, list[tuple[int, str, str, str]]
    ] = {}
    if uxlc_keys:
        with HEBREW_WORDS_PATH.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            for row in reader:
                try:
                    key = (
                        int(row["fsb_bnumber"]),
                        int(row["chapter"]),
                        int(row["verse"]),
                        int(row["word_index"]),
                    )
                except (KeyError, TypeError, ValueError):
                    continue
                uxlc_key = key[:3]
                if uxlc_key not in uxlc_keys:
                    continue
                words_by_uxlc.setdefault(uxlc_key, []).append(
                    (
                        key[3],
                        row.get("kind", "w"),
                        row.get("text", ""),
                        row.get("note", ""),
                    )
                )
    for uxlc_key in words_by_uxlc:
        words_by_uxlc[uxlc_key].sort(key=lambda item: (item[0], item[1]))

    result: dict[int, list[tuple[int, str, str, str]]] = {}
    for verse in fsb_verses:
        merged: list[
            tuple[VerseKey, tuple[int, str, str, str]]
        ] = []
        for uxlc_key in dataset.hebrew_mapping.uxlc_verses_for_fsb(
            (book_number, chapter, verse)
        ):
            for item in words_by_uxlc.get(uxlc_key, []):
                merged.append((uxlc_key, item))
        merged.sort(key=lambda pair: (pair[0], pair[1][0], pair[1][1]))
        result[verse] = [item for _key, item in merged]
    return result


def load_hebrew_words_with_strongs_for_fsb_chapter(
    dataset: Dataset, book_number: int, chapter: int
) -> dict[int, list[dict]]:
    """Load UXLC words with Strong's data keyed by FSB verse number.

    Each word is a dict with ``word_index``, ``kind``, ``text``, ``note``,
    ``strongs`` and ``dstrong``. Strong's data is keyed by word position, so
    ketiv and qere share the same numbers. ``word_index`` remains the original
    index within the UXLC verse, while the unified ``source``
    (``{"chapter": ..., "verse": ...}``) and the 1-based ``position`` remove
    any ambiguity when one FSB verse merges several UXLC verses.
    """
    if not is_old_testament(book_number):
        return {}
    fsb_verses = [
        verse
        for verse, _text in dataset.books[book_number].chapters.get(chapter, ())
    ]
    uxlc_keys = {
        uxlc_key
        for verse in fsb_verses
        for uxlc_key in dataset.hebrew_mapping.uxlc_verses_for_fsb(
            (book_number, chapter, verse)
        )
    }
    words_by_uxlc: dict[
        VerseKey, list[tuple[int, str, str, str]]
    ] = {}
    strongs_by_position: dict[tuple[VerseKey, int], tuple[str, str]] = {}
    if uxlc_keys:
        with HEBREW_WORDS_PATH.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            for row in reader:
                try:
                    key = (
                        int(row["fsb_bnumber"]),
                        int(row["chapter"]),
                        int(row["verse"]),
                        int(row["word_index"]),
                    )
                except (KeyError, TypeError, ValueError):
                    continue
                uxlc_key = key[:3]
                if uxlc_key not in uxlc_keys:
                    continue
                words_by_uxlc.setdefault(uxlc_key, []).append(
                    (
                        key[3],
                        row.get("kind", "w"),
                        row.get("text", ""),
                        row.get("note", ""),
                    )
                )
        with HEBREW_STRONGS_PATH.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            for row in reader:
                try:
                    key = (
                        int(row["fsb_bnumber"]),
                        int(row["chapter"]),
                        int(row["verse"]),
                        int(row["word_index"]),
                    )
                except (KeyError, TypeError, ValueError):
                    continue
                uxlc_key = key[:3]
                if uxlc_key not in uxlc_keys:
                    continue
                strongs_by_position[(uxlc_key, key[3])] = (
                    row.get("strongs", ""),
                    row.get("dstrong", ""),
                )
    for uxlc_key in words_by_uxlc:
        words_by_uxlc[uxlc_key].sort(key=lambda item: (item[0], item[1]))

    result: dict[int, list[dict]] = {}
    for verse in fsb_verses:
        merged: list[
            tuple[VerseKey, tuple[int, str, str, str]]
        ] = []
        for uxlc_key in dataset.hebrew_mapping.uxlc_verses_for_fsb(
            (book_number, chapter, verse)
        ):
            for item in words_by_uxlc.get(uxlc_key, []):
                merged.append((uxlc_key, item))
        merged.sort(key=lambda pair: (pair[0], pair[1][0], pair[1][1]))
        words: list[dict] = []
        for position, (uxlc_key, item) in enumerate(merged, start=1):
            strongs, dstrong = strongs_by_position.get(
                (uxlc_key, item[0]), ("", "")
            )
            words.append(
                {
                    "position": position,
                    "source": {
                        "chapter": uxlc_key[1],
                        "verse": uxlc_key[2],
                    },
                    "word_index": item[0],
                    "kind": item[1],
                    "text": item[2],
                    "note": item[3],
                    "strongs": strongs,
                    "dstrong": dstrong,
                }
            )
        result[verse] = words
    return result
