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
HEBREW_BOOK_MAP_PATH = ROOT / "data" / "hebrew" / "osis_to_fsb.json"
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
    11: ("1 kon", "1 konungaboken", "första konungaboken", "1 kings"),
    12: ("2 kon", "2 konungaboken", "andra konungaboken", "2 kings"),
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
    23: ("esa", "jesaja", "isaiah"),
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
    return Dataset(
        books=books,
        greek=_load_greek(),
        hebrew=_load_hebrew(),
        osis_to_bnumber=osis_to_bnumber,
        aliases=_build_aliases(books, osis_to_bnumber),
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
    for books 1–39.
    """
    book = dataset.books[book_number]
    fsb_rows = book.chapters.get(chapter)
    if fsb_rows is None:
        raise KeyError(f"kapitlet {book_number}:{chapter} finns inte i FSB")
    source_rows = (
        dataset.hebrew.get((book_number, chapter), {})
        if is_old_testament(book_number)
        else dataset.greek.get((book_number, chapter), {})
    )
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
