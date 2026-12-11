#!/usr/bin/env python3
"""Build Hebrew word-level and verse-level TSV files from the UXLC XML source.

The authoritative source is the Unicode/XML Leningrad Codex (UXLC) from
tanach.us. It is distributed as ``Tanach.xml.zip``. We extract only the
biblical text from the book files. Images, pages and the site's look-and-feel
are not used or redistributed.

Usage::

    # First time, from the official zip (download it yourself):
    python3 scripts/parse_hebrew.py --source-zip /path/to/Tanach.xml.zip --verify-source

    # Rebuild the verse-level file from the vendored word-level file:
    python3 scripts/parse_hebrew.py

    # Build and validate the FSB/UXLC verse mapping:
    python3 scripts/parse_hebrew.py --write-mapping
    python3 scripts/parse_hebrew.py --validate-mapping

The word-level file keeps the UXLC text, including ketiv and qere readings.
The verse-level file uses the qere reading where one exists, otherwise the
written form. Transcription notes (``<x>``) are stored in the ``note`` column
and are never part of the verse text.

Output files:

    data/hebrew/uxlc-words.tsv    word-level, tab-delimited
    data/hebrew/uxlc-verses.tsv   verse-level, tab-delimited
    data/hebrew/uxlc_to_fsb.tsv   FSB/UXLC verse mapping (--write-mapping)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from collections import OrderedDict
from pathlib import Path

from biblelib import (
    HEBREW_MAPPING_PATH,
    build_hebrew_verse_mapping_from_keys,
    load_hebrew_mapping,
    save_hebrew_mapping,
    validate_hebrew_mapping,
)

ROOT = Path(__file__).resolve().parents[1]
WORDS = ROOT / "data/hebrew/uxlc-words.tsv"
VERSES = ROOT / "data/hebrew/uxlc-verses.tsv"
BOOK_MAP = ROOT / "data/hebrew/osis_to_fsb.json"
FSB = ROOT / "data/bibles/FSB.xml"

EXPECTED_ZIP_SHA256 = "423469bdcc4bfe36d7666f8e76fbd02c1674d77469093c06cee9779c0fba83e3"

WORD_COLUMNS = (
    "osis_book",
    "fsb_bnumber",
    "chapter",
    "verse",
    "word_index",
    "kind",
    "text",
    "note",
)
VERSE_COLUMNS = ("osis_book", "fsb_bnumber", "chapter", "verse", "text")

# UXLC book filename, OSIS abbreviation and FSB book number (Protestant canon).
# The UXLC ``number`` element follows the Hebrew order, which is not the same
# as the Swedish/Protestant order, so the mapping is explicit.
UXLC_BOOKS: tuple[tuple[str, str, int], ...] = (
    ("Genesis", "Gen", 1),
    ("Exodus", "Exod", 2),
    ("Leviticus", "Lev", 3),
    ("Numbers", "Num", 4),
    ("Deuteronomy", "Deut", 5),
    ("Joshua", "Josh", 6),
    ("Judges", "Judg", 7),
    ("Ruth", "Ruth", 8),
    ("Samuel_1", "1Sam", 9),
    ("Samuel_2", "2Sam", 10),
    ("Kings_1", "1Kgs", 11),
    ("Kings_2", "2Kgs", 12),
    ("Chronicles_1", "1Chr", 13),
    ("Chronicles_2", "2Chr", 14),
    ("Ezra", "Ezra", 15),
    ("Nehemiah", "Neh", 16),
    ("Esther", "Esth", 17),
    ("Job", "Job", 18),
    ("Psalms", "Ps", 19),
    ("Proverbs", "Prov", 20),
    ("Ecclesiastes", "Eccl", 21),
    ("Song_of_Songs", "Song", 22),
    ("Isaiah", "Isa", 23),
    ("Jeremiah", "Jer", 24),
    ("Lamentations", "Lam", 25),
    ("Ezekiel", "Ezek", 26),
    ("Daniel", "Dan", 27),
    ("Hosea", "Hos", 28),
    ("Joel", "Joel", 29),
    ("Amos", "Amos", 30),
    ("Obadiah", "Obad", 31),
    ("Jonah", "Jonah", 32),
    ("Micah", "Mic", 33),
    ("Nahum", "Nah", 34),
    ("Habakkuk", "Hab", 35),
    ("Zephaniah", "Zeph", 36),
    ("Haggai", "Hag", 37),
    ("Zechariah", "Zech", 38),
    ("Malachi", "Mal", 39),
)

MAQQEF = "\u05be"
STRUCTURAL_TAGS = {"pe", "samekh", "reversednun", "x"}
RANK = {"k": 1, "w": 2, "q": 3}


def check_book_map() -> str | None:
    """Check that the explicit UXLC table and the shared JSON map agree."""
    if not BOOK_MAP.exists():
        return f"Saknar bokmappning: {BOOK_MAP}"
    mapping = {
        name: int(number)
        for name, number in json.loads(BOOK_MAP.read_text(encoding="utf-8")).items()
    }
    for _, osis, bnumber in UXLC_BOOKS:
        if mapping.get(osis) != bnumber:
            return (
                f"Bokmappningen stämmer inte för {osis}: "
                f"JSON säger {mapping.get(osis)}, koden säger {bnumber}"
            )
    return None


def clean_text(value: str) -> str:
    """Collapse XML whitespace without touching Hebrew combining marks."""
    return re.sub(r"\s+", " ", value).strip()


def extract_text(element: ET.Element) -> tuple[str, list[str]]:
    """Return an element's text and any nested transcription notes.

    ``<x>`` elements hold transcription notes and must not become part of the
    reading text. ``<s>`` elements only add text decorations, so their text is
    included. Tails are part of the surrounding word and are kept.
    """
    parts: list[str] = []
    notes: list[str] = []
    if element.text:
        parts.append(element.text)
    for child in element:
        if child.tag == "x":
            note = clean_text(child.text or "")
            if note:
                notes.append(note)
        else:
            text, child_notes = extract_text(child)
            parts.append(text)
            notes.extend(child_notes)
        if child.tail:
            parts.append(child.tail)
    return clean_text("".join(parts)), notes


def verse_words(verse: ET.Element) -> list[dict[str, object]]:
    """Return word rows for one verse.

    Ketiv and qere share a ``word_index`` because they are two readings of the
    same textual position. A ketiv without a qere is kept as the only reading.
    """
    rows: list[dict[str, object]] = []
    position = 0
    children = list(verse)
    index = 0
    while index < len(children):
        child = children[index]
        tag = child.tag
        if tag in STRUCTURAL_TAGS:
            index += 1
            continue

        if tag == "k":
            text, notes = extract_text(child)
            position += 1
            if text:
                rows.append(
                    {
                        "word_index": position,
                        "kind": "k",
                        "text": text,
                        "note": ";".join(notes),
                    }
                )
            next_is_qere = index + 1 < len(children) and children[index + 1].tag == "q"
            if next_is_qere:
                qere = children[index + 1]
                qtext, qnotes = extract_text(qere)
                if qtext:
                    rows.append(
                        {
                            "word_index": position,
                            "kind": "q",
                            "text": qtext,
                            "note": ";".join(qnotes),
                        }
                    )
                index += 2
                continue
            index += 1
            continue

        if tag in ("w", "q"):
            text, notes = extract_text(child)
            position += 1
            if text:
                rows.append(
                    {
                        "word_index": position,
                        "kind": tag,
                        "text": text,
                        "note": ";".join(notes),
                    }
                )
            index += 1
            continue

        index += 1

    return rows


def verse_text(rows: list[dict[str, object]]) -> str:
    """Join word rows into a verse, preferring qere over ketiv.

    A word ending in maqqef is joined to the next word without a space, which
    matches the UXLC text files and normal Hebrew typesetting.
    """
    chosen: dict[int, dict[str, object]] = {}
    for row in rows:
        text = str(row["text"])
        if not text:
            continue
        index = int(row["word_index"])
        current = chosen.get(index)
        if current is None or RANK[str(row["kind"])] > RANK[str(current["kind"])]:
            chosen[index] = row

    parts = [str(chosen[index]["text"]) for index in sorted(chosen)]
    text = ""
    for part in parts:
        if not text:
            text = part
        elif text.endswith(MAQQEF):
            text += part
        else:
            text += " " + part
    return clean_text(text)


def book_rows_from_zip(
    source_zip: Path,
) -> tuple[list[tuple[object, ...]], list[tuple[object, ...]]]:
    word_rows: list[tuple[object, ...]] = []
    verse_rows: list[tuple[object, ...]] = []

    with zipfile.ZipFile(source_zip) as archive:
        names = set(archive.namelist())
        for filename, osis_book, bnumber in UXLC_BOOKS:
            member = f"Books/{filename}.xml"
            if member not in names:
                raise ValueError(f"saknar {member} i {source_zip}")
            root = ET.fromstring(archive.read(member))
            book = root.find(".//book")
            if book is None:
                raise ValueError(f"{member} saknar <book>")
            for chapter in book.findall("c"):
                chapter_number = int(chapter.get("n", "0"))
                for verse in chapter.findall("v"):
                    verse_number = int(verse.get("n", "0"))
                    rows = verse_words(verse)
                    for row in rows:
                        word_rows.append(
                            (
                                osis_book,
                                bnumber,
                                chapter_number,
                                verse_number,
                                row["word_index"],
                                row["kind"],
                                row["text"],
                                row["note"],
                            )
                        )
                    verse_rows.append(
                        (
                            osis_book,
                            bnumber,
                            chapter_number,
                            verse_number,
                            verse_text(rows),
                        )
                    )

    return word_rows, verse_rows


def read_word_rows(path: Path) -> list[dict[str, object]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != WORD_COLUMNS:
            raise ValueError(
                f"{path} har fel kolumner; förväntade {WORD_COLUMNS}"
            )
        rows: list[dict[str, object]] = []
        for line_number, row in enumerate(reader, start=2):
            try:
                rows.append(
                    {
                        "osis_book": row["osis_book"],
                        "fsb_bnumber": int(row["fsb_bnumber"]),
                        "chapter": int(row["chapter"]),
                        "verse": int(row["verse"]),
                        "word_index": int(row["word_index"]),
                        "kind": row["kind"],
                        "text": row["text"],
                        "note": row["note"],
                    }
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"{path}:{line_number}: {exc}") from exc
    return rows


def verse_rows_from_words(
    rows: list[dict[str, object]],
) -> list[tuple[object, ...]]:
    grouped: OrderedDict[tuple[str, int, int, int], list[dict[str, object]]] = (
        OrderedDict()
    )
    for row in rows:
        key = (
            str(row["osis_book"]),
            int(row["fsb_bnumber"]),
            int(row["chapter"]),
            int(row["verse"]),
        )
        grouped.setdefault(key, []).append(row)

    verse_rows: list[tuple[object, ...]] = []
    for (osis_book, bnumber, chapter, verse), words in grouped.items():
        verse_rows.append(
            (osis_book, bnumber, chapter, verse, verse_text(words))
        )
    return verse_rows


def write_tsv(path: Path, columns: tuple[str, ...], rows: list[tuple[object, ...]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


def parse_fsb_ot() -> dict[tuple[int, int, int], str]:
    root = ET.parse(FSB).getroot()
    verses: dict[tuple[int, int, int], str] = {}
    for book in root.findall("BIBLEBOOK"):
        bnumber = int(book.get("bnumber", "0"))
        if bnumber < 1 or bnumber > 39:
            continue
        for chapter in book.findall("CHAPTER"):
            chapter_number = int(chapter.get("cnumber", "0"))
            for verse in chapter.findall("VERS"):
                verse_number = int(verse.get("vnumber", "0"))
                verses[(bnumber, chapter_number, verse_number)] = "".join(
                    verse.itertext()
                )
    return verses


def fsb_verse_keys(
    verses: dict[tuple[int, int, int], str],
) -> dict[int, list[tuple[int, int, int]]]:
    keys: dict[int, list[tuple[int, int, int]]] = {}
    for book, chapter, verse in verses:
        keys.setdefault(book, []).append((book, chapter, verse))
    return {book: sorted(values) for book, values in keys.items()}


def hebrew_verse_keys(
    verse_rows: list[tuple[object, ...]],
) -> dict[int, list[tuple[int, int, int]]]:
    keys: dict[int, list[tuple[int, int, int]]] = {}
    for row in verse_rows:
        book = int(row[1])
        chapter = int(row[2])
        verse = int(row[3])
        keys.setdefault(book, []).append((book, chapter, verse))
    return {book: sorted(values) for book, values in keys.items()}


def format_mapping_key(key: tuple[int, int, int] | None) -> str:
    return "-" if key is None else f"{key[0]}:{key[1]}:{key[2]}"


def format_mapping_report(report: dict, details: bool) -> list[str]:
    counts = report["counts"]
    lines = [
        "Versmappning UXLC -> FSB",
        f"  rader:              {counts['rows']}",
        f"  FSB-verser:         {counts['fsb_verses']} "
        f"({counts['mapped_fsb']} mappade)",
        f"  UXLC-verser:        {counts['uxlc_verses']} "
        f"({counts['mapped_uxlc']} mappade)",
        f"  en-till-en:         {counts['one_to_one']}",
        f"  flerversmappningar: {counts['multi']}",
        f"  FSB utan UXLC:      {counts['fsb_only']}",
        f"  UXLC utan FSB:      {counts['uxlc_only']}",
    ]
    limit = None if details else 20

    def add_keys(label: str, keys: list, formatter=format_mapping_key) -> None:
        if not keys:
            return
        lines.append("")
        lines.append(label)
        for key in keys[:limit]:
            lines.append(f"  {formatter(key)}")
        if limit is not None and len(keys) > limit:
            lines.append(f"  ... och {len(keys) - limit} fler")

    add_keys("FSB-verser som saknas i mappningen:", report["missing_fsb"])
    add_keys("UXLC-verser som saknas i mappningen:", report["missing_uxlc"])
    add_keys("FSB-nycklar i mappningen som inte finns i FSB:", report["extra_fsb"])
    add_keys(
        "UXLC-nycklar i mappningen som inte finns i UXLC:",
        report["extra_uxlc"],
    )
    add_keys(
        "Dubblerade mappningsrader:",
        report["duplicates"],
        formatter=lambda pair: (
            f"{format_mapping_key(pair[0])} -> {format_mapping_key(pair[1])}"
        ),
    )
    if report["relation_errors"]:
        lines.append("")
        lines.append("Rader med fel relation:")
        for item in report["relation_errors"][:limit]:
            lines.append(
                f"  {format_mapping_key(item['fsb'])} -> "
                f"{format_mapping_key(item['uxlc'])}: "
                f"{item['declared']!r} (förväntade {item['expected']!r})"
            )
        if limit is not None and len(report["relation_errors"]) > limit:
            lines.append(
                f"  ... och {len(report['relation_errors']) - limit} fler"
            )
    if report["ambiguous"]:
        lines.append("")
        lines.append("Flerversmappningar utan förklaring:")
        for item in report["ambiguous"][:limit]:
            lines.append(
                f"  {format_mapping_key(item['fsb'])} -> "
                f"{format_mapping_key(item['uxlc'])}"
            )
        if limit is not None and len(report["ambiguous"]) > limit:
            lines.append(f"  ... och {len(report['ambiguous']) - limit} fler")
    lines.append("")
    if report["valid"]:
        lines.append("Mappningen är giltig.")
    else:
        lines.append("Mappningen är INTE giltig:")
        for error in report["errors"]:
            lines.append(f"  - {error}")
    for warning in report["warnings"]:
        lines.append(f"Varning: {warning}")
    return lines


def compare_with_fsb(
    verse_rows: list[tuple[object, ...]], details: bool
) -> list[str]:
    fsb = parse_fsb_ot()
    hebrew = {
        (int(row[1]), int(row[2]), int(row[3])): str(row[4])
        for row in verse_rows
    }
    fsb_keys = set(fsb)
    hebrew_keys = set(hebrew)
    missing_in_hebrew = sorted(fsb_keys - hebrew_keys)
    missing_in_fsb = sorted(hebrew_keys - fsb_keys)
    empty_hebrew = sorted(
        key for key, text in hebrew.items() if not text.strip()
    )

    lines = [
        f"FSB GT-nycklar: {len(fsb_keys)}",
        f"Hebreiska nycklar: {len(hebrew_keys)}",
        f"Tomma hebreiska verser: {len(empty_hebrew)}",
        f"FSB-nycklar som saknas i hebreiskan: {len(missing_in_hebrew)}",
        f"Hebreiska nycklar som saknas i FSB: {len(missing_in_fsb)}",
        "",
        "Skillnaderna beror delvis på olika versnumrering (t.ex. Joel,",
        "Malaki, Psaltaren och Daniel). Den hebreiska filen behåller",
        "UXLC:s numrering. Kontrollera den kanoniska versmappningen med",
        "  python3 scripts/parse_hebrew.py --validate-mapping",
    ]
    limit = None if details else 30
    if missing_in_hebrew:
        lines.append("")
        lines.append("FSB-nycklar som saknas i hebreiskan:")
        for key in missing_in_hebrew[:limit]:
            lines.append(f"  {key}")
        if limit is not None and len(missing_in_hebrew) > limit:
            lines.append(f"  ... och {len(missing_in_hebrew) - limit} fler")
    if missing_in_fsb:
        lines.append("")
        lines.append("Hebreiska nycklar som saknas i FSB:")
        for key in missing_in_fsb[:limit]:
            lines.append(f"  {key}")
        if limit is not None and len(missing_in_fsb) > limit:
            lines.append(f"  ... och {len(missing_in_fsb) - limit} fler")
    if empty_hebrew:
        lines.append("")
        lines.append("Tomma hebreiska verser:")
        for key in empty_hebrew[:limit]:
            lines.append(f"  {key}")
        if limit is not None and len(empty_hebrew) > limit:
            lines.append(f"  ... och {len(empty_hebrew) - limit} fler")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-zip",
        type=Path,
        help="official Tanach.xml.zip from tanach.us; rebuild both TSV files",
    )
    parser.add_argument(
        "--verify-source",
        action="store_true",
        help="verify the SHA-256 checksum of --source-zip",
    )
    parser.add_argument(
        "--output-words",
        type=Path,
        default=WORDS,
        help=f"word-level output (default: {WORDS.relative_to(ROOT)})",
    )
    parser.add_argument(
        "--output-verses",
        type=Path,
        default=VERSES,
        help=f"verse-level output (default: {VERSES.relative_to(ROOT)})",
    )
    parser.add_argument(
        "--no-fsb-check",
        action="store_true",
        help="skip the comparison with FSB's Old Testament verse keys",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="print all FSB differences instead of the first 30",
    )
    parser.add_argument(
        "--mapping",
        type=Path,
        default=HEBREW_MAPPING_PATH,
        help=(
            "verse mapping file "
            f"(default: {HEBREW_MAPPING_PATH.relative_to(ROOT)})"
        ),
    )
    parser.add_argument(
        "--write-mapping",
        action="store_true",
        help="build the FSB/UXLC verse mapping from current verse keys",
    )
    parser.add_argument(
        "--validate-mapping",
        action="store_true",
        help="validate the verse mapping against FSB and UXLC verse keys",
    )
    args = parser.parse_args()

    map_error = check_book_map()
    if map_error:
        print(map_error, file=sys.stderr)
        return 1

    if args.verify_source and args.source_zip is None:
        print("--verify-source kräver --source-zip", file=sys.stderr)
        return 1

    if args.source_zip is not None:
        if not args.source_zip.exists():
            print(f"Saknar källfil: {args.source_zip}", file=sys.stderr)
            return 1
        if args.verify_source:
            digest = hashlib.sha256(args.source_zip.read_bytes()).hexdigest()
            if digest != EXPECTED_ZIP_SHA256:
                print(
                    "Källkontrollen misslyckades:\n"
                    f"  förväntade {EXPECTED_ZIP_SHA256}\n"
                    f"  fick      {digest}",
                    file=sys.stderr,
                )
                return 1
            print("Källkontroll OK")

        try:
            word_rows, verse_rows = book_rows_from_zip(args.source_zip)
        except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
            print(f"Kunde inte läsa källfilen: {exc}", file=sys.stderr)
            return 1
        write_tsv(args.output_words, WORD_COLUMNS, word_rows)
        write_tsv(args.output_verses, VERSE_COLUMNS, verse_rows)
        source_label = str(args.source_zip)
    else:
        if not args.output_words.exists():
            print(
                f"Saknar {args.output_words}. Ange --source-zip första gången.",
                file=sys.stderr,
            )
            return 1
        try:
            word_rows = read_word_rows(args.output_words)
        except (OSError, ValueError) as exc:
            print(f"Kunde inte läsa ordlistan: {exc}", file=sys.stderr)
            return 1
        verse_rows = verse_rows_from_words(word_rows)
        write_tsv(args.output_verses, VERSE_COLUMNS, verse_rows)
        source_label = str(args.output_words)

    print(f"Läste {source_label}")
    print(f"Skrev {args.output_verses.relative_to(ROOT)}")
    print(f"  böcker:  {len({row[1] for row in verse_rows})}")
    print(f"  verser:  {len(verse_rows)}")
    print(f"  ord:     {len(word_rows)}")

    mapping_exit_code = 0
    mapping = None
    if args.write_mapping or args.validate_mapping:
        fsb_keys = fsb_verse_keys(parse_fsb_ot())
        uxlc_keys = hebrew_verse_keys(verse_rows)
        fsb_key_set = {key for values in fsb_keys.values() for key in values}
        uxlc_key_set = {key for values in uxlc_keys.values() for key in values}
        if args.write_mapping:
            try:
                mapping = build_hebrew_verse_mapping_from_keys(
                    fsb_keys, uxlc_keys
                )
                save_hebrew_mapping(mapping, args.mapping)
            except (OSError, ValueError) as exc:
                print(
                    f"Kunde inte skriva versmappningen: {exc}",
                    file=sys.stderr,
                )
                return 1
            print()
            print(f"Skrev versmappningen {args.mapping}")
            print(f"  rader: {len(mapping.rows)}")
        if args.validate_mapping:
            try:
                if mapping is None:
                    mapping = load_hebrew_mapping(args.mapping)
                report = validate_hebrew_mapping(
                    mapping, fsb_key_set, uxlc_key_set
                )
            except (OSError, ValueError) as exc:
                print(
                    f"Kunde inte läsa versmappningen: {exc}",
                    file=sys.stderr,
                )
                return 1
            print()
            for line in format_mapping_report(report, details=args.details):
                print(line)
            if not report["valid"]:
                mapping_exit_code = 1

    if (
        not args.no_fsb_check
        and not args.write_mapping
        and not args.validate_mapping
    ):
        print()
        for line in compare_with_fsb(verse_rows, details=args.details):
            print(line)

    return mapping_exit_code


if __name__ == "__main__":
    sys.exit(main())
