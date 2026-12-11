#!/usr/bin/env python3
"""Manage footnotes, comments and textual variants for FSB.

Machine interface (default): JSON on stdout.
Human interface: ``--format text``.

The canonical note source is ``data/translation/notes.tsv``. The script
validates notes against the canonical FSB text, exports a standalone XML view
(``data/translation/notes.xml``), and can build a derived Bible with embedded
``<NOTES>`` blocks (``data/build/FSB_with_notes.xml``).

Examples:
    python3 scripts/notes.py validate
    python3 scripts/notes.py list --book "Matteusevangeliet" --chapter 1 --pretty
    python3 scripts/notes.py add "Matt 1:1" --type variant --text "..." \
        --source "Nestle 1904" --reading "..." --status proposed
    python3 scripts/notes.py edit n40-001-001-01 --status approved
    python3 scripts/notes.py export
    python3 scripts/notes.py embed
"""

from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from biblelib import (
    NOTE_COLUMNS,
    NOTE_STATUSES,
    NOTE_TYPES,
    NOTES_PATH,
    ROOT,
    acquire_file_lock,
    chapter_verse_map,
    load_dataset,
    load_notes,
    notes_for_chapter,
    resolve_book,
    save_notes,
    split_reference,
    split_verse_reference,
)
from cli import JsonArgumentParser, add_output_options, emit_failure, print_json, success

DEFAULT_XML = ROOT / "data" / "translation" / "notes.xml"
DEFAULT_EMBED = ROOT / "data" / "build" / "FSB_with_notes.xml"
NOTE_ID_RE = re.compile(r"^n\d{2}-\d{3}-\d{3}-\d{2}$")

# Note types where an external source is needed to support the claim. For
# culture/comment/omitted/other an empty source is allowed by policy.
SOURCE_REQUIRED_TYPES = frozenset({"variant", "measure", "coin", "wordplay"})


def next_note_id(rows: list[dict[str, str]], book: int, chapter: int, verse: int) -> str:
    used = {row["id"] for row in rows}
    prefix = f"n{book:02d}-{chapter:03d}-{verse:03d}-"
    sequence = 1
    while f"{prefix}{sequence:02d}" in used:
        sequence += 1
    return f"{prefix}{sequence:02d}"


def validate_rows(
    rows: list[dict[str, str]],
    dataset,
    book_filter: int | None = None,
    chapter_filter: int | None = None,
) -> tuple[list[str], list[str], int]:
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    validated = 0

    for line, row in enumerate(rows, start=2):
        note_id = row["id"].strip()
        prefix = f"rad {line} ({note_id or 'utan id'})"
        if not note_id:
            errors.append(f"{prefix}: id saknas")
        elif not NOTE_ID_RE.match(note_id):
            errors.append(f"{prefix}: id ska ha formen n40-001-001-01")
        elif note_id in seen_ids:
            errors.append(f"{prefix}: dubbelt id")
        seen_ids.add(note_id)

        try:
            book_number = int(row["book"])
            chapter = int(row["chapter"])
            verse = int(row["verse"])
        except (TypeError, ValueError):
            errors.append(f"{prefix}: book, chapter och verse måste vara heltal")
            continue

        if book_filter is not None and book_number != book_filter:
            continue
        if chapter_filter is not None and chapter != chapter_filter:
            continue
        validated += 1

        book = dataset.books.get(book_number)
        if book is None:
            errors.append(f"{prefix}: boken {book_number} finns inte")
            continue
        if chapter not in book.chapters:
            errors.append(f"{prefix}: {book.swedish_name} har inget kapitel {chapter}")
            continue
        verse_map = chapter_verse_map(book, chapter)
        if verse not in verse_map:
            errors.append(
                f"{prefix}: {book.swedish_name} {chapter}:{verse} finns inte"
            )
            continue

        if row["type"] not in NOTE_TYPES:
            errors.append(f"{prefix}: okänd typ {row['type']!r}")
        if row["status"] not in NOTE_STATUSES:
            errors.append(f"{prefix}: okänd status {row['status']!r}")
        if not row["text"].strip():
            errors.append(f"{prefix}: text saknas")
        if "\t" in row["text"] or "\n" in row["text"]:
            errors.append(f"{prefix}: text får inte innehålla tabb eller radbrytning")
        if row["type"] == "variant" and not row["reading"].strip():
            language = "hebreisk" if book_number <= 39 else "grekisk"
            warnings.append(f"{prefix}: variantnot saknar {language} läsning")
        if row["type"] in SOURCE_REQUIRED_TYPES and not row["source"].strip():
            warnings.append(f"{prefix}: källa saknas för {row['type']}-not")

        anchor = row["anchor"].strip()
        if anchor and anchor not in verse_map[verse]:
            errors.append(
                f"{prefix}: ankaret {anchor!r} finns inte i "
                f"{book.swedish_name} {chapter}:{verse}"
            )

    return errors, warnings, validated


