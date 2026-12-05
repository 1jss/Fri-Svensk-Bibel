#!/usr/bin/env python3
"""Track self-checked New Testament chapters.

Machine interface (default): JSON on stdout.
Human interface: ``--format text``.

Status is stored per chapter in ``data/translation/status.json``.
Self-checked chapters store SHA-256 hashes for FSB text, Greek text and active
notes.

Examples:
    python3 scripts/track.py
    python3 scripts/track.py status --book "Matteusevangeliet" --pretty
    python3 scripts/track.py show "Lukas 2"
    python3 scripts/track.py show "Lukasevangeliet" 2
    python3 scripts/track.py set "Lukas 2" in_progress
    python3 scripts/track.py set "Lukasevangeliet" 2 in_progress
    python3 scripts/track.py set "Matteusevangeliet" 1 self_checked
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from biblelib import (
    NT_FIRST,
    NT_LAST,
    STATUS_LABELS,
    STATUSES,
    chapter_hashes,
    chapter_key,
    chapter_state,
    chapter_verse_map,
    load_dataset,
    load_notes,
    load_status,
    notes_for_chapter,
    nt_chapters,
    resolve_book,
    save_status,
    split_reference,
)
from cli import JsonArgumentParser, add_output_options, emit_failure, print_json, success

STATUS_ALIASES = {
    "todo": "not_started",
    "reset": "not_started",
    "ej_paborjad": "not_started",
    "start": "in_progress",
    "pagar": "in_progress",
    "pagaende": "in_progress",
    "progress": "in_progress",
    "self_checked": "self_checked",
    "self-checked": "self_checked",
    "sjalvkontrollerad": "self_checked",
    "checked": "self_checked",
}


STATUS_HELP = "not_started, in_progress eller self_checked"


def normalize_status(raw: str) -> str:
    key = raw.strip().lower().replace("-", "_")
    return STATUS_ALIASES.get(key, key)


def is_status(raw: str) -> bool:
    return normalize_status(raw) in STATUSES


def parse_status(parser: argparse.ArgumentParser, raw: str) -> str:
    key = normalize_status(raw)
    if key not in STATUSES:
        raise ValueError(f"okänd status {raw!r}; använd {STATUS_HELP}")
    return key


def looks_like_reference(value: str) -> bool:
    try:
        split_reference(value)
    except ValueError:
        return False
    return True


def parse_show_arguments(parts: list[str]) -> tuple[str, int]:
    """Parse ``"Lukas 2"`` or the older ``"Lukasevangeliet" 2`` form."""
    usage = 'använd t.ex. show "Lukas 2" eller show "Lukasevangeliet" 2'
    if len(parts) == 1:
        try:
            return split_reference(parts[0])
        except ValueError as exc:
            raise ValueError(f"{exc}; {usage}") from exc
    if len(parts) == 2:
        if looks_like_reference(parts[0]):
            raise ValueError(f"för många argument; {usage}")
        try:
            chapter = int(parts[1])
        except ValueError as exc:
            raise ValueError(
                f"kapitel måste vara ett heltal, fick {parts[1]!r}; {usage}"
            ) from exc
        return parts[0], chapter
    raise ValueError(f"för många argument; {usage}")


def parse_set_arguments(parts: list[str]) -> tuple[str, int, str]:
    """Parse ``"Lukas 2" in_progress`` or ``"Lukasevangeliet" 2 in_progress``."""
    usage = (
        'använd t.ex. set "Lukas 2" in_progress eller '
        'set "Lukasevangeliet" 2 in_progress'
    )
    if len(parts) == 1:
        raise ValueError(f"status saknas; {usage}")
    if len(parts) == 2:
        book_part, second = parts
        if is_status(second):
            try:
                book_raw, chapter = split_reference(book_part)
            except ValueError as exc:
                raise ValueError(
                    f"kapitelnummer saknas i referensen {book_part!r}; {usage}"
                ) from exc
            return book_raw, chapter, second
        if second.lstrip("+-").isdigit():
            raise ValueError(f"status saknas; {usage}")
        try:
            book_raw, chapter = split_reference(book_part)
        except ValueError as exc:
            raise ValueError(f"{exc}; {usage}") from exc
        return book_raw, chapter, second
    if len(parts) == 3:
        book_part, chapter_part, status_part = parts
        if looks_like_reference(book_part):
            raise ValueError(f"för många argument; {usage}")
        try:
            chapter = int(chapter_part)
        except ValueError as exc:
            raise ValueError(
                f"kapitel måste vara ett heltal, fick {chapter_part!r}; {usage}"
            ) from exc
        return book_part, chapter, status_part
    raise ValueError(f"för många argument; {usage}")


def valid_transition(current: str, new: str) -> bool:
    if new == "self_checked":
        return current in ("in_progress", "self_checked")
    return True


def book_counts(dataset, status_data, notes_rows, book) -> dict[str, int]:
    counts = {status: 0 for status in STATUSES}
    counts["stale"] = 0
    for chapter in sorted(book.chapters):
        state = chapter_state(
            dataset, status_data, book.number, chapter, notes_rows=notes_rows
        )
        counts[state] += 1
    return counts


def book_payload(dataset, status_data, notes_rows, book) -> dict:
    counts = book_counts(dataset, status_data, notes_rows, book)
    return {
        "number": book.number,
        "swedish_name": book.swedish_name,
        "total": len(book.chapters),
        "self_checked": counts["self_checked"],
        "in_progress": counts["in_progress"],
        "not_started": counts["not_started"],
        "stale": counts["stale"],
    }


def find_next_chapter(dataset, status_data, notes_rows, selected_book=None):
    candidates = (
        [(selected_book, chapter) for chapter in sorted(selected_book.chapters)]
        if selected_book is not None
        else list(nt_chapters(dataset))
    )
    for wanted in ("in_progress", "stale", "not_started"):
        for book, chapter in candidates:
            state = chapter_state(
                dataset, status_data, book.number, chapter, notes_rows=notes_rows
            )
            if state == wanted:
                return book, chapter, wanted
    return None


def find_stale_chapters(dataset, status_data, notes_rows, selected_book=None):
    candidates = (
        [(selected_book, chapter) for chapter in sorted(selected_book.chapters)]
        if selected_book is not None
        else list(nt_chapters(dataset))
    )
    return [
        (book, chapter)
        for book, chapter in candidates
        if chapter_state(
            dataset, status_data, book.number, chapter, notes_rows=notes_rows
        )
        == "stale"
    ]


def build_report_data(
    dataset,
    status_data,
    notes_rows,
    selected_book=None,
    include_books: bool = False,
) -> dict:
    books = (
        [selected_book]
        if selected_book is not None
        else [
            dataset.books[number]
            for number in sorted(dataset.books)
            if NT_FIRST <= number <= NT_LAST
        ]
    )
    book_rows = [
        book_payload(dataset, status_data, notes_rows, book) for book in books
    ]
    total = sum(row["total"] for row in book_rows)
    self_checked = sum(row["self_checked"] for row in book_rows)
    in_progress = sum(row["in_progress"] for row in book_rows)
    not_started = sum(row["not_started"] for row in book_rows)
    stale = sum(row["stale"] for row in book_rows)
    next_chapter = find_next_chapter(
        dataset, status_data, notes_rows, selected_book
    )
    stale_chapters = find_stale_chapters(
        dataset, status_data, notes_rows, selected_book
    )

    next_payload = None
    if next_chapter:
        book, chapter, state = next_chapter
        next_payload = {
            "book_number": book.number,
            "swedish_name": book.swedish_name,
            "chapter": chapter,
            "state": state,
            "reference": f"{book.swedish_name} {chapter}",
        }

    show_book_rows = include_books or selected_book is not None
    return {
        "scope": "NT",
        "selected_book": (
            {
                "number": selected_book.number,
                "swedish_name": selected_book.swedish_name,
            }
            if selected_book is not None
            else None
        ),
        "total": total,
        "self_checked": self_checked,
        "in_progress": in_progress,
        "not_started": not_started,
        "stale": stale,
        "percent_self_checked": round(100 * self_checked / total, 1) if total else 0.0,
        "books_included": show_book_rows,
        "books": book_rows if show_book_rows else [],
        "next": next_payload,
        "stale_chapters": [
            {
                "book_number": book.number,
                "swedish_name": book.swedish_name,
                "chapter": chapter,
                "reference": f"{book.swedish_name} {chapter}",
            }
            for book, chapter in stale_chapters
        ],
    }


def render_report_text(data: dict) -> str:
    title = (
        data["selected_book"]["swedish_name"]
        if data["selected_book"]
        else "Nya testamentet"
    )
    lines = [
        f"Översättningsstatus – {title}",
        "Grundtext: Nestle 1904 · Svensk text: FSB · Noter: notes.tsv",
        f"Självkontrollerade: {data['self_checked']}/{data['total']} kapitel "
        f"({str(data['percent_self_checked']).replace('.', ',')} %)",
        f"Pågår: {data['in_progress']} · Ej påbörjade: {data['not_started']} · "
        f"Inaktuella: {data['stale']}",
        "",
    ]
    if data["books"]:
        name_width = max(len(row["swedish_name"]) for row in data["books"])
        lines.append(
            f"{'Bok':<{name_width}}  {'Självkontr.':>10}  "
            f"{'Pågår':>6}  {'Kvar':>5}  {'Inaktuella':>10}"
        )
        for row in data["books"]:
            lines.append(
                f"{row['swedish_name']:<{name_width}}  "
                f"{row['self_checked']:>10}  {row['in_progress']:>6}  "
                f"{row['not_started']:>5}  {row['stale']:>10}"
            )
    if data["stale_chapters"]:
        lines.append("")
        lines.append("Inaktuella kapitel (kräver ny självkontroll):")
        for item in data["stale_chapters"]:
            lines.append(f"  - {item['reference']}")
    if lines and lines[-1] != "":
        lines.append("")
    if data["next"]:
        lines.append(
            f"Nästa kapitel: {data['next']['reference']} "
            f"({STATUS_LABELS[data['next']['state']]})"
        )
    else:
        lines.append("Alla kapitel i urvalet är självkontrollerade.")
    return "\n".join(lines)


def build_show_data(dataset, status_data, notes_rows, book, chapter: int) -> dict:
    entry = status_data["chapters"].get(chapter_key(book.number, chapter))
    state = chapter_state(
        dataset, status_data, book.number, chapter, notes_rows=notes_rows
    )
    fsb_map = chapter_verse_map(book, chapter)
    greek_map = dataset.greek.get((book.number, chapter), {})
    fsb_hash, greek_hash, notes_digest = chapter_hashes(
        dataset, book.number, chapter, notes_rows=notes_rows
    )
    chapter_notes = notes_for_chapter(notes_rows, book.number, chapter)

    def hash_payload(stored_key: str, current: str) -> dict:
        stored = entry.get(stored_key) if entry else None
        return {
            "stored": stored,
            "current": current,
            "matches": stored == current if stored is not None else None,
        }

    return {
        "book": {
            "number": book.number,
            "swedish_name": book.swedish_name,
        },
        "chapter": chapter,
        "reference": f"{book.swedish_name} {chapter}",
        "status": state,
        "stale": state == "stale",
        "entry": entry,
        "hashes": {
            "fsb_sha256": hash_payload("fsb_sha256", fsb_hash),
            "greek_sha256": hash_payload("greek_sha256", greek_hash),
            "notes_sha256": hash_payload("notes_sha256", notes_digest),
        },
        "counts": {
            "fsb_verses": len(fsb_map),
            "greek_verses": len(greek_map),
            "empty_fsb_verses": sum(
                1 for text in fsb_map.values() if not text.strip()
            ),
            "active_notes": len(chapter_notes),
            "proposed_notes": sum(
                1 for row in chapter_notes if row["status"] == "proposed"
            ),
            "approved_notes": sum(
                1 for row in chapter_notes if row["status"] == "approved"
            ),
        },
    }


def render_show_text(data: dict) -> str:
    lines = [
        f"{data['reference']} ({data['book']['number']}:{data['chapter']})",
        f"Status: {STATUS_LABELS[data['status']]}",
    ]
    entry = data["entry"] or {}
    if entry.get("date"):
        lines.append(f"Datum: {entry['date']}")
    if entry.get("note"):
        lines.append(f"Anteckning: {entry['note']}")
    for label, key in (
        ("FSB-text", "fsb_sha256"),
        ("Grekisk text", "greek_sha256"),
        ("Noter", "notes_sha256"),
    ):
        matches = data["hashes"][key]["matches"]
        if matches is None:
            lines.append(f"{label}: ingen sparad hash")
        else:
            lines.append(
                f"{label}: "
                + (
                    "oförändrad sedan självkontrollen"
                    if matches
                    else "ÄNDRAD sedan självkontrollen"
                )
            )
    counts = data["counts"]
    lines.append(
        f"Verser: {counts['fsb_verses']} i FSB, {counts['greek_verses']} i Nestle 1904, "
        f"{counts['empty_fsb_verses']} tomma i FSB"
    )
    lines.append(
        f"Noter: {counts['active_notes']} aktiva, "
        f"{counts['proposed_notes']} föreslagna, {counts['approved_notes']} godkända"
    )
    return "\n".join(lines)


def apply_status(
    dataset,
    status_data,
    notes_rows,
    book,
    chapter: int,
    status: str,
    note,
) -> dict:
    key = chapter_key(book.number, chapter)
    if status == "not_started":
        removed = status_data["chapters"].pop(key, None)
        entry = None
    else:
        entry = status_data["chapters"].get(key, {})
        entry["status"] = status
        entry["date"] = date.today().isoformat()
        if note is not None:
            entry["note"] = note
        if status == "self_checked":
            fsb_hash, greek_hash, notes_digest = chapter_hashes(
                dataset, book.number, chapter, notes_rows=notes_rows
            )
            entry["fsb_sha256"] = fsb_hash
            entry["greek_sha256"] = greek_hash
            entry["notes_sha256"] = notes_digest
        else:
            entry.pop("fsb_sha256", None)
            entry.pop("greek_sha256", None)
            entry.pop("notes_sha256", None)
        status_data["chapters"][key] = entry
        removed = None
    save_status(status_data)
    return {
        "book": {
            "number": book.number,
            "swedish_name": book.swedish_name,
        },
        "chapter": chapter,
        "reference": f"{book.swedish_name} {chapter}",
        "status": status,
        "entry": entry,
        "removed_entry": removed,
    }


def main() -> int:
    parser = JsonArgumentParser(
        tool="track",
        description="Status för revision av Nya testamentet mot Nestle 1904.",
        epilog=(
            "JSON är standard. Använd --format text för mänsklig läsning. "
            "Statusfil: data/translation/status.json."
        ),
    )
    add_output_options(parser)
    subparsers = parser.add_subparsers(dest="command")

    status_parser = subparsers.add_parser("status", help="visa progress")
    status_parser.add_argument("--book", help="visa bara en bok")
    status_parser.add_argument(
        "--books", action="store_true", help="inkludera per-bok-tabellen"
    )
    add_output_options(status_parser)

    show_parser = subparsers.add_parser("show", help="visa status för ett kapitel")
    show_parser.add_argument(
        "reference",
        nargs="+",
        metavar="REFERENS",
        help='t.ex. "Lukas 2" eller "Lukasevangeliet" 2',
    )
    add_output_options(show_parser)

    set_parser = subparsers.add_parser("set", help="sätt status för ett kapitel")
    set_parser.add_argument(
        "reference",
        nargs="+",
        metavar="REFERENS",
        help='t.ex. "Lukas 2" in_progress eller "Lukasevangeliet" 2 in_progress',
    )
    set_parser.add_argument("--note", help="kort anteckning")
    add_output_options(set_parser)

    args = parser.parse_args()

    try:
        dataset = load_dataset()
        status_data = load_status()
        notes_rows = load_notes()
    except (OSError, ValueError) as exc:
        return emit_failure("track", "data_error", str(exc))

    if args.command in (None, "status"):
        selected_book = None
        book_raw = getattr(args, "book", None)
        if book_raw:
            try:
                selected_book = resolve_book(dataset, book_raw)
            except ValueError as exc:
                return emit_failure("track", "invalid_reference", str(exc))
            if not (NT_FIRST <= selected_book.number <= NT_LAST):
                return emit_failure(
                    "track",
                    "old_testament_not_tracked",
                    f"{selected_book.swedish_name} tillhör Gamla testamentet",
                )
        try:
            data = build_report_data(
                dataset,
                status_data,
                notes_rows,
                selected_book=selected_book,
                include_books=getattr(args, "books", False),
            )
        except (OSError, ValueError) as exc:
            return emit_failure("track", "hash_error", str(exc))
        if args.format == "text":
            print(render_report_text(data))
        else:
            print_json(success("track", data), pretty=args.pretty)
        return 0

    if args.command == "show":
        try:
            book_raw, chapter = parse_show_arguments(args.reference)
        except ValueError as exc:
            return emit_failure("track", "invalid_reference", str(exc))
        status_raw = None
    elif args.command == "set":
        try:
            book_raw, chapter, status_raw = parse_set_arguments(args.reference)
        except ValueError as exc:
            return emit_failure("track", "usage_error", str(exc))
    else:
        parser.print_help()
        return 1

    try:
        book = resolve_book(dataset, book_raw)
    except ValueError as exc:
        return emit_failure("track", "invalid_reference", str(exc))

    if not (NT_FIRST <= book.number <= NT_LAST):
        return emit_failure(
            "track",
            "old_testament_not_tracked",
            f"{book.swedish_name} tillhör Gamla testamentet",
        )

    if args.command == "show":
        if chapter not in book.chapters:
            return emit_failure(
                "track",
                "chapter_not_found",
                f"{book.swedish_name} har inget kapitel {chapter}",
                {"available_chapters": sorted(book.chapters)},
            )
        try:
            data = build_show_data(dataset, status_data, notes_rows, book, chapter)
        except (OSError, ValueError) as exc:
            return emit_failure("track", "hash_error", str(exc))
        if args.format == "text":
            print(render_show_text(data))
        else:
            print_json(success("track", data), pretty=args.pretty)
        return 0

    if args.command == "set":
        try:
            status = parse_status(parser, status_raw)
        except ValueError as exc:
            return emit_failure("track", "invalid_status", str(exc))
        if chapter not in book.chapters:
            return emit_failure(
                "track",
                "chapter_not_found",
                f"{book.swedish_name} har inget kapitel {chapter}",
                {"available_chapters": sorted(book.chapters)},
            )
        current_entry = status_data["chapters"].get(
            chapter_key(book.number, chapter), {}
        )
        current_status = current_entry.get("status", "not_started")
        if not valid_transition(current_status, status):
            return emit_failure(
                "track",
                "invalid_transition",
                f"kan inte gå från {current_status} till {status}",
                {
                    "current": current_status,
                    "requested": status,
                    "hint": "gå via in_progress och self_checked i ordning",
                },
            )
        try:
            data = apply_status(
                dataset,
                status_data,
                notes_rows,
                book,
                chapter,
                status,
                args.note,
            )
        except (OSError, ValueError) as exc:
            return emit_failure("track", "hash_error", str(exc))
        if args.format == "text":
            print(f"{data['reference']}: {STATUS_LABELS[status]}")
            if status == "self_checked":
                print(
                    "Kör python3 scripts/validate.py --json och committa "
                    "FSB.xml + status.json."
                )
        else:
            print_json(success("track", data), pretty=args.pretty)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
