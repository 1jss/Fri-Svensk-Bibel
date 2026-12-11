#!/usr/bin/env python3
"""Manage the New and Old Testament translation glossaries.

Machine interface (default): JSON on stdout.
Human interface: ``--format text``.

The canonical glossaries are separated by testament:

- ``data/translation/glossary-nt.tsv`` – Greek forms and Strong's numbers.
- ``data/translation/glossary-ot.tsv`` – Hebrew forms and Strong's numbers.

Each glossary is a decision log, not a complete word list. Add entries only
for terms, names, measures and coins that need a decision. This script
validates the files, searches them, shows which entries occur in a chapter and
exports generated Markdown overviews.

Examples:
    python3 scripts/glossary.py validate
    python3 scripts/glossary.py list --scope nt --category term --pretty
    python3 scripts/glossary.py list --search "förvaltare"
    python3 scripts/glossary.py show charis
    python3 scripts/glossary.py chapter "Rom 3"
    python3 scripts/glossary.py chapter "Gen 1"
    python3 scripts/glossary.py export --scope all
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from biblelib import (
    GLOSSARY_NT_PATH,
    GLOSSARY_OT_PATH,
    ROOT,
    acquire_file_lock,
    atomic_write_text,
    chapter_verse_map,
    load_dataset,
    load_hebrew_words_with_strongs_for_fsb_chapter,
    load_morph_for_fsb_chapter,
    resolve_book,
    split_reference,
    testament_scope,
)
from cli import JsonArgumentParser, add_output_options, emit_failure, print_json, success

NT_COLUMNS = (
    "id",
    "category",
    "greek",
    "strongs",
    "swedish",
    "status",
    "decision",
    "references",
)
OT_COLUMNS = (
    "id",
    "category",
    "hebrew",
    "strongs",
    "swedish",
    "status",
    "decision",
    "references",
)
# Backwards-compatible alias for the former single-glossary schema.
GLOSSARY_COLUMNS = NT_COLUMNS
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
SCOPES = ("nt", "ot")
SCOPE_CHOICES = ("all", "nt", "ot")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
STRONGS_RE = re.compile(r"^\d+(,\d+)*$")


@dataclass(frozen=True)
class GlossaryScope:
    key: str
    label: str
    title: str
    source_column: str
    source_label: str
    columns: tuple[str, ...]
    path: Path
    export_path: Path


SCOPE_CONFIG = {
    "nt": GlossaryScope(
        key="nt",
        label="Nya testamentet",
        title="Ordlista – Nya testamentet",
        source_column="greek",
        source_label="Grekiska",
        columns=NT_COLUMNS,
        path=GLOSSARY_NT_PATH,
        export_path=ROOT / "docs" / "GLOSSARY-NT.md",
    ),
    "ot": GlossaryScope(
        key="ot",
        label="Gamla testamentet",
        title="Ordlista – Gamla testamentet",
        source_column="hebrew",
        source_label="Hebreiska",
        columns=OT_COLUMNS,
        path=GLOSSARY_OT_PATH,
        export_path=ROOT / "docs" / "GLOSSARY-OT.md",
    ),
}
DEFAULT_EXPORT = SCOPE_CONFIG["nt"].export_path


def scope_config(scope: str) -> GlossaryScope:
    try:
        return SCOPE_CONFIG[scope]
    except KeyError as exc:
        raise ValueError(f"okänt scope {scope!r}; använd nt eller ot") from exc


def selected_scopes(scope: str) -> list[str]:
    if scope == "all":
        return list(SCOPES)
    return [scope_config(scope).key]


def load_glossary(scope: str, path: Path | None = None) -> list[dict[str, str]]:
    config = scope_config(scope)
    source = path or config.path
    if not source.exists():
        raise ValueError(f"ordlistan {source} finns inte")
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != config.columns:
            raise ValueError(
                f"ordlistan {source} har fel kolumner; förväntade {config.columns}"
            )
        rows: list[dict[str, str]] = []
        for row in reader:
            if not any((value or "").strip() for value in row.values()):
                continue
            rows.append({column: (row.get(column) or "") for column in config.columns})
    return rows


def save_glossary(rows: list[dict[str, str]], scope: str) -> None:
    config = scope_config(scope)
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, delimiter="\t", fieldnames=config.columns, lineterminator="\n"
    )
    writer.writeheader()
    for row in rows:
        writer.writerow({column: row.get(column, "") for column in config.columns})
    atomic_write_text(config.path, buffer.getvalue())


def validate_rows(
    rows: list[dict[str, str]], scope: str
) -> tuple[list[str], list[str]]:
    config = scope_config(scope)
    source_column = config.source_column
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    seen_terms: dict[tuple[str, str], str] = {}

    for line, row in enumerate(rows, start=2):
        entry_id = row["id"].strip()
        prefix = f"{scope.upper()} rad {line} ({entry_id or 'utan id'})"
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
        if row["category"] != "style" and not row[source_column].strip():
            errors.append(f"{prefix}: {config.source_label.lower()} form saknas")
        if row["strongs"].strip() and not STRONGS_RE.match(row["strongs"].strip()):
            errors.append(
                f"{prefix}: strongs ska vara siffror åtskilda av kommatecken"
            )

        key = (row[source_column].strip(), row["strongs"].strip())
        if key != ("", ""):
            if key in seen_terms:
                warnings.append(
                    f"{prefix}: samma {config.source_label.lower()} form som "
                    f"{seen_terms[key]}"
                )
            else:
                seen_terms[key] = entry_id

    return errors, warnings


def format_table(
    rows: list[dict[str, str]], scope: str, show_scope: bool = False
) -> str:
    config = scope_config(scope)
    if not rows:
        return "Inga poster."
    widths = {
        "id": max(len("ID"), *(len(row["id"]) for row in rows)),
        "category": max(len("Kategori"), *(len(row["category"]) for row in rows)),
        "source": max(
            len(config.source_label), *(len(row[config.source_column]) for row in rows)
        ),
        "swedish": max(len("Svenska"), *(len(row["swedish"]) for row in rows)),
        "status": max(len("Status"), *(len(row["status"]) for row in rows)),
    }
    scope_header = "Testamente  " if show_scope else ""
    lines = [
        f"{scope_header}{'ID':<{widths['id']}}  "
        f"{'Kategori':<{widths['category']}}  "
        f"{config.source_label:<{widths['source']}}  "
        f"{'Svenska':<{widths['swedish']}}  {'Status':<{widths['status']}}"
    ]
    for row in rows:
        scope_value = f"{scope.upper():<12}" if show_scope else ""
        lines.append(
            f"{scope_value}{row['id']:<{widths['id']}}  "
            f"{row['category']:<{widths['category']}}  "
            f"{row[config.source_column]:<{widths['source']}}  "
            f"{row['swedish']:<{widths['swedish']}}  "
            f"{row['status']:<{widths['status']}}"
        )
    return "\n".join(lines)


# Swedish definite/article endings used by the simple form heuristic. Longest
# endings first so that e.g. "sonen" is reduced to "son" before "sonen" -> "sone".
SWEDISH_FORM_ENDINGS = ("erna", "arna", "orna", "en", "et", "na", "n", "t")
# The same internal-hyphen rule as wordstats.py. FSB alternates between
# "Betlehem" and "Bet-Lehem", and the glossary should treat them as one form.
SWEDISH_INTERNAL_HYPHEN_RE = re.compile(
    r"(?<=[a-zåäöáéíóúü])-(?=[a-zåäöáéíóúü])"
)
# Common endings a Swedish chapter word may add to a glossary form. Matching
# whole words with these endings avoids false hits such as "Rut" in "brutit".
SWEDISH_WORD_SUFFIXES = (
    "erna",
    "arna",
    "orna",
    "s",
    "n",
    "en",
    "et",
    "na",
    "ar",
    "er",
    "or",
)


def normalize_greek(value: str) -> str:
    value = unicodedata.normalize("NFD", value).lower().replace("ς", "σ")
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
    return re.sub(r"\s+", " ", value).strip()


def normalize_hebrew(value: str) -> str:
    """Strip niqqud and te'amim and return an unpointed search form.

    Final letter forms are kept distinct because they are distinct letters in
    the source text. Maqqef and punctuation become word boundaries. Zero-width
    joiners and combining grapheme joiners are formatting characters in UXLC,
    not part of the word, so they are removed before tokenisation.
    """
    value = unicodedata.normalize("NFD", value).replace("\u05be", " ")
    value = (
        value.replace("\u034f", "")
        .replace("\u200c", "")
        .replace("\u200d", "")
    )
    value = "".join(
        char for char in value if not (0x0591 <= ord(char) <= 0x05C7)
    )
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
    return re.sub(r"\s+", " ", value).strip()


def normalize_swedish(value: str) -> str:
    """Lower-case Swedish text and remove internal hyphens.

    This mirrors the tokenizer rule in ``wordstats.py`` so that the glossary
    treats ``Bet-Lehem`` and ``Betlehem`` as the same form.
    """
    return SWEDISH_INTERNAL_HYPHEN_RE.sub("", value.lower())


def _whole_word_in_text(word: str, text: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text))


def swedish_form_match(form: str, text: str) -> str:
    """Check a Swedish glossary form against chapter text.

    Both the form and the text are normalised to lower case with internal
    hyphens removed. Returns ``"exact"`` for a whole-word occurrence,
    ``"stem"`` when the chapter word adds a common ending or a regular
    definite ending can be stripped from the glossary form, and ``"none"``
    otherwise. This is a deliberately simple heuristic, not a full Swedish
    inflector.
    """
    form = normalize_swedish(form.strip())
    text = normalize_swedish(text)
    if not form:
        return "none"
    if _whole_word_in_text(form, text):
        return "exact"
    if len(form) >= 2:
        for suffix in SWEDISH_WORD_SUFFIXES:
            if _whole_word_in_text(form + suffix, text):
                return "stem"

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


def source_forms(value: str) -> list[str]:
    return [form.strip() for form in re.split(r"\s+/\s+|;", value) if form.strip()]


# Common Hebrew proclitics (conjunction, prepositions, article and relative
# marker). The search fallback adds at most one of these to a glossary form.
HEBREW_PREFIXES = ("ו", "ב", "ל", "מ", "ה", "כ", "ש")
# Do not let the prefix fallback match very short stems: only forms with at
# least three letters are tried, so the remainder after a prefix is never a
# one- or two-letter fragment.
MIN_HEBREW_PREFIX_STEM = 3


def phrase_in_tokens(phrase: str, tokens: list[str]) -> bool:
    parts = phrase.split()
    if not parts:
        return False
    if len(parts) == 1:
        return parts[0] in tokens
    for index in range(len(tokens) - len(parts) + 1):
        if tokens[index : index + len(parts)] == parts:
            return True
    return False


def hebrew_form_in_tokens(form: str, tokens: list[str]) -> bool:
    """Check a normalized Hebrew form, allowing one common prefix.

    The exact form is tried first. If it does not occur, one common Hebrew
    prefix is added to the first word of the form (so construct phrases such
    as ``בית לחם`` also match ``מבית לחם``). Only a single prefix is allowed
    and short stems are ignored, keeping the matching conservative.
    """
    if not form:
        return False
    if phrase_in_tokens(form, tokens):
        return True

    parts = form.split()
    stem = parts[0]
    if len(stem) < MIN_HEBREW_PREFIX_STEM:
        return False
    for prefix in HEBREW_PREFIXES:
        variant = " ".join((prefix + stem, *parts[1:]))
        if phrase_in_tokens(variant, tokens):
            return True
    return False


def hebrew_chapter_data(
    dataset, book_number: int, chapter: int
) -> tuple[list[str], set[str]]:
    """Return Hebrew chapter tokens and the Strong's numbers present."""
    words = load_hebrew_words_with_strongs_for_fsb_chapter(
        dataset, book_number, chapter
    )
    tokens: list[str] = []
    strongs: set[str] = set()
    for verse in sorted(words):
        for word in words[verse]:
            tokens.extend(normalize_hebrew(word["text"]).split())
            strongs.update(strongs_numbers(word["strongs"]))
    return tokens, strongs


