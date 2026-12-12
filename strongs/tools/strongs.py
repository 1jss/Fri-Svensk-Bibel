#!/usr/bin/env python3
"""Command line tool for the independent Strong's reference index.

The index points from original-language words to spans in the Swedish FSB
text. It is stored separately from ``data/bibles/FSB.xml`` so a changed
translation never corrupts the Bible file. Every span has an offset, a length
and the exact Swedish text; the text is used to invalidate the span when the
verse changes.

The table is a link table: one row per source word (plus extra rows for
additional spans). Run ``python3 strongs/tools/strongs.py --help`` for the
available commands.
"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

import model
import sources
from books import short_book_name
from model import Reference
from sources import SourceWord

TOOL = "strongs"
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


class ToolError(Exception):
    pass


def emit_json(tool: str, data: object, pretty: bool, ok: bool = True) -> None:
    payload: dict[str, object] = {"ok": ok, "tool": tool}
    if ok:
        payload["data"] = data
    else:
        payload["error"] = data
    print(
        json.dumps(
            payload,
            ensure_ascii=False,
            indent=2 if pretty else None,
            separators=None if pretty else (",", ":"),
        )
    )


def finish(tool: str, args: argparse.Namespace, data: object, text: object) -> int:
    if args.format == "json":
        emit_json(tool, data, args.pretty)
    elif isinstance(text, str):
        print(text)
    else:
        for line in text:
            print(line)
    return 0


def fail(tool: str, args: argparse.Namespace, message: str) -> int:
    if args.format == "json":
        emit_json(
            tool,
            {"type": "error", "message": message},
            args.pretty,
            ok=False,
        )
    else:
        print(f"Fel: {message}", file=sys.stderr)
    return 1


def refs_paths(data_dir: Path) -> tuple[Path, Path]:
    return data_dir / "refs" / "ot.tsv", data_dir / "refs" / "nt.tsv"


def refs_path_for_book(data_dir: Path, book: int) -> Path:
    ot_path, nt_path = refs_paths(data_dir)
    return ot_path if book <= 39 else nt_path


def refs_have_rows(path: Path) -> bool:
    if not path.exists():
        return False
    with path.open(encoding="utf-8") as handle:
        next(handle, None)
        return any(line.strip() for line in handle)


def load_all_refs(data_dir: Path, create: bool = False) -> list[Reference]:
    refs: list[Reference] = []
    for path in refs_paths(data_dir):
        if path.exists():
            refs.extend(model.load_refs(path))
        elif create:
            path.parent.mkdir(parents=True, exist_ok=True)
            model.write_refs(path, [])
    return refs


def write_all_refs(data_dir: Path, refs: list[Reference]) -> None:
    unknown = [ref for ref in refs if not 1 <= ref.book <= 66]
    if unknown:
        raise ValueError(
            "referenser med ogiltigt boknummer: "
            + ", ".join(f"{ref.book}:{ref.chapter}:{ref.verse}" for ref in unknown[:5])
        )
    ot_path, nt_path = refs_paths(data_dir)
    ot = [ref for ref in refs if 1 <= ref.book <= 39]
    nt = [ref for ref in refs if 40 <= ref.book <= 66]
    model.write_refs(ot_path, ot)
    model.write_refs(nt_path, nt)


def resolve_specs(
    specs: list[str] | None, fsb: sources.FsbData
) -> set[tuple[int, int, int]]:
    keys: set[tuple[int, int, int]] = set()
    for spec in specs or []:
        try:
            book, chapter, verse = fsb.resolve_verse_ref(spec)
            keys.add((book, chapter, verse))
        except ValueError:
            book, chapter = fsb.resolve_chapter_ref(spec)
            keys.update(
                (book, chapter, verse) for verse in fsb.chapter_verses(book, chapter)
            )
    return keys


def load_refs_for_chapters(
    data_dir: Path,
    chapters: list[tuple[int, int]],
    fsb: sources.FsbData,
) -> list[Reference]:
    keys = {
        (book, chapter, verse)
        for book, chapter in chapters
        for verse in fsb.chapter_verses(book, chapter)
    }
    ot_path, nt_path = refs_paths(data_dir)
    ot_keys = {key for key in keys if key[0] <= 39}
    nt_keys = {key for key in keys if key[0] >= 40}
    return model.load_refs_for_keys(ot_path, ot_keys) + model.load_refs_for_keys(
        nt_path, nt_keys
    )


def load_refs_for_specs(
    data_dir: Path, specs: list[str] | None, fsb: sources.FsbData
) -> list[Reference]:
    if not specs:
        return load_all_refs(data_dir)
    keys = resolve_specs(specs, fsb)
    ot_path, nt_path = refs_paths(data_dir)
    ot_keys = {key for key in keys if key[0] <= 39}
    nt_keys = {key for key in keys if key[0] >= 40}
    return model.load_refs_for_keys(ot_path, ot_keys) + model.load_refs_for_keys(
        nt_path, nt_keys
    )


def filter_refs(
    refs: list[Reference], specs: list[str] | None, fsb: sources.FsbData
) -> list[Reference]:
    if not specs:
        return refs
    keys: set[tuple[int, int, int]] = set()
    for spec in specs:
        try:
            book, chapter, verse = fsb.resolve_verse_ref(spec)
            keys.add((book, chapter, verse))
        except ValueError:
            book, chapter = fsb.resolve_chapter_ref(spec)
            keys.update(
                (book, chapter, verse) for verse in fsb.chapter_verses(book, chapter)
            )
    return [ref for ref in refs if (ref.book, ref.chapter, ref.verse) in keys]


def resolve_chapter(fsb: sources.FsbData, spec: str) -> tuple[int, int]:
    try:
        book, chapter, _verse = fsb.resolve_verse_ref(spec)
        return book, chapter
    except ValueError:
        return fsb.resolve_chapter_ref(spec)


def missing_source_hint(src: str, source_by_id: dict[str, SourceWord]) -> str:
    matches = difflib.get_close_matches(src, list(source_by_id), n=3, cutoff=0.55)
    if matches:
        return " Menade du: " + ", ".join(matches) + "?"
    if source_by_id:
        return " Tillgängliga id: " + ", ".join(sorted(source_by_id)[:12])
    return " Versen har inga källord."


def resolve_target_args(
    args: argparse.Namespace, verse_text: str
) -> tuple[int, int, str]:
    if not args.text and args.offset is None:
        raise ToolError("ange --text eller --offset/--length")
    offset, length, text, warnings = model.resolve_target(
        verse_text,
        text=args.text or "",
        offset=args.offset,
        length=args.length,
    )
    for warning in warnings:
        print(f"Varning: {warning}", file=sys.stderr)
    return offset, length, text


def build_reference(
    args: argparse.Namespace,
    fsb: sources.FsbData,
    refs: list[Reference],
    replace: bool,
) -> tuple[Reference, list[Reference]]:
    book, chapter, verse = fsb.resolve_verse_ref(args.ref)
    verse_text = fsb.verse_text(book, chapter, verse)
    source_by_id = sources.source_words_by_id(book, chapter, verse)

    src = args.src
    if not src:
        raise ToolError("--src krävs")
    if src not in source_by_id:
        raise ToolError(
            f"källords-id {src!r} finns inte i {fsb.label(book, chapter, verse)}."
            + missing_source_hint(src, source_by_id)
        )

    offset, length, text = resolve_target_args(args, verse_text)
    reference = Reference(
        book=book,
        chapter=chapter,
        verse=verse,
        src=src,
        offset=offset,
        length=length,
        text=text,
        status=args.status,
    )

    if replace:
        kept = [
            ref
            for ref in refs
            if not (
                ref.book == book
                and ref.chapter == chapter
                and ref.verse == verse
                and ref.src == src
            )
        ]
    else:
        # Adding the first span to a generated row must consume the empty row,
        # otherwise validation would see both an empty row and a target span.
        kept = [
            ref
            for ref in refs
            if not (
                ref.book == book
                and ref.chapter == chapter
                and ref.verse == verse
                and ref.src == src
                and not ref.has_target
            )
        ]
        duplicate = any(
            ref.book == book
            and ref.chapter == chapter
            and ref.verse == verse
            and ref.src == src
            and ref.offset == offset
            and ref.length == length
            for ref in kept
        )
        if duplicate:
            raise ToolError("en identisk referens finns redan; använd set för att ersätta")

    kept.append(reference)
    return reference, kept


def reference_text(reference: Reference) -> str:
    if not reference.has_target:
        return "(tom)"
    suffix = "" if reference.status == "draft" else f" ({reference.status})"
    return f"{reference.offset}+{reference.length} {reference.text!r}{suffix}"


def ruler_lines(text: str, width: int = 100) -> list[str]:
    lines: list[str] = []
    for start in range(0, len(text), width):
        chunk = text[start : start + width]
        lines.append("  " + chunk)
        tens = "".join(
            str((start + index) // 10 % 10) if (start + index) % 10 == 0 else " "
            for index in range(len(chunk))
        )
        units = "".join(str((start + index) % 10) for index in range(len(chunk)))
        lines.append("  " + tens)
        lines.append("  " + units)
    return lines


def word_description(word: SourceWord) -> str:
    lemma = f" {word.lemma}" if word.lemma else ""
    morph = f" [{word.morph}]" if word.morph else ""
    return f"{word.id}  {word.form}{lemma}{morph}  {word.display_strongs}"


def iter_empty_rows(
    fsb: sources.FsbData,
    testament: str | None,
    counters: dict[str, int],
):
    """Yield one empty row per source word in canonical order."""
    for book in sorted(fsb.books.values(), key=lambda item: item.number):
        if testament == "nt" and book.number < 40:
            continue
        if testament == "ot" and book.number > 39:
            continue
        for chapter in sorted(book.chapters):
            for verse in book.chapters[chapter]:
                words = sources.source_words_for_ref(book.number, chapter, verse)
                if words:
                    counters["verses"] += 1
                for word in words:
                    counters["rows"] += 1
                    yield model.empty_reference(
                        book.number, chapter, verse, word.id
                    )


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def cmd_init(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()

    if args.all:
        ot_path, nt_path = refs_paths(args.data_dir)
        targets: list[tuple[str, Path]] = []
        if args.testament in (None, "ot"):
            targets.append(("ot", ot_path))
        if args.testament in (None, "nt"):
            targets.append(("nt", nt_path))
        for _testament, path in targets:
            if refs_have_rows(path) and not args.force:
                raise ToolError(
                    f"{path} har redan referenser; använd --force för att "
                    "generera om hela bibeln"
                )
        counters = {"rows": 0, "verses": 0}
        for testament, path in targets:
            model.write_refs_stream(
                path, iter_empty_rows(fsb, testament, counters)
            )
        data = {
            "all": True,
            "testament": args.testament or "both",
            "verses": counters["verses"],
            "created": counters["rows"],
        }
        text = [
            f"Genererade {counters['rows']} tomma rader för "
            f"{counters['verses']} verser."
        ]
        return finish("init", args, data, text)

    book, chapter = resolve_chapter(fsb, args.ref)
    path = refs_path_for_book(args.data_dir, book)
    keys = {
        (book, chapter, verse) for verse in fsb.chapter_verses(book, chapter)
    }
    existing = model.load_refs_for_keys(path, keys)
    if existing and not args.force:
        raise ToolError(
            f"{fsb.chapter_label(book, chapter)} har redan {len(existing)} "
            "referenser; använd --force för att skriva om"
        )

    created: list[Reference] = []
    verse_count = 0
    for verse in fsb.chapter_verses(book, chapter):
        words = sources.source_words_for_ref(book, chapter, verse)
        if not words:
            continue
        verse_count += 1
        for word in words:
            created.append(
                model.empty_reference(book, chapter, verse, word.id)
            )

    if not created:
        raise ToolError(f"hittade inga källord för {fsb.chapter_label(book, chapter)}")

    model.replace_refs(path, keys, created)
    data = {
        "ref": fsb.chapter_label(book, chapter),
        "verses": verse_count,
        "created": len(created),
    }
    text = [
        f"Skapade {len(created)} tomma rader i {fsb.chapter_label(book, chapter)} "
        f"({verse_count} verser)."
    ]
    return finish("init", args, data, text)


def cmd_sources(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    book, chapter, verse = fsb.resolve_verse_ref(args.ref)
    words = sources.source_words_for_ref(book, chapter, verse)
    data = {
        "ref": fsb.label(book, chapter, verse),
        "source": [asdict(word) for word in words],
    }
    text = [f"{fsb.label(book, chapter, verse)}  ({len(words)} källord)"]
    for word in words:
        text.append("  " + word_description(word))
    return finish("sources", args, data, text)


def cmd_show(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    book, chapter, verse = fsb.resolve_verse_ref(args.ref)
    verse_text = fsb.verse_text(book, chapter, verse)
    path = refs_path_for_book(args.data_dir, book)
    refs = model.load_refs_for_keys(path, {(book, chapter, verse)})
    words = sources.source_words_for_ref(book, chapter, verse)
    by_src: dict[str, list[Reference]] = defaultdict(list)
    for ref in refs:
        by_src[ref.src].append(ref)

    data = {
        "ref": fsb.label(book, chapter, verse),
        "text": verse_text,
        "textHash": model.text_hash(verse_text),
        "source": [
            {
                **asdict(word),
                "rows": [
                    {
                        "offset": ref.offset,
                        "length": ref.length,
                        "text": ref.text,
                        "status": ref.status,
                    }
                    for ref in by_src.get(word.id, [])
                ],
            }
            for word in words
        ],
    }

    text = [
        f"{fsb.label(book, chapter, verse)}  ·  {len(verse_text)} tecken (NFC)",
        "Text:",
    ]
    text.extend(ruler_lines(verse_text))
    text.append("")
    text.append(f"Källord ({len(words)}):")
    for word in words:
        rows = by_src.get(word.id, [])
        spans = [
            reference_text(ref) for ref in rows if ref.has_target
        ]
        if not rows:
            suffix = "  ->  (saknar rad)"
        elif not spans:
            suffix = "  ->  (tom)"
        else:
            suffix = "  ->  " + ", ".join(spans)
        text.append("  " + word_description(word) + suffix)
    return finish("show", args, data, text)


def cmd_words(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    book, chapter, verse = fsb.resolve_verse_ref(args.ref)
    verse_text = fsb.verse_text(book, chapter, verse)
    path = refs_path_for_book(args.data_dir, book)
    refs = model.load_refs_for_keys(path, {(book, chapter, verse)})
    targets = [ref for ref in refs if ref.has_target]

    rows = []
    for start, end in model.target_word_spans(verse_text):
        overlapping = [
            ref
            for ref in targets
            if ref.offset is not None
            and ref.length is not None
            and start < ref.offset + ref.length
            and ref.offset < end
        ]
        if args.missing and overlapping:
            continue
        rows.append(
            {
                "offset": start,
                "length": end - start,
                "text": verse_text[start:end],
                "sources": [
                    {
                        "src": ref.src,
                        "offset": ref.offset,
                        "length": ref.length,
                        "text": ref.text,
                        "status": ref.status,
                    }
                    for ref in overlapping
                ],
            }
        )

    data = {
        "ref": fsb.label(book, chapter, verse),
        "text": verse_text,
        "words": rows,
    }
    if args.format == "json":
        return finish("words", args, data, "")

    width = max((len(row["text"]) for row in rows), default=0)
    text = [
        f"{fsb.label(book, chapter, verse)}  ·  {len(verse_text)} tecken (NFC)"
    ]
    for row in rows:
        source_text = ", ".join(
            f"{source['src']} {source['status']}" for source in row["sources"]
        )
        if not source_text:
            source_text = "(ingen)"
        text.append(
            f"  {row['offset']:>3}+{row['length']:<2}  "
            f"{row['text']:<{width}}  {source_text}"
        )
    return finish("words", args, data, text)


def mapping_index_path(data_dir: Path) -> Path:
    return data_dir / "mapping-index.tsv"


def pattern_is_function_only(
    pattern: model.SyncPattern, source_words: Sequence[SourceWord]
) -> bool:
    """True when a one-word pattern is only a Greek function word."""
    if len(pattern.identities) != 1:
        return False
    matches = [
        word
        for word in source_words
        if model.source_identity(word) == pattern.identities[0]
    ]
    return bool(matches) and all(sources.is_function_word(word) for word in matches)


def sync_patterns_across_bible(
    data_dir: Path,
    fsb: sources.FsbData,
    patterns: Sequence[model.SyncPattern],
) -> tuple[int, list[dict[str, object]]]:
    """Apply confirmed patterns to every matching verse in the Bible.

    The scan only loads source words and reference rows for verses where the
    Swedish target actually occurs. Only changed verses are written back.
    """
    if not patterns:
        return 0, []

    patterns_by_target: dict[str, list[model.SyncPattern]] = defaultdict(list)
    for pattern in patterns:
        patterns_by_target[pattern.target].append(pattern)

    matches: dict[tuple[int, int, int], dict[str, dict[str, object]]] = {}
    words_by_key: dict[tuple[int, int, int], Sequence[SourceWord]] = {}
    for key, verse_text in fsb.verses.items():
        links: dict[str, dict[str, object]] = {}
        words: Sequence[SourceWord] | None = None
        for target, target_patterns in patterns_by_target.items():
            if target not in verse_text:
                continue
            if words is None:
                words = sources.source_words_for_ref(*key)
            for pattern in target_patterns:
                for src, link in model.pattern_links_for_verse(
                    pattern, verse_text, words
                ).items():
                    links.setdefault(src, link)
        if links:
            matches[key] = links
            words_by_key[key] = words or ()

    if not matches:
        return 0, []

    ot_path, nt_path = refs_paths(data_dir)
    ot_keys = {key for key in matches if key[0] <= 39}
    nt_keys = {key for key in matches if key[0] >= 40}
    rows_by_key: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for path, keys in ((ot_path, ot_keys), (nt_path, nt_keys)):
        if not keys:
            continue
        for ref in model.load_refs_for_keys(path, keys):
            rows_by_key[(ref.book, ref.chapter, ref.verse)].append(ref)

    new_rows_by_key: dict[tuple[int, int, int], list[Reference]] = {}
    changed_keys: set[tuple[int, int, int]] = set()
    applied: list[dict[str, object]] = []
    for key, links in matches.items():
        book, chapter, verse = key
        new_rows, verse_applied = model.fill_rows_with_links(
            book,
            chapter,
            verse,
            rows_by_key.get(key, []),
            words_by_key.get(key, ()),
            links,
            label=fsb.label(book, chapter, verse),
        )
        if verse_applied:
            new_rows_by_key[key] = new_rows
            changed_keys.add(key)
            applied.extend(verse_applied)

    if changed_keys:
        for path, keys in (
            (ot_path, ot_keys & changed_keys),
            (nt_path, nt_keys & changed_keys),
        ):
            if not keys:
                continue
            subset: list[Reference] = []
            for key in keys:
                subset.extend(new_rows_by_key.get(key, []))
            model.replace_refs(path, keys, subset)

    return len(applied), applied


def auto_sync_reference(
    args: argparse.Namespace,
    fsb: sources.FsbData,
    reference: Reference,
    rows: Sequence[Reference],
) -> tuple[int, list[dict[str, object]], str]:
    """Sync the confirmed pattern for one newly written reference."""
    if reference.status not in ("draft", "reviewed"):
        return 0, [], ""
    if reference.offset is None or reference.length is None or not reference.text:
        return 0, [], ""

    source_words = sources.source_words_for_ref(
        reference.book, reference.chapter, reference.verse
    )
    pattern = model.pattern_for_span(
        rows,
        source_words,
        reference.offset,
        reference.length,
        reference.text,
    )
    if pattern is None:
        return 0, [], ""
    if pattern_is_function_only(pattern, source_words):
        return 0, [], "funktionsord"

    count, applied = sync_patterns_across_bible(
        args.data_dir, fsb, [pattern]
    )
    return count, applied, ""


def cmd_index(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    refs = load_refs_for_specs(args.data_dir, args.ref, fsb)
    if args.testament == "nt":
        refs = [ref for ref in refs if 40 <= ref.book <= 66]
    elif args.testament == "ot":
        refs = [ref for ref in refs if 1 <= ref.book <= 39]

    entries = model.build_mapping_index(refs, sources.source_words_for_ref)
    out = args.out or mapping_index_path(args.data_dir)
    model.write_mapping_index(out, entries)
    links = sum(entry.count for entry in entries)
    data = {
        "path": str(out),
        "entries": len(entries),
        "links": links,
    }
    text = [
        f"Byggde mappningsindex med {len(entries)} poster "
        f"({links} kopplingar) i {out}."
    ]
    return finish("index", args, data, text)


def cmd_accept(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    book, chapter, verse = fsb.resolve_verse_ref(args.ref)
    path = refs_path_for_book(args.data_dir, book)
    keys = {(book, chapter, verse)}
    refs = model.load_refs_for_keys(path, keys)
    new_refs, accepted, issues = model.accept_suggestions(
        refs, fsb, status=args.status
    )
    label = fsb.label(book, chapter, verse)

    synced = 0
    if accepted and not args.dry_run:
        model.replace_refs(path, keys, new_refs)
        patterns = model.build_sync_patterns(
            new_refs, sources.source_words_for_ref
        )
        if patterns:
            synced, _applied = sync_patterns_across_bible(
                args.data_dir, fsb, patterns
            )

    data = {
        "ref": label,
        "dryRun": args.dry_run,
        "accepted": len(accepted),
        "status": args.status,
        "syncedSuggestions": synced,
        "items": accepted[:50],
        "issues": issues,
    }
    prefix = "Torrkörning: " if args.dry_run else ""
    if accepted:
        text = [
            f"{prefix}{label}: accepterade {len(accepted)} förslag som "
            f"{args.status}."
        ]
        for item in accepted[:20]:
            text.append(
                f"  {item['src']} -> "
                f"{item['offset']}+{item['length']} {item['text']!r}"
            )
        if len(accepted) > 20:
            text.append(f"  ... och {len(accepted) - 20} fler")
    else:
        text = [f"{prefix}{label}: inga suggested-rader att acceptera."]
    for issue in issues:
        text.append(f"VARNING: {issue['ref']}: {issue['message']}")
    if synced:
        text.append(f"Synkade {synced} suggested-förslag i hela bibeln.")
    return finish("accept", args, data, text)


def cmd_view(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    book, chapter, verse = fsb.resolve_verse_ref(args.ref)
    verse_text = fsb.verse_text(book, chapter, verse)
    path = refs_path_for_book(args.data_dir, book)
    index_path = mapping_index_path(args.data_dir)
    entries = model.load_mapping_index(index_path)
    refs = model.load_refs_for_keys(path, {(book, chapter, verse)})
    source_words = sources.source_words_for_ref(book, chapter, verse)

    by_src: dict[str, list[Reference]] = defaultdict(list)
    for ref in refs:
        by_src[ref.src].append(ref)

    suggestion_index = model.SuggestionIndex.from_entries(entries)
    candidate_by_word: dict[tuple[int, int], list[str]] = defaultdict(list)
    source_payload = []
    for word in source_words:
        suggestions = suggestion_index.suggest(
            word, verse_text, limit=args.limit
        )
        source_payload.append(
            {
                **asdict(word),
                "rows": [
                    {
                        "offset": ref.offset,
                        "length": ref.length,
                        "text": ref.text,
                        "status": ref.status,
                    }
                    for ref in by_src.get(word.id, [])
                ],
                "suggestions": suggestions,
            }
        )
        for suggestion in suggestions:
            for occurrence in suggestion["occurrences"]:
                start = occurrence["offset"]
                end = start + occurrence["length"]
                for word_start, word_end in model.target_word_spans(verse_text):
                    if start < word_end and word_start < end:
                        candidates = candidate_by_word[(word_start, word_end)]
                        if word.id not in candidates:
                            candidates.append(word.id)

    targets = [ref for ref in refs if ref.has_target]
    swedish_payload = []
    for start, end in model.target_word_spans(verse_text):
        overlapping = [
            ref
            for ref in targets
            if ref.offset is not None
            and ref.length is not None
            and start < ref.offset + ref.length
            and ref.offset < end
        ]
        swedish_payload.append(
            {
                "offset": start,
                "length": end - start,
                "text": verse_text[start:end],
                "sources": [
                    {
                        "src": ref.src,
                        "offset": ref.offset,
                        "length": ref.length,
                        "text": ref.text,
                        "status": ref.status,
                    }
                    for ref in overlapping
                ],
                "suggestedSources": candidate_by_word.get((start, end), []),
            }
        )

    data = {
        "ref": fsb.label(book, chapter, verse),
        "text": verse_text,
        "textHash": model.text_hash(verse_text),
        "swedish": swedish_payload,
        "source": source_payload,
        "index": {
            "path": str(index_path),
            "available": index_path.exists(),
            "entries": len(entries),
        },
    }
    if args.format == "json":
        return finish("view", args, data, "")

    label = fsb.label(book, chapter, verse)
    text = [f"{label}  ·  {len(verse_text)} tecken (NFC)", "Text:"]
    text.extend(ruler_lines(verse_text))
    text.append("")

    width = max(
        (len(row["text"]) for row in swedish_payload), default=0
    )
    text.append(f"Svenska ord ({len(swedish_payload)}):")
    for row in swedish_payload:
        linked = ", ".join(
            f"{source['src']} ({source['status']})" for source in row["sources"]
        )
        if not linked:
            linked = "(ingen)"
        suggested = [
            src
            for src in row["suggestedSources"]
            if src not in {source["src"] for source in row["sources"]}
        ]
        suffix = f"  ? {', '.join(suggested)}" if suggested else ""
        text.append(
            f"  {row['offset']:>3}+{row['length']:<2}  "
            f"{row['text']:<{width}}  <- {linked}{suffix}"
        )
    text.append("")

    text.append(f"Källord ({len(source_words)}):")
    for word, payload in zip(source_words, source_payload):
        rows = payload["rows"]
        spans = [reference_text(ref) for ref in by_src.get(word.id, []) if ref.has_target]
        if not rows:
            suffix = "  ->  (saknar rad)"
        elif not spans:
            suffix = "  ->  (tom)"
        else:
            suffix = "  ->  " + ", ".join(spans)
        text.append("  " + word_description(word) + suffix)
        suggestions = payload["suggestions"]
        if suggestions:
            formatted = []
            for suggestion in suggestions:
                offsets = ", ".join(
                    str(occurrence["offset"])
                    for occurrence in suggestion["occurrences"]
                )
                where = f" @{offsets}" if offsets else ""
                marker = " [lemma]" if suggestion["matchedBy"] == "lemma" else ""
                formatted.append(
                    f"{suggestion['text']} ({suggestion['count']})"
                    f"{where}{marker}"
                )
            text.append("      förslag: " + "; ".join(formatted))
        elif entries:
            text.append("      förslag: (inga)")
        else:
            text.append("      förslag: (index saknas)")

    if not index_path.exists():
        text.append("")
        text.append(
            "Bygg mappningsindex med: python3 strongs/tools/strongs.py index"
        )
    return finish("view", args, data, text)


def cmd_set(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    book, chapter, verse = fsb.resolve_verse_ref(args.ref)
    path = refs_path_for_book(args.data_dir, book)
    keys = {(book, chapter, verse)}
    verse_refs = model.load_refs_for_keys(path, keys)
    reference, kept = build_reference(args, fsb, verse_refs, replace=True)
    model.replace_refs(path, keys, kept)
    synced, _sync_items, _sync_skip = auto_sync_reference(
        args, fsb, reference, kept
    )
    label = fsb.label(reference.book, reference.chapter, reference.verse)
    data = {
        "ref": label,
        "reference": asdict(reference),
        "syncedSuggestions": synced,
    }
    status_suffix = (
        f" ({reference.status})" if reference.status == "draft" else ""
    )
    text = [
        f"{label}: {reference.src} -> {reference_text(reference)}"
        f"{status_suffix}"
    ]
    if synced:
        text.append(f"Synkade {synced} suggested-förslag i hela bibeln.")
    return finish("set", args, data, text)


def cmd_add(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    book, chapter, verse = fsb.resolve_verse_ref(args.ref)
    path = refs_path_for_book(args.data_dir, book)
    keys = {(book, chapter, verse)}
    verse_refs = model.load_refs_for_keys(path, keys)
    reference, kept = build_reference(args, fsb, verse_refs, replace=False)
    model.replace_refs(path, keys, kept)
    synced, _sync_items, _sync_skip = auto_sync_reference(
        args, fsb, reference, kept
    )
    label = fsb.label(reference.book, reference.chapter, reference.verse)
    data = {
        "ref": label,
        "reference": asdict(reference),
        "syncedSuggestions": synced,
    }
    status_suffix = (
        f" ({reference.status})" if reference.status == "draft" else ""
    )
    text = [
        f"{label}: lade till {reference.src} -> "
        f"{reference_text(reference)}{status_suffix}"
    ]
    if synced:
        text.append(f"Synkade {synced} suggested-förslag i hela bibeln.")
    return finish("add", args, data, text)


def cmd_remove(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    book, chapter, verse = fsb.resolve_verse_ref(args.ref)
    verse_text = fsb.verse_text(book, chapter, verse)
    path = refs_path_for_book(args.data_dir, book)
    keys = {(book, chapter, verse)}
    verse_refs = model.load_refs_for_keys(path, keys)
    source_words = sources.source_words_for_ref(book, chapter, verse)

    if args.all:
        removed = [ref for ref in verse_refs if ref.has_target]
        kept = [
            model.empty_reference(book, chapter, verse, word.id)
            for word in source_words
        ]
    else:
        if args.src:
            if args.text or args.offset is not None:
                offset, length, text = resolve_target_args(args, verse_text)
                matches = [
                    ref
                    for ref in verse_refs
                    if ref.src == args.src
                    and ref.offset == offset
                    and ref.length == length
                ]
            else:
                matches = [
                    ref for ref in verse_refs if ref.src == args.src
                ]
        elif args.text or args.offset is not None:
            offset, length, text = resolve_target_args(args, verse_text)
            matches = [
                ref
                for ref in verse_refs
                if ref.offset == offset and ref.length == length
            ]
        else:
            raise ToolError("ange --src, --text/--offset eller --all")

        matches = [ref for ref in matches if ref.has_target]
        if not matches:
            raise ToolError("hittade ingen target-referens att ta bort")
        removed = matches
        kept = [ref for ref in verse_refs if ref not in removed]
        affected_srcs = {ref.src for ref in removed}
        for src in affected_srcs:
            still_there = any(
                ref.book == book
                and ref.chapter == chapter
                and ref.verse == verse
                and ref.src == src
                for ref in kept
            )
            if not still_there:
                kept.append(model.empty_reference(book, chapter, verse, src))

    model.replace_refs(path, keys, kept)
    label = fsb.label(book, chapter, verse)
    data = {"ref": label, "removed": len(removed), "status": "empty"}
    text = [f"{label}: tog bort {len(removed)} target(s); tomma rader behölls."]
    return finish("remove", args, data, text)


def cmd_validate(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    if args.write_status:
        all_refs = load_all_refs(args.data_dir)
        refs = filter_refs(all_refs, args.ref, fsb)
    else:
        all_refs = []
        refs = load_refs_for_specs(args.data_dir, args.ref, fsb)

    if args.write_status:
        for ref in refs:
            if not ref.has_target:
                ref.status = "empty"
                continue
            try:
                verse_text = fsb.verse_text(ref.book, ref.chapter, ref.verse)
            except ValueError:
                continue
            if (
                ref.offset is None
                or ref.length is None
                or ref.text != verse_text[ref.offset : ref.offset + ref.length]
            ):
                ref.status = "stale"
        write_all_refs(args.data_dir, all_refs)

    result = model.validate_refs(
        refs, fsb, sources.source_words_for_ref, strict=args.strict
    )
    data = {
        "valid": result.ok,
        "stats": result.stats,
        "issues": [issue.as_dict() for issue in result.issues],
    }
    if args.format == "json":
        if result.ok:
            emit_json("validate", data, args.pretty)
        else:
            emit_json(
                "validate",
                {
                    "type": "validation_failed",
                    "message": f"{len(result.errors)} fel",
                    "details": data,
                },
                args.pretty,
                ok=False,
            )
    else:
        for issue in result.errors:
            print(f"FEL: {issue.ref}: {issue.message}")
        for issue in result.warnings:
            print(f"VARNING: {issue.ref}: {issue.message}")
        print(
            "Referenser: {refs}, verser: {verses}, källord: {source_words} "
            "(med rad {source_words_with_row}, utan rad "
            "{source_words_missing}), svenska ord: {target_words} "
            "(täckta {target_words_covered}, utan {target_words_missing}).".format(
                **result.stats
            )
        )
        print(
            "Status: empty {empty}, draft {draft}, reviewed {reviewed}, "
            "suggested {suggested}, stale {stale}. Fel: {errors}, "
            "varningar: {warnings}.".format(
                **result.stats
            )
        )
    return 0 if result.ok else 1


def cmd_stats(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    refs = load_refs_for_specs(args.data_dir, args.ref, fsb)
    result = model.validate_refs(refs, fsb, sources.source_words_for_ref)
    data = result.stats
    text = [
        "Rader: {refs} i {verses} verser".format(**data),
        "Status: empty {empty}, draft {draft}, reviewed {reviewed}, "
        "suggested {suggested}, stale {stale}".format(**data),
        "Källord: {source_words}, med rad {source_words_with_row}, "
        "utan rad {source_words_missing}".format(**data),
        "Svenska ord: {target_words}, täckta {target_words_covered}, "
        "utan {target_words_missing}".format(**data),
        "Fel: {errors}, varningar: {warnings}".format(**data),
    ]
    return finish("stats", args, data, text)


def _chapter_keys(
    args: argparse.Namespace, refs: list[Reference], fsb: sources.FsbData
) -> list[tuple[int, int]]:
    keys: set[tuple[int, int]] = set()
    if args.all:
        for book in fsb.books.values():
            for chapter in book.chapters:
                keys.add((book.number, chapter))
    else:
        keys.update((ref.book, ref.chapter) for ref in refs)
        for spec in args.ref or []:
            keys.add(resolve_chapter(fsb, spec))
    if args.testament == "nt":
        keys = {(book, chapter) for book, chapter in keys if 40 <= book <= 66}
    elif args.testament == "ot":
        keys = {(book, chapter) for book, chapter in keys if 1 <= book <= 39}
    return sorted(keys)


def cmd_build(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    refs = load_refs_for_specs(args.data_dir, args.ref, fsb)

    chapters = _chapter_keys(args, refs, fsb)
    if not chapters:
        raise ToolError("inga kapitel att bygga")

    if args.ref:
        refs = load_refs_for_chapters(args.data_dir, chapters, fsb)
    else:
        chapter_set = set(chapters)
        refs = [
            ref for ref in refs if (ref.book, ref.chapter) in chapter_set
        ]

    result = model.validate_refs(refs, fsb, sources.source_words_for_ref)
    if not result.ok and not args.allow_errors:
        raise ToolError(
            f"referenserna har {len(result.errors)} fel; kör validate eller "
            "använd --allow-errors"
        )

    out_root = args.out
    manifest: dict[str, object] = {
        "version": 1,
        "tool": TOOL,
        "chapters": 0,
        "verses": 0,
        "references": 0,
        "empty": 0,
        "draft": 0,
        "reviewed": 0,
        "suggested": 0,
        "stale": 0,
        "skipped_stale": 0,
    }
    refs_by_verse: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for ref in refs:
        refs_by_verse[(ref.book, ref.chapter, ref.verse)].append(ref)

    for book, chapter in chapters:
        verses_payload: dict[str, object] = {}
        for verse in fsb.chapter_verses(book, chapter):
            verse_text = fsb.verse_text(book, chapter, verse)
            words = sources.source_words_for_ref(book, chapter, verse)
            rows = refs_by_verse.get((book, chapter, verse), [])
            by_src: dict[str, list[Reference]] = defaultdict(list)
            for ref in rows:
                if ref.src:
                    by_src[ref.src].append(ref)

            source_payload = []
            for word in words:
                word_rows = by_src.get(word.id, [])
                spans = []
                status = "empty"
                for ref in word_rows:
                    if not ref.has_target:
                        status = ref.status
                        continue
                    if (
                        ref.offset is None
                        or ref.length is None
                        or verse_text[ref.offset : ref.offset + ref.length] != ref.text
                    ):
                        status = "stale"
                        manifest["skipped_stale"] = int(manifest["skipped_stale"]) + 1
                        continue
                    if ref.status == "stale":
                        status = "stale"
                        manifest["skipped_stale"] = int(manifest["skipped_stale"]) + 1
                        continue
                    status = ref.status
                    spans.append(
                        {
                            "offset": ref.offset,
                            "length": ref.length,
                            "text": ref.text,
                            "status": ref.status,
                        }
                    )
                source_payload.append(
                    {
                        "id": word.id,
                        "position": word.position,
                        "form": word.form,
                        "lemma": word.lemma,
                        "strongs": word.strongs,
                        "strongsRoot": word.strongs_root,
                        "morph": word.morph,
                        "kind": word.kind,
                        "disambiguated": word.disambiguated,
                        "status": status,
                        "spans": spans,
                    }
                )

            verses_payload[str(verse)] = {
                "text": verse_text,
                "textHash": model.text_hash(verse_text),
                "source": source_payload,
            }
            manifest["verses"] = int(manifest["verses"]) + 1

        testament = "nt" if book >= 40 else "ot"
        path = out_root / testament / f"{book:02d}" / f"{chapter}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"book": book, "chapter": chapter, "verses": verses_payload}
        path.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        manifest["chapters"] = int(manifest["chapters"]) + 1

    manifest["references"] = len(refs)
    manifest["empty"] = sum(1 for ref in refs if not ref.has_target)
    manifest["draft"] = sum(1 for ref in refs if ref.status == "draft")
    manifest["reviewed"] = sum(1 for ref in refs if ref.status == "reviewed")
    manifest["suggested"] = sum(1 for ref in refs if ref.status == "suggested")
    manifest["stale"] = sum(1 for ref in refs if ref.status == "stale")
    out_root.mkdir(parents=True, exist_ok=True)
    (out_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    text = [
        f"Byggde {manifest['chapters']} kapitel, {manifest['verses']} verser, "
        f"{manifest['references']} rader till {out_root}."
    ]
    if manifest["skipped_stale"]:
        text.append(
            f"Varning: {manifest['skipped_stale']} stale spann hoppades över."
        )
    if manifest["suggested"]:
        text.append(
            f"{manifest['suggested']} rader har status suggested (förslag)."
        )
    return finish("build", args, manifest, text)


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------


def add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help=f"data directory (default: {DEFAULT_DATA_DIR})",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="output format",
    )
    parser.add_argument("--pretty", action="store_true", help="indent JSON output")


def add_target_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--ref", required=True)
    parser.add_argument("--src", required=True)
    parser.add_argument("--offset", type=int)
    parser.add_argument("--length", type=int)
    parser.add_argument("--text", default="")
    parser.add_argument(
        "--status", choices=("draft", "reviewed"), default="draft"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Oberoende Strongs-referensindex för FSB.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser(
        "init", help="generera tomma rader per källord"
    )
    add_common(init_parser)
    init_group = init_parser.add_mutually_exclusive_group(required=True)
    init_group.add_argument("--ref", help="t.ex. 'Matt 1'")
    init_group.add_argument(
        "--all", action="store_true", help="generera hela bibeln"
    )
    init_parser.add_argument("--testament", choices=("nt", "ot"))
    init_parser.add_argument("--force", action="store_true")
    init_parser.set_defaults(func=cmd_init)

    sources_parser = subparsers.add_parser(
        "sources", help="visa källord för en vers"
    )
    add_common(sources_parser)
    sources_parser.add_argument("--ref", required=True, help="t.ex. 'Matt 1:1'")
    sources_parser.set_defaults(func=cmd_sources)

    show_parser = subparsers.add_parser(
        "show", help="visa vers, källord och referenser"
    )
    add_common(show_parser)
    show_parser.add_argument("--ref", required=True, help="t.ex. 'Matt 1:1'")
    show_parser.set_defaults(func=cmd_show)

    words_parser = subparsers.add_parser(
        "words", help="visa svenska ord med offset och källor"
    )
    add_common(words_parser)
    words_parser.add_argument("--ref", required=True, help="t.ex. 'Matt 1:1'")
    words_parser.add_argument(
        "--missing",
        action="store_true",
        help="visa bara svenska ord som saknar källa",
    )
    words_parser.set_defaults(func=cmd_words)

    view_parser = subparsers.add_parser(
        "view",
        help="visa en vers ur svensk och grekisk synvinkel med förslag",
    )
    add_common(view_parser)
    view_parser.add_argument("--ref", required=True, help="t.ex. 'Matt 1:1'")
    view_parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="max antal förslag per källord (default: 5)",
    )
    view_parser.set_defaults(func=cmd_view)

    accept_parser = subparsers.add_parser(
        "accept",
        help="acceptera alla suggested-rader i en vers",
    )
    add_common(accept_parser)
    accept_parser.add_argument("--ref", required=True, help="t.ex. 'Matt 1:1'")
    accept_parser.add_argument(
        "--status",
        choices=("draft", "reviewed"),
        default="draft",
        help="status för accepterade rader (default: draft)",
    )
    accept_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="visa vad som skulle accepteras utan att skriva",
    )
    accept_parser.set_defaults(func=cmd_accept)

    index_parser = subparsers.add_parser(
        "index", help="bygg mappningsindex (ordlista) från ifyllda rader"
    )
    add_common(index_parser)
    index_parser.add_argument(
        "--ref",
        action="append",
        help="begränsa till vers eller kapitel; kan upprepas",
    )
    index_parser.add_argument("--testament", choices=("nt", "ot"))
    index_parser.add_argument(
        "--out",
        type=Path,
        help="utdatafil (default: <data-dir>/mapping-index.tsv)",
    )
    index_parser.set_defaults(func=cmd_index)

    set_parser = subparsers.add_parser(
        "set", help="ersätt referenserna för ett källord"
    )
    add_common(set_parser)
    add_target_arguments(set_parser)
    set_parser.set_defaults(func=cmd_set)

    link_parser = subparsers.add_parser(
        "link", help="skriv en referens (alias för set)"
    )
    add_common(link_parser)
    add_target_arguments(link_parser)
    link_parser.set_defaults(func=cmd_set)

    add_parser = subparsers.add_parser(
        "add", help="lägg till ett spann för ett källord"
    )
    add_common(add_parser)
    add_target_arguments(add_parser)
    add_parser.set_defaults(func=cmd_add)

    remove_parser = subparsers.add_parser(
        "remove", help="ta bort target-spann"
    )
    add_common(remove_parser)
    remove_parser.add_argument("--ref", required=True)
    remove_parser.add_argument("--src", default="")
    remove_parser.add_argument("--offset", type=int)
    remove_parser.add_argument("--length", type=int)
    remove_parser.add_argument("--text", default="")
    remove_parser.add_argument("--all", action="store_true")
    remove_parser.set_defaults(func=cmd_remove)

    validate_parser = subparsers.add_parser(
        "validate", help="validera referenserna"
    )
    add_common(validate_parser)
    validate_parser.add_argument(
        "--ref",
        action="append",
        help="begränsa till vers eller kapitel; kan upprepas",
    )
    validate_parser.add_argument(
        "--strict", action="store_true", help="behandla varningar som fel"
    )
    validate_parser.add_argument(
        "--write-status",
        action="store_true",
        help="skriv status=stale för referenser som inte längre matchar",
    )
    validate_parser.set_defaults(func=cmd_validate)

    stats_parser = subparsers.add_parser("stats", help="visa täckning")
    add_common(stats_parser)
    stats_parser.add_argument(
        "--ref",
        action="append",
        help="begränsa till vers eller kapitel; kan upprepas",
    )
    stats_parser.set_defaults(func=cmd_stats)

    build_parser = subparsers.add_parser(
        "build", help="generera läsar-JSON"
    )
    add_common(build_parser)
    build_parser.add_argument(
        "--ref",
        action="append",
        help="bygg ett kapitel eller en vers; kan upprepas",
    )
    build_parser.add_argument("--testament", choices=("nt", "ot"))
    build_parser.add_argument(
        "--all", action="store_true", help="bygg alla kapitel"
    )
    build_parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "build",
    )
    build_parser.add_argument(
        "--allow-errors",
        action="store_true",
        help="bygg även om valideringen har fel",
    )
    build_parser.set_defaults(func=cmd_build)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ToolError, ValueError, FileNotFoundError) as exc:
        return fail(args.command, args, str(exc))
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