def format_note_row(row: dict[str, str]) -> str:
    reference = f"{row['book']}:{row['chapter']}:{row['verse']}"
    text = row["text"] if len(row["text"]) <= 70 else row["text"][:67] + "..."
    return (
        f"{row['id']}  {reference:<12}  {row['type']:<9}  "
        f"{row['status']:<11}  {text}"
    )


def export_xml(rows: list[dict[str, str]], output: Path) -> int:
    root = ET.Element("NOTES")
    count = 0
    for row in sorted(
        rows,
        key=lambda item: (
            int(item["book"]),
            int(item["chapter"]),
            int(item["verse"]),
            item["id"],
        ),
    ):
        attributes = {
            "id": row["id"],
            "book": row["book"],
            "chapter": row["chapter"],
            "verse": row["verse"],
            "type": row["type"],
            "status": row["status"],
        }
        if row["anchor"].strip():
            attributes["anchor"] = row["anchor"]
        note = ET.SubElement(root, "NOTE", attributes)
        for tag, column in (("TEXT", "text"), ("SOURCE", "source"), ("READING", "reading")):
            value = row[column].strip()
            if value:
                child = ET.SubElement(note, tag)
                child.text = value
        count += 1
    ET.indent(root, space=" ")
    output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(
        output, encoding="utf-8", xml_declaration=True, short_empty_elements=True
    )
    return count


def embed_notes(rows: list[dict[str, str]], output: Path) -> int:
    tree = ET.parse(ROOT / "data" / "bibles" / "FSB.xml")
    root = tree.getroot()
    grouped: dict[tuple[int, int], list[dict[str, str]]] = {}
    for row in rows:
        if row["status"] == "deprecated":
            continue
        grouped.setdefault((int(row["book"]), int(row["chapter"])), []).append(row)

    count = 0
    for book in root.findall("BIBLEBOOK"):
        book_number = int(book.get("bnumber", "0"))
        for chapter in book.findall("CHAPTER"):
            chapter_number = int(chapter.get("cnumber", "0"))
            existing = chapter.find("NOTES")
            if existing is not None:
                chapter.remove(existing)
            chapter_rows = grouped.get((book_number, chapter_number))
            if not chapter_rows:
                continue
            notes_element = ET.SubElement(chapter, "NOTES")
            for row in sorted(
                chapter_rows,
                key=lambda item: (int(item["verse"]), item["id"]),
            ):
                attributes = {
                    "id": row["id"],
                    "verse": row["verse"],
                    "type": row["type"],
                    "status": row["status"],
                }
                if row["anchor"].strip():
                    attributes["anchor"] = row["anchor"]
                note = ET.SubElement(notes_element, "NOTE", attributes)
                for tag, column in (
                    ("TEXT", "text"),
                    ("SOURCE", "source"),
                    ("READING", "reading"),
                ):
                    value = row[column].strip()
                    if value:
                        child = ET.SubElement(note, tag)
                        child.text = value
                count += 1

    ET.indent(tree, space=" ")
    output.parent.mkdir(parents=True, exist_ok=True)
    tree.write(output, encoding="utf-8", xml_declaration=True, short_empty_elements=True)
    return count


def save_and_refresh(
    rows: list[dict[str, str]], dataset, xml_output: Path
) -> tuple[bool, list[str], list[str]]:
    errors, warnings, _validated = validate_rows(rows, dataset)
    if errors:
        return False, errors, warnings
    save_notes(rows)
    export_xml(rows, xml_output)
    return True, [], warnings


