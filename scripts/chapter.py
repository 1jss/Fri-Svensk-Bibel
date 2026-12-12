#!/usr/bin/env python3
"""Read one Bible chapter with the original-language text, FSB and notes.

The New Testament uses Nestle 1904. The Old Testament uses the Unicode/XML
Leningrad Codex (UXLC). Hebrew is included automatically for Old Testament
chapters; ``--hebrew`` is kept for explicit requests. The Hebrew text follows
the canonical FSB/UXLC verse mapping in ``data/hebrew/uxlc_to_fsb.tsv``, so
``HB`` lines use the FSB verse numbers. The New Testament uses the canonical
FSB/Nestle 1904 mapping in ``data/greek/nestle_to_fsb.tsv``, so ``GR`` lines
and morphology use FSB verse numbers. ``--words`` and ``--morph`` show
word-level data for both testaments: Greek morphology for the New Testament
and UXLC words with Strong's numbers for the Old Testament. Output format is
``text`` when stdout is a terminal and ``json``
when stdout is piped or redirected. Use ``--format text`` or ``--format json``
to force a format. JSON output is always valid, machine-readable JSON on
stdout.

With ``--fsb-only`` only the FSB text is shown: one ``N: text`` line per verse
in text mode, and ``{"verse": N, "text": "..."}`` objects in JSON. It can be
combined with ``--verses`` and ``--format``. It cannot be combined with
``--xml``, ``--morph``, ``--words`` or ``--hebrew``.

Examples:
    python3 scripts/chapter.py "Matt 1"
    python3 scripts/chapter.py "Matt 1" --verses 1-4 --morph --pretty
    python3 scripts/chapter.py "Ps 1"
    python3 scripts/chapter.py "Gen 1" --words
    python3 scripts/chapter.py "Matt 1" --words
    python3 scripts/chapter.py "Matt 1" --format text
    python3 scripts/chapter.py "Matt 1" --xml
    python3 scripts/chapter.py "Matt 1" --fsb-only --format text
    python3 scripts/chapter.py "Matt 1" --fsb-only --verses 1-3
    python3 scripts/chapter.py "Matt 1" --format json | python3 -m json.tool

``--xml`` prints the raw ``<CHAPTER>`` block from ``FSB.xml`` unchanged. It is
a read-only view, not an editing path. The 1917 reference is deliberately not
included.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import textwrap

from biblelib import (
    STATUS_LABELS,
    chapter_hashes,
    chapter_state,
    chapter_verse_map,
    is_old_testament,
    load_dataset,
    load_hebrew_words_with_strongs_for_fsb_chapter,
    load_morph_for_fsb_chapter,
    load_notes,
    load_status,
    notes_for_chapter,
    raw_chapter_xml,
    resolve_book,
    source_hash_key,
    source_label,
    split_reference,
)
from cli import JsonArgumentParser, add_output_options, emit_failure, print_json, success


def default_format() -> str:
    return "text" if sys.stdout.isatty() else "json"


def terminal_width() -> int:
    width = shutil.get_terminal_size((100, 24)).columns
    return max(60, min(width, 110))


def text_block(label: str, text: str, width: int) -> str:
    prefix = f"  {label:<3} "
    return textwrap.fill(
        text,
        width=width,
        initial_indent=prefix,
        subsequent_indent=" " * len(prefix),
    )


def word_source_key(word: dict) -> tuple[int, int] | None:
    source = word.get("source")
    if not isinstance(source, dict):
        return None
    chapter = source.get("chapter")
    verse = source.get("verse")
    if chapter is None or verse is None:
        return None
    return chapter, verse


def show_source_headers(words: list[dict], chapter: int, verse: int) -> bool:
    """Show source-verse headers only when they add information."""
    return any(
        key is not None and key != (chapter, verse)
        for key in (word_source_key(word) for word in words)
    )


def parse_verses(spec: str, available: list[int]) -> list[int]:
    selected: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_text, end_text = part.split("-", 1)
            selected.update(range(int(start_text), int(end_text) + 1))
        else:
            selected.add(int(part))
    unknown = sorted(selected - set(available))
    if unknown:
        raise ValueError(
            "följande verser finns inte i kapitlet: "
            + ", ".join(str(number) for number in unknown)
        )
    return [number for number in available if number in selected]


def note_payload(row: dict[str, str]) -> dict[str, str]:
    return {
        "id": row["id"],
        "type": row["type"],
        "anchor": row["anchor"],
        "text": row["text"],
        "source": row["source"],
        "reading": row["reading"],
        "status": row["status"],
    }


def build_payload(
    dataset,
    book,
    chapter: int,
    state: str,
    verse_numbers: list[int],
    fsb_map: dict[int, str],
    greek_map: dict[int, str],
    hebrew_map: dict[int, str],
    morph: dict[int, list[dict]],
    hebrew_words: dict[int, list[dict]],
    include_morph: bool,
    include_hebrew: bool,
    include_words: bool,
    notes_rows: list[dict[str, str]],
    warnings: list[str],
) -> dict:
    osis = next(
        (
            name
            for name, number in dataset.osis_to_bnumber.items()
            if number == book.number
        ),
        None,
    )
    notes_by_verse: dict[int, list[dict[str, str]]] = {}
    for row in notes_for_chapter(notes_rows, book.number, chapter):
        notes_by_verse.setdefault(int(row["verse"]), []).append(note_payload(row))

    fsb_hash, source_hash, notes_digest = chapter_hashes(
        dataset, book.number, chapter, notes_rows=notes_rows
    )
    old_testament = is_old_testament(book.number)
    source = "hebrew" if old_testament else "greek"

    verses = []
    for verse in verse_numbers:
        item = {
            "verse": verse,
            "reference": f"{osis or book.number} {chapter}:{verse}",
            "greek": greek_map.get(verse),
            "fsb": fsb_map.get(verse),
            "greek_present": verse in greek_map,
            "fsb_present": verse in fsb_map,
            "fsb_empty": verse in fsb_map and not fsb_map[verse].strip(),
        }
        if include_hebrew:
            item["hebrew"] = hebrew_map.get(verse)
            item["hebrew_present"] = verse in hebrew_map
        notes = notes_by_verse.get(verse)
        if notes:
            item["notes"] = notes
        if include_morph:
            item["morph"] = [
                {
                    "text": word["text"],
                    "function": word["function"],
                    "lemma": word["lemma"],
                    "strongs": word["strongs"],
                    "source": word["source"],
                    "position": word["position"],
                }
                for word in morph.get(verse, [])
            ]
        if include_words:
            item["hebrew_words"] = [
                {
                    "word_index": word["word_index"],
                    "kind": word["kind"],
                    "text": word["text"],
                    "note": word["note"],
                    "strongs": word["strongs"],
                    "dstrong": word["dstrong"],
                    "source": word["source"],
                    "position": word["position"],
                }
                for word in hebrew_words.get(verse, [])
            ]
        verses.append(item)

    data = {
        "book": {
            "number": book.number,
            "swedish_name": book.swedish_name,
            "osis": osis,
        },
        "chapter": chapter,
        "status": state,
        "source": {
            "language": source,
            "label": source_label(book.number),
            "sha256": source_hash,
        },
        "verses": verses,
        "hashes": {
            "fsb_sha256": fsb_hash,
            "source_sha256": source_hash,
            source_hash_key(book.number): source_hash,
            "notes_sha256": notes_digest,
        },
    }
    if warnings:
        data["warnings"] = warnings
    return data


def fsb_only_payload(
    dataset,
    book,
    chapter: int,
    verse_numbers: list[int],
    fsb_map: dict[int, str],
) -> dict:
    """Return a minimal payload with only the FSB verse text."""
    osis = next(
        (
            name
            for name, number in dataset.osis_to_bnumber.items()
            if number == book.number
        ),
        None,
    )
    return {
        "book": {
            "number": book.number,
            "swedish_name": book.swedish_name,
            "osis": osis,
        },
        "chapter": chapter,
        "verses": [
            {"verse": verse, "text": fsb_map.get(verse) or ""}
            for verse in verse_numbers
        ],
    }


def render_fsb_only(data: dict) -> str:
    """Render one ``N: text`` line per verse, suitable for piping."""
    return "\n".join(
        f"{item['verse']}: {item['text']}" for item in data["verses"]
    )


def render_text(data: dict) -> str:
    width = terminal_width()
    book = data["book"]
    chapter = data["chapter"]
    lines = [
        f"{book['swedish_name']} {chapter} (bok {book['number']})",
        f"Status: {STATUS_LABELS[data['status']]} · {len(data['verses'])} verser",
    ]
    for warning in data.get("warnings", []):
        lines.append(f"Varning: {warning}")
    if data["status"] == "stale":
        lines.append(
            "Kapitlet har ändrats efter självkontrollen. Markera det som "
            "självkontrollerat igen när texten är kontrollerad."
        )

    source = data.get("source", {})
    source_name = "Nestle" if source.get("language") == "greek" else "UXLC"
    for item in data["verses"]:
        verse = item["verse"]
        lines.append("")
        lines.append(f"{chapter}:{verse}")
        if item["greek"] is not None:
            lines.append(text_block("GR", item["greek"], width))
        elif item.get("hebrew") is None and source.get("language") != "hebrew":
            lines.append(text_block("GR", "– (saknas i Nestle 1904)", width))
        if item.get("hebrew"):
            lines.append(text_block("HB", item["hebrew"], width))
        elif item.get("hebrew") == "":
            lines.append(
                text_block("HB", "– (ingen motsvarande hebreisk vers)", width)
            )
        elif source.get("language") == "hebrew":
            lines.append(text_block("HB", "– (saknas i UXLC)", width))
        if item["fsb"] is None:
            fsb_display = "– (saknas i FSB)"
        elif item["fsb_empty"]:
            fsb_display = "– (tom vers)"
        else:
            fsb_display = item["fsb"]
        lines.append(text_block("FSB", fsb_display, width))
        for note in item.get("notes", []):
            detail = f"[{note['type']}] {note['text']}"
            if note["anchor"]:
                detail += f" (ankare: {note['anchor']})"
            lines.append(text_block("NOT", detail, width))
        morph_words = item.get("morph", [])
        morph_headers = show_source_headers(morph_words, chapter, verse)
        previous_source = None
        for word in morph_words:
            current_source = word_source_key(word)
            if (
                morph_headers
                and current_source is not None
                and current_source != previous_source
            ):
                lines.append(
                    f"       -- {source_name} "
                    f"{current_source[0]}:{current_source[1]} --"
                )
                previous_source = current_source
            detail = (
                f"{word['text']}  [{word['function']}]  "
                f"{word['lemma']}  {word['strongs']}"
            ).rstrip()
            lines.append(
                textwrap.fill(
                    detail,
                    width=width,
                    initial_indent="       · ",
                    subsequent_indent="         ",
                )
            )
        hebrew_word_items = item.get("hebrew_words", [])
        hebrew_headers = show_source_headers(hebrew_word_items, chapter, verse)
        previous_source = None
        for word in hebrew_word_items:
            current_source = word_source_key(word)
            if (
                hebrew_headers
                and current_source is not None
                and current_source != previous_source
            ):
                lines.append(
                    f"       -- {source_name} "
                    f"{current_source[0]}:{current_source[1]} --"
                )
                previous_source = current_source
            detail = f"{word['word_index']:>3} {word['kind']}  {word['text']}"
            if word.get("strongs"):
                detail += f"  {word['strongs']}"
            if word.get("dstrong"):
                detail += f"  [{word['dstrong']}]"
            if word["note"]:
                detail += f"  [{word['note']}]"
            lines.append(
                textwrap.fill(
                    detail,
                    width=width,
                    initial_indent="       · ",
                    subsequent_indent="         ",
                )
            )
    return "\n".join(lines)


def main() -> int:
    parser = JsonArgumentParser(
        tool="chapter",
        description="Läs ett kapitel med grundtext, FSB och noter.",
        epilog=(
            "Standard: text när stdout är en terminal, annars JSON (lämpat för "
            "piping). Använd --format text eller --format json för att tvinga "
            "fram ett format. NT använder Nestle 1904. GT använder UXLC, som "
            "visas automatiskt; --words ger ordnivå. --fsb-only visar bara "
            "FSB-texten och kan kombineras med --verses. Exempel: "
            "python3 scripts/chapter.py 'Gen 1' --words"
        ),
    )
    parser.add_argument(
        "reference",
        help="bok och kapitel, t.ex. 'Matt 1' eller '1 Johannes 3'",
    )
    parser.add_argument(
        "chapter",
        nargs="?",
        type=int,
        help="kapitel, om det inte anges i referensen",
    )
    parser.add_argument(
        "--verses",
        metavar="N",
        help="visa bara vissa verser, t.ex. 1-5 eller 1,3,5",
    )
    parser.add_argument(
        "--morph",
        action="store_true",
        help="ord-för-ord-data: grekisk morfologi för NT, Strong-nummer för GT",
    )
    parser.add_argument(
        "--words",
        action="store_true",
        help="ordnivå med Strong-nummer för både NT och GT",
    )
    parser.add_argument(
        "--hebrew",
        action="store_true",
        help="begär hebreisk grundtext (UXLC); visas automatiskt för GT",
    )
    parser.add_argument(
        "--xml",
        action="store_true",
        help="skriv ut kapitlets råa XML-block från FSB.xml (skrivskyddat)",
    )
    parser.add_argument(
        "--fsb-only",
        action="store_true",
        help=(
            "visa bara FSB-texten: 'N: text' per vers i text och "
            "{verse, text} i JSON"
        ),
    )
    add_output_options(parser, default_format=None)
    args = parser.parse_args()
    output_format = args.format or default_format()

    try:
        if args.chapter is None:
            book_raw, chapter = split_reference(args.reference)
        else:
            book_raw, chapter = args.reference, args.chapter
        dataset = load_dataset()
        book = resolve_book(dataset, book_raw)
    except ValueError as exc:
        return emit_failure("chapter", "invalid_reference", str(exc))

    if chapter not in book.chapters:
        available = sorted(book.chapters)
        return emit_failure(
            "chapter",
            "chapter_not_found",
            f"{book.swedish_name} har inget kapitel {chapter}",
            {"available_chapters": available},
        )

    old_testament = is_old_testament(book.number)

    if args.fsb_only and (args.xml or args.morph or args.words or args.hebrew):
        return emit_failure(
            "chapter",
            "usage_error",
            "--fsb-only kan inte kombineras med --xml, --morph, --words "
            "eller --hebrew",
        )

    if args.fsb_only:
        fsb_map = chapter_verse_map(book, chapter)
        verse_numbers = sorted(fsb_map)
        if args.verses:
            try:
                verse_numbers = parse_verses(args.verses, verse_numbers)
            except ValueError as exc:
                return emit_failure(
                    "chapter", "invalid_verse_selection", str(exc)
                )
        if not verse_numbers:
            return emit_failure(
                "chapter",
                "empty_chapter",
                f"{book.swedish_name} {chapter} har inga verser",
            )
        data = fsb_only_payload(
            dataset, book, chapter, verse_numbers, fsb_map
        )
        if output_format == "text":
            print(render_fsb_only(data))
        else:
            print_json(success("chapter", data), pretty=args.pretty)
        return 0

    if args.xml:
        if args.verses or args.morph or args.words or args.hebrew:
            return emit_failure(
                "chapter",
                "usage_error",
                "--xml kan inte kombineras med --verses, --morph, --words "
                "eller --hebrew",
            )
        try:
            print(raw_chapter_xml(book.number, chapter))
        except (KeyError, ValueError) as exc:
            return emit_failure("chapter", "xml_export_error", str(exc))
        return 0

    include_hebrew = args.hebrew or old_testament
    fsb_map = chapter_verse_map(book, chapter)
    greek_map = (
        {}
        if old_testament
        else dataset.greek_mapping.greek_for_fsb_chapter(
            dataset,
            book.number,
            chapter,
            fsb_verses=fsb_map.keys(),
        )
    )
    hebrew_map = (
        dataset.hebrew_mapping.hebrew_for_fsb_chapter(
            dataset,
            book.number,
            chapter,
            fsb_verses=fsb_map.keys(),
        )
        if old_testament
        else {}
    )
    verse_numbers = sorted(set(fsb_map) | set(greek_map))
    if include_hebrew:
        verse_numbers = sorted(set(verse_numbers) | set(hebrew_map))
    if args.verses:
        try:
            verse_numbers = parse_verses(args.verses, verse_numbers)
        except ValueError as exc:
            return emit_failure("chapter", "invalid_verse_selection", str(exc))
    if not verse_numbers:
        return emit_failure(
            "chapter", "empty_chapter", f"{book.swedish_name} {chapter} har inga verser"
        )

    warnings: list[str] = []
    if include_hebrew and old_testament:
        mapping_status = dataset.hebrew_mapping_status
        if mapping_status.get("source") == "dynamic":
            message = mapping_status.get("message", "").strip().rstrip(".")
            warnings.append(
                (message + ". " if message else "")
                + "Verktyget använder en dynamiskt beräknad versmappning. "
                "Uppdatera data/hebrew/uxlc_to_fsb.tsv med "
                "python3 scripts/parse_hebrew.py --write-mapping."
            )
        missing = sorted(
            verse for verse, text in hebrew_map.items() if text is None
        )
        if missing:
            warnings.append(
                f"Hebreisk text saknas för mappade verser i "
                f"{book.swedish_name} {chapter}: "
                + ", ".join(str(verse) for verse in missing)
                + "."
            )
    elif not old_testament:
        mapping_status = dataset.greek_mapping_status
        if mapping_status.get("source") == "dynamic":
            message = mapping_status.get("message", "").strip().rstrip(".")
            warnings.append(
                (message + ". " if message else "")
                + "Verktyget använder en dynamiskt beräknad versmappning. "
                "Uppdatera data/greek/nestle_to_fsb.tsv med "
                "python3 scripts/parse_greek.py --write-mapping."
            )
        missing = sorted(
            verse for verse, text in greek_map.items() if text is None
        )
        if missing:
            warnings.append(
                f"Grekisk text saknas för mappade verser i "
                f"{book.swedish_name} {chapter}: "
                + ", ".join(str(verse) for verse in missing)
                + "."
            )
    try:
        notes_rows = load_notes()
    except ValueError as exc:
        notes_rows = []
        warnings.append(str(exc))

    try:
        status_data = load_status()
        state = chapter_state(
            dataset, status_data, book.number, chapter, notes_rows=notes_rows
        )
    except (OSError, ValueError) as exc:
        return emit_failure("chapter", "status_error", str(exc))

    include_morph = not old_testament and (args.morph or args.words)
    include_hebrew_words = old_testament and (args.words or args.morph)
    morph = (
        load_morph_for_fsb_chapter(dataset, book.number, chapter)
        if include_morph
        else {}
    )
    hebrew_words = (
        load_hebrew_words_with_strongs_for_fsb_chapter(
            dataset, book.number, chapter
        )
        if include_hebrew_words
        else {}
    )
    data = build_payload(
        dataset,
        book,
        chapter,
        state,
        verse_numbers,
        fsb_map,
        greek_map,
        hebrew_map,
        morph,
        hebrew_words,
        include_morph,
        include_hebrew,
        include_hebrew_words,
        notes_rows,
        warnings,
    )

    if output_format == "text":
        print(render_text(data))
    else:
        print_json(success("chapter", data), pretty=args.pretty)
    return 0


if __name__ == "__main__":
    sys.exit(main())
