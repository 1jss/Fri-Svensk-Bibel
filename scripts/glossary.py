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
    python3 scripts/glossary.py show charis
    python3 scripts/glossary.py chapter "Rom 3"
    python3 scripts/glossary.py chapter "Lukas 2" --missing --format text
    python3 scripts/glossary.py chapter "Lukas 2" --missing --all-words --format text
    python3 scripts/glossary.py chapter "Lukas 2" --missing --min-count 3 --format text
    python3 scripts/glossary.py chapter "Lukas 3" --missing --terms --format text
    python3 scripts/glossary.py chapter "Lukas 3" --missing --names --format text
    python3 scripts/glossary.py export

``chapter --missing`` is a raw lemma inventory, not a to-do list. Function
words are filtered out by default; add entries only for terms, names,
measures and coins that need a decision. Missing lemmas are also split into
terms (content words) and names (proper names), because genealogies and other
name-heavy chapters otherwise drown the terms that actually need a decision.
The default view shows the terms and hides the names behind ``--names``.
Use ``--all-words`` for the complete inventory and ``--min-count`` to hide
rare words.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import textwrap
import unicodedata
from pathlib import Path

from biblelib import (
    GLOSSARY_PATH,
    ROOT,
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
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, delimiter="\t", fieldnames=GLOSSARY_COLUMNS, lineterminator="\n"
        )
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in GLOSSARY_COLUMNS})
    temporary.replace(path)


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


# Robinson-style morphology tags that mainly carry grammatical function rather
# than lexical content. The part before the first "-" is the base tag, so
# e.g. "T-NSM", "P-1DP" and "ADV-I" are covered.
FUNCTION_WORD_TAGS = frozenset(
    {
        "CONJ",
        "PREP",
        "PRT",
        "COND",
        "INJ",
        "ADV",
        "T",
        "P",
        "D",
        "R",
        "X",
        "F",
        "C",
        "I",
        "Q",
        "K",
        "S",
    }
)

# Swedish definite/article endings used by the simple form heuristic. Longest
# endings first so that e.g. "sonen" is reduced to "son" before "sonen" -> "sone".
SWEDISH_FORM_ENDINGS = ("erna", "arna", "orna", "en", "et", "na", "n", "t")


def normalize_greek(value: str) -> str:
    value = unicodedata.normalize("NFD", value).lower().replace("ς", "σ")
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
    return re.sub(r"\s+", " ", value).strip()


def is_function_word(function: str) -> bool:
    """Return True for morphology tags that are function words."""
    return function.split("-", 1)[0].upper() in FUNCTION_WORD_TAGS


def is_proper_name(lemma: str, functions: dict[str, int]) -> bool:
    """Return True for a proper name, using two simple morphology signals.

    Nestle 1904 lemmas are written in lower case except for proper names, so
    a leading capital letter is a reliable and easy-to-explain hint. The
    Robinson tag ``N-PRI`` marks indeclinable proper nouns and catches any
    name whose lemma happens not to be capitalised. Both signals are
    deliberately shallow: this classification is only a reading aid, not a
    substitute for a translator's judgement.
    """
    if lemma[:1].isupper():
        return True
    return any(
        function.upper().startswith("N-") and "PRI" in function.upper()
        for function in functions
    )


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


def glossary_coverage(rows: list[dict[str, str]]) -> tuple[set[str], set[str]]:
    """Return the Strong numbers and lemmas covered by active glossary entries."""
    covered_strongs: set[str] = set()
    covered_lemmas: set[str] = set()
    for row in rows:
        if row["status"] == "deprecated":
            continue
        numbers = strongs_numbers(row["strongs"])
        if numbers:
            covered_strongs.update(numbers)
        elif row["greek"].strip():
            covered_lemmas.update(
                token for token in normalize_greek(row["greek"]).split() if token
            )
    return covered_strongs, covered_lemmas