def build_chapter_data(
    dataset,
    rows,
    book,
    chapter: int,
    show_all: bool,
    scope: str,
) -> dict:
    config = scope_config(scope)
    fsb_map = chapter_verse_map(book, chapter)
    fsb_text = normalize_swedish(" ".join(text for text in fsb_map.values()))

    chapter_strongs: set[str] = set()
    chapter_lemmas: set[str] = set()
    chapter_tokens: list[str] = []
    if scope == "nt":
        morph = load_morph_for_fsb_chapter(dataset, book.number, chapter)
        for words in morph.values():
            for word in words:
                chapter_strongs.update(strongs_numbers(word["strongs"]))
                lemma = word["lemma"]
                if lemma:
                    chapter_lemmas.add(normalize_greek(lemma))
    else:
        chapter_tokens, chapter_strongs = hebrew_chapter_data(
            dataset, book.number, chapter
        )

    entries = []
    for row in rows:
        if row["status"] == "deprecated":
            continue
        source_value = row[config.source_column]
        is_style = row["category"] == "style"

        present = False
        matched_by = None
        if not is_style:
            # Strong's is the primary match for both testaments.
            if row["strongs"].strip() and chapter_strongs:
                wanted = strongs_numbers(row["strongs"])
                if wanted and wanted.issubset(chapter_strongs):
                    present = True
                    matched_by = "strongs"
            if not present and source_value.strip():
                if scope == "nt":
                    wanted_lemmas = [
                        token
                        for token in normalize_greek(source_value).split()
                        if token
                    ]
                    if wanted_lemmas and all(
                        lemma in chapter_lemmas for lemma in wanted_lemmas
                    ):
                        present = True
                        matched_by = "lemma"
                else:
                    forms = [
                        normalize_hebrew(form) for form in source_forms(source_value)
                    ]
                    if any(
                        hebrew_form_in_tokens(form, chapter_tokens)
                        for form in forms
                        if form
                    ):
                        present = True
                        matched_by = "hebrew-form"

        forms = [form.strip().lower() for form in row["swedish"].split(" / ")]
        swedish_match = "none"
        for form in forms:
            match = swedish_form_match(form, fsb_text)
            if match == "exact":
                swedish_match = "exact"
                break
            if match == "stem":
                swedish_match = "stem"
        swedish_form_found = swedish_match != "none"

        # Strong's is authoritative when it can be checked. Only fall back to
        # the Swedish form when the source could not be checked that way,
        # e.g. for GT entries without a Strong's number. Otherwise a common
        # Swedish word elsewhere in the chapter could produce false hits.
        strongs_checked = bool(row["strongs"].strip()) and bool(chapter_strongs)
        swedish_fallback = (
            not is_style
            and not present
            and not strongs_checked
            and swedish_form_found
        )
        if swedish_fallback:
            matched_by = "swedish-form"

        if not present and not swedish_fallback and not show_all:
            continue

        entry = {
            "id": row["id"],
            "category": row["category"],
            config.source_column: source_value,
            "strongs": row["strongs"],
            "swedish": row["swedish"],
            "status": row["status"],
            "present_in_source": present,
            "matched_by": matched_by,
            "swedish_form_found": swedish_form_found,
            "swedish_match": swedish_match,
        }
        entry[
            "present_in_greek" if scope == "nt" else "present_in_hebrew"
        ] = present
        entries.append(entry)

    return {
        "scope": scope,
        "scope_label": config.label,
        "source": config.source_column,
        "book": {
            "number": book.number,
            "swedish_name": book.swedish_name,
        },
        "chapter": chapter,
        "count": len(entries),
        "entries": entries,
    }


