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

Verify mode compares the chapter in the working tree with a git revision
without writing to FSB.xml::

    python3 scripts/edit_chapter.py "Matt 1" --verify
    python3 scripts/edit_chapter.py "Matt 1" --verify --diff-from HEAD~1
    python3 scripts/edit_chapter.py "Matt 1" --verify --expect "7,8,11"

``--expect`` fails with exit code 1 unless exactly those verses changed.

Examples:
    python3 scripts/edit_chapter.py "Matt 1" --patch patch.json --dry-run
    python3 scripts/edit_chapter.py "Matt 1" --patch patch.json
    cat patch.json | python3 scripts/edit_chapter.py "Matt 1" --patch -
    python3 scripts/edit_chapter.py "Matt 1" --verify --format text
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from biblelib import (
    FSB_PATH,
    ROOT,
    chapter_hashes,
    chapter_verse_map,
    double_quote_status,
    load_dataset,
    load_notes,
    notes_for_chapter,
    quote_issues,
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
    full_verse_map,
    read_fsb_text,
    replace_verse_texts,
    verify_only_chapter_changed,
    verse_map_hash,
    write_fsb_text,
)

VALIDATE_SCRIPT = ROOT / "scripts" / "validate.py"
NOTES_SCRIPT = ROOT / "scripts" / "notes.py"
FSB_REL = FSB_PATH.relative_to(ROOT).as_posix()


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


def parse_expect(value: str) -> list[int]:
    """Parse a comma- or space-separated list of verse numbers."""
    parts = [part for part in re.split(r"[,\s]+", value.strip()) if part]
    if not parts:
        raise ValueError("--expect innehåller inga versnummer")
    verses = []
    for part in parts:
        try:
            verse = int(part)
        except ValueError:
            raise ValueError(f"ogiltigt versnummer i --expect: {part!r}") from None
        if verse < 1:
            raise ValueError(f"ogiltigt versnummer i --expect: {part!r}")
        verses.append(verse)
    return sorted(set(verses))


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


def _quote_issue_payload(
    issue: dict,
    before: dict,
    book,
    chapter: int,
    *,
    blocking: bool,
) -> dict:
    labels = {"double": "dubbla", "single": "enkla"}
    label = labels.get(issue["quote_type"], issue["quote_type"])
    unclosed_from = issue["unclosed_from"]
    location = (
        f"vers {unclosed_from}" if unclosed_from is not None else "okänd vers"
    )
    return {
        "book": {
            "number": book.number,
            "name": book.name,
            "swedish_name": book.swedish_name,
        },
        "chapter": chapter,
        "reference": f"{book.swedish_name} {chapter}",
        "quote_type": issue["quote_type"],
        "count": issue["count"],
        "balanced": issue["balanced"],
        "blocking": blocking,
        "verses": list(issue["verses"]),
        "opening_verses": list(issue["opening_verses"]),
        "closing_verses": list(issue["closing_verses"]),
        "unclosed_from": unclosed_from,
        "before": {
            "count": before["count"],
            "balanced": before["balanced"],
            "unclosed_from": before["unclosed_from"],
        },
        "message": (
            f"{book.name} {chapter}: obalans i {label} citattecken "
            f"({issue['count']}); citat som öppnas i {location} stängs inte"
        ),
    }


def book_chapter_verse_maps(
    text: str, book_number: int
) -> list[tuple[int, dict[int, str]]]:
    """Group a parsed FSB text into chapter maps for one book."""
    grouped: dict[int, dict[int, str]] = {}
    for (book, chapter, verse), value in full_verse_map(text).items():
        if book == book_number:
            grouped.setdefault(chapter, {})[verse] = value
    return [(chapter, grouped[chapter]) for chapter in sorted(grouped)]