def build_missing_words(
    morph: dict[int, list[tuple[str, str, str, str]]],
    rows: list[dict[str, str]],
    limit: int | None = None,
    content_only: bool = True,
    min_count: int = 1,
    group: str | None = None,
) -> tuple[list[dict], dict[str, list[dict]], dict]:
    """Return chapter words that no active glossary entry covers, with stats.

    ``content_only`` drops lemmas that occur only as function words (articles,
    pronouns, conjunctions, prepositions and similar). ``min_count`` hides
    lemmas that occur fewer than that many times in the chapter.

    Missing lemmas are split into ``terms`` (content words that are not proper
    names) and ``names`` (proper names). ``group`` may be ``"terms"`` or
    ``"names"`` to return only that group in the first list; the second return
    value always contains both complete groups. ``limit`` applies to the
    selected list, so it behaves as before when no group is selected.
    """
    covered_strongs, covered_lemmas = glossary_coverage(rows)

    aggregates: dict[tuple[str, str], dict] = {}
    for words in morph.values():
        for _form, function, lemma, strongs in words:
            numbers = strongs_numbers(strongs)
            normalized = normalize_greek(lemma)
            covered = bool(numbers & covered_strongs) or (
                bool(normalized) and normalized in covered_lemmas
            )
            if covered:
                continue

            strongs_key = ",".join(sorted(numbers))
            key = (normalized, strongs_key)
            item = aggregates.get(key)
            if item is None:
                item = {
                    "lemma": lemma,
                    "strongs": strongs_key,
                    "count": 0,
                    "content_count": 0,
                    "functions": {},
                }
                aggregates[key] = item
            item["count"] += 1
            if not is_function_word(function):
                item["content_count"] += 1
            item["functions"][function] = item["functions"].get(function, 0) + 1

    candidates: list[dict] = []
    excluded_function_words = 0
    excluded_function_word_tokens = 0
    excluded_by_min_count = 0
    for item in aggregates.values():
        functions = item["functions"]
        function = (
            sorted(functions.items(), key=lambda pair: (-pair[1], pair[0]))[0][0]
            if functions
            else ""
        )
        if content_only and item["content_count"] == 0:
            excluded_function_words += 1
            excluded_function_word_tokens += item["count"]
            continue
        if item["count"] < min_count:
            excluded_by_min_count += 1
            continue
        candidates.append(
            {
                "lemma": item["lemma"],
                "strongs": item["strongs"],
                "count": item["count"],
                "function": function,
                "group": (
                    "names"
                    if is_proper_name(item["lemma"], functions)
                    else "terms"
                ),
            }
        )

    candidates.sort(key=lambda item: (-item["count"], normalize_greek(item["lemma"])))
    groups = {
        "terms": [item for item in candidates if item["group"] == "terms"],
        "names": [item for item in candidates if item["group"] == "names"],
    }
    selected = groups.get(group, candidates) if group else candidates
    before_limit = len(selected)
    missing = selected[:limit] if limit is not None else list(selected)

    stats = {
        "missing_total": len(aggregates),
        "missing_before_limit": before_limit,
        "missing_count": len(missing),
        "content_only": content_only,
        "min_count": min_count,
        "excluded_function_words": excluded_function_words,
        "excluded_function_word_tokens": excluded_function_word_tokens,
        "excluded_by_min_count": excluded_by_min_count,
        "filtered_count": excluded_function_words + excluded_by_min_count,
        "terms_count": len(groups["terms"]),
        "names_count": len(groups["names"]),
        "limit": limit,
    }
    return missing, groups, stats


