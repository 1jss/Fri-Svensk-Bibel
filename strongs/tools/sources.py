#!/usr/bin/env python3
"""Read FSB text and original-language words without the translation tools.

The module reads the project's data files directly and intentionally does not
import ``scripts/biblelib.py``. That keeps the Strong's reference index
independent from the translation workflow.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import pickle
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from books import (
    Book,
    build_aliases,
    resolve_book,
    short_book_name,
    split_chapter_reference,
    split_verse_reference,
)

ROOT = Path(
    os.environ.get("STRONGS_FSB_ROOT", Path(__file__).resolve().parents[2])
).resolve()
FSB_PATH = ROOT / "data" / "bibles" / "FSB.xml"
GREEK_MORPH_PATH = ROOT / "data" / "greek" / "nestle1904-morph.tsv"
GREEK_MAPPING_PATH = ROOT / "data" / "greek" / "nestle_to_fsb.tsv"
GREEK_BOOK_MAP_PATH = ROOT / "data" / "greek" / "osis_to_fsb.json"
HEBREW_STRONGS_PATH = ROOT / "data" / "hebrew" / "strongs.tsv"
HEBREW_WORDS_PATH = ROOT / "data" / "hebrew" / "uxlc-words.tsv"
HEBREW_MAPPING_PATH = ROOT / "data" / "hebrew" / "uxlc_to_fsb.tsv"
HEBREW_BOOK_MAP_PATH = ROOT / "data" / "hebrew" / "osis_to_fsb.json"


@dataclass(frozen=True)
class SourceWord:
    """One word in the original-language text."""

    id: str
    testament: str
    book: int
    chapter: int
    verse: int
    position: int
    form: str
    lemma: str
    strongs: str
    strongs_root: str
    morph: str
    kind: str = "w"
    disambiguated: str = ""

    @property
    def display_strongs(self) -> str:
        return self.disambiguated or self.strongs_root or self.strongs


FUNCTION_MORPH_PREFIXES = ("T-", "P-", "R-", "X-")
FUNCTION_MORPH_VALUES = {"CONJ", "PREP", "PRT", "INJ"}


def is_function_word(word: SourceWord) -> bool:
    """Return True for Greek function words that should not sync alone.

    Articles, pronouns, conjunctions and particles are often linked together
    with a content word to the same Swedish span. A single function word is
    too ambiguous to propagate on its own, so auto-sync waits until the head
    word is part of the same span. Hebrew prefixes are attached to the word in
    UXLC, so Hebrew words are treated as content words.
    """
    if word.testament != "G":
        return False
    morph = (word.morph or "").upper()
    if not morph:
        return False
    if morph in FUNCTION_MORPH_VALUES:
        return True
    return any(morph.startswith(prefix) for prefix in FUNCTION_MORPH_PREFIXES)


@dataclass
class FsbData:
    books: dict[int, Book]
    verses: dict[tuple[int, int, int], str]
    aliases: dict[str, int]
    non_nfc_verses: set[tuple[int, int, int]]

    def resolve_verse_ref(self, value: str) -> tuple[int, int, int]:
        book_raw, chapter, verse = split_verse_reference(value)
        book = resolve_book(self.aliases, book_raw)
        if book not in self.books:
            raise ValueError(f"boken {book} finns inte i FSB")
        if chapter not in self.books[book].chapters:
            raise ValueError(f"{short_book_name(book)} har inget kapitel {chapter}")
        if verse not in self.books[book].chapters[chapter]:
            raise ValueError(
                f"{short_book_name(book)} {chapter} har ingen vers {verse}"
            )
        return book, chapter, verse

    def resolve_chapter_ref(self, value: str) -> tuple[int, int]:
        book_raw, chapter = split_chapter_reference(value)
        book = resolve_book(self.aliases, book_raw)
        if book not in self.books:
            raise ValueError(f"boken {book} finns inte i FSB")
        if chapter not in self.books[book].chapters:
            raise ValueError(f"{short_book_name(book)} har inget kapitel {chapter}")
        return book, chapter

    def verse_text(self, book: int, chapter: int, verse: int) -> str:
        try:
            return self.verses[(book, chapter, verse)]
        except KeyError as exc:
            raise ValueError(
                f"versen {short_book_name(book)} {chapter}:{verse} finns inte"
            ) from exc

    def chapter_verses(self, book: int, chapter: int) -> tuple[int, ...]:
        try:
            return self.books[book].chapters[chapter]
        except KeyError as exc:
            raise ValueError(
                f"{short_book_name(book)} har inget kapitel {chapter}"
            ) from exc

    def label(self, book: int, chapter: int, verse: int) -> str:
        return f"{short_book_name(book)} {chapter}:{verse}"

    def chapter_label(self, book: int, chapter: int) -> str:
        return f"{short_book_name(book)} {chapter}"


def _int(value: str) -> int:
    return int((value or "").strip())


def lexical_strongs(value: str) -> str:
    """Return the first lexical number from a possibly compound Strong's value.

    Nestle's morphology uses values such as ``1080&5656``; the first part is the
    lexical Strong's number and the second is a form/grammar number.
    """
    for part in (value or "").replace("&", ",").split(","):
        part = part.strip()
        if part:
            return part
    return ""


# On-disk cache for the expensive source parsing. Parsing FSB.xml and the
# original-language TSV files takes noticeably longer than reading a pickle, so
# the parsed structures are stored in ``strongs/build/cache`` keyed by a
# fingerprint of the input files. The in-process ``lru_cache`` still guarantees
# that each dataset is loaded at most once per process.
CACHE_FORMAT_VERSION = 1
CACHE_DIR_ENV = "STRONGS_CACHE_DIR"
CACHE_DISABLE_ENV = "STRONGS_NO_CACHE"
_CACHE_MISS = object()
_TRUE_ENV_VALUES = {"1", "true", "yes", "on"}


def _cache_disabled() -> bool:
    return os.environ.get(CACHE_DISABLE_ENV, "").strip().lower() in _TRUE_ENV_VALUES


def _cache_directory() -> Path | None:
    if _cache_disabled():
        return None
    override = os.environ.get(CACHE_DIR_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    return ROOT / "strongs" / "build" / "cache"


def _absolute_path(path: Path) -> str:
    return str(Path(path).expanduser().resolve())


def _file_signature(paths: tuple[Path, ...]) -> list[tuple[str, int, int]] | None:
    """Return ``(absolute path, mtime_ns, size)`` for every input file.

    Returns ``None`` if any input is missing; callers then parse without
    touching the cache.
    """
    signature: list[tuple[str, int, int]] = []
    for path in paths:
        try:
            stat = Path(path).stat()
        except OSError:
            return None
        signature.append((_absolute_path(path), stat.st_mtime_ns, stat.st_size))
    return signature


def _cache_digest(name: str, files: list[tuple[str, int, int]]) -> str:
    payload = json.dumps(
        {
            "version": CACHE_FORMAT_VERSION,
            "name": name,
            "files": files,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _read_cache(cache_file: Path, digest: str) -> Any:
    try:
        with cache_file.open("rb") as handle:
            payload = pickle.load(handle)
        if not isinstance(payload, dict):
            return _CACHE_MISS
        if payload.get("version") != CACHE_FORMAT_VERSION:
            return _CACHE_MISS
        if payload.get("digest") != digest:
            return _CACHE_MISS
        return payload["data"]
    except Exception:
        # Corrupt, truncated, old or unreadable cache: parse and rewrite.
        return _CACHE_MISS


def _write_cache(
    cache_file: Path,
    digest: str,
    files: list[tuple[str, int, int]],
    data: Any,
) -> None:
    temporary: Path | None = None
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache_file.with_name(f"{cache_file.name}.{os.getpid()}.tmp")
        with temporary.open("wb") as handle:
            pickle.dump(
                {
                    "version": CACHE_FORMAT_VERSION,
                    "digest": digest,
                    "files": files,
                    "data": data,
                },
                handle,
                protocol=pickle.HIGHEST_PROTOCOL,
            )
        os.replace(temporary, cache_file)
    except Exception:
        # A read-only or otherwise unusable cache directory must never make a
        # command fail; the parsed data is still returned to the caller.
        if temporary is not None:
            try:
                temporary.unlink()
            except OSError:
                pass


def _load_cached(
    name: str,
    paths: tuple[Path, ...],
    parse: Callable[[], Any],
) -> Any:
    files = _file_signature(paths)
    cache_file: Path | None = None
    digest = ""
    directory = _cache_directory()
    if files is not None and directory is not None:
        digest = _cache_digest(name, files)
        cache_file = directory / f"{name}-{digest}.pkl"
        cached = _read_cache(cache_file, digest)
        if cached is not _CACHE_MISS:
            return cached

    data = parse()

    if files is not None and cache_file is not None:
        _write_cache(cache_file, digest, files, data)
    return data


@lru_cache(maxsize=1)
def load_osis_maps() -> dict[str, int]:
    return _load_cached(
        "osis-maps",
        (GREEK_BOOK_MAP_PATH, HEBREW_BOOK_MAP_PATH),
        _parse_osis_maps,
    )


def _parse_osis_maps() -> dict[str, int]:
    mapping: dict[str, int] = {}
    for path in (GREEK_BOOK_MAP_PATH, HEBREW_BOOK_MAP_PATH):
        if path.exists():
            mapping.update(
                {
                    name: int(number)
                    for name, number in json.loads(
                        path.read_text(encoding="utf-8")
                    ).items()
                }
            )
    return mapping


@lru_cache(maxsize=1)
def load_fsb() -> FsbData:
    return _load_cached(
        "fsb",
        (FSB_PATH, GREEK_BOOK_MAP_PATH, HEBREW_BOOK_MAP_PATH),
        _parse_fsb,
    )


def _parse_fsb() -> FsbData:
    root = ET.parse(FSB_PATH).getroot()
    books: dict[int, Book] = {}
    verses: dict[tuple[int, int, int], str] = {}
    non_nfc: set[tuple[int, int, int]] = set()

    for element in root.findall("BIBLEBOOK"):
        number = _int(element.get("bnumber", "0"))
        chapters: dict[int, tuple[int, ...]] = {}
        for chapter_element in element.findall("CHAPTER"):
            chapter = _int(chapter_element.get("cnumber", "0"))
            verse_numbers: list[int] = []
            for verse_element in chapter_element.findall("VERS"):
                verse = _int(verse_element.get("vnumber", "0"))
                raw = "".join(verse_element.itertext()).strip()
                normalized = unicodedata.normalize("NFC", raw)
                if normalized != raw:
                    non_nfc.add((number, chapter, verse))
                verses[(number, chapter, verse)] = normalized
                verse_numbers.append(verse)
            chapters[chapter] = tuple(verse_numbers)
        books[number] = Book(
            number=number,
            name=element.get("bname", ""),
            swedish_name=element.get("bsname", ""),
            chapters=chapters,
        )

    return FsbData(
        books=books,
        verses=verses,
        aliases=build_aliases(books, load_osis_maps()),
        non_nfc_verses=non_nfc,
    )


@lru_cache(maxsize=1)
def load_greek_mapping() -> dict[tuple[int, int, int], tuple[tuple[int, int], ...]]:
    return _load_cached(
        "greek-mapping",
        (GREEK_MAPPING_PATH,),
        _parse_greek_mapping,
    )


def _parse_greek_mapping() -> dict[tuple[int, int, int], tuple[tuple[int, int], ...]]:
    mapping: dict[tuple[int, int, int], list[tuple[int, int]]] = {}
    with GREEK_MAPPING_PATH.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            fsb_chapter = (row.get("fsb_chapter") or "").strip()
            fsb_verse = (row.get("fsb_verse") or "").strip()
            greek_chapter = (row.get("greek_chapter") or "").strip()
            greek_verse = (row.get("greek_verse") or "").strip()
            if not (fsb_chapter and fsb_verse and greek_chapter and greek_verse):
                continue
            key = (int(row["book"]), int(fsb_chapter), int(fsb_verse))
            mapping.setdefault(key, []).append(
                (int(greek_chapter), int(greek_verse))
            )
    return {key: tuple(value) for key, value in mapping.items()}


@lru_cache(maxsize=1)
def load_greek_morph() -> dict[tuple[int, int, int], tuple[SourceWord, ...]]:
    return _load_cached(
        "greek-morph",
        (GREEK_MORPH_PATH, GREEK_BOOK_MAP_PATH, HEBREW_BOOK_MAP_PATH),
        _parse_greek_morph,
    )


def _parse_greek_morph() -> dict[tuple[int, int, int], tuple[SourceWord, ...]]:
    osis_to_bnumber = load_osis_maps()
    grouped: dict[tuple[int, int, int], list[SourceWord]] = {}
    counters: dict[tuple[int, int, int], int] = {}

    with GREEK_MORPH_PATH.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            bcv = (row.get("BCV") or "").strip()
            if not bcv:
                continue
            try:
                book_name, chapter_verse = bcv.rsplit(maxsplit=1)
                chapter_text, verse_text = chapter_verse.split(":", 1)
                chapter = int(chapter_text)
                verse = int(verse_text)
            except (ValueError, IndexError):
                continue
            book = osis_to_bnumber.get(book_name)
            if book is None:
                continue
            key = (book, chapter, verse)
            counters[key] = counters.get(key, 0) + 1
            position = counters[key]
            strongs = (row.get("strongs") or "").strip()
            grouped.setdefault(key, []).append(
                SourceWord(
                    id=f"G:{book}:{chapter}:{verse}:{position}",
                    testament="G",
                    book=book,
                    chapter=chapter,
                    verse=verse,
                    position=position,
                    form=(row.get("text") or "").strip(),
                    lemma=(row.get("lemma") or "").strip(),
                    strongs=strongs,
                    strongs_root=lexical_strongs(strongs),
                    morph=(row.get("form_morph") or row.get("func_morph") or "").strip(),
                )
            )
    return {key: tuple(value) for key, value in grouped.items()}


@lru_cache(maxsize=1)
def load_hebrew_words() -> dict[tuple[str, int, int, int, str], str]:
    return _load_cached(
        "hebrew-words",
        (HEBREW_WORDS_PATH,),
        _parse_hebrew_words,
    )


def _parse_hebrew_words() -> dict[tuple[str, int, int, int, str], str]:
    words: dict[tuple[str, int, int, int, str], str] = {}
    with HEBREW_WORDS_PATH.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            try:
                key = (
                    (row.get("osis_book") or "").strip(),
                    int(row["chapter"]),
                    int(row["verse"]),
                    int(row["word_index"]),
                    (row.get("kind") or "w").strip() or "w",
                )
            except (KeyError, ValueError):
                continue
            words[key] = (row.get("text") or "").strip()
    return words


@lru_cache(maxsize=1)
def load_hebrew_strongs() -> dict[tuple[int, int, int], tuple[SourceWord, ...]]:
    return _load_cached(
        "hebrew-strongs",
        (HEBREW_STRONGS_PATH, HEBREW_WORDS_PATH),
        _parse_hebrew_strongs,
    )


def _parse_hebrew_strongs() -> dict[tuple[int, int, int], tuple[SourceWord, ...]]:
    words = load_hebrew_words()
    grouped: dict[tuple[int, int, int], list[SourceWord]] = {}
    with HEBREW_STRONGS_PATH.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            try:
                book = int(row["fsb_bnumber"])
                chapter = int(row["chapter"])
                verse = int(row["verse"])
                position = int(row["word_index"])
            except (KeyError, ValueError):
                continue
            osis_book = (row.get("osis_book") or "").strip()
            kind = (row.get("kind") or "w").strip() or "w"
            strongs = (row.get("strongs") or "").strip()
            disambiguated = (row.get("dstrong") or "").strip()
            form = words.get(
                (osis_book, chapter, verse, position, kind),
                words.get((osis_book, chapter, verse, position, "w"), ""),
            )
            grouped.setdefault((book, chapter, verse), []).append(
                SourceWord(
                    id=f"H:{book}:{chapter}:{verse}:{position}",
                    testament="H",
                    book=book,
                    chapter=chapter,
                    verse=verse,
                    position=position,
                    form=form,
                    lemma="",
                    strongs=strongs,
                    strongs_root=disambiguated or strongs,
                    morph="",
                    kind=kind,
                    disambiguated=disambiguated,
                )
            )
    return {
        key: tuple(sorted(value, key=lambda word: word.position))
        for key, value in grouped.items()
    }


@lru_cache(maxsize=1)
def load_hebrew_mapping() -> dict[tuple[int, int, int], tuple[tuple[int, int], ...]]:
    return _load_cached(
        "hebrew-mapping",
        (HEBREW_MAPPING_PATH,),
        _parse_hebrew_mapping,
    )


def _parse_hebrew_mapping() -> dict[tuple[int, int, int], tuple[tuple[int, int], ...]]:
    mapping: dict[tuple[int, int, int], list[tuple[int, int]]] = {}
    with HEBREW_MAPPING_PATH.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            fsb_chapter = (row.get("fsb_chapter") or "").strip()
            fsb_verse = (row.get("fsb_verse") or "").strip()
            uxlc_chapter = (row.get("uxlc_chapter") or "").strip()
            uxlc_verse = (row.get("uxlc_verse") or "").strip()
            if not (fsb_chapter and fsb_verse and uxlc_chapter and uxlc_verse):
                continue
            key = (int(row["book"]), int(fsb_chapter), int(fsb_verse))
            mapping.setdefault(key, []).append(
                (int(uxlc_chapter), int(uxlc_verse))
            )
    return {key: tuple(value) for key, value in mapping.items()}


def source_words_for_ref(book: int, chapter: int, verse: int) -> tuple[SourceWord, ...]:
    """Return all original-language words for one FSB verse, in source order."""
    if 40 <= book <= 66:
        words: list[SourceWord] = []
        for greek_chapter, greek_verse in load_greek_mapping().get(
            (book, chapter, verse), ()
        ):
            words.extend(
                load_greek_morph().get((book, greek_chapter, greek_verse), ())
            )
        return tuple(words)

    if 1 <= book <= 39:
        words = []
        for uxlc_chapter, uxlc_verse in load_hebrew_mapping().get(
            (book, chapter, verse), ()
        ):
            words.extend(
                load_hebrew_strongs().get((book, uxlc_chapter, uxlc_verse), ())
            )
        return tuple(words)

    return ()


def source_words_by_id(
    book: int, chapter: int, verse: int
) -> dict[str, SourceWord]:
    return {word.id: word for word in source_words_for_ref(book, chapter, verse)}