def analyze_quote_imbalance(
    old_map: dict[int, str],
    new_map: dict[int, str],
    book,
    chapter: int,
    *,
    book_double_balanced_before: bool | None = None,
    book_double_balanced_after: bool | None = None,
) -> tuple[list[dict], list[dict]]:
    """Compare quote balance before and after a patch.

    Double quotes may span chapter boundaries, so they are evaluated for the
    whole book when the caller supplies book-level status. Single quotes are
    inner quotations and remain chapter-local.

    Existing imbalances in FSB are common, so only a change from balanced to
    unbalanced blocks the patch. Remaining imbalances are returned as
    non-blocking warnings with location details.
    """
    before = {issue["quote_type"]: issue for issue in quote_issues(old_map)}
    after = {issue["quote_type"]: issue for issue in quote_issues(new_map)}
    warnings: list[dict] = []
    blocking: list[dict] = []
    for quote_type in ("double", "single"):
        old_issue = before[quote_type]
        new_issue = after[quote_type]
        if quote_type == "double" and book_double_balanced_after is not None:
            if book_double_balanced_before and not book_double_balanced_after:
                blocking.append(
                    _quote_issue_payload(
                        new_issue, old_issue, book, chapter, blocking=True
                    )
                )
            elif (
                not book_double_balanced_before
                and not book_double_balanced_after
                and not new_issue["balanced"]
            ):
                warnings.append(
                    _quote_issue_payload(
                        new_issue, old_issue, book, chapter, blocking=False
                    )
                )
            continue
        if old_issue["balanced"] and not new_issue["balanced"]:
            blocking.append(
                _quote_issue_payload(
                    new_issue, old_issue, book, chapter, blocking=True
                )
            )
        elif not old_issue["balanced"] and not new_issue["balanced"]:
            warnings.append(
                _quote_issue_payload(
                    new_issue, old_issue, book, chapter, blocking=False
                )
            )
    return warnings, blocking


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
    for warning in data.get("quote_warnings", []):
        lines.append("")
        lines.append(f"Varning: {warning['message']}")
    lines.append("")
    if data["dry_run"]:
        lines.append("Provkörning: inget skrevs till FSB.xml.")
    elif data["applied"]:
        lines.append("Ändringarna skrevs till FSB.xml och validerades.")
    else:
        lines.append("Inga ändringar behövde skrivas.")
    return "\n".join(lines)


def render_summary(data: dict) -> str:
    def numbers(verses: list[int]) -> str:
        return ", ".join(str(verse) for verse in verses) or "–"

    changed_verses = [item["verse"] for item in data["changed"]]
    lines = [
        data["reference"],
        f"Ändrade verser: {len(changed_verses)} ({numbers(changed_verses)})",
        f"Oförändrade verser: {len(data['unchanged'])} "
        f"({numbers(data['unchanged'])})",
    ]
    for warning in data.get("quote_warnings", []):
        lines.append(f"Varning: {warning['message']}")
    if data["dry_run"]:
        lines.append("Provkörning: inget skrevs till FSB.xml.")
    elif data["applied"]:
        lines.append("Ändringarna skrevs till FSB.xml och validerades.")
    else:
        lines.append("Inga ändringar behövde skrivas.")
    return "\n".join(lines)


def _shorten(text: str, width: int = 110) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 1] + "…"


def render_diff(data: dict, max_verses: int = 6) -> str:
    """Return a short human-readable diff of the changed verses."""
    changed = data["changed"]
    if not changed:
        return ""
    lines = [f"Diff: {len(changed)} ändrade verser"]
    for item in changed[:max_verses]:
        lines.append(f"  {data['chapter']}:{item['verse']}")
        lines.append(f"  - {_shorten(item['old'])}")
        lines.append(f"  + {_shorten(item['new'])}")
    if len(changed) > max_verses:
        lines.append(f"  … {len(changed) - max_verses} fler verser")
    return "\n".join(lines)


def _verse_number_list(verses: list[int]) -> str:
    return ", ".join(str(verse) for verse in verses) or "–"


def render_verify_text(data: dict) -> str:
    lines = [
        f"{data['reference']} (jämfört med {data['revision']})",
        f"Ändrade verser: {len(data['changed'])} "
        f"({_verse_number_list(data['changed'])})",
    ]
    for item in data["diff"]:
        lines.append("")
        lines.append(f"{item['verse']}: -{item['old']}")
        lines.append(f"{item['verse']}: +{item['new']}")
    return "\n".join(lines)


def render_verify_summary(data: dict) -> str:
    return "\n".join(
        [
            f"{data['reference']} (jämfört med {data['revision']})",
            f"Ändrade verser: {len(data['changed'])} "
            f"({_verse_number_list(data['changed'])})",
            f"Oförändrade verser: {len(data['unchanged'])}",
        ]
    )


def emit_verify(data: dict, args: argparse.Namespace) -> None:
    if args.quiet:
        return
    if args.summary:
        print(render_verify_summary(data))
    elif args.format == "text":
        print(render_verify_text(data))
    else:
        print_json(success("edit_chapter", data), pretty=args.pretty)


def _chapter_map_from_verses(
    verses: dict[tuple[int, int, int], str], book_number: int, chapter: int
) -> dict[int, str]:
    return {
        verse: text
        for (book, chapter_number, verse), text in verses.items()
        if book == book_number and chapter_number == chapter
    }