MATCH_METHOD_LABELS = {
    "strongs": "strongs",
    "lemma": "lemma",
    "hebrew-form": "hebreisk form",
    "swedish-form": "svensk form",
}


def render_chapter_text(data: dict) -> str:
    scope = data["scope"]
    config = scope_config(scope)
    lines = [f"{data['book']['swedish_name']} {data['chapter']} – {config.label}"]
    lines.append(
        "  ✓ = vald svensk form finns i FSB-kapitlet (direkt eller enkel "
        "böjningsmatchning; interna bindestreck ignoreras), – = ingen träff."
    )
    lines.append(
        "  Parentesen anger hur posten matchades: strongs, lemma eller hebreisk "
        "form mot grundtexten, eller svensk form när bara den svenska formen "
        "finns i kapitlet."
    )
    lines.append(
        "  Matchningskontrollen är en heuristik; kontrollera betydelsen manuellt."
    )
    lines.append("")
    for entry in data["entries"]:
        marker = "✓" if entry["swedish_form_found"] else "–"
        label = MATCH_METHOD_LABELS.get(entry["matched_by"], entry["matched_by"])
        detail = f" ({label})" if label else ""
        lines.append(
            f"  {entry['id']:<20}  {entry[config.source_column]:<18}  "
            f"{entry['swedish']:<24}  {marker}{detail}"
        )
    if not data["entries"]:
        lines.append("  Inga ordlisteposter matchar kapitlet.")

    return "\n".join(lines)