def main() -> int:
    parser = JsonArgumentParser(
        tool="notes",
        description="Fotnoter, kommentarer och textvarianter för FSB.",
        epilog="Kanonisk fil: data/translation/notes.tsv. JSON är standard.",
    )
    subparsers = parser.add_subparsers(dest="command")

    validate_parser = subparsers.add_parser("validate", help="validera noterna")
    validate_parser.add_argument("--book", help="begränsa till en bok")
    validate_parser.add_argument("--chapter", type=int, help="begränsa till ett kapitel")
    add_output_options(validate_parser)

    list_parser = subparsers.add_parser("list", help="lista noter")
    list_parser.add_argument("--book", help="begränsa till en bok")
    list_parser.add_argument("--chapter", type=int)
    list_parser.add_argument("--type", choices=NOTE_TYPES)
    list_parser.add_argument("--status", choices=NOTE_STATUSES)
    add_output_options(list_parser)

    show_parser = subparsers.add_parser("show", help="visa en not")
    show_parser.add_argument("id")
    add_output_options(show_parser)

    chapter_parser = subparsers.add_parser("chapter", help="visa noter i ett kapitel")
    chapter_parser.add_argument("reference", help="t.ex. 'Matt 1'")
    chapter_parser.add_argument("chapter", nargs="?", type=int)
    add_output_options(chapter_parser)

    add_parser = subparsers.add_parser("add", help="lägg till en not")
    add_parser.add_argument("reference", help="t.ex. 'Matt 1:1'")
    add_parser.add_argument("--type", required=True, choices=NOTE_TYPES)
    add_parser.add_argument("--text", required=True)
    add_parser.add_argument("--anchor", default="")
    add_parser.add_argument("--source", default="")
    add_parser.add_argument("--reading", default="")
    add_parser.add_argument("--status", choices=NOTE_STATUSES, default="proposed")
    add_parser.add_argument("--id", dest="note_id")
    add_output_options(add_parser)

    edit_parser = subparsers.add_parser("edit", help="ändra en not")
    edit_parser.add_argument("id")
    edit_parser.add_argument("--type", choices=NOTE_TYPES)
    edit_parser.add_argument("--text")
    edit_parser.add_argument("--anchor")
    edit_parser.add_argument("--source")
    edit_parser.add_argument("--reading")
    edit_parser.add_argument("--status", choices=NOTE_STATUSES)
    add_output_options(edit_parser)

    export_parser = subparsers.add_parser("export", help="skriv notes.xml")
    export_parser.add_argument("--output", type=Path, default=DEFAULT_XML)
    add_output_options(export_parser)

    embed_parser = subparsers.add_parser(
        "embed", help="bygg en härledd bibel med inbäddade NOTES-block"
    )
    embed_parser.add_argument("--output", type=Path, default=DEFAULT_EMBED)
    add_output_options(embed_parser)

    args = parser.parse_args()

    if args.command in ("add", "edit"):
        _lock = acquire_file_lock(NOTES_PATH)  # held until process exit

    try:
        rows = load_notes()
        dataset = load_dataset()
    except (OSError, ValueError) as exc:
        return emit_failure("notes", "data_error", str(exc))

    book_filter = None
    chapter_filter = None
    if getattr(args, "book", None):
        try:
            book_filter = resolve_book(dataset, args.book).number
        except ValueError as exc:
            return emit_failure("notes", "invalid_reference", str(exc))
    if getattr(args, "chapter", None):
        if book_filter is None:
            return emit_failure(
                "notes", "missing_book_filter", "--chapter kräver --book"
            )
        chapter_filter = args.chapter

    errors, warnings, validated = validate_rows(
        rows, dataset, book_filter, chapter_filter
    )

    if args.command == "validate":
        details = {
            "valid": not errors,
            "count": len(rows),
            "validated_count": validated,
            "errors": errors,
            "warnings": warnings,
        }
        if errors:
            return emit_failure(
                "notes", "validation_failed", "noterna har fel", details
            )
        if args.format == "text":
            for warning in warnings:
                print(f"Varning: {warning}")
            print(f"Noterna är giltiga: {len(rows)} poster.")
        else:
            print_json(success("notes", details), pretty=args.pretty)
        return 0

    if args.command == "list":
        selected = rows
        if book_filter is not None:
            selected = [row for row in selected if int(row["book"]) == book_filter]
        if chapter_filter is not None:
            selected = [
                row for row in selected if int(row["chapter"]) == chapter_filter
            ]
        if args.type:
            selected = [row for row in selected if row["type"] == args.type]
        if args.status:
            selected = [row for row in selected if row["status"] == args.status]
        data = {"count": len(selected), "notes": selected}
        if args.format == "text":
            for row in selected:
                print(format_note_row(row))
            if not selected:
                print("Inga noter.")
        else:
            print_json(success("notes", data), pretty=args.pretty)
        return 0

    if args.command == "show":
        matches = [row for row in rows if row["id"] == args.id]
        if not matches:
            return emit_failure("notes", "not_found", f"ingen not med id {args.id!r}")
        if args.format == "text":
            for key in NOTE_COLUMNS:
                print(f"{key}: {matches[0][key]}")
        else:
            print_json(success("notes", {"note": matches[0]}), pretty=args.pretty)
        return 0

    if args.command == "chapter":
        try:
            if args.chapter is None:
                book_raw, chapter = split_reference(args.reference)
            else:
                book_raw, chapter = args.reference, args.chapter
            book = resolve_book(dataset, book_raw)
        except ValueError as exc:
            return emit_failure("notes", "invalid_reference", str(exc))
        if chapter not in book.chapters:
            return emit_failure(
                "notes",
                "chapter_not_found",
                f"{book.swedish_name} har inget kapitel {chapter}",
                {"available_chapters": sorted(book.chapters)},
            )
        verse_map = chapter_verse_map(book, chapter)
        chapter_rows = notes_for_chapter(rows, book.number, chapter)
        by_verse: dict[int, list[dict[str, str]]] = {}
        for row in chapter_rows:
            by_verse.setdefault(int(row["verse"]), []).append(row)
        data = {
            "book": {
                "number": book.number,
                "swedish_name": book.swedish_name,
            },
            "chapter": chapter,
            "reference": f"{book.swedish_name} {chapter}",
            "count": len(chapter_rows),
            "verses": [
                {
                    "verse": verse,
                    "text": verse_map.get(verse, ""),
                    "notes": by_verse[verse],
                }
                for verse in sorted(by_verse)
            ],
        }
        if args.format == "text":
            print(f"{book.swedish_name} {chapter}")
            if not chapter_rows:
                print("  Inga noter.")
            for verse in sorted(by_verse):
                print()
                print(f"  {chapter}:{verse}  {verse_map.get(verse, '')}")
                for row in by_verse[verse]:
                    print(f"    [{row['type']}] {row['text']}  ({row['status']})")
        else:
            print_json(success("notes", data), pretty=args.pretty)
        return 0

    if args.command == "add":
        try:
            book_raw, chapter, verse = split_verse_reference(args.reference)
            book = resolve_book(dataset, book_raw)
        except ValueError as exc:
            return emit_failure("notes", "invalid_reference", str(exc))
        if chapter not in book.chapters or verse not in chapter_verse_map(book, chapter):
            return emit_failure(
                "notes",
                "verse_not_found",
                f"versen {args.reference!r} finns inte i FSB",
            )
        note_id = args.note_id or next_note_id(rows, book.number, chapter, verse)
        if any(row["id"] == note_id for row in rows):
            return emit_failure(
                "notes", "duplicate_id", f"id {note_id!r} finns redan"
            )
        row = {
            "id": note_id,
            "book": str(book.number),
            "chapter": str(chapter),
            "verse": str(verse),
            "type": args.type,
            "anchor": args.anchor,
            "text": args.text,
            "source": args.source,
            "reading": args.reading,
            "status": args.status,
        }
        candidate = rows + [row]
        ok, errors, warnings = save_and_refresh(candidate, dataset, DEFAULT_XML)
        if not ok:
            return emit_failure(
                "notes",
                "validation_failed",
                "noten kunde inte läggas till",
                {"errors": errors, "warnings": warnings},
            )
        data = {
            "note": row,
            "count": len(candidate),
            "xml_output": str(DEFAULT_XML.relative_to(ROOT)),
            "warnings": warnings,
        }
        if args.format == "text":
            for warning in warnings:
                print(f"Varning: {warning}")
            print(f"Lade till {note_id} ({book.swedish_name} {chapter}:{verse}).")
        else:
            print_json(success("notes", data), pretty=args.pretty)
        return 0

    if args.command == "edit":
        matches = [index for index, row in enumerate(rows) if row["id"] == args.id]
        if not matches:
            return emit_failure("notes", "not_found", f"ingen not med id {args.id!r}")
        index = matches[0]
        changed = False
        for field in ("type", "text", "anchor", "source", "reading", "status"):
            value = getattr(args, field)
            if value is not None:
                rows[index][field] = value
                changed = True
        if not changed:
            return emit_failure("notes", "no_changes", "inga ändringar angavs")
        ok, errors, warnings = save_and_refresh(rows, dataset, DEFAULT_XML)
        if not ok:
            return emit_failure(
                "notes",
                "validation_failed",
                "noten kunde inte uppdateras",
                {"errors": errors, "warnings": warnings},
            )
        data = {
            "note": rows[index],
            "count": len(rows),
            "xml_output": str(DEFAULT_XML.relative_to(ROOT)),
            "warnings": warnings,
        }
        if args.format == "text":
            for warning in warnings:
                print(f"Varning: {warning}")
            print(f"Uppdaterade {args.id}.")
        else:
            print_json(success("notes", data), pretty=args.pretty)
        return 0

    if args.command == "export":
        count = export_xml(rows, args.output)
        data = {"output": str(args.output), "count": count}
        if args.format == "text":
            print(f"Skrev {args.output.relative_to(ROOT)}")
        else:
            print_json(success("notes", data), pretty=args.pretty)
        return 0

    if args.command == "embed":
        if errors:
            return emit_failure(
                "notes",
                "validation_failed",
                "noterna är inte giltiga, kan inte bädda in",
                {"errors": errors, "warnings": warnings},
            )
        count = embed_notes(rows, args.output)
        data = {"output": str(args.output), "count": count}
        if args.format == "text":
            print(f"Skrev {args.output.relative_to(ROOT)}")
        else:
            print_json(success("notes", data), pretty=args.pretty)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
