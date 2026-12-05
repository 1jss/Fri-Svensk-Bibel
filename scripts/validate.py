#!/usr/bin/env python3
"""Validate the canonical FSB XML and the fixed 1917 reference.

This script intentionally has no third-party dependencies. It checks the
structural invariants that the project relies on:

- both files are well-formed XML with an <XMLBIBLE> root
- 66 books with bnumber 1..66
- no duplicate verse keys
- FSB and 1917 have the same verse keys
- verse numbering gaps and empty verses are reported
- quotation marks are balanced per book (warning)

Errors make the script exit with status 1. Warnings do not.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FSB_PATH = ROOT / "data" / "bibles" / "FSB.xml"
REF_PATH = ROOT / "data" / "bibles" / "1917.xml"

# FSB follows Nestle 1904's versification in Luke 17: the critical text has an
# empty 17:36 and the "Where, Lord?" saying at 17:37. The 1917 reference keeps
# the traditional 36-verse numbering, so 17:37 is intentionally FSB-only.
KNOWN_FSB_ONLY_KEYS = {(42, 17, 37)}
KNOWN_REF_ONLY_KEYS: set[tuple[int, int, int]] = set()


class Result:
    def __init__(self, label: str, path: Path) -> None:
        self.label = label
        self.path = path
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.verses: list[tuple[int, int, int, str]] = []
        self.books: list[ET.Element] = []
        self.root: ET.Element | None = None

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def parse_file(label: str, path: Path) -> Result:
    result = Result(label, path)
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        result.error(f"XML parse error: {exc}")
        return result

    result.root = root
    if root.tag != "XMLBIBLE":
        result.error(f"root element is <{root.tag}>, expected <XMLBIBLE>")

    info = root.find("INFORMATION")
    if info is None:
        result.error("missing <INFORMATION>")
    else:
        for field in ("title", "date"):
            if info.find(field) is None or not (info.findtext(field) or "").strip():
                result.warn(f"<INFORMATION> is missing a non-empty <{field}>")

    books = root.findall("BIBLEBOOK")
    result.books = books
    if len(books) != 66:
        result.error(f"found {len(books)} books, expected 66")

    numbers: list[int] = []
    for book in books:
        raw = book.get("bnumber")
        try:
            number = int(raw or "")
        except ValueError:
            result.error(f"invalid bnumber {raw!r}")
            continue
        numbers.append(number)

        if not (book.get("bname") or "").strip():
            result.error(f"book {number} has no bname")
        if not (book.get("bsname") or "").strip():
            result.error(f"book {number} has no bsname")

        chapters = book.findall("CHAPTER")
        if not chapters:
            result.error(f"book {number} has no chapters")
        chapter_numbers: list[int] = []
        for chapter in chapters:
            raw_chapter = chapter.get("cnumber")
            try:
                chapter_number = int(raw_chapter or "")
            except ValueError:
                result.error(f"book {number} has invalid cnumber {raw_chapter!r}")
                continue
            chapter_numbers.append(chapter_number)

            verse_numbers: list[int] = []
            for verse in chapter.findall("VERS"):
                raw_verse = verse.get("vnumber")
                try:
                    verse_number = int(raw_verse or "")
                except ValueError:
                    result.error(
                        f"book {number} chapter {chapter_number} has invalid vnumber {raw_verse!r}"
                    )
                    continue
                verse_numbers.append(verse_number)
                text = "".join(verse.itertext())
                result.verses.append((number, chapter_number, verse_number, text))

            if verse_numbers and verse_numbers != list(range(1, max(verse_numbers) + 1)):
                missing = sorted(set(range(1, max(verse_numbers) + 1)) - set(verse_numbers))
                result.warn(
                    f"book {number} chapter {chapter_number} has verse gaps: {missing}"
                )
            if verse_numbers != sorted(verse_numbers):
                result.error(
                    f"book {number} chapter {chapter_number} has unsorted verse numbers"
                )

        if chapter_numbers and chapter_numbers != list(range(1, max(chapter_numbers) + 1)):
            missing = sorted(set(range(1, max(chapter_numbers) + 1)) - set(chapter_numbers))
            result.error(f"book {number} has chapter gaps: {missing}")

    expected = list(range(1, 67))
    if numbers != expected:
        result.error(f"bnumber sequence is not 1..66: {numbers}")

    keys = [(b, c, v) for b, c, v, _ in result.verses]
    duplicates = [key for key, count in Counter(keys).items() if count > 1]
    if duplicates:
        result.error(f"{len(duplicates)} duplicate verse keys, first: {duplicates[:10]}")

    return result


def quote_balance(result: Result) -> None:
    if result.root is None:
        return
    for book in result.books:
        text = "".join(book.itertext())
        for char, name in (('"', "double"), ("'", "single")):
            count = text.count(char)
            if count % 2:
                result.warn(
                    f"{book.get('bname')}: odd number of {name} quotes ({count})"
                )


def compare(fsb: Result, ref: Result) -> None:
    fsb_keys = {(b, c, v) for b, c, v, _ in fsb.verses}
    ref_keys = {(b, c, v) for b, c, v, _ in ref.verses}
    only_fsb = sorted(fsb_keys - ref_keys)
    only_ref = sorted(ref_keys - fsb_keys)
    unexpected_fsb = [key for key in only_fsb if key not in KNOWN_FSB_ONLY_KEYS]
    unexpected_ref = [key for key in only_ref if key not in KNOWN_REF_ONLY_KEYS]

    if unexpected_fsb:
        fsb.error(f"{len(unexpected_fsb)} verse keys only in FSB, first: {unexpected_fsb[:10]}")
    elif only_fsb:
        fsb.warn(f"known FSB-only verse keys: {only_fsb}")

    if unexpected_ref:
        fsb.error(f"{len(unexpected_ref)} verse keys only in 1917, first: {unexpected_ref[:10]}")
    elif only_ref:
        fsb.warn(f"known 1917-only verse keys: {only_ref}")


def print_result(result: Result) -> None:
    print(f"\n{result.label}: {result.path.relative_to(ROOT)}")
    print(f"  books: {len(result.books)}")
    print(f"  verses: {len(result.verses)}")
    empty = [f"{b}:{c}:{v}" for b, c, v, text in result.verses if not text.strip()]
    print(f"  empty verse texts: {len(empty)}")
    if empty:
        preview = ", ".join(empty[:16])
        print(f"    {preview}{' ...' if len(empty) > 16 else ''}")

    if result.warnings:
        print(f"  warnings: {len(result.warnings)}")
        for warning in result.warnings[:10]:
            print(f"    - {warning}")
        if len(result.warnings) > 10:
            print(f"    ... and {len(result.warnings) - 10} more")

    if result.errors:
        print(f"  errors: {len(result.errors)}")
        for error in result.errors:
            print(f"    ! {error}")
    else:
        print("  errors: 0")


def result_payload(result: Result, details: bool = False) -> dict:
    payload = {
        "path": str(result.path.relative_to(ROOT)),
        "books": len(result.books),
        "verses": len(result.verses),
        "empty_verses": sum(1 for _, _, _, text in result.verses if not text.strip()),
        "errors": len(result.errors),
        "warnings": len(result.warnings),
    }
    if details:
        payload["empty_verse_texts"] = [
            f"{book}:{chapter}:{verse}"
            for book, chapter, verse, text in result.verses
            if not text.strip()
        ]
        payload["error_messages"] = result.errors
        payload["warning_messages"] = result.warnings
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="exit with status 1 if there are warnings as well as errors",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="write machine-readable JSON instead of text",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="indent JSON output",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="include full warning and error lists in JSON output",
    )
    args = parser.parse_args()

    fsb = parse_file("FSB", FSB_PATH)
    ref = parse_file("1917", REF_PATH)

    if not fsb.errors and not ref.errors:
        compare(fsb, ref)

    quote_balance(fsb)
    quote_balance(ref)

    errors = len(fsb.errors) + len(ref.errors)
    warnings = len(fsb.warnings) + len(ref.warnings)
    failed = bool(errors or (args.strict and warnings))

    if args.json:
        payload = {
            "ok": not failed,
            "tool": "validate",
            "data": {
                "fsb": result_payload(fsb, details=args.details),
                "ref": result_payload(ref, details=args.details),
                "summary": {
                    "errors": errors,
                    "warnings": warnings,
                    "strict": bool(args.strict),
                },
            },
        }
        if args.pretty:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                json.dumps(
                    payload,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            )
        return 1 if failed else 0

    print_result(fsb)
    print_result(ref)

    print(f"\nSummary: {errors} error(s), {warnings} warning(s)")
    if failed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
