#!/usr/bin/env python3
"""Build a verse-level TSV from the word-level Nestle 1904 morphology file.

Input:
    data/greek/nestle1904-morph.tsv   (word-level, tab-delimited)
Output:
    data/greek/nestle1904-verses.tsv  (verse-level, tab-delimited)
    data/greek/nestle_to_fsb.tsv      (FSB/Nestle verse mapping, --write-mapping)

The input is the Nestle 1904 file from biblicalhumanities/Nestle1904,
morph/Nestle1904.csv. It has one word per line and seven fields:

    BCV  text  func_morph  form_morph  strongs  lemma  normalized

The source file has a UTF-8 BOM, a trailing empty eighth field on most lines,
and one line with two extra morphology fields. This script reads the first
seven fields and ignores the rest.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
import xml.etree.ElementTree as ET
from collections import OrderedDict
from pathlib import Path

from biblelib import (
    GREEK_MAPPING_PATH,
    build_greek_verse_mapping_from_keys,
    load_greek_mapping,
    save_greek_mapping,
    validate_greek_mapping,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/greek/nestle1904-morph.tsv"
OUTPUT = ROOT / "data/greek/nestle1904-verses.tsv"
BOOK_MAP = ROOT / "data/greek/osis_to_fsb.json"
FSB = ROOT / "data/bibles/FSB.xml"
EXPECTED_SOURCE_SHA256 = "3beee6abb6302f691110fe0fc949fc195593b999cf2d0e463c9b573c1bb67150"

BCV_RE = re.compile(r"^(\S+) (\d+):(\d+)$")

# Greek and Latin punctuation that should not have a space before it.
NO_SPACE_BEFORE = set(",.;:·!?") | {"\u037e", "\u0387", "\u00b7"}
# Opening brackets and dashes that should not have a space after them.
NO_SPACE_AFTER = set("[(\u2014")
# Closing brackets that should not have a space before them.
NO_SPACE_BEFORE_CLOSING = set("])")


def normalize_verse(words: list[str]) -> str:
    text = " ".join(word.strip() for word in words if word.strip())
    text = re.sub(r"\s+", " ", text).strip()

    # Remove whitespace before closing punctuation and brackets.
    text = re.sub(
        r"\s+([" + re.escape("".join(NO_SPACE_BEFORE | NO_SPACE_BEFORE_CLOSING)) + r"])",
        r"\1",
        text,
    )
    # Remove whitespace after opening brackets and dashes.
    text = re.sub(
        r"([" + re.escape("".join(NO_SPACE_AFTER)) + r"])\s+",
        r"\1",
        text,
    )
    return text


def read_source() -> tuple[OrderedDict[str, list[str]], list[str]]:
    verses: OrderedDict[str, list[str]] = OrderedDict()
    errors: list[str] = []

    with SOURCE.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t")
        header = next(reader)
        expected = ["BCV", "text", "func_morph", "form_morph", "strongs", "lemma", "normalized"]
        if header[:7] != expected:
            errors.append(f"unexpected header: {header!r}")

        for line_number, row in enumerate(reader, start=2):
            if not row or not any(field.strip() for field in row):
                continue
            if len(row) < 7:
                errors.append(f"line {line_number}: expected at least 7 fields, got {len(row)}")
                continue
            bcv, word = row[0].strip(), row[1]
            if not BCV_RE.match(bcv):
                errors.append(f"line {line_number}: invalid BCV reference {bcv!r}")
                continue
            if not word.strip():
                errors.append(f"line {line_number}: empty word for {bcv}")
                continue
            verses.setdefault(bcv, []).append(word)

    return verses, errors


def parse_fsb_nt() -> dict[tuple[int, int, int], str]:
    root = ET.parse(FSB).getroot()
    verses: dict[tuple[int, int, int], str] = {}
    for book in root.findall("BIBLEBOOK"):
        bnumber = int(book.get("bnumber", "0"))
        if bnumber < 40:
            continue
        for chapter in book.findall("CHAPTER"):
            cnumber = int(chapter.get("cnumber", "0"))
            for verse in chapter.findall("VERS"):
                vnumber = int(verse.get("vnumber", "0"))
                verses[(bnumber, cnumber, vnumber)] = "".join(verse.itertext())
    return verses


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument(
        "--no-fsb-check",
        action="store_true",
        help="skip the comparison with FSB's New Testament verse keys",
    )
    parser.add_argument(
        "--verify-source",
        action="store_true",
        help="verify the SHA-256 checksum of the word-level source file",
    )
    parser.add_argument(
        "--mapping",
        type=Path,
        default=GREEK_MAPPING_PATH,
        help="path to the FSB/Nestle verse mapping TSV",
    )
    parser.add_argument(
        "--write-mapping",
        action="store_true",
        help="build the FSB/Nestle verse mapping from current verse keys",
    )
    parser.add_argument(
        "--validate-mapping",
        action="store_true",
        help="validate the verse mapping against FSB and Nestle verse keys",
    )
    args = parser.parse_args()

    if not SOURCE.exists():
        print(f"Missing source file: {SOURCE}", file=sys.stderr)
        return 1
    if not BOOK_MAP.exists():
        print(f"Missing book map: {BOOK_MAP}", file=sys.stderr)
        return 1
    if args.verify_source:
        digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
        if digest != EXPECTED_SOURCE_SHA256:
            print(
                f"Source checksum mismatch:\n  expected {EXPECTED_SOURCE_SHA256}\n  got      {digest}",
                file=sys.stderr,
            )
            return 1
        print("Source checksum OK")

    import json

    book_map = json.loads(BOOK_MAP.read_text(encoding="utf-8"))
    verses, errors = read_source()

    rows: list[tuple[str, int, int, int, str]] = []
    seen: set[tuple[int, int, int]] = set()
    for bcv, words in verses.items():
        match = BCV_RE.match(bcv)
        if not match:
            errors.append(f"invalid BCV reference: {bcv!r}")
            continue
        osis_book, chapter, verse = match.group(1), int(match.group(2)), int(match.group(3))
        if osis_book not in book_map:
            errors.append(f"unknown OSIS book: {osis_book!r}")
            continue
        bnumber = int(book_map[osis_book])
        key = (bnumber, chapter, verse)
        if key in seen:
            errors.append(f"duplicate verse key: {key}")
            continue
        seen.add(key)
        rows.append((osis_book, bnumber, chapter, verse, normalize_verse(words)))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(["osis_book", "fsb_bnumber", "chapter", "verse", "text"])
        for row in rows:
            writer.writerow(row)

    print(f"Wrote {args.output.relative_to(ROOT)}")
    print(f"  books:  {len({row[0] for row in rows})}")
    print(f"  verses: {len(rows)}")
    print(f"  words:  {sum(len(words) for words in verses.values())}")
    if errors:
        print(f"  errors: {len(errors)}", file=sys.stderr)
        for error in errors[:20]:
            print(f"    ! {error}", file=sys.stderr)
        if len(errors) > 20:
            print(f"    ... and {len(errors) - 20} more", file=sys.stderr)

    fsb_verses = parse_fsb_nt()
    fsb_keys = set(fsb_verses)
    greek_text = {(row[1], row[2], row[3]): row[4] for row in rows}
    greek_keys = set(greek_text)
    mapping_exit_code = 0

    def keys_by_book(keys: set[tuple[int, int, int]]) -> dict[int, list[tuple[int, int, int]]]:
        grouped: dict[int, list[tuple[int, int, int]]] = {}
        for key in sorted(keys):
            grouped.setdefault(key[0], []).append(key)
        return grouped

    mapping = None
    if args.write_mapping or args.validate_mapping:
        try:
            if args.write_mapping:
                mapping = build_greek_verse_mapping_from_keys(
                    keys_by_book(fsb_keys), keys_by_book(greek_keys)
                )
                save_greek_mapping(mapping, args.mapping)
            if args.validate_mapping:
                if mapping is None:
                    mapping = load_greek_mapping(args.mapping)
                report = validate_greek_mapping(mapping, fsb_keys, greek_keys)
        except (OSError, ValueError) as exc:
            print(f"Kunde inte hantera versmappningen: {exc}", file=sys.stderr)
            return 1
        print()
        if args.write_mapping:
            print(f"Skrev versmappningen {args.mapping}")
            print(f"  rader: {len(mapping.rows)}")
        if args.validate_mapping:
            counts = report["counts"]
            print(f"FSB-verser: {counts['fsb_verses']}")
            print(f"Grekiska verser: {counts['greek_verses']}")
            print(f"En-till-en: {counts['one_to_one']}")
            print(f"Flera-till-en: {counts['multi']}")
            print(f"Endast FSB: {counts['fsb_only']}")
            print(f"Endast grekiska: {counts['greek_only']}")
            for error in report["errors"]:
                print(f"  ! {error}", file=sys.stderr)
            if not report["valid"]:
                mapping_exit_code = 1

    if not args.no_fsb_check:
        if mapping is None:
            try:
                mapping = load_greek_mapping(args.mapping)
            except (OSError, ValueError):
                mapping = build_greek_verse_mapping_from_keys(
                    keys_by_book(fsb_keys), keys_by_book(greek_keys)
                )
        unmapped_fsb = sorted(fsb_keys - set(mapping.fsb_to_greek))
        unmapped_greek = sorted(greek_keys - set(mapping.greek_to_fsb))
        fsb_empty = {key for key, text in fsb_verses.items() if not text.strip()}

        print(f"\nFSB NT keys: {len(fsb_keys)}")
        print(f"Greek NT keys: {len(greek_keys)}")
        print(f"FSB empty NT verses: {len(fsb_empty)}")
        print(f"Unmapped FSB keys: {len(unmapped_fsb)}")
        for key in unmapped_fsb:
            print(f"  {key}")
        print(f"Unmapped Greek keys: {len(unmapped_greek)}")
        for key in unmapped_greek:
            print(f"  {key}")
        special = [
            row
            for row in mapping.rows
            if row.relation not in ("one_to_one",)
        ]
        print(f"Special mappings: {len(special)}")
        for row in special:
            print(
                f"  FSB {row.fsb or '–'} -> Greek {row.greek or '–'} "
                f"({row.relation})"
            )

    return 1 if errors or mapping_exit_code else 0


if __name__ == "__main__":
    sys.exit(main())