def build_chapter_data(
    dataset,
    rows,
    book,
    chapter: int,
    show_all: bool,
    include_missing: bool = False,
    limit: int | None = None,
    content_only: bool = True,
    min_count: int = 1,
    group: str | None = None,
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
    if include_missing:
        missing, missing_groups, stats = build_missing_words(
            morph,
            rows,
            limit=limit,
            content_only=content_only,
            min_count=min_count,
            group=group,
        )
        data["missing"] = missing
        data.update(stats)
        data["missing_groups"] = missing_groups
        data["summary"] = {
            "terms": stats["terms_count"],
            "names": stats["names_count"],
            "total": stats["terms_count"] + stats["names_count"],
            "shown": len(missing),
            "selected": group or "all",
        }
        if group:
            data["group"] = group
    return data


def _render_missing_terms(items: list[dict]) -> list[str]:
    lemma_width = max(len("Lemma"), *(len(item["lemma"]) for item in items))
    strongs_labels = [item["strongs"] or "–" for item in items]
    strongs_width = max(len("Strong"), *(len(label) for label in strongs_labels))
    lines = [
        f"  {'Lemma':<{lemma_width}}  {'Strong':<{strongs_width}}  "
        f"{'Antal':>5}  Morfologi"
    ]
    for item, strongs_label in zip(items, strongs_labels):
        lines.append(
            f"  {item['lemma']:<{lemma_width}}  {strongs_label:<{strongs_width}}  "
            f"{item['count']:>5}  {item.get('function', '')}"
        )
    return lines


def _render_missing_names(items: list[dict]) -> list[str]:
    tokens = [
        f"{item['lemma']} ({item['strongs'] or '–'}, {item['count']})"
        for item in items
    ]
    wrapped = textwrap.fill(
        ", ".join(tokens),
        width=78,
        initial_indent="  ",
        subsequent_indent="  ",
        break_long_words=False,
        break_on_hyphens=False,
    )
    return ["  Namn (lemma, Strong, antal):", *wrapped.splitlines()]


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

    if "missing" in data:
        missing = data["missing"]
        groups = data.get("missing_groups", {})
        summary = data.get("summary", {})
        selected = data.get("group")
        term_total = summary.get("terms", len(groups.get("terms", [])))
        name_total = summary.get("names", len(groups.get("names", [])))
        total = summary.get("total", term_total + name_total)
        shown_terms = [item for item in missing if item.get("group") != "names"]
        shown_names = [item for item in missing if item.get("group") == "names"]

        lines.append("")
        if selected == "terms":
            lines.append("Saknade ordlisteposter – termer:")
        elif selected == "names":
            lines.append("Saknade ordlisteposter – namn:")
        else:
            lines.append("Saknade ordlisteposter:")
        if data.get("content_only", True):
            lines.append(
                "  Funktionsord är bortfiltrerade; lägg bara till poster för "
                "termer, namn, mått och mynt som behöver ett beslut."
            )
        else:
            lines.append(
                "  Alla ord visas (--all-words), inklusive funktionsord. "
                "Listan är en rå lemma-lista, inte en åtgärdslista."
            )
        if data.get("min_count", 1) > 1:
            lines.append(
                f"  Endast ord som förekommer minst {data['min_count']} gånger visas."
            )

        if selected is None:
            counts_line = (
                f"  {term_total} termer, {name_total} namn "
                f"(totalt {total} lemman)."
            )
            if data.get("limit") is not None:
                counts_line += (
                    f" Visar {len(missing)} lemman (--limit {data['limit']})."
                )
            lines.append(counts_line)
        else:
            group_total = term_total if selected == "terms" else name_total
            group_label = "termer" if selected == "terms" else "namn"
            counts_line = f"  Visar {len(missing)} av {group_total} {group_label}."
            if data.get("limit") is not None:
                counts_line += f" (--limit {data['limit']})"
            lines.append(counts_line)

        filtered = []
        if data.get("excluded_function_words"):
            filtered.append(
                f"{data['excluded_function_words']} funktionsord"
            )
        if data.get("excluded_by_min_count"):
            filtered.append(
                f"{data['excluded_by_min_count']} ord under --min-count"
            )
        if filtered:
            lines.append("  Bortfiltrerat: " + " och ".join(filtered) + ".")

        if selected != "names":
            if shown_terms:
                lines.extend(_render_missing_terms(shown_terms))
            elif term_total == 0:
                lines.append("  Inga termer saknar ordlistepost.")
            else:
                lines.append("  Inga termer visas med nuvarande --limit.")

        if selected == "names":
            if shown_names:
                lines.extend(_render_missing_names(shown_names))
            elif name_total == 0:
                lines.append("  Inga namn saknar ordlistepost.")
            else:
                lines.append("  Inga namn visas med nuvarande --limit.")
            if term_total:
                lines.append(
                    f"  {term_total} termer visas inte; använd --terms för att visa dem."
                )
        elif name_total:
            verb = "visas inte" if selected == "terms" else "är dolda"
            lines.append(
                f"  {name_total} namn {verb}; använd --names för att visa dem."
            )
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
    list_parser.add_argument("--search", help="sök i id, grekiska, svenska och beslut")
    add_output_options(list_parser)

    show_parser = subparsers.add_parser("show", help="visa en post")
    show_parser.add_argument("id")
    add_output_options(show_parser)

    chapter_parser = subparsers.add_parser(
        "chapter",
        help=(
            "visa poster som förekommer i ett kapitel; --missing delar upp "
            "saknade lemman i termer och namn"
        ),
    )
    chapter_parser.add_argument("reference", help="t.ex. 'Rom 3'")
    chapter_parser.add_argument("chapter", nargs="?", type=int)
    chapter_parser.add_argument(
        "--all", action="store_true", help="visa även poster som inte matchar"
    )
    chapter_parser.add_argument(
        "--missing",
        action="store_true",
        help=(
            "visa grekiska ord i kapitlet som saknar ordlistepost "
            "(termer visas som standard, egennamn döljs; funktionsord "
            "filtreras bort)"
        ),
    )
    missing_group = chapter_parser.add_mutually_exclusive_group()
    missing_group.add_argument(
        "--terms",
        action="store_true",
        help="med --missing: visa bara termer, inte egennamn",
    )
    missing_group.add_argument(
        "--names",
        action="store_true",
        help="med --missing: visa bara egennamn",
    )
    chapter_parser.add_argument(
        "--all-words",
        action="store_true",
        help="visa alla ord, även funktionsord (CONJ, PREP, artiklar, pronomen m.fl.)",
    )
    chapter_parser.add_argument(
        "--min-count",
        type=int,
        default=1,
        metavar="N",
        help="visa bara ord som förekommer minst N gånger (standard: 1)",
    )
    chapter_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="begränsa antalet saknade poster (standard: ingen gräns)",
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
                        row["greek"],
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
        if args.missing and args.limit is not None and args.limit < 0:
            return emit_failure(
                "glossary", "invalid_argument", "--limit får inte vara negativt"
            )
        if args.missing and args.min_count < 1:
            return emit_failure(
                "glossary", "invalid_argument", "--min-count måste vara minst 1"
            )
        if (args.terms or args.names) and not args.missing:
            return emit_failure(
                "glossary",
                "invalid_argument",
                "--terms och --names kräver --missing",
            )
        group = "terms" if args.terms else "names" if args.names else None
        data = build_chapter_data(
            dataset,
            rows,
            book,
            chapter,
            args.all,
            include_missing=args.missing,
            limit=args.limit,
            content_only=not args.all_words,
            min_count=args.min_count,
            group=group,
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
