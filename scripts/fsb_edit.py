#!/usr/bin/env python3
"""Safe, text-preserving edits of verse text in FSB.xml.

Only the text inside the selected chapter's ``<VERS>`` elements is replaced.
The rest of the file is left byte-for-byte intact, including the BOM and
formatting.
"""

from __future__ import annotations

import hashlib
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable
from xml.sax.saxutils import escape

from biblelib import FSB_PATH


def read_fsb_text() -> str:
    return FSB_PATH.read_text(encoding="utf-8")


def write_fsb_text(text: str) -> None:
    temporary = FSB_PATH.with_name(FSB_PATH.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    os.replace(temporary, FSB_PATH)


def chapter_span(text: str, book_number: int, chapter: int) -> tuple[int, int]:
    book_pattern = re.compile(
        rf'<BIBLEBOOK\b[^>]*\bbnumber="{book_number}"[^>]*>.*?</BIBLEBOOK>',
        re.DOTALL,
    )
    book_match = book_pattern.search(text)
    if not book_match:
        raise ValueError(f"boken {book_number} finns inte i FSB.xml")
    book_block = book_match.group(0)
    chapter_pattern = re.compile(
        rf'<CHAPTER\b[^>]*\bcnumber="{chapter}"[^>]*>.*?</CHAPTER>',
        re.DOTALL,
    )
    chapter_match = chapter_pattern.search(book_block)
    if not chapter_match:
        raise ValueError(f"kapitlet {book_number}:{chapter} finns inte i FSB.xml")
    return (
        book_match.start() + chapter_match.start(),
        book_match.start() + chapter_match.end(),
    )


def replace_verse_texts(
    text: str,
    book_number: int,
    chapter: int,
    updates: dict[int, str],
) -> str:
    start, end = chapter_span(text, book_number, chapter)
    block = text[start:end]
    verse_pattern = re.compile(r'(<VERS\s+vnumber="(\d+)"\s*>)(.*?)(</VERS>)', re.DOTALL)
    seen: set[int] = set()

    def replace(match: re.Match[str]) -> str:
        verse = int(match.group(2))
        if verse not in updates:
            return match.group(0)
        seen.add(verse)
        return match.group(1) + escape(updates[verse]) + match.group(4)

    new_block = verse_pattern.sub(replace, block)
    missing = sorted(set(updates) - seen)
    if missing:
        raise ValueError(
            "följande verser finns inte i kapitlet: "
            + ", ".join(str(number) for number in missing)
        )
    return text[:start] + new_block + text[end:]


def _parse_xml_text(text: str) -> ET.Element:
    payload = text.encode("utf-8")
    if payload.startswith(b"\xef\xbb\xbf"):
        payload = payload[3:]
    return ET.fromstring(payload)


def full_verse_map(text: str) -> dict[tuple[int, int, int], str]:
    root = _parse_xml_text(text)
    verses: dict[tuple[int, int, int], str] = {}
    for book in root.findall("BIBLEBOOK"):
        book_number = int(book.get("bnumber", "0"))
        for chapter in book.findall("CHAPTER"):
            chapter_number = int(chapter.get("cnumber", "0"))
            for verse in chapter.findall("VERS"):
                verse_number = int(verse.get("vnumber", "0"))
                verses[(book_number, chapter_number, verse_number)] = "".join(
                    verse.itertext()
                )
    return verses


def chapter_verse_map(
    text: str, book_number: int, chapter: int
) -> dict[int, str]:
    return {
        verse: value
        for (book, chapter_number, verse), value in full_verse_map(text).items()
        if book == book_number and chapter_number == chapter
    }


def verse_map_hash(verses: Iterable[tuple[int, str]] | dict[int, str]) -> str:
    items = verses.items() if isinstance(verses, dict) else verses
    payload = "\n".join(f"{number}\t{text}" for number, text in sorted(items))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_only_chapter_changed(
    old_text: str,
    new_text: str,
    book_number: int,
    chapter: int,
    updates: dict[int, str],
) -> None:
    old_verses = full_verse_map(old_text)
    new_verses = full_verse_map(new_text)
    for key in sorted(set(old_verses) | set(new_verses)):
        expected = old_verses.get(key)
        if key[0] == book_number and key[1] == chapter and key[2] in updates:
            expected = updates[key[2]]
        actual = new_verses.get(key)
        if actual != expected:
            raise ValueError(
                f"oavsiktlig ändring utanför patch: {key[0]}:{key[1]}:{key[2]}"
            )
