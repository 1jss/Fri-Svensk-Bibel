#!/usr/bin/env python3
"""Build a patch JSON for ``edit_chapter.py`` from a draft.

The tool never applies the patch and never modifies ``data/bibles/FSB.xml``.
It reads a draft, compares it with the current FSB text and writes a patch
with the current chapter hash so ``edit_chapter.py`` can verify the base.

Draft format (object)::

    {"updates": {"1": "Ny text för vers 1.", "2": "Ny text för vers 2."}}

Draft format (bare object)::

    {"1": "Ny text för vers 1.", "2": "Ny text för vers 2."}

Draft format (list)::

    {"updates": [{"verse": 1, "text": "Ny text"}]}

    [{"verse": 1, "text": "Ny text"}]

Verses that already match the FSB text are left out unless
``--keep-unchanged`` is given. The resulting patch has the form::

    {
      "base_fsb_sha256": "...",
      "updates": {"1": "Ny text för vers 1."}
    }

Examples:
    python3 scripts/make_patch.py "Lukas 2" --input draft.json --output patch.json
    cat draft.json | python3 scripts/make_patch.py "Lukasevangeliet" 2 --input - --output patch.json
    python3 scripts/make_patch.py "Lukas 2" --input draft.json --output patch.json --keep-unchanged --pretty
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from biblelib import (
    chapter_hashes,
    chapter_verse_map,
    load_dataset,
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

TOOL = "make_patch"


def parse_update_dict(raw: dict[Any, Any]) -> dict[int, str]:
    updates: dict[int, str] = {}
    for verse_raw, text in raw.items():
        try:
            verse = int(verse_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"ogiltigt versnummer: {verse_raw!r}") from exc
        updates[verse] = str(text)
    if not updates:
        raise ValueError("indata innehåller inga verser")
    return updates


def parse_update_list(items: list[Any]) -> dict[int, str]:
    updates: dict[int, str] = {}
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict) or "verse" not in item or "text" not in item:
            raise ValueError(
                f"post {index} i listan måste vara ett objekt med verse och text"
            )
        try:
            verse = int(item["verse"])
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"ogiltigt versnummer i post {index}: {item['verse']!r}"
            ) from exc
        updates[verse] = str(item["text"])
    if not updates:
        raise ValueError("listan med versändringar är tom")
    return updates


def parse_input(raw: Any) -> dict[int, str]:
    if isinstance(raw, list):
        return parse_update_list(raw)
    if not isinstance(raw, dict):
        raise ValueError("indata måste vara ett JSON-objekt eller en lista")

    updates = raw.get("updates") if "updates" in raw else raw
    if isinstance(updates, list):
        return parse_update_list(updates)
    if isinstance(updates, dict):
        return parse_update_dict(updates)
    raise ValueError("indata saknar ett giltigt updates-fält")


def render_text(data: dict[str, Any]) -> str:
    lines = [data["reference"]]
    lines.append(f"Bas-hash: {data['base_fsb_sha256']}")

    changed = ", ".join(str(verse) for verse in data["changed"]) or "–"
    unchanged = ", ".join(str(verse) for verse in data["unchanged"]) or "–"
    lines.append(f"Ändrade verser: {data['changed_count']} ({changed})")
    if data["keep_unchanged"]:
        lines.append(f"Oförändrade verser: {data['unchanged_count']} ({unchanged})")
    else:
        lines.append(
            f"Oförändrade verser: {data['unchanged_count']} ({unchanged}), hoppas över"
        )
    written = data["written_count"]
    verse_word = "vers" if written == 1 else "verser"
    lines.append(f"Skrev {written} {verse_word} till {data['output']}")
    return "\n".join(lines)


def write_patch(path: Path, patch: dict[str, Any], pretty: bool) -> None:
    if pretty:
        serialized = json.dumps(patch, ensure_ascii=False, indent=2)
    else:
        serialized = json.dumps(patch, ensure_ascii=False, separators=(",", ":"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(serialized + "\n", encoding="utf-8")


def main() -> int:
    parser = JsonArgumentParser(
        tool=TOOL,
        description="Bygg en patch-JSON åt edit_chapter.py utan att ändra FSB.xml.",
        epilog=(
            "JSON är standard. Verktyget skriver patchen till --output och en "
            "sammanfattning till stdout. Exempel: python3 scripts/make_patch.py "
            "'Lukas 2' --input draft.json --output patch.json"
        ),
    )
    parser.add_argument(
        "reference",
        help="bok och kapitel, t.ex. 'Lukas 2' eller 'Lukasevangeliet 2'",
    )
    parser.add_argument(
        "chapter",
        nargs="?",
        type=int,
        help="kapitel, om det inte anges i referensen",
    )
    parser.add_argument(
        "--input",
        required=True,
        help="JSON-fil med utkast, eller - för stdin",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="fil som patchen skrivs till",
    )
    parser.add_argument(
        "--keep-unchanged",
        action="store_true",
        help="ta med verser som redan matchar FSB-texten",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="skriv över en befintlig outputfil",
    )
    add_output_options(parser)
    args = parser.parse_args()

    output = Path(args.output)
    if output.exists() and not args.force:
        return emit_failure(
            TOOL,
            "output_exists",
            f"filen {output} finns redan; använd --force för att skriva över",
        )

    try:
        if args.chapter is None:
            book_raw, chapter = split_reference(args.reference)
        else:
            book_raw, chapter = args.reference, args.chapter
        dataset = load_dataset()
        book = resolve_book(dataset, book_raw)
    except (ValueError, OSError) as exc:
        return emit_failure(TOOL, "data_error", str(exc))

    if chapter not in book.chapters:
        return emit_failure(
            TOOL,
            "chapter_not_found",
            f"{book.swedish_name} har inget kapitel {chapter}",
            {"available_chapters": sorted(book.chapters)},
        )

    try:
        raw_input = read_json_input(args.input)
        updates = parse_input(raw_input)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return emit_failure(TOOL, "invalid_input", str(exc))

    old_map = chapter_verse_map(book, chapter)
    unknown = sorted(set(updates) - set(old_map))
    if unknown:
        return emit_failure(
            TOOL,
            "verse_not_found",
            "utkastet innehåller verser som inte finns i kapitlet",
            {"verses": unknown, "available_verses": sorted(old_map)},
        )

    invalid_text = [
        verse
        for verse, text in updates.items()
        if "\t" in text or "\n" in text or "\r" in text
    ]
    if invalid_text:
        return emit_failure(
            TOOL,
            "invalid_text",
            "verstext får inte innehålla tabb eller radbrytning",
            {"verses": sorted(invalid_text)},
        )

    changed = sorted(verse for verse in updates if updates[verse] != old_map[verse])
    unchanged = sorted(verse for verse in updates if updates[verse] == old_map[verse])

    included = sorted(updates) if args.keep_unchanged else changed
    if not included:
        return emit_failure(
            TOOL,
            "no_changes",
            "inga verser skiljer sig från nuvarande FSB-text; "
            "patchen skulle bli tom och edit_chapter accepterar inte det",
            {"unchanged": unchanged},
        )

    try:
        base_hash, _, _ = chapter_hashes(dataset, book.number, chapter)
    except (KeyError, OSError, ValueError) as exc:
        return emit_failure(TOOL, "data_error", str(exc))

    patch = {
        "base_fsb_sha256": base_hash,
        "updates": {str(verse): updates[verse] for verse in included},
    }

    try:
        write_patch(output, patch, args.pretty)
    except OSError as exc:
        return emit_failure(TOOL, "write_error", str(exc))

    data = {
        "book": {
            "number": book.number,
            "swedish_name": book.swedish_name,
        },
        "chapter": chapter,
        "reference": f"{book.swedish_name} {chapter}",
        "base_fsb_sha256": base_hash,
        "changed": changed,
        "unchanged": unchanged,
        "changed_count": len(changed),
        "unchanged_count": len(unchanged),
        "written": included,
        "written_count": len(included),
        "keep_unchanged": bool(args.keep_unchanged),
        "output": str(output),
    }

    if args.format == "text":
        print(render_text(data))
    else:
        print_json(success(TOOL, data), pretty=args.pretty)
    return 0


if __name__ == "__main__":
    sys.exit(main())