def export_markdown(
    rows: list[dict[str, str]], output: Path, scope: str
) -> None:
    config = scope_config(scope)
    try:
        source_path = str(config.path.relative_to(ROOT))
    except ValueError:
        source_path = str(config.path)
    lines = [
        f"# {config.title}",
        "",
        f"**Genererad från `{source_path}`.** Redigera inte den",
        "här filen för hand. Ändra i TSV-filen och kör:",
        "",
        "```sh",
        f"python3 scripts/glossary.py export --scope {scope}",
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
        lines.append(
            f"| ID | {config.source_label} | Strong | Svenska | Status | "
            "Beslut | Referens |"
        )
        lines.append("|---|---|---|---|---|---|---|")
        for row in sorted(group, key=lambda item: item["id"]):
            values = [
                row["id"],
                row[config.source_column],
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


def save_and_export(
    rows: list[dict[str, str]], scope: str
) -> tuple[bool, list[str], list[str]]:
    errors, warnings = validate_rows(rows, scope)
    if errors:
        return False, errors, warnings
    save_glossary(rows, scope)
    export_markdown(rows, scope_config(scope).export_path, scope)
    return True, [], warnings


def all_rows(scope: str) -> list[tuple[str, list[dict[str, str]]]]:
    return [(key, load_glossary(key)) for key in selected_scopes(scope)]


def find_rows(
    scope: str, entry_id: str
) -> list[tuple[str, list[dict[str, str]], int]]:
    matches: list[tuple[str, list[dict[str, str]], int]] = []
    for key in selected_scopes(scope):
        rows = load_glossary(key)
        for index, row in enumerate(rows):
            if row["id"] == entry_id:
                matches.append((key, rows, index))
    return matches


def resolve_add_scope(args) -> str:
    if args.scope == "all":
        raise ValueError("--scope all kan inte användas med add; välj nt eller ot")
    if args.scope:
        return args.scope
    if args.greek and not args.hebrew:
        return "nt"
    if args.hebrew and not args.greek:
        return "ot"
    raise ValueError("ange --scope nt eller --scope ot (eller rätt källformsflagga)")


def add_scope_argument(
    parser: argparse.ArgumentParser, default: str = "all"
) -> None:
    parser.add_argument(
        "--scope",
        choices=SCOPE_CHOICES,
        default=default,
        help="Nya testamentet (nt), Gamla testamentet (ot) eller båda (all)",
    )


def main() -> int:
    parser = JsonArgumentParser(
        tool="glossary",
        description="Ordlistor och termbaser för FSB, separerade per testamente.",
        epilog=(
            "Kanoniska filer: data/translation/glossary-nt.tsv och "
            "data/translation/glossary-ot.tsv. JSON är standard."
        ),
    )
    subparsers = parser.add_subparsers(dest="command")

    validate_parser = subparsers.add_parser("validate", help="validera ordlistorna")
    add_scope_argument(validate_parser)
    add_output_options(validate_parser)

    list_parser = subparsers.add_parser("list", help="lista poster")
    add_scope_argument(list_parser)
    list_parser.add_argument("--category", choices=CATEGORIES)
    list_parser.add_argument("--status", choices=STATUSES)
    list_parser.add_argument(
        "--search",
        help="sök i id, kategori, källform, strongs, svenska, beslut och referenser",
    )
    add_output_options(list_parser)

    show_parser = subparsers.add_parser("show", help="visa en post")
    show_parser.add_argument("id")
    add_scope_argument(show_parser)
    add_output_options(show_parser)

    chapter_parser = subparsers.add_parser(
        "chapter",
        help="visa ordlisteposter som förekommer i ett kapitel",
    )
    chapter_parser.add_argument("reference", help="t.ex. 'Rom 3' eller 'Gen 1'")
    chapter_parser.add_argument("chapter", nargs="?", type=int)
    chapter_parser.add_argument(
        "--all", action="store_true", help="visa även poster som inte matchar"
    )
    add_scope_argument(chapter_parser, default="all")
    add_output_options(chapter_parser)

    add_parser = subparsers.add_parser("add", help="lägg till en post")
    add_parser.add_argument("--id", required=True)
    add_parser.add_argument("--category", required=True, choices=CATEGORIES)
    add_parser.add_argument("--greek", default="", help="grekisk form (NT)")
    add_parser.add_argument("--hebrew", default="", help="hebreisk form (GT)")
    add_parser.add_argument("--strongs", default="")
    add_parser.add_argument("--swedish", required=True)
    add_parser.add_argument("--status", choices=STATUSES, default="proposed")
    add_parser.add_argument("--decision", default="")
    add_parser.add_argument("--references", default="")
    add_scope_argument(add_parser, default=None)
    add_output_options(add_parser)

    edit_parser = subparsers.add_parser("edit", help="ändra en post")
    edit_parser.add_argument("id")
    edit_parser.add_argument("--category", choices=CATEGORIES)
    edit_parser.add_argument("--greek")
    edit_parser.add_argument("--hebrew")
    edit_parser.add_argument("--strongs")
    edit_parser.add_argument("--swedish")
    edit_parser.add_argument("--status", choices=STATUSES)
    edit_parser.add_argument("--decision")
    edit_parser.add_argument("--references")
    add_scope_argument(edit_parser, default=None)
    add_output_options(edit_parser)

    export_parser = subparsers.add_parser(
        "export", help="skriv docs/GLOSSARY-NT.md och docs/GLOSSARY-OT.md"
    )
    export_parser.add_argument("--output", type=Path)
    add_scope_argument(export_parser)
    add_output_options(export_parser)

    args = parser.parse_args()

    if args.command in ("add", "edit"):
        # The target file is not known until the scope has been resolved.
        pass

    if args.command == "validate":
        details = {
            "valid": True,
            "count": 0,
            "scopes": {},
            "errors": [],
            "warnings": [],
        }
        for key in selected_scopes(args.scope):
            try:
                rows = load_glossary(key)
            except (OSError, ValueError) as exc:
                return emit_failure("glossary", "data_error", str(exc))
            errors, warnings = validate_rows(rows, key)
            details["scopes"][key] = {
                "count": len(rows),
                "errors": errors,
                "warnings": warnings,
            }
            details["count"] += len(rows)
            details["errors"].extend(errors)
            details["warnings"].extend(warnings)
        details["valid"] = not details["errors"]
        if details["errors"]:
            return emit_failure(
                "glossary", "validation_failed", "ordlistan har fel", details
            )
        if args.format == "text":
            for warning in details["warnings"]:
                print(f"Varning: {warning}")
            counts = ", ".join(
                f"{key.upper()}: {value['count']}"
                for key, value in details["scopes"].items()
            )
            print(f"Ordlistorna är giltiga: {details['count']} poster ({counts}).")
        else:
            print_json(success("glossary", details), pretty=args.pretty)
        return 0

    if args.command == "list":
        selected = []
        show_scope = len(selected_scopes(args.scope)) > 1
        for key in selected_scopes(args.scope):
            try:
                rows = load_glossary(key)
            except (OSError, ValueError) as exc:
                return emit_failure("glossary", "data_error", str(exc))
            for row in rows:
                selected.append({**row, "scope": key})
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
                        row.get("greek", ""),
                        row.get("hebrew", ""),
                        row["strongs"],
                        row["swedish"],
                        row["decision"],
                        row["references"],
                        row["scope"],
                    )
                ).lower()
            ]
        data = {"count": len(selected), "entries": selected}
        if args.format == "text":
            if show_scope:
                for key in selected_scopes(args.scope):
                    scoped = [row for row in selected if row["scope"] == key]
                    if not scoped:
                        continue
                    print(f"\n{SCOPE_CONFIG[key].label}:")
                    print(
                        format_table(
                            scoped, key, show_scope=False
                        )
                    )
            else:
                print(format_table(selected, args.scope))
        else:
            print_json(success("glossary", data), pretty=args.pretty)
        return 0

    if args.command == "show":
        matches = find_rows(args.scope, args.id)
        if not matches:
            return emit_failure(
                "glossary", "not_found", f"ingen ordlistepost med id {args.id!r}"
            )
        if len(matches) > 1:
            return emit_failure(
                "glossary",
                "ambiguous_id",
                f"id {args.id!r} finns i flera testamenten; ange --scope",
                {"scopes": [key for key, _rows, _index in matches]},
            )
        key, rows, index = matches[0]
        row = rows[index]
        if args.format == "text":
            print(f"scope: {key}")
            for column in SCOPE_CONFIG[key].columns:
                print(f"{column}: {row[column]}")
        else:
            print_json(
                success(
                    "glossary", {"scope": key, "entry": row}
                ),
                pretty=args.pretty,
            )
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
        inferred = testament_scope(book.number)
        if args.scope != "all" and args.scope != inferred:
            return emit_failure(
                "glossary",
                "scope_mismatch",
                f"{book.swedish_name} tillhör inte scope {args.scope}",
            )
        try:
            rows = load_glossary(inferred)
        except (OSError, ValueError) as exc:
            return emit_failure("glossary", "data_error", str(exc))
        data = build_chapter_data(
            dataset,
            rows,
            book,
            chapter,
            args.all,
            inferred,
        )
        if args.format == "text":
            print(render_chapter_text(data))
        else:
            print_json(success("glossary", data), pretty=args.pretty)
        return 0

    if args.command == "add":
        try:
            key = resolve_add_scope(args)
            config = scope_config(key)
            rows = load_glossary(key)
        except (OSError, ValueError) as exc:
            return emit_failure("glossary", "data_error", str(exc))
        if key == "nt" and args.hebrew:
            return emit_failure(
                "glossary", "scope_mismatch", "--hebrew kan inte användas för NT"
            )
        if key == "ot" and args.greek:
            return emit_failure(
                "glossary", "scope_mismatch", "--greek kan inte användas för GT"
            )
        if any(row["id"] == args.id for row in rows):
            return emit_failure(
                "glossary", "duplicate_id", f"id {args.id!r} finns redan i {key}"
            )
        row = {
            "id": args.id,
            "category": args.category,
            config.source_column: (
                args.greek if key == "nt" else args.hebrew
            ),
            "strongs": args.strongs,
            "swedish": args.swedish,
            "status": args.status,
            "decision": args.decision,
            "references": args.references,
        }
        _lock = acquire_file_lock(config.path)  # held until process exit
        candidate = rows + [row]
        ok, errors, warnings = save_and_export(candidate, key)
        if not ok:
            return emit_failure(
                "glossary",
                "validation_failed",
                "posten kunde inte läggas till",
                {"errors": errors, "warnings": warnings},
            )
        data = {
            "scope": key,
            "entry": row,
            "count": len(candidate),
            "markdown_output": str(config.export_path.relative_to(ROOT)),
        }
        if args.format == "text":
            print(f"Lade till {args.id} ({key.upper()}).")
            print(f"Uppdaterade {data['markdown_output']} automatiskt.")
        else:
            print_json(success("glossary", data), pretty=args.pretty)
        return 0

    if args.command == "edit":
        matches = find_rows(args.scope or "all", args.id)
        if not matches:
            return emit_failure(
                "glossary", "not_found", f"ingen ordlistepost med id {args.id!r}"
            )
        if len(matches) > 1:
            return emit_failure(
                "glossary",
                "ambiguous_id",
                f"id {args.id!r} finns i flera testamenten; ange --scope",
                {"scopes": [key for key, _rows, _index in matches]},
            )
        key, rows, index = matches[0]
        config = scope_config(key)
        if key == "nt" and args.hebrew is not None:
            return emit_failure(
                "glossary", "scope_mismatch", "--hebrew kan inte användas för NT"
            )
        if key == "ot" and args.greek is not None:
            return emit_failure(
                "glossary", "scope_mismatch", "--greek kan inte användas för GT"
            )
        changed = False
        for field in (
            "category",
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
        source_value = args.greek if key == "nt" else args.hebrew
        if source_value is not None:
            rows[index][config.source_column] = source_value
            changed = True
        if not changed:
            return emit_failure("glossary", "no_changes", "inga ändringar angavs")
        _lock = acquire_file_lock(config.path)  # held until process exit
        ok, errors, warnings = save_and_export(rows, key)
        if not ok:
            return emit_failure(
                "glossary",
                "validation_failed",
                "posten kunde inte uppdateras",
                {"errors": errors, "warnings": warnings},
            )
        data = {
            "scope": key,
            "entry": rows[index],
            "count": len(rows),
            "markdown_output": str(config.export_path.relative_to(ROOT)),
        }
        if args.format == "text":
            print(f"Uppdaterade {args.id} ({key.upper()}).")
            print(f"Uppdaterade {data['markdown_output']} automatiskt.")
        else:
            print_json(success("glossary", data), pretty=args.pretty)
        return 0

    if args.command == "export":
        keys = selected_scopes(args.scope)
        if args.output and len(keys) > 1:
            return emit_failure(
                "glossary",
                "usage_error",
                "--output kan bara användas med ett testamente i taget",
            )
        exports = []
        try:
            for key in keys:
                config = scope_config(key)
                rows = load_glossary(key)
                output = args.output or config.export_path
                export_markdown(rows, output, key)
                exports.append(
                    {
                        "scope": key,
                        "output": str(output.relative_to(ROOT))
                        if output.is_relative_to(ROOT)
                        else str(output),
                        "count": len(rows),
                    }
                )
        except (OSError, ValueError) as exc:
            return emit_failure("glossary", "data_error", str(exc))
        data = {"exports": exports, "count": sum(item["count"] for item in exports)}
        if args.format == "text":
            for item in exports:
                print(f"Skrev {item['output']} ({item['count']} poster).")
        else:
            print_json(success("glossary", data), pretty=args.pretty)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