def read_revision_text(
    revision: str,
) -> tuple[str | None, str | None, str | None]:
    """Return FSB.xml at a git revision, or an error type and message."""
    try:
        check = subprocess.run(
            [
                "git",
                "-C",
                str(ROOT),
                "rev-parse",
                "--verify",
                "--quiet",
                f"{revision}^{{commit}}",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None, "git_unavailable", "git finns inte; --verify kräver git"
    if check.returncode != 0:
        return (
            None,
            "revision_not_found",
            f"git-revisionen {revision!r} finns inte",
        )
    try:
        completed = subprocess.run(
            ["git", "-C", str(ROOT), "show", f"{revision}:{FSB_REL}"],
            capture_output=True,
            check=False,
        )
    except FileNotFoundError:
        return None, "git_unavailable", "git finns inte; --verify kräver git"
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        return (
            None,
            "revision_unreadable",
            f"kunde inte läsa {FSB_REL} från revisionen {revision!r}: "
            f"{detail or f'git avslutades med kod {completed.returncode}'}",
        )
    return completed.stdout.decode("utf-8-sig"), None, None


def verify_chapter(
    args: argparse.Namespace,
    book,
    chapter: int,
    expect: list[int] | None,
) -> int:
    revision = args.diff_from or "HEAD"

    revision_text, error_type, error = read_revision_text(revision)
    if error is not None:
        return emit_failure(
            "edit_chapter", error_type or "revision_error", error or ""
        )

    try:
        revision_verses = full_verse_map(revision_text or "")
    except (ET.ParseError, ValueError) as exc:
        return emit_failure(
            "edit_chapter",
            "revision_unreadable",
            f"kunde inte tolka {FSB_REL} från revisionen {revision!r}: {exc}",
            {"revision": revision},
        )

    try:
        current_text = read_fsb_text()
        current_verses = full_verse_map(current_text)
    except (OSError, ET.ParseError, ValueError) as exc:
        return emit_failure(
            "edit_chapter",
            "fsb_unreadable",
            f"kunde inte läsa {FSB_REL}: {exc}",
            {"file": FSB_REL},
        )

    old_map = _chapter_map_from_verses(revision_verses, book.number, chapter)
    if not old_map:
        available = sorted(
            {
                chapter_number
                for (book_number, chapter_number, _), _text in revision_verses.items()
                if book_number == book.number
            }
        )
        return emit_failure(
            "edit_chapter",
            "chapter_not_found_in_revision",
            f"{book.swedish_name} {chapter} finns inte i revisionen {revision!r}",
            {"revision": revision, "available_chapters": available},
        )

    new_map = _chapter_map_from_verses(current_verses, book.number, chapter)
    if not new_map:
        available = sorted(book.chapters)
        return emit_failure(
            "edit_chapter",
            "chapter_not_found",
            f"{book.swedish_name} {chapter} finns inte i {FSB_REL}",
            {"file": FSB_REL, "available_chapters": available},
        )

    diff: list[dict[str, Any]] = []
    changed: list[int] = []
    unchanged: list[int] = []
    for verse in sorted(set(old_map) | set(new_map)):
        old_text = old_map.get(verse)
        new_text = new_map.get(verse)
        if old_text is not None and old_text == new_text:
            unchanged.append(verse)
        else:
            changed.append(verse)
            diff.append(
                {
                    "verse": verse,
                    "old": old_text if old_text is not None else "",
                    "new": new_text if new_text is not None else "",
                }
            )

    data: dict[str, Any] = {
        "book": {
            "number": book.number,
            "swedish_name": book.swedish_name,
        },
        "chapter": chapter,
        "reference": f"{book.swedish_name} {chapter}",
        "revision": revision,
        "changed": changed,
        "unchanged": unchanged,
        "verse_count": len(set(old_map) | set(new_map)),
        "diff": diff,
    }
    if expect is not None:
        data["expect"] = expect
        data["expect_ok"] = expect == changed

    if expect is not None and expect != changed:
        missing = sorted(set(expect) - set(changed))
        unexpected = sorted(set(changed) - set(expect))
        return emit_failure(
            "edit_chapter",
            "expect_mismatch",
            (
                "ändrade verser matchar inte --expect: "
                f"förväntade {len(expect)} ({_verse_number_list(expect)}), "
                f"fick {len(changed)} ({_verse_number_list(changed)})"
            ),
            {
                "revision": revision,
                "expect": expect,
                "expect_ok": False,
                "changed": changed,
                "missing": missing,
                "unexpected": unexpected,
                "diff": diff,
            },
        )

    emit_verify(data, args)
    return 0


def emit_success(data: dict, args: argparse.Namespace) -> None:
    if args.quiet:
        return
    if args.summary:
        print(render_summary(data))
        diff = render_diff(data)
        if diff:
            print()
            print(diff)
    elif args.format == "text":
        print(render_text(data))
    else:
        print_json(success("edit_chapter", data), pretty=args.pretty)
        diff = render_diff(data)
        if diff:
            print(diff, file=sys.stderr)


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
            "JSON är standard. Använd --dry-run för att granska utan att skriva, "
            "--verify för att jämföra med en git-revision, --summary för kompakt "
            "text och --quiet för att tysta lyckad utdata. "
            "Exempel: python3 scripts/edit_chapter.py 'Matt 1' --patch patch.json"
        ),
    )
    parser.add_argument("reference", help="bok och kapitel, t.ex. 'Matt 1'")
    parser.add_argument("chapter", nargs="?", type=int)
    parser.add_argument(
        "--patch",
        help="JSON-fil med ändringar, eller - för stdin (krävs utan --verify)",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="jämför kapitlet i arbetskatalogen med en git-revision, utan att skriva",
    )
    parser.add_argument(
        "--diff-from",
        metavar="REV",
        help="revision att jämföra med i --verify-läget (standard: HEAD)",
    )
    parser.add_argument(
        "--expect",
        metavar="VERSER",
        help=(
            "kommaseparerade versnummer som förväntas vara ändrade i "
            "--verify-läget; avvikelse ger exitkod 1"
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validera och visa diff utan att skriva",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help=(
            "skriv en kompakt textsammanfattning med ändrade/oförändrade "
            "verser i stället för gammal och ny text"
        ),
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="skriv inget till stdout när kommandot lyckas",
    )
    add_output_options(parser)
    args = parser.parse_args()

    if args.verify:
        if args.patch is not None:
            parser.error("--patch kan inte kombineras med --verify")
    else:
        if args.patch is None:
            parser.error("--patch krävs om inte --verify används")
        if args.diff_from is not None:
            parser.error("--diff-from kräver --verify")
        if args.expect is not None:
            parser.error("--expect kräver --verify")

    expect: list[int] | None = None
    if args.expect is not None:
        try:
            expect = parse_expect(args.expect)
        except ValueError as exc:
            parser.error(str(exc))

    try:
        if args.chapter is None:
            book_raw, chapter = split_reference(args.reference)
        else:
            book_raw, chapter = args.reference, args.chapter
        dataset = load_dataset()
        book = resolve_book(dataset, book_raw)
        notes_rows = [] if args.verify else load_notes()
    except (ValueError, OSError, ET.ParseError) as exc:
        return emit_failure("edit_chapter", "data_error", str(exc))

    if chapter not in book.chapters:
        return emit_failure(
            "edit_chapter",
            "chapter_not_found",
            f"{book.swedish_name} har inget kapitel {chapter}",
            {"available_chapters": sorted(book.chapters)},
        )

    if args.verify:
        return verify_chapter(args, book, chapter, expect)

    try:
        raw_patch = read_json_input(args.patch)
        updates, base_hash = parse_patch(raw_patch)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return emit_failure("edit_chapter", "invalid_patch", str(exc))

    old_text = read_fsb_text()
    old_map = raw_chapter_verse_map(old_text, book.number, chapter)
    book_double_before = double_quote_status(
        book_chapter_verse_maps(old_text, book.number)
    )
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
        quote_warnings, _ = analyze_quote_imbalance(
            old_map,
            old_map,
            book,
            chapter,
            book_double_balanced_before=book_double_before["balanced"],
            book_double_balanced_after=book_double_before["balanced"],
        )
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
            "quote_warnings": quote_warnings,
            "validation": {
                "xml": {"ok": True, "skipped": True},
                "notes": {"ok": True, "skipped": True},
            },
        }
        emit_success(data, args)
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

    book_double_after = double_quote_status(
        book_chapter_verse_maps(new_text, book.number)
    )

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

    quote_warnings, blocking_quotes = analyze_quote_imbalance(
        old_map,
        new_map,
        book,
        chapter,
        book_double_balanced_before=book_double_before["balanced"],
        book_double_balanced_after=book_double_after["balanced"],
    )
    if blocking_quotes:
        first = blocking_quotes[0]
        details = {
            "book": {
                "number": book.number,
                "name": book.name,
                "swedish_name": book.swedish_name,
            },
            "chapter": chapter,
            "reference": f"{book.swedish_name} {chapter}",
            "quote_type": first["quote_type"],
            "count": first["count"],
            "verses": first["verses"],
            "unclosed_from": first["unclosed_from"],
            "issues": blocking_quotes,
            "quote_warnings": quote_warnings,
        }
        return emit_failure(
            "edit_chapter",
            "quote_imbalance",
            "patchen inför en ny citatobalans i kapitlet",
            details,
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
        "quote_warnings": quote_warnings,
        "validation": {
            "xml": {"ok": True, "skipped": bool(args.dry_run)},
            "notes": {"ok": True, "skipped": bool(args.dry_run)},
        },
        "file": "data/bibles/FSB.xml",
    }

    if args.dry_run:
        emit_success(data, args)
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
    emit_success(data, args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
