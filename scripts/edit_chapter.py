#!/usr/bin/env python3
"""Apply a JSON verse patch to one FSB chapter.

Machine interface only. No editor, no prompts.

Patch format (object)::

    {
      "base_fsb_sha256": "<optional hash from chapter.py>",
      "updates": {
        "1": "Ny text för vers 1.",
        "2": "Ny text för vers 2."
      }
    }

Patch format (list)::

    {
      "base_fsb_sha256": "<optional>",
      "updates": [
        {"verse": 1, "text": "Ny text"},
        {"verse": 2, "text": "Ny text"}
      ]
    }

Examples:
    python3 scripts/edit_chapter.py "Matt 1" --patch patch.json --dry-run
    python3 scripts/edit_chapter.py "Matt 1" --patch patch.json
    cat patch.json | python3 scripts/edit_chapter.py "Matt 1" --patch -
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from biblelib import (
    ROOT,
    chapter_hashes,
    chapter_verse_map,
    load_dataset,
    load_notes,
    notes_for_chapter,
    resolve_book,
    split_reference,
)
from cli import (
    JsonArgumentParser,
    add_output_options,
    emit_failure,
    print_json,
    read_json_input,
    success,
)
from fsb_edit import (
    chapter_verse_map as raw_chapter_verse_map,
    read_fsb_text,
    replace_verse_texts,
    verify_only_chapter_changed,
    verse_map_hash,
    write_fsb_text,
)

VALIDATE_SCRIPT = ROOT / "scripts" / "validate.py"
NOTES_SCRIPT = ROOT / "scripts" / "notes.py"


def parse_patch(raw: Any) -> tuple[dict[int, str], str | None]:
    if isinstance(raw, dict):
        updates = raw.get("updates")
        base_hash = raw.get("base_fsb_sha256") or raw.get("base_sha256")
    elif isinstance(raw, list):
        updates = raw
        base_hash = None
    else:
        raise ValueError("patchen måste vara ett JSON-objekt eller en lista")

    if isinstance(updates, dict):
        parsed = {int(verse): str(text) for verse, text in updates.items()}
    elif isinstance(updates, list):
        parsed = {}
        for item in updates:
            if not isinstance(item, dict) or "verse" not in item or "text" not in item:
                raise ValueError(
                    "varje post i updates måste vara ett objekt med verse och text"
                )
            parsed[int(item["verse"])] = str(item["text"])
    else:
        raise ValueError("patchen saknar ett giltigt updates-fält")

    if not parsed:
        raise ValueError("patchen innehåller inga versändringar")
    if not base_hash:
        raise ValueError(
            "patchen saknar base_fsb_sha256; läs kapitlet med chapter.py först"
        )
    return parsed, str(base_hash)


def run_json_command(command: list[str]) -> tuple[int, dict | None, str]:
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    payload = None
    output = completed.stdout.strip()
    if output:
        try:
            payload = json.loads(output)
        except json.JSONDecodeError:
            payload = None
    return completed.returncode, payload, (completed.stderr or "").strip()


def check_notes_anchors(
    notes_rows: list[dict[str, str]],
    book_number: int,
    chapter: int,
    old_map: dict[int, str],
    updates: dict[int, str],
) -> list[dict[str, str]]:
    broken = []
    for row in notes_for_chapter(notes_rows, book_number, chapter):
        anchor = row["anchor"].strip()
        if not anchor:
            continue
        verse = int(row["verse"])
        text = updates.get(verse, old_map.get(verse, ""))
        if anchor not in text:
            broken.append(
                {
                    "id": row["id"],
                    "verse": verse,
                    "anchor": anchor,
                    "message": "ankaret finns inte i den nya versen",
                }
            )
    return broken


def diff_payload(
    old_map: dict[int, str], updates: dict[int, str]
) -> tuple[list[dict[str, Any]], list[int]]:
    changed = []
    unchanged = []
    for verse, new_text in sorted(updates.items()):
        old_text = old_map.get(verse, "")
        if old_text == new_text:
            unchanged.append(verse)
        else:
            changed.append({"verse": verse, "old": old_text, "new": new_text})
    return changed, unchanged


def render_text(data: dict) -> str:
    lines = [data["reference"]]
    for item in data["changed"]:
        lines.append("")
        lines.append(f"{data['chapter']}:{item['verse']}")
        lines.append(f"- {item['old']}")
        lines.append(f"+ {item['new']}")
    if data["unchanged"]:
        lines.append("")
        lines.append(
            "Oförändrade verser: "
            + ", ".join(str(number) for number in data["unchanged"])
        )
    lines.append("")
    if data["dry_run"]:
        lines.append("Provkörning: inget skrevs till FSB.xml.")
    elif data["applied"]:
        lines.append("Ändringarna skrevs till FSB.xml och validerades.")
    else:
        lines.append("Inga ändringar behövde skrivas.")
    return "\n".join(lines)


def summarize_validation(code: int, payload: dict | None) -> dict:
    if not payload:
        return {"ok": code == 0}
    if "error" in payload:
        details = payload["error"].get("details", {})
        return {
            "ok": False,
            "errors": len(details.get("errors", [])),
            "warnings": len(details.get("warnings", [])),
        }
    data = payload.get("data", {})
    summary = data.get("summary", {})
    if "summary" in data:
        return {
            "ok": code == 0,
            "errors": summary.get("errors", 0),
            "warnings": summary.get("warnings", 0),
        }
    return {
        "ok": code == 0,
        "errors": len(data.get("errors", [])),
        "warnings": len(data.get("warnings", [])),
    }


def main() -> int:
    parser = JsonArgumentParser(
        tool="edit_chapter",
        description="Tillämpa en JSON-patch på en FSB-verssamling.",
        epilog=(
            "JSON är standard. Använd --dry-run för att granska utan att skriva. "
            "Exempel: python3 scripts/edit_chapter.py 'Matt 1' --patch patch.json"
        ),
    )
    parser.add_argument("reference", help="bok och kapitel, t.ex. 'Matt 1'")
    parser.add_argument("chapter", nargs="?", type=int)
    parser.add_argument(
        "--patch",
        required=True,
        help="JSON-fil med ändringar, eller - för stdin",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validera och visa diff utan att skriva",
    )
    add_output_options(parser)
    args = parser.parse_args()

    try:
        if args.chapter is None:
            book_raw, chapter = split_reference(args.reference)
        else:
            book_raw, chapter = args.reference, args.chapter
        dataset = load_dataset()
        book = resolve_book(dataset, book_raw)
        notes_rows = load_notes()
    except (ValueError, OSError) as exc:
        return emit_failure("edit_chapter", "data_error", str(exc))

    if chapter not in book.chapters:
        return emit_failure(
            "edit_chapter",
            "chapter_not_found",
            f"{book.swedish_name} har inget kapitel {chapter}",
            {"available_chapters": sorted(book.chapters)},
        )

    try:
        raw_patch = read_json_input(args.patch)
        updates, base_hash = parse_patch(raw_patch)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return emit_failure("edit_chapter", "invalid_patch", str(exc))

    old_text = read_fsb_text()
    old_map = raw_chapter_verse_map(old_text, book.number, chapter)
    unknown = sorted(set(updates) - set(old_map))
    if unknown:
        return emit_failure(
            "edit_chapter",
            "verse_not_found",
            "patchen innehåller verser som inte finns i kapitlet",
            {"verses": unknown, "available_verses": sorted(old_map)},
        )

    invalid_text = [
        verse
        for verse, text in updates.items()
        if "\t" in text or "\n" in text or "\r" in text
    ]
    if invalid_text:
        return emit_failure(
            "edit_chapter",
            "invalid_text",
            "verstext får inte innehålla tabb eller radbrytning",
            {"verses": sorted(invalid_text)},
        )

    current_fsb_hash = verse_map_hash(old_map)
    if base_hash and base_hash != current_fsb_hash:
        return emit_failure(
            "edit_chapter",
            "base_hash_mismatch",
            "kapitlet har ändrats sedan patchen skapades",
            {
                "expected": base_hash,
                "actual": current_fsb_hash,
                "hint": "läs kapitlet igen och använd hashes.fsb_sha256",
            },
        )

    changed, unchanged = diff_payload(old_map, updates)
    if not changed:
        data = {
            "book": {
                "number": book.number,
                "swedish_name": book.swedish_name,
            },
            "chapter": chapter,
            "reference": f"{book.swedish_name} {chapter}",
            "applied": False,
            "dry_run": args.dry_run,
            "base_fsb_sha256": {
                "expected": base_hash,
                "actual_before": current_fsb_hash,
                "matches": True if base_hash is None else base_hash == current_fsb_hash,
            },
            "hashes": {
                "before_fsb_sha256": current_fsb_hash,
                "after_fsb_sha256": current_fsb_hash,
            },
            "changed": [],
            "unchanged": unchanged,
            "validation": {
                "xml": {"ok": True, "skipped": True},
                "notes": {"ok": True, "skipped": True},
            },
        }
        if args.format == "text":
            print(render_text(data))
        else:
            print_json(success("edit_chapter", data), pretty=args.pretty)
        return 0

    try:
        new_text = replace_verse_texts(
            old_text, book.number, chapter, updates
        )
        verify_only_chapter_changed(
            old_text, new_text, book.number, chapter, updates
        )
        new_map = raw_chapter_verse_map(new_text, book.number, chapter)
    except ValueError as exc:
        return emit_failure("edit_chapter", "patch_application_failed", str(exc))

    broken_anchors = check_notes_anchors(
        notes_rows, book.number, chapter, old_map, updates
    )
    if broken_anchors:
        return emit_failure(
            "edit_chapter",
            "notes_anchor_broken",
            "en eller flera noter tappar sitt ankare",
            {"notes": broken_anchors},
        )

    before_fsb_hash = current_fsb_hash
    after_fsb_hash = verse_map_hash(new_map)
    data = {
        "book": {
            "number": book.number,
            "swedish_name": book.swedish_name,
        },
        "chapter": chapter,
        "reference": f"{book.swedish_name} {chapter}",
        "applied": False,
        "dry_run": bool(args.dry_run),
        "base_fsb_sha256": {
            "expected": base_hash,
            "actual_before": before_fsb_hash,
            "matches": True if base_hash is None else base_hash == before_fsb_hash,
        },
        "hashes": {
            "before_fsb_sha256": before_fsb_hash,
            "after_fsb_sha256": after_fsb_hash,
        },
        "changed": changed,
        "unchanged": unchanged,
        "validation": {
            "xml": {"ok": True, "skipped": bool(args.dry_run)},
            "notes": {"ok": True, "skipped": bool(args.dry_run)},
        },
        "file": "data/bibles/FSB.xml",
    }

    if args.dry_run:
        if args.format == "text":
            print(render_text(data))
        else:
            print_json(success("edit_chapter", data), pretty=args.pretty)
        return 0

    write_fsb_text(new_text)
    validate_code, validate_payload, validate_stderr = run_json_command(
        [sys.executable, str(VALIDATE_SCRIPT), "--json", "--details"]
    )
    notes_code, notes_payload, notes_stderr = run_json_command(
        [
            sys.executable,
            str(NOTES_SCRIPT),
            "validate",
            "--book",
            str(book.number),
            "--chapter",
            str(chapter),
        ]
    )

    xml_ok = validate_code == 0
    notes_ok = notes_code == 0
    validation = {
        "xml": summarize_validation(validate_code, validate_payload),
        "notes": summarize_validation(notes_code, notes_payload),
    }
    data["validation"] = validation

    if not xml_ok or not notes_ok:
        write_fsb_text(old_text)
        return emit_failure(
            "edit_chapter",
            "validation_failed",
            "ändringarna skrevs inte eftersom valideringen misslyckades",
            {
                "validation": validation,
                "details": {
                    "xml": validate_payload or validate_stderr,
                    "notes": notes_payload or notes_stderr,
                },
                "rolled_back": True,
            },
        )

    data["applied"] = True
    if args.format == "text":
        print(render_text(data))
    else:
        print_json(success("edit_chapter", data), pretty=args.pretty)
    return 0


if __name__ == "__main__":
    sys.exit(main())
