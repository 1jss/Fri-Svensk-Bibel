#!/usr/bin/env python3
"""Fix verse boundaries where a sentence continues with lowercase ``och``.

A verse that continues a sentence starts with a lowercase letter. When the next
verse starts with ``och`` and the previous verse still ends with a period, the
period is the inconsistent part. This tool removes that period and keeps
``och`` at the start of the next verse.

The scan covers the whole Bible. Only periods are fixed automatically. Question
marks and exclamation marks are reported but left untouched, because removing
them changes the sentence type and needs a human decision.

The tool is a dry run unless ``--apply`` is given:

    python3 scripts/fix_continuations.py --format text
    python3 scripts/fix_continuations.py --apply --format text

After writing, the tool re-validates ``FSB.xml`` and rolls back if validation
reports an error.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

from biblelib import ROOT, continuation_issues, remove_final_period
from cli import (
    JsonArgumentParser,
    add_output_options,
    emit_failure,
    print_json,
    success,
)
from fsb_edit import (
    full_verse_map,
    read_fsb_text,
    replace_verse_texts,
    write_fsb_text,
)

TOOL = "fix_continuations"
VALIDATE_SCRIPT = ROOT / "scripts" / "validate.py"


def find_changes(
    verses: dict[tuple[int, int, int], str],
) -> tuple[list[dict], list[dict]]:
    """Return fixable and unfixable continuation issues for all books."""
    by_book: dict[int, dict[int, dict[int, str]]] = {}
    for (book, chapter, verse), text in verses.items():
        by_book.setdefault(book, {}).setdefault(chapter, {})[verse] = text

    changes: list[dict] = []
    remaining: list[dict] = []
    for book_number in sorted(by_book):
        chapters = [
            (chapter, by_book[book_number][chapter])
            for chapter in sorted(by_book[book_number])
        ]
        for issue in continuation_issues(chapters):
            issue = {"book": book_number, **issue}
            if not issue["fixable"] and issue["closing"]:
                # A quoted question or exclamation can end inside a larger
                # sentence that continues with lowercase "och".
                continue
            old_text = by_book[book_number][issue["chapter"]][issue["verse"]]
            new_text = remove_final_period(old_text)
            if new_text == old_text:
                remaining.append(issue)
                continue
            changes.append(
                {
                    **issue,
                    "old": old_text,
                    "new": new_text,
                }
            )
    return changes, remaining


def apply_changes(
    text: str, changes: list[dict]
) -> str:
    updates: dict[tuple[int, int], dict[int, str]] = {}
    for change in changes:
        updates.setdefault(
            (change["book"], change["chapter"]), {}
        )[change["verse"]] = change["new"]

    new_text = text
    for (book_number, chapter), verse_updates in sorted(updates.items()):
        new_text = replace_verse_texts(
            new_text, book_number, chapter, verse_updates
        )
    return new_text


def verify_changes(
    old_text: str, new_text: str, changes: list[dict]
) -> None:
    old_verses = full_verse_map(old_text)
    new_verses = full_verse_map(new_text)
    expected = {
        (change["book"], change["chapter"], change["verse"]): change["new"]
        for change in changes
    }
    for key in sorted(set(old_verses) | set(new_verses)):
        expected_text = expected.get(key, old_verses.get(key))
        if new_verses.get(key) != expected_text:
            raise ValueError(
                "oväntad ändring utanför fixen: "
                f"{key[0]}:{key[1]}:{key[2]}"
            )


def run_validation() -> tuple[int, dict | None, str]:
    completed = subprocess.run(
        [sys.executable, str(VALIDATE_SCRIPT), "--json", "--details"],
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


def render_text(data: dict, details: bool = False) -> str:
    lines = [
        f"Versgränser med 'och': {data['change_count']} period(er) att ta bort "
        f"i {data['chapter_count']} kapitel.",
    ]
    if data["changes"] and details:
        for change in data["changes"]:
            lines.append(
                f"{change['book']}:{change['chapter']}:{change['verse']} -> "
                f"{change['next_chapter']}:{change['next_verse']}"
            )
    if data["remaining"]:
        lines.append("")
        lines.append(
            "Kvar för manuell bedömning (annan slutpunkt än punkt): "
            f"{len(data['remaining'])}"
        )
        for issue in data["remaining"]:
            lines.append(
                f"  {issue['book']}:{issue['chapter']}:{issue['verse']} "
                f"slutar med {issue['punctuation']!r}; "
                f"{issue['next_chapter']}:{issue['next_verse']} börjar med 'och'"
            )
    lines.append("")
    if data["applied"]:
        lines.append("FSB.xml uppdaterades och validerades.")
    else:
        lines.append("Provkörning: inget skrevs till FSB.xml (använd --apply).")
    return "\n".join(lines)


def main() -> int:
    parser = JsonArgumentParser(
        tool=TOOL,
        description=(
            "Ta bort punkt före verser som fortsätter med litet 'och'."
        ),
        epilog=(
            "Standard är provkörning. Använd --apply för att skriva till "
            "FSB.xml. Endast punkt tas bort automatiskt; frågetecken och "
            "utropstecken rapporteras för manuell bedömning. "
            "Exempel: python3 scripts/fix_continuations.py --apply --format text"
        ),
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="skriv ändringarna till FSB.xml (standard är provkörning)",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="lista varje ändrad vers i textutdata",
    )
    add_output_options(parser)
    args = parser.parse_args()

    try:
        old_text = read_fsb_text()
        old_verses = full_verse_map(old_text)
        changes, remaining = find_changes(old_verses)
    except (OSError, ValueError) as exc:
        return emit_failure(TOOL, "data_error", str(exc))

    chapter_count = len({(change["book"], change["chapter"]) for change in changes})
    data = {
        "applied": False,
        "change_count": len(changes),
        "chapter_count": chapter_count,
        "changes": changes,
        "remaining": remaining,
        "file": "data/bibles/FSB.xml",
    }

    if not changes:
        if args.format == "text":
            print(render_text(data, details=args.details))
        else:
            print_json(success(TOOL, data), pretty=args.pretty)
        return 0

    try:
        new_text = apply_changes(old_text, changes)
        verify_changes(old_text, new_text, changes)
    except ValueError as exc:
        return emit_failure(TOOL, "fix_application_failed", str(exc))

    if not args.apply:
        if args.format == "text":
            print(render_text(data, details=args.details))
        else:
            print_json(success(TOOL, data), pretty=args.pretty)
        return 0

    write_fsb_text(new_text)
    validate_code, validate_payload, validate_stderr = run_validation()
    if validate_code != 0:
        write_fsb_text(old_text)
        return emit_failure(
            TOOL,
            "validation_failed",
            "ändringarna skrevs inte eftersom valideringen misslyckades",
            {
                "rolled_back": True,
                "validation": validate_payload or validate_stderr,
            },
        )

    data["applied"] = True
    if validate_payload:
        data["validation"] = validate_payload.get("data", {}).get("summary", {})
    if args.format == "text":
        print(render_text(data, details=args.details))
    else:
        print_json(success(TOOL, data), pretty=args.pretty)
    return 0


if __name__ == "__main__":
    sys.exit(main())
