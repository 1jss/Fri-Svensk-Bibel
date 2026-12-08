#!/usr/bin/env python3
"""Manage the translation glossary.

Machine interface (default): JSON on stdout.
Human interface: ``--format text``.

The canonical glossary is ``data/translation/glossary.tsv``. This script
validates it, searches it, shows which entries occur in a chapter, and exports
a generated Markdown overview to ``docs/GLOSSARY.md``.

Examples:
    python3 scripts/glossary.py validate
    python3 scripts/glossary.py list --category term --pretty
    python3 scripts/glossary.py list --search "förvaltare"
    python3 scripts/glossary.py show charis
    python3 scripts/glossary.py chapter "Rom 3"
    python3 scripts/glossary.py export

``chapter`` shows the entries that occur in a chapter and marks whether the
chosen Swedish form is found in the FSB text. ``list --search`` finds an entry
by id, Greek form, Swedish form or decision. The glossary is a decision log,
not a complete word list; add entries only for terms, names, measures and coins
that need a decision.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import unicodedata
from pathlib import Path

from biblelib import (
    GLOSSARY_PATH,
    ROOT,
    acquire_file_lock,
    atomic_write_text,
    chapter_verse_map,
    load_dataset,
    load_morph_chapter,
    resolve_book,
    split_reference,
)
from cli import JsonArgumentParser, add_output_options, emit_failure, print_json, success

GLOSSARY_COLUMNS = (
    "id",
    "category",
    "greek",
    "strongs",
    "swedish",
    "status",
    "decision",
    "references",
)
CATEGORIES = ("term", "name", "divine-title", "measure", "coin", "style")
CATEGORY_LABELS = {
    "term": "Termer",
    "name": "Namn",
    "divine-title": "Gudsbeteckningar",
    "measure": "Mått",
    "coin": "Mynt",
    "style": "Stilval",
}
STATUSES = ("approved", "proposed", "deprecated")
DEFAULT_EXPORT = ROOT / "docs" / "GLOSSARY.md"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
STRONGS_RE = re.compile(r"^\d+(,\d+)*$")


def load_glossary(path: Path = GLOSSARY_PATH) -> list[dict[str, str]]:
    if not path.exists():
        raise ValueError(f"ordlistan {path} finns inte")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != GLOSSARY_COLUMNS:
            raise ValueError(
                f"ordlistan {path} har fel kolumner; förväntade {GLOSSARY_COLUMNS}"
            )
        rows: list[dict[str, str]] = []
        for row in reader:
            if not any((value or "").strip() for value in row.values()):
                continue
            rows.append({column: (row.get(column) or "") for column in GLOSSARY_COLUMNS})
    return rows


def save_glossary(rows: list[dict[str, str]], path: Path = GLOSSARY_PATH) -> None:
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, delimiter="\t", fieldnames=GLOSSARY_COLUMNS, lineterminator="\n"
    )
    writer.writeheader()
    for row in rows:
        writer.writerow({column: row.get(column, "") for column in GLOSSARY_COLUMNS})
    atomic_write_text(path, buffer.getvalue())


def validate_rows(rows: list[dict[str, str]]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    seen_terms: dict[tuple[str, str], str] = {}

    for line, row in enumerate(rows, start=2):
        entry_id = row["id"].strip()
        prefix = f"rad {line} ({entry_id or 'utan id'})"
        if not entry_id:
            errors.append(f"{prefix}: id saknas")
        elif not ID_RE.match(entry_id):
            errors.append(f"{prefix}: id får bara innehålla a-z, 0-9 och bindestreck")
        elif entry_id in seen_ids:
            errors.append(f"{prefix}: dubbelt id")
        seen_ids.add(entry_id)

        if row["category"] not in CATEGORIES:
            errors.append(f"{prefix}: okänd kategori {row['category']!r}")
        if row["status"] not in STATUSES:
            errors.append(f"{prefix}: okänd status {row['status']!r}")
        if not row["swedish"].strip():
            errors.append(f"{prefix}: svensk form saknas")
        if not row["decision"].strip():
            warnings.append(f"{prefix}: beslut/motivering saknas")
        if row["category"] != "style" and not row["greek"].strip():
            errors.append(f"{prefix}: grekisk form saknas")
        if row["strongs"].strip() and not STRONGS_RE.match(row["strongs"].strip()):
            errors.append(
                f"{prefix}: strongs ska vara siffror åtskilda av kommatecken"
            )

        key = (row["greek"].strip(), row["strongs"].strip())
        if key != ("", ""):
            if key in seen_terms:
                warnings.append(
                    f"{prefix}: samma grekiska form som {seen_terms[key]}"
                )
            else:
                seen_terms[key] = entry_id

    return errors, warnings


def format_table(rows: list[dict[str, str]]) -> str:
    if not rows:
        return "Inga poster."
    widths = {
        "id": max(len("ID"), *(len(row["id"]) for row in rows)),
        "category": max(len("Kategori"), *(len(row["category"]) for row in rows)),
        "greek": max(len("Grekiska"), *(len(row["greek"]) for row in rows)),
        "swedish": max(len("Svenska"), *(len(row["swedish"]) for row in rows)),
        "status": max(len("Status"), *(len(row["status"]) for row in rows)),
    }
    lines = [
        f"{'ID':<{widths['id']}}  {'Kategori':<{widths['category']}}  "
        f"{'Grekiska':<{widths['greek']}}  {'Svenska':<{widths['swedish']}}  "
        f"{'Status':<{widths['status']}}"
    ]
    for row in rows:
        lines.append(
            f"{row['id']:<{widths['id']}}  {row['category']:<{widths['category']}}  "
            f"{row['greek']:<{widths['greek']}}  {row['swedish']:<{widths['swedish']}}  "
            f"{row['status']:<{widths['status']}}"
        )
    return "\n".join(lines)


# Swedish definite/article endings used by the simple form heuristic. Longest
# endings first so that e.g. "sonen" is reduced to "son" before "sonen" -> "sone".
SWEDISH_FORM_ENDINGS = ("erna", "arna", "orna", "en", "et", "na", "n", "t")


def normalize_greek(value: str) -> str:
    value = unicodedata.normalize("NFD", value).lower().replace("ς", "σ")
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
    return re.sub(r"\s+", " ", value).strip()


def _whole_word_in_text(word: str, text: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text))


def swedish_form_match(form: str, text: str) -> str:
    """Check a Swedish glossary form against lower-cased chapter text.

    Returns ``"exact"`` for a direct (case-insensitive) occurrence, ``"stem"``
    when a regular definite ending can be stripped and the stem occurs as a
    whole word, and ``"none"`` otherwise. This is a deliberately simple
    heuristic, not a full Swedish inflector.
    """
    form = form.strip().lower()
    if not form:
        return "none"
    if form in text:
        return "exact"

    stems = {form}
    for ending in SWEDISH_FORM_ENDINGS:
        if form.endswith(ending):
            stem = form[: -len(ending)]
            if len(stem) >= 2:
                stems.add(stem)
    for stem in sorted(stems, key=len, reverse=True):
        if stem != form and _whole_word_in_text(stem, text):
            return "stem"
    return "none"


def strongs_numbers(value: str) -> set[str]:
    return {
        part.strip().split("&", 1)[0]
        for part in value.split(",")
        if part.strip()
    }


def build_chapter_data(
    dataset,
    rows,
    book,
    chapter: int,
    show_all: bool,
) -> dict:
    fsb_map = chapter_verse_map(book, chapter)
    fsb_text = " ".join(text for text in fsb_map.values()).lower()
    morph = load_morph_chapter(dataset, book.number, chapter)

    chapter_strongs: set[str] = set()
    chapter_lemmas: set[str] = set()
    for words in morph.values():
        for _word, _function, lemma, strongs in words:
            chapter_strongs.update(strongs_numbers(strongs))
            if lemma:
                chapter_lemmas.add(normalize_greek(lemma))

    entries = []
    for row in rows:
        if row["status"] == "deprecated":
            continue
        if row["category"] == "style":
            present = False
            matched_by = None
        elif row["strongs"].strip():
            wanted = strongs_numbers(row["strongs"])
            present = bool(wanted) and wanted.issubset(chapter_strongs)
            matched_by = "strongs"
        elif row["greek"].strip():
            wanted_lemmas = [
                token for token in normalize_greek(row["greek"]).split() if token
            ]
            present = bool(wanted_lemmas) and all(
                lemma in chapter_lemmas for lemma in wanted_lemmas
            )
            matched_by = "lemma"
        else:
            present = False
            matched_by = None

        if not present and not show_all:
            continue

        forms = [form.strip().lower() for form in row["swedish"].split(" / ")]
        swedish_match = "none"
        for form in forms:
            match = swedish_form_match(form, fsb_text)
            if match == "exact":
                swedish_match = "exact"
                break
            if match == "stem":
                swedish_match = "stem"
        entries.append(
            {
                "id": row["id"],
                "category": row["category"],
                "greek": row["greek"],
                "strongs": row["strongs"],
                "swedish": row["swedish"],
                "status": row["status"],
                "present_in_greek": present,
                "matched_by": matched_by,
                "swedish_form_found": swedish_match != "none",
                "swedish_match": swedish_match,
            }
        )

    data = {
        "book": {
            "number": book.number,
            "swedish_name": book.swedish_name,
        },
        "chapter": chapter,
        "count": len(entries),
        "entries": entries,
    }
    return data


def render_chapter_text(data: dict) -> str:
    lines = [f"{data['book']['swedish_name']} {data['chapter']}"]
    lines.append(
        "  ✓ = vald svensk form finns i FSB-kapitlet (exakt eller enkel "
        "böjningsmatchning), – = ingen träff."
    )
    lines.append(
        "  Matchningskontrollen är en heuristik; kontrollera betydelsen manuellt."
    )
    lines.append("")
    for entry in data["entries"]:
        marker = "✓" if entry["swedish_form_found"] else "–"
        detail_parts = []
        if entry["matched_by"]:
            detail_parts.append(entry["matched_by"])
        if entry.get("swedish_match") == "stem":
            detail_parts.append("stam")
        detail = f" ({', '.join(detail_parts)})" if detail_parts else ""
        lines.append(
            f"  {entry['id']:<20}  {entry['greek']:<18}  "
            f"{entry['swedish']:<24}  {marker}{detail}"
        )
    if not data["entries"]:
        lines.append("  Inga ordlisteposter matchar kapitlet.")

    return "\n".join(lines)


def export_markdown(rows: list[dict[str, str]], output: Path) -> None:
    lines = [
        "# Ordlista",
        "",
        "**Genererad från `data/translation/glossary.tsv`.** Redigera inte den här",
        "filen för hand. Ändra i TSV-filen och kör:",
        "",
        "```sh",
        "python3 scripts/glossary.py export",
        "```",
        "",
        f"Antal poster: {len(rows)}.",
        "",
    ]
    for category in CATEGORIES:
        group = [row for row in rows if row["category"] == category]
        if not group:
            continue
        lines.append(f"## {CATEGORY_LABELS[category]}")
        lines.append("")
        lines.append("| ID | Grekiska | Strong | Svenska | Status | Beslut | Referens |")
        lines.append("|---|---|---|---|---|---|---|")
        for row in sorted(group, key=lambda item: item["id"]):
            values = [
                row["id"],
                row["greek"],
                row["strongs"],
                row["swedish"],
                row["status"],
                row["decision"],
                row["references"],
            ]
            escaped = [value.replace("|", "\\|") for value in values]
            lines.append("| " + " | ".join(escaped) + " |")
        lines.append("")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def save_and_export(rows: list[dict[str, str]]) -> tuple[bool, list[str], list[str]]:
    errors, warnings = validate_rows(rows)
    if errors:
        return False, errors, warnings
    save_glossary(rows)
    export_markdown(rows, DEFAULT_EXPORT)
    return True, [], warnings


def main() -> int:
    parser = JsonArgumentParser(
        tool="glossary",
        description="Ordlista och termbas för FSB.",
        epilog="Kanonisk fil: data/translation/glossary.tsv. JSON är standard.",
    )
    subparsers = parser.add_subparsers(dest="command")

    validate_parser = subparsers.add_parser("validate", help="validera ordlistan")
    add_output_options(validate_parser)

    list_parser = subparsers.add_parser("list", help="lista poster")
    list_parser.add_argument("--category", choices=CATEGORIES)
    list_parser.add_argument("--status", choices=STATUSES)
    list_parser.add_argument(
        "--search", help="sök i id, kategori, grekiska, strongs, svenska, beslut och referenser"
    )
    add_output_options(list_parser)

    show_parser = subparsers.add_parser("show", help="visa en post")
    show_parser.add_argument("id")
    add_output_options(show_parser)

    chapter_parser = subparsers.add_parser(
        "chapter",
        help="visa ordlisteposter som förekommer i ett kapitel",
    )
    chapter_parser.add_argument("reference", help="t.ex. 'Rom 3'")
    chapter_parser.add_argument("chapter", nargs="?", type=int)
    chapter_parser.add_argument(
        "--all", action="store_true", help="visa även poster som inte matchar"
    )
    add_output_options(chapter_parser)

    add_parser = subparsers.add_parser("add", help="lägg till en post")
    add_parser.add_argument("--id", required=True)
    add_parser.add_argument("--category", required=True, choices=CATEGORIES)
    add_parser.add_argument("--greek", default="")
    add_parser.add_argument("--strongs", default="")
    add_parser.add_argument("--swedish", required=True)
    add_parser.add_argument("--status", choices=STATUSES, default="proposed")
    add_parser.add_argument("--decision", default="")
    add_parser.add_argument("--references", default="")
    add_output_options(add_parser)

    edit_parser = subparsers.add_parser("edit", help="ändra en post")
    edit_parser.add_argument("id")
    edit_parser.add_argument("--category", choices=CATEGORIES)
    edit_parser.add_argument("--greek")
    edit_parser.add_argument("--strongs")
    edit_parser.add_argument("--swedish")
    edit_parser.add_argument("--status", choices=STATUSES)
    edit_parser.add_argument("--decision")
    edit_parser.add_argument("--references")
    add_output_options(edit_parser)

    export_parser = subparsers.add_parser("export", help="skriv docs/GLOSSARY.md")
    export_parser.add_argument("--output", type=Path, default=DEFAULT_EXPORT)
    add_output_options(export_parser)

    args = parser.parse_args()

    if args.command in ("add", "edit"):
        _lock = acquire_file_lock(GLOSSARY_PATH)  # held until process exit

    try:
        rows = load_glossary()
    except (OSError, ValueError) as exc:
        return emit_failure("glossary", "data_error", str(exc))

    errors, warnings = validate_rows(rows)

    if args.command == "validate":
        details = {"valid": not errors, "count": len(rows), "errors": errors, "warnings": warnings}
        if errors:
            return emit_failure(
                "glossary", "validation_failed", "ordlistan har fel", details
            )
        if args.format == "text":
            for warning in warnings:
                print(f"Varning: {warning}")
            print(f"Ordlistan är giltig: {len(rows)} poster.")
        else:
            print_json(success("glossary", details), pretty=args.pretty)
        return 0

    if args.command == "list":
        selected = rows
        if args.category:
            selected = [row for row in selected if row["category"] == args.category]
        if args.status:
            selected = [row for row in selected if row["status"] == args.status]
        if args.search:
            needle = args.search.lower()
            selected = [
                row
                for row in selected
                if needle
                in " ".join(
                    (
                        row["id"],
                        row["category"],
                        row["greek"],
                        row["strongs"],
                        row["swedish"],
                        row["decision"],
                        row["references"],
                    )
                ).lower()
            ]
        data = {"count": len(selected), "entries": selected}
        if args.format == "text":
            print(format_table(selected))
        else:
            print_json(success("glossary", data), pretty=args.pretty)
        return 0

    if args.command == "show":
        matches = [row for row in rows if row["id"] == args.id]
        if not matches:
            return emit_failure(
                "glossary", "not_found", f"ingen ordlistepost med id {args.id!r}"
            )
        if args.format == "text":
            for key, value in matches[0].items():
                print(f"{key}: {value}")
        else:
            print_json(success("glossary", {"entry": matches[0]}), pretty=args.pretty)
        return 0

    if args.command == "chapter":
        try:
            if args.chapter is None:
                book_raw, chapter = split_reference(args.reference)
            else:
                book_raw, chapter = args.reference, args.chapter
            dataset = load_dataset()
            book = resolve_book(dataset, book_raw)
        except ValueError as exc:
            return emit_failure("glossary", "invalid_reference", str(exc))
        if chapter not in book.chapters:
            return emit_failure(
                "glossary",
                "chapter_not_found",
                f"{book.swedish_name} har inget kapitel {chapter}",
                {"available_chapters": sorted(book.chapters)},
            )
        data = build_chapter_data(
            dataset,
            rows,
            book,
            chapter,
            args.all,
        )
        if args.format == "text":
            print(render_chapter_text(data))
        else:
            print_json(success("glossary", data), pretty=args.pretty)
        return 0

    if args.command == "add":
        if any(row["id"] == args.id for row in rows):
            return emit_failure(
                "glossary", "duplicate_id", f"id {args.id!r} finns redan"
            )
        row = {
            "id": args.id,
            "category": args.category,
            "greek": args.greek,
            "strongs": args.strongs,
            "swedish": args.swedish,
            "status": args.status,
            "decision": args.decision,
            "references": args.references,
        }
        candidate = rows + [row]
        ok, errors, warnings = save_and_export(candidate)
        if not ok:
            return emit_failure(
                "glossary",
                "validation_failed",
                "posten kunde inte läggas till",
                {"errors": errors, "warnings": warnings},
            )
        data = {
            "entry": row,
            "count": len(candidate),
            "markdown_output": str(DEFAULT_EXPORT.relative_to(ROOT)),
        }
        if args.format == "text":
            print(f"Lade till {args.id}.")
            print(f"Uppdaterade {data['markdown_output']} automatiskt.")
        else:
            print_json(success("glossary", data), pretty=args.pretty)
        return 0

    if args.command == "edit":
        matches = [index for index, row in enumerate(rows) if row["id"] == args.id]
        if not matches:
            return emit_failure(
                "glossary", "not_found", f"ingen ordlistepost med id {args.id!r}"
            )
        index = matches[0]
        changed = False
        for field in (
            "category",
            "greek",
            "strongs",
            "swedish",
            "status",
            "decision",
            "references",
        ):
            value = getattr(args, field)
            if value is not None:
                rows[index][field] = value
                changed = True
        if not changed:
            return emit_failure("glossary", "no_changes", "inga ändringar angavs")
        ok, errors, warnings = save_and_export(rows)
        if not ok:
            return emit_failure(
                "glossary",
                "validation_failed",
                "posten kunde inte uppdateras",
                {"errors": errors, "warnings": warnings},
            )
        data = {
            "entry": rows[index],
            "count": len(rows),
            "markdown_output": str(DEFAULT_EXPORT.relative_to(ROOT)),
        }
        if args.format == "text":
            print(f"Uppdaterade {args.id}.")
            print(f"Uppdaterade {data['markdown_output']} automatiskt.")
        else:
            print_json(success("glossary", data), pretty=args.pretty)
        return 0

    if args.command == "export":
        export_markdown(rows, args.output)
        data = {"output": str(args.output), "count": len(rows)}
        if args.format == "text":
            print(f"Skrev {args.output.relative_to(ROOT)}")
        else:
            print_json(success("glossary", data), pretty=args.pretty)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
