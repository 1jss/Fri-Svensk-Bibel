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
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

import model
import sources
from books import is_verse_range, short_book_name, split_verse_range
from model import Reference
from sources import SourceWord

TOOL = "strongs"
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data"
# Antal förslag som visas i textläget. JSON behåller fler.
TEXT_SUGGESTION_LIMIT = 3
BUILD_SUGGESTION_LIMIT = 20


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


def sync_hint(refs: Sequence[str]) -> str:
    """Return the reminder printed after a write without ``--sync``."""
    options = " ".join(
        f'--ref "{ref}"' for ref in refs if ref
    )
    return (
        "Ingen synk körd. Kör: python3 strongs/tools/strongs.py "
        f"sync {options}"
    )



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


def resolve_range_keys(
    fsb: sources.FsbData, spec: str
) -> list[tuple[int, int, int]]:
    """Resolve ``Matt 1:9-12`` into one key per verse, with clear errors."""
    book_raw, chapter, start, end = split_verse_range(spec)
    book, chapter_number = fsb.resolve_chapter_ref(f"{book_raw} {chapter}")
    if start > end:
        raise ValueError(
            f"ogiltigt intervall {spec!r}: startvers {start} är större än "
            f"slutvers {end}"
        )
    verses = fsb.chapter_verses(book, chapter_number)
    for verse in range(start, end + 1):
        if verse not in verses:
            raise ValueError(
                f"{fsb.chapter_label(book, chapter_number)} har ingen vers {verse}"
            )
    return [(book, chapter_number, verse) for verse in range(start, end + 1)]


def resolve_ref_keys(
    fsb: sources.FsbData, spec: str
) -> list[tuple[int, int, int]]:
    """Resolve a verse, range or chapter reference into verse keys."""
    if is_verse_range(spec):
        return resolve_range_keys(fsb, spec)
    try:
        book, chapter, verse = fsb.resolve_verse_ref(spec)
    except ValueError:
        book, chapter = fsb.resolve_chapter_ref(spec)
        return [
            (book, chapter, candidate)
            for candidate in fsb.chapter_verses(book, chapter)
        ]
    return [(book, chapter, verse)]


def resolve_specs(
    specs: list[str] | None, fsb: sources.FsbData
) -> set[tuple[int, int, int]]:
    keys: set[tuple[int, int, int]] = set()
    for spec in specs or []:
        keys.update(resolve_ref_keys(fsb, spec))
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


def load_refs_for_keys(
    data_dir: Path, keys: set[tuple[int, int, int]]
) -> list[Reference]:
    """Load the rows for explicit verse keys from the right testament files."""
    ot_path, nt_path = refs_paths(data_dir)
    ot_keys = {key for key in keys if key[0] <= 39}
    nt_keys = {key for key in keys if key[0] >= 40}
    return model.load_refs_for_keys(ot_path, ot_keys) + model.load_refs_for_keys(
        nt_path, nt_keys
    )


def scope_ref_label(
    fsb: sources.FsbData, specs: list[str], keys: set[tuple[int, int, int]]
) -> str:
    """Return a readable label for a batch scope (verse, chapter or list)."""
    if len(keys) == 1:
        return fsb.label(*next(iter(keys)))
    if len(specs) == 1:
        try:
            book, chapter = fsb.resolve_chapter_ref(specs[0])
            return fsb.chapter_label(book, chapter)
        except ValueError:
            pass
    return ", ".join(specs)


def filter_refs(
    refs: list[Reference], specs: list[str] | None, fsb: sources.FsbData
) -> list[Reference]:
    if not specs:
        return refs
    keys = resolve_specs(specs, fsb)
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
    occurrence = getattr(args, "occurrence", None)
    if occurrence is not None:
        if not args.text:
            raise ToolError("--occurrence kräver --text")
        if args.offset is not None or args.length is not None:
            raise ToolError(
                "--occurrence kan inte kombineras med --offset/--length"
            )
        occurrences = model.find_occurrences(verse_text, args.text)
        if not occurrences:
            raise ToolError(f"texten {args.text!r} finns inte i versen")
        if occurrence < 1 or occurrence > len(occurrences):
            raise ToolError(
                f"--occurrence {occurrence} ligger utanför versen; "
                f"texten {args.text!r} förekommer {len(occurrences)} gång(er)"
            )
        start, end = occurrences[occurrence - 1]
        offset, length, text, warnings = model.resolve_target(
            verse_text,
            text=args.text,
            offset=start,
            length=end - start,
        )
        for warning in warnings:
            print(f"Varning: {warning}", file=sys.stderr)
        return offset, length, text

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
            raise ToolError("en identisk referens finns redan; använd link för att ersätta")

    kept.append(reference)
    return reference, kept


def read_batch_items(value: str) -> list[object]:
    """Read ``--items`` from inline JSON, ``-`` (stdin) or a file path.

    Förutom en JSON-array accepteras ett planobjekt från
    ``view --format plan``. Planen har antingen en ``items``-lista eller en
    ``verses``-lista med ett ``items``-fält per vers.
    """
    if value.lstrip().startswith(("[", "{")):
        raw = value
    elif value == "-":
        raw = sys.stdin.read()
    else:
        path = Path(value)
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ToolError(f"kunde inte läsa --items {path}: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ToolError(f"--items är inte giltig JSON: {exc}") from exc
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        data = data["items"]
    elif isinstance(data, dict) and isinstance(data.get("verses"), list):
        collected: list[object] = []
        for verse in data["verses"]:
            if isinstance(verse, dict) and isinstance(verse.get("items"), list):
                collected.extend(verse["items"])
            else:
                raise ToolError(
                    "--items: varje post i 'verses' måste vara ett objekt "
                    "med en 'items'-lista"
                )
        data = collected
    if not isinstance(data, list):
        raise ToolError(
            "--items måste vara en JSON-array eller ett planobjekt med "
            "'items'"
        )
    return data


def parse_only_values(values: list[str] | None) -> set[str]:
    """Flatten repeated ``--only SRC[,SRC...]`` values into a set."""
    result: set[str] = set()
    for value in values or []:
        for part in value.split(","):
            part = part.strip()
            if part:
                result.add(part)
    return result


def source_sort_key(src: str) -> tuple:
    """Numeric sort key for a source id, independent of the row object."""
    return Reference(book=0, chapter=0, verse=0, src=src).src_sort_key()


def batch_ref_mode(
    fsb: sources.FsbData, ref: str
) -> tuple[int, int, int | None, str, set[int]]:
    """Return ``(book, chapter, verse, kind, allowed_verses)``.

    ``kind`` is ``"verse"``, ``"range"`` or ``"chapter"``. For a verse the
    single verse is the only allowed one; for a range or chapter the caller
    must supply a ``verse`` in every batch item.
    """
    try:
        book, chapter, verse = fsb.resolve_verse_ref(ref)
        return book, chapter, verse, "verse", {verse}
    except ValueError:
        pass
    keys = resolve_ref_keys(fsb, ref)
    book, chapter = keys[0][0], keys[0][1]
    allowed = {key[2] for key in keys}
    kind = "range" if is_verse_range(ref) else "chapter"
    return book, chapter, None, kind, allowed


def optional_item_int(
    item: dict[str, object], key: str, where: str
) -> int | None:
    value = item.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolError(f"{where}: '{key}' måste vara ett heltal")
    return value


def parse_batch_items(
    args: argparse.Namespace, fsb: sources.FsbData
) -> list[dict[str, object]]:
    """Validate a whole ``--items`` batch before anything is written."""
    raw_items = read_batch_items(args.items)
    if not raw_items:
        raise ToolError("--items innehåller inga poster")

    book, chapter, base_verse, kind, allowed_verses = batch_ref_mode(
        fsb, args.ref
    )
    verse_mode = kind == "verse"
    chapter_verses = set(fsb.chapter_verses(book, chapter))
    chapter_label = fsb.chapter_label(book, chapter)
    parsed: list[dict[str, object]] = []

    for number, raw in enumerate(raw_items, start=1):
        where = f"post {number}"
        if not isinstance(raw, dict):
            raise ToolError(f"{where}: måste vara ett JSON-objekt")

        src = raw.get("src")
        if not isinstance(src, str) or not src.strip():
            raise ToolError(f"{where}: 'src' saknas eller är tomt")
        src = src.strip()

        verse_value = optional_item_int(raw, "verse", where)
        if verse_value is None:
            if not verse_mode:
                raise ToolError(
                    f"{where}: 'verse' krävs när --ref är ett kapitel eller "
                    "intervall"
                )
            assert base_verse is not None
            verse = base_verse
        else:
            verse = verse_value
            if verse_mode and verse != base_verse:
                raise ToolError(
                    f"{where}: anger vers {verse}, men --ref pekar på "
                    f"{fsb.label(book, chapter, base_verse)}"
                )
            if verse not in chapter_verses:
                raise ToolError(
                    f"{where}: {chapter_label} har ingen vers {verse}"
                )
            if verse not in allowed_verses:
                raise ToolError(
                    f"{where}: vers {verse} ligger utanför --ref {args.ref!r}"
                )

        verse_text = fsb.verse_text(book, chapter, verse)
        source_by_id = sources.source_words_by_id(book, chapter, verse)
        if src not in source_by_id:
            raise ToolError(
                f"{where}: källords-id {src!r} finns inte i "
                f"{fsb.label(book, chapter, verse)}."
                + missing_source_hint(src, source_by_id)
            )

        offset = optional_item_int(raw, "offset", where)
        length = optional_item_int(raw, "length", where)
        if "text" in raw and raw["text"] is None:
            raise ToolError(f"{where}: 'text' saknas (fyll i planen)")
        text = raw.get("text", "")
        if text is None:
            text = ""
        if not isinstance(text, str):
            raise ToolError(f"{where}: 'text' måste vara en sträng")

        status = raw.get("status") or getattr(args, "status", "draft")
        if status not in ("draft", "reviewed"):
            raise ToolError(
                f"{where}: 'status' måste vara 'draft' eller 'reviewed'"
            )

        add = raw.get("add", False)
        if not isinstance(add, bool):
            raise ToolError(
                f"{where}: 'add' måste vara true eller false"
            )

        try:
            offset, length, text, warnings = model.resolve_target(
                verse_text, text=text, offset=offset, length=length
            )
        except ValueError as exc:
            raise ToolError(f"{where}: {exc}") from exc
        for warning in warnings:
            print(f"Varning: {where}: {warning}", file=sys.stderr)

        parsed.append(
            {
                "post": number,
                "book": book,
                "chapter": chapter,
                "verse": verse,
                "src": src,
                "offset": offset,
                "length": length,
                "text": text,
                "status": status,
                "add": add,
            }
        )
    return parsed


def apply_batch(
    args: argparse.Namespace,
    fsb: sources.FsbData,
    items: list[dict[str, object]],
    mode: str,
) -> tuple[list[dict[str, object]], int]:
    """Apply a validated batch in memory, then write once per testament."""
    grouped: dict[tuple[int, int, int], list[dict[str, object]]] = defaultdict(
        list
    )
    for item in items:
        key = (
            int(item["book"]),
            int(item["chapter"]),
            int(item["verse"]),
        )
        grouped[key].append(item)

    ot_path, nt_path = refs_paths(args.data_dir)
    ot_keys = {key for key in grouped if key[0] <= 39}
    nt_keys = {key for key in grouped if key[0] >= 40}
    rows_by_key: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for path, keys in ((ot_path, ot_keys), (nt_path, nt_keys)):
        if not keys:
            continue
        for ref in model.load_refs_for_keys(path, keys):
            rows_by_key[(ref.book, ref.chapter, ref.verse)].append(ref)

    working: dict[tuple[int, int, int], list[Reference]] = {}
    summaries: list[dict[str, object]] = []
    for key in sorted(grouped):
        book, chapter, verse = key
        label = fsb.label(book, chapter, verse)
        verse_items = grouped[key]
        rows = list(rows_by_key.get(key, []))

        if mode == "set":
            # The first post for a source word replaces its rows, like ``link``.
            # Later posts for the same source need ``"add": true`` and add an
            # extra span, like ``add``. A first post with ``"add": true`` adds
            # to the existing rows instead of replacing them.
            seen_src: set[str] = set()
            for item in verse_items:
                src = str(item["src"])
                add = bool(item.get("add"))
                if src in seen_src and not add:
                    raise ToolError(
                        f"post {item['post']}: {src} finns redan i versen; "
                        'sätt "add": true för ett extra spann'
                    )
                if not add:
                    rows = [ref for ref in rows if ref.src != src]
                else:
                    rows = [
                        ref
                        for ref in rows
                        if not (ref.src == src and not ref.has_target)
                    ]
                    duplicate = any(
                        ref.src == src
                        and ref.offset == item["offset"]
                        and ref.length == item["length"]
                        and ref.text == item["text"]
                        for ref in rows
                    )
                    if duplicate:
                        raise ToolError(
                            f"post {item['post']}: en identisk referens finns "
                            f"redan för {src}"
                        )
                seen_src.add(src)
                rows.append(
                    Reference(
                        book=book,
                        chapter=chapter,
                        verse=verse,
                        src=src,
                        offset=int(item["offset"]),
                        length=int(item["length"]),
                        text=str(item["text"]),
                        status=str(item["status"]),
                    )
                )
        else:
            for item in verse_items:
                src = str(item["src"])
                rows = [
                    ref
                    for ref in rows
                    if not (ref.src == src and not ref.has_target)
                ]
                duplicate = any(
                    ref.src == src
                    and ref.offset == item["offset"]
                    and ref.length == item["length"]
                    and ref.text == item["text"]
                    for ref in rows
                )
                if duplicate:
                    raise ToolError(
                        f"{label}: en identisk referens finns redan för {src}; "
                        "använd link för att ersätta"
                    )
                rows.append(
                    Reference(
                        book=book,
                        chapter=chapter,
                        verse=verse,
                        src=src,
                        offset=int(item["offset"]),
                        length=int(item["length"]),
                        text=str(item["text"]),
                        status=str(item["status"]),
                    )
                )

        working[key] = rows
        span_sources: dict[tuple[int, int, str], set[str]] = defaultdict(set)
        for item in verse_items:
            span = (
                int(item["offset"]),
                int(item["length"]),
                str(item["text"]),
            )
            span_sources[span].add(str(item["src"]))
        summaries.append(
            {
                "ref": label,
                "links": len(verse_items),
                "sources": len({str(item["src"]) for item in verse_items}),
                "shared": sum(
                    1 for srcs in span_sources.values() if len(srcs) > 1
                ),
            }
        )

    if not args.dry_run:
        for path, keys in ((ot_path, ot_keys), (nt_path, nt_keys)):
            if not keys:
                continue
            subset: list[Reference] = []
            for key in sorted(keys):
                subset.extend(working.get(key, []))
            model.replace_refs(path, keys, subset)

    synced = 0
    if not args.dry_run and args.sync:
        affected_rows: list[Reference] = []
        for key in sorted(working):
            affected_rows.extend(working[key])
        patterns = model.build_sync_patterns(
            affected_rows, sources.source_words_for_ref
        )
        if patterns:
            synced, _applied = sync_patterns_across_bible(
                args.data_dir, fsb, patterns
            )

    return summaries, synced


def cmd_batch(
    args: argparse.Namespace, fsb: sources.FsbData, mode: str
) -> int:
    items = parse_batch_items(args, fsb)
    summaries, synced = apply_batch(args, fsb, items, mode)

    book, chapter, base_verse, kind, _allowed = batch_ref_mode(fsb, args.ref)
    if kind == "verse":
        ref_label = fsb.label(book, chapter, base_verse)
    elif kind == "chapter":
        ref_label = fsb.chapter_label(book, chapter)
    else:
        ref_label = args.ref
    data = {
        "ref": ref_label,
        "verses": [
            {
                "ref": summary["ref"],
                "links": summary["links"],
                "sources": summary["sources"],
            }
            for summary in summaries
        ],
        "items": [
            {
                "ref": fsb.label(
                    int(item["book"]),
                    int(item["chapter"]),
                    int(item["verse"]),
                ),
                "src": item["src"],
                "offset": item["offset"],
                "length": item["length"],
                "text": item["text"],
                "status": item["status"],
            }
            for item in items
        ],
        "syncedSuggestions": synced,
        "dryRun": args.dry_run,
    }
    prefix = "Torrkörning: " if args.dry_run else ""
    text = [
        f"{prefix}{summary['ref']}: {summary['links']} länkar "
        f"({summary['sources']} källord, {summary['shared']} delade spann)"
        for summary in summaries
    ]
    if args.dry_run:
        text.append("Torrkörning: inget skrevs och ingen synk kördes.")
    elif args.sync:
        text.append(f"Synkade {synced} suggested-förslag i hela bibeln.")
    else:
        text.append(sync_hint([args.ref]))
    return finish("link" if mode == "set" else mode, args, data, text)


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


def mapping_index_path(data_dir: Path) -> Path:
    return data_dir / "mapping-index.tsv"


def mapping_index_header(path: Path) -> tuple[str, ...] | None:
    """Return the header row without trailing whitespace, or ``None``."""
    if not path.exists():
        return None
    with path.open(encoding="utf-8", newline="") as handle:
        line = handle.readline()
    if not line:
        return ()
    return tuple(line.rstrip("\r\n").split("\t"))


def has_approved_links(data_dir: Path) -> bool:
    """True when at least one draft/reviewed row has a target span."""
    for path in refs_paths(data_dir):
        if not path.exists():
            continue
        with path.open(encoding="utf-8", newline="") as handle:
            handle.readline()
            for line in handle:
                parts = line.rstrip("\r\n").split("\t")
                if len(parts) < 8:
                    continue
                if parts[7].strip() not in ("draft", "reviewed"):
                    continue
                if parts[4].strip() and parts[5].strip() and parts[6]:
                    return True
    return False


def ensure_mapping_index(
    data_dir: Path,
) -> tuple[list[model.IndexEntry], str, bool]:
    """Load the mapping index, rebuilding it when needed.

    A missing file, a wrong/legacy header, or an empty file with approved
    links triggers a rebuild. An existing empty index with no approved links
    is left alone so ``view`` does not rebuild it on every call.
    """
    path = mapping_index_path(data_dir)
    header = mapping_index_header(path)
    entries: list[model.IndexEntry] = []
    if header == model.INDEX_COLUMNS:
        entries = model.load_mapping_index(path)
        if entries:
            return entries, "", False
        if not has_approved_links(data_dir):
            return (
                [],
                "Mappningsindex är tomt (inga godkända kopplingar ännu).",
                False,
            )

    refs = load_all_refs(data_dir)
    entries = model.build_mapping_index(refs, sources.source_words_for_ref)
    model.write_mapping_index(path, entries)
    return (
        entries,
        f"Byggde mappningsindex automatiskt ({len(entries)} poster).",
        True,
    )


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
    scope: set[tuple[int, int, int]] | None = None,
    dry_run: bool = False,
    rows_override: dict[tuple[int, int, int], list[Reference]] | None = None,
) -> tuple[int, list[dict[str, object]]]:
    """Apply confirmed patterns to matching verses in ``scope``.

    ``scope`` is a set of verse keys or ``None`` for the whole Bible. The scan
    only loads source words and reference rows for verses where the Swedish
    target actually occurs. Verses and patterns are processed in sorted order
    so repeated runs converge; only changed verses are written back. With
    ``dry_run`` nothing is written, but the applied suggestions are returned.

    Existing ``suggested`` rows are overwritten when a pattern points at a
    different span, so a corrected manual link replaces an old suggestion.

    ``rows_override`` replaces the rows read from disk for the given verse
    keys. ``sync --reset-suggested`` uses it so a dry run can calculate the
    result against the table *after* the suggested rows have been removed
    without writing anything.
    """
    if not patterns:
        return 0, []

    ordered_patterns = sorted(patterns, key=lambda pattern: pattern.sort_key())
    patterns_by_target: dict[str, list[model.SyncPattern]] = defaultdict(list)
    for pattern in ordered_patterns:
        patterns_by_target[pattern.target].append(pattern)

    verse_keys = sorted(fsb.verses if scope is None else scope)
    matches: dict[tuple[int, int, int], dict[str, dict[str, object]]] = {}
    words_by_key: dict[tuple[int, int, int], Sequence[SourceWord]] = {}
    for key in verse_keys:
        verse_text = fsb.verses.get(key)
        if verse_text is None:
            continue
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
    overridden = set(rows_override or ())
    if rows_override:
        for key, rows in rows_override.items():
            rows_by_key[key] = list(rows)
    for path, keys in ((ot_path, ot_keys), (nt_path, nt_keys)):
        if not keys:
            continue
        for ref in model.load_refs_for_keys(path, keys - overridden):
            rows_by_key[(ref.book, ref.chapter, ref.verse)].append(ref)

    new_rows_by_key: dict[tuple[int, int, int], list[Reference]] = {}
    changed_keys: set[tuple[int, int, int]] = set()
    applied: list[dict[str, object]] = []
    for key in sorted(matches):
        book, chapter, verse = key
        new_rows, verse_applied = model.fill_rows_with_links(
            book,
            chapter,
            verse,
            rows_by_key.get(key, []),
            words_by_key.get(key, ()),
            matches[key],
            label=fsb.label(book, chapter, verse),
            overwrite_suggested=True,
        )
        if verse_applied:
            new_rows_by_key[key] = new_rows
            changed_keys.add(key)
            applied.extend(verse_applied)

    if changed_keys and not dry_run:
        for path, keys in (
            (ot_path, ot_keys & changed_keys),
            (nt_path, nt_keys & changed_keys),
        ):
            if not keys:
                continue
            subset: list[Reference] = []
            for key in sorted(keys):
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
    refs = load_all_refs(args.data_dir)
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


def sync_scope(
    args: argparse.Namespace, fsb: sources.FsbData
) -> set[tuple[int, int, int]] | None:
    """Return verse keys for a sync, or ``None`` for the whole Bible."""
    if args.all:
        return None
    keys: set[tuple[int, int, int]] | None = None
    if args.ref:
        keys = resolve_specs(args.ref, fsb)
    if args.testament:
        if args.testament == "nt":
            testament_keys = {
                key for key in fsb.verses if 40 <= key[0] <= 66
            }
        else:
            testament_keys = {
                key for key in fsb.verses if 1 <= key[0] <= 39
            }
        keys = (
            testament_keys if keys is None else keys & testament_keys
        )
    return keys


def reset_suggested_in_scope(
    refs: Sequence[Reference],
) -> tuple[list[Reference], dict[tuple[int, int, int], list[Reference]], int]:
    """Remove every ``suggested`` row in scope, keeping one empty row.

    ``draft``, ``reviewed``, ``stale`` and ``empty`` are untouched. A source
    word that only had suggested rows gets one empty row, the same rule as
    ``remove --all``. Returns the updated rows, the changed verses and the
    number of cleared suggested rows.
    """
    grouped: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for ref in refs:
        grouped[(ref.book, ref.chapter, ref.verse)].append(ref)

    updated: list[Reference] = []
    changed: dict[tuple[int, int, int], list[Reference]] = {}
    cleared = 0
    for key in sorted(grouped):
        rows = grouped[key]
        suggested = [ref for ref in rows if ref.status == "suggested"]
        if not suggested:
            updated.extend(rows)
            continue

        cleared += len(suggested)
        kept = [ref for ref in rows if ref.status != "suggested"]
        srcs_with_rows = {ref.src for ref in kept}
        for ref in suggested:
            if ref.src not in srcs_with_rows:
                kept.append(
                    model.empty_reference(
                        ref.book, ref.chapter, ref.verse, ref.src
                    )
                )
                srcs_with_rows.add(ref.src)
        kept.sort(key=lambda ref: ref.sort_key())
        changed[key] = kept
        updated.extend(kept)

    updated.sort(key=lambda ref: ref.sort_key())
    return updated, changed, cleared


def write_changed_verses(
    data_dir: Path, changed: dict[tuple[int, int, int], list[Reference]]
) -> None:
    """Write changed verses once per testament."""
    if not changed:
        return
    ot_path, nt_path = refs_paths(data_dir)
    for path, first_book, last_book in ((ot_path, 1, 39), (nt_path, 40, 66)):
        keys = {
            key for key in changed if first_book <= key[0] <= last_book
        }
        if not keys:
            continue
        subset: list[Reference] = []
        for key in sorted(keys):
            subset.extend(changed[key])
        model.replace_refs(path, keys, subset)


def cmd_sync(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    if not args.all and not args.ref and not args.testament:
        raise ToolError("ange --ref, --testament eller --all")
    scope = sync_scope(args, fsb)
    if scope is None:
        refs = load_all_refs(args.data_dir)
        scope_label = "hela bibeln"
    else:
        ot_path, nt_path = refs_paths(args.data_dir)
        ot_keys = {key for key in scope if key[0] <= 39}
        nt_keys = {key for key in scope if key[0] >= 40}
        refs = model.load_refs_for_keys(
            ot_path, ot_keys
        ) + model.load_refs_for_keys(nt_path, nt_keys)
        if args.ref:
            scope_label = ", ".join(args.ref)
        else:
            scope_label = "NT" if args.testament == "nt" else "GT"

    cleared = 0
    reset_changed: dict[tuple[int, int, int], list[Reference]] = {}
    if args.reset_suggested:
        refs, reset_changed, cleared = reset_suggested_in_scope(refs)
        if not args.dry_run:
            write_changed_verses(args.data_dir, reset_changed)

    patterns = model.build_sync_patterns(refs, sources.source_words_for_ref)
    synced, applied = sync_patterns_across_bible(
        args.data_dir,
        fsb,
        patterns,
        scope=scope,
        dry_run=args.dry_run,
        rows_override=reset_changed,
    )
    changed_verses = sorted({str(item["ref"]) for item in applied})
    data = {
        "ref": scope_label,
        "scopeVerses": len(scope) if scope is not None else len(fsb.verses),
        "resetSuggested": args.reset_suggested,
        "clearedSuggestions": cleared,
        "patterns": len(patterns),
        "syncedSuggestions": synced,
        "changedVerses": changed_verses,
        "dryRun": args.dry_run,
    }
    prefix = "Torrkörning: " if args.dry_run else ""
    if args.reset_suggested:
        text = [
            f"{prefix}Rensade {cleared} suggested-rader; synkade {synced} i "
            f"{len(changed_verses)} verser ({len(patterns)} mönster)."
        ]
    elif args.dry_run:
        text = [
            f"Torrkörning: skulle synka {synced} suggested-förslag i "
            f"{len(changed_verses)} verser ({len(patterns)} mönster)."
        ]
        text.extend(f"  {ref}" for ref in changed_verses)
    else:
        text = [
            f"Synkade {synced} suggested-förslag i {len(changed_verses)} "
            f"verser ({len(patterns)} mönster)."
        ]
    return finish("sync", args, data, text)


def cmd_accept(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    keys = resolve_specs(args.ref, fsb)
    refs = load_refs_for_keys(args.data_dir, keys)
    only = parse_only_values(args.only)

    if only:
        suggested_srcs = {
            ref.src
            for ref in refs
            if ref.status == "suggested" and ref.has_target
        }
        unknown = only - suggested_srcs
        if unknown:
            scope_label = ", ".join(args.ref)
            raise ToolError(
                "okänt src i --only: "
                + ", ".join(sorted(unknown, key=source_sort_key))
                + f"; finns inte bland förslagen i {scope_label}"
            )
        selected = [
            ref
            for ref in refs
            if ref.status != "suggested" or ref.src in only
        ]
    else:
        selected = refs

    new_refs, accepted, issues = model.accept_suggestions(
        selected, fsb, status=args.status
    )
    if only:
        new_refs.extend(
            ref
            for ref in refs
            if ref.status == "suggested" and ref.src not in only
        )
    new_refs.sort(key=lambda ref: ref.sort_key())
    accepted.sort(
        key=lambda item: (
            source_sort_key(str(item["src"])),
            -1 if item["offset"] is None else item["offset"],
            -1 if item["length"] is None else item["length"],
        )
    )
    issues.sort(
        key=lambda item: (
            item["ref"],
            source_sort_key(str(item["src"])),
            item["message"],
        )
    )

    changed_keys: set[tuple[int, int, int]] = set()
    for item in accepted:
        _testament, book, chapter, verse, _position = model.parse_source_id(
            str(item["src"])
        )
        changed_keys.add((book, chapter, verse))

    synced = 0
    if accepted and not args.dry_run:
        rows_by_key: dict[tuple[int, int, int], list[Reference]] = defaultdict(
            list
        )
        for ref in new_refs:
            rows_by_key[(ref.book, ref.chapter, ref.verse)].append(ref)
        ot_path, nt_path = refs_paths(args.data_dir)
        for path, first_book, last_book in (
            (ot_path, 1, 39),
            (nt_path, 40, 66),
        ):
            write_keys = {
                key
                for key in changed_keys
                if first_book <= key[0] <= last_book
            }
            if not write_keys:
                continue
            subset: list[Reference] = []
            for key in sorted(write_keys):
                subset.extend(rows_by_key.get(key, []))
            model.replace_refs(path, write_keys, subset)

        if args.sync:
            sync_rows = [
                ref
                for ref in new_refs
                if (ref.book, ref.chapter, ref.verse) in changed_keys
            ]
            patterns = model.build_sync_patterns(
                sync_rows, sources.source_words_for_ref
            )
            if patterns:
                synced, _applied = sync_patterns_across_bible(
                    args.data_dir, fsb, patterns
                )

    accepted_by_key: dict[tuple[int, int, int], list[dict[str, object]]] = (
        defaultdict(list)
    )
    for item in accepted:
        _testament, book, chapter, verse, _position = model.parse_source_id(
            str(item["src"])
        )
        accepted_by_key[(book, chapter, verse)].append(item)

    ref_label = scope_ref_label(fsb, args.ref, keys)

    data = {
        "ref": ref_label,
        "refs": [fsb.label(*key) for key in sorted(keys)],
        "dryRun": args.dry_run,
        "accepted": len(accepted),
        "status": args.status,
        "syncedSuggestions": synced,
        "items": accepted[:50],
        "issues": issues,
    }
    prefix = "Torrkörning: " if args.dry_run else ""
    if accepted:
        text: list[str] = []
        for key in sorted(accepted_by_key):
            text.append(
                f"{prefix}{fsb.label(*key)}: accepterade "
                f"{len(accepted_by_key[key])} förslag som {args.status}."
            )
        for item in accepted[:20]:
            text.append(
                f"  {item['src']} -> "
                f"{item['offset']}+{item['length']} {item['text']!r}"
            )
        if len(accepted) > 20:
            text.append(f"  ... och {len(accepted) - 20} fler")
    else:
        text = [f"{prefix}{ref_label}: inga suggested-rader att acceptera."]
    for issue in issues:
        text.append(f"VARNING: {issue['ref']}: {issue['message']}")
    if accepted and not args.dry_run:
        if args.sync:
            text.append(
                f"Synkade {synced} suggested-förslag i hela bibeln."
            )
        else:
            text.append(sync_hint(args.ref))
    return finish("accept", args, data, text)


def payload_has_target(row: dict[str, object]) -> bool:
    return (
        row.get("offset") is not None
        or row.get("length") is not None
        or bool(row.get("text"))
    )


def payload_reference_text(row: dict[str, object]) -> str:
    if not payload_has_target(row):
        return "(tom)"
    status = str(row.get("status") or "")
    suffix = "" if status == "draft" else f" ({status})"
    return (
        f"{row.get('offset')}+{row.get('length')} "
        f"{row.get('text')!r}{suffix}"
    )


def payload_word_description(word: dict[str, object]) -> str:
    lemma = f" {word.get('lemma')}" if word.get("lemma") else ""
    morph = f" [{word.get('morph')}]" if word.get("morph") else ""
    display = (
        word.get("disambiguated")
        or word.get("strongs_root")
        or word.get("strongs")
        or ""
    )
    return f"{word.get('id')}  {word.get('form')}{lemma}{morph}  {display}"


def build_verse_view(
    fsb: sources.FsbData,
    book: int,
    chapter: int,
    verse: int,
    refs: Sequence[Reference],
    source_words: Sequence[SourceWord],
    suggestion_index: model.SuggestionIndex,
    index_info: dict[str, object],
    limit: int,
) -> dict[str, object]:
    """Build the same payload for one verse in single and chapter mode."""
    verse_text = fsb.verse_text(book, chapter, verse)
    by_src: dict[str, list[Reference]] = defaultdict(list)
    for ref in refs:
        by_src[ref.src].append(ref)

    candidate_by_word: dict[tuple[int, int], list[str]] = defaultdict(list)
    source_payload = []
    word_spans = model.target_word_spans(verse_text)
    for word in source_words:
        suggestions = suggestion_index.suggest(
            word, verse_text, limit=limit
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
                for word_start, word_end in word_spans:
                    if start < word_end and word_start < end:
                        candidates = candidate_by_word[(word_start, word_end)]
                        if word.id not in candidates:
                            candidates.append(word.id)

    targets = [ref for ref in refs if ref.has_target]
    swedish_payload = []
    for start, end in word_spans:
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

    return {
        "ref": fsb.label(book, chapter, verse),
        "text": verse_text,
        "textHash": model.text_hash(verse_text),
        "swedish": swedish_payload,
        "source": source_payload,
        "index": index_info,
    }


def view_summary_line(payload: dict[str, object]) -> str:
    counts: Counter[str] = Counter()
    for word in payload["source"]:  # type: ignore[union-attr]
        for row in word["rows"]:  # type: ignore[index]
            counts[str(row["status"])] += 1
    parts = [
        f"{len(payload['source'])} källord",  # type: ignore[arg-type]
        f"{counts.get('draft', 0)} draft",
        f"{counts.get('empty', 0)} tomma",
        f"{counts.get('suggested', 0)} förslag",
    ]
    if counts.get("reviewed"):
        parts.append(f"{counts['reviewed']} reviewed")
    if counts.get("stale"):
        parts.append(f"{counts['stale']} stale")
    return f"{payload['ref']}  " + ", ".join(parts)


def verbose_view_lines(
    payload: dict[str, object],
    entries: Sequence[model.IndexEntry],
    index_note: str,
    index_path: Path,
) -> list[str]:
    verse_text = str(payload["text"])
    text = [f"{payload['ref']}  ·  {len(verse_text)} tecken (NFC)", "Text:"]
    text.extend(ruler_lines(verse_text))
    text.append("")

    swedish = payload["swedish"]
    source_payload = payload["source"]
    width = max(
        (len(row["text"]) for row in swedish),  # type: ignore[union-attr]
        default=0,
    )
    text.append(f"Svenska ord ({len(swedish)}):")  # type: ignore[arg-type]
    for row in swedish:  # type: ignore[union-attr]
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

    text.append(f"Källord ({len(source_payload)}):")  # type: ignore[arg-type]
    for word in source_payload:  # type: ignore[union-attr]
        rows = word["rows"]
        spans = [
            payload_reference_text(ref)
            for ref in rows
            if payload_has_target(ref)
        ]
        if not rows:
            suffix = "  ->  (saknar rad)"
        elif not spans:
            suffix = "  ->  (tom)"
        else:
            suffix = "  ->  " + ", ".join(spans)
        text.append("  " + payload_word_description(word) + suffix)
        suggestions = word["suggestions"]
        if suggestions:
            formatted = []
            for suggestion in suggestions[:TEXT_SUGGESTION_LIMIT]:
                offsets = ", ".join(
                    str(occurrence["offset"])
                    for occurrence in suggestion["occurrences"]
                )
                where = f" @{offsets}" if offsets else ""
                marker = (
                    " [lemma]"
                    if suggestion["matchedBy"] in ("lemma", "lemma+morph")
                    else ""
                )
                formatted.append(
                    f"{suggestion['text']} ({suggestion['count']})"
                    f"{where}{marker}"
                )
            text.append("      förslag: " + "; ".join(formatted))
        elif entries:
            text.append("      förslag: (inga)")
        else:
            text.append("      förslag: (index saknas)")

    if index_note:
        text.append("")
        text.append(index_note)
    if not index_path.exists():
        text.append("")
        text.append(
            "Bygg mappningsindex med: python3 strongs/tools/strongs.py index"
        )
    return text


def payload_word_is_function(word: dict[str, object]) -> bool:
    if word.get("testament") != "G":
        return False
    morph = str(word.get("morph") or "").upper()
    if not morph:
        return False
    if morph in sources.FUNCTION_MORPH_VALUES:
        return True
    return any(
        morph.startswith(prefix) for prefix in sources.FUNCTION_MORPH_PREFIXES
    )


def plan_from_payloads(
    payloads: Sequence[dict[str, object]],
    ref_label: str,
) -> dict[str, object]:
    """Build a fill-in template that can be fed to ``link --items``.

    Every source word that lacks a ``draft``/``reviewed``/``stale`` span becomes
    an item. A content word with a safe suggestion (unique occurrence whose
    slice still matches) gets ``offset``/``length``/``text``; the rest get
    ``"text": null`` plus form, lemma, morph, Strong's number and suggestions so
    an agent can fill them in. Lone function words are always left unfilled and
    marked ``"functionWord": true``; their suggestions are still listed for the
    agent to choose from. Already linked source words are listed under ``done``
    instead of ``items``.

    ``swedish`` is a word bank per verse (keyed by the verse number as a
    string) with the same word spans that ``view`` uses. An agent can copy
    ``offset``/``length`` straight from it when filling in ``"text": null``.
    """
    plan: dict[str, object] = {
        "ref": ref_label,
        "items": [],
        "done": [],
        "swedish": {},
    }
    items = plan["items"]
    done = plan["done"]
    swedish = plan["swedish"]
    assert isinstance(items, list)
    assert isinstance(done, list)
    assert isinstance(swedish, dict)

    for payload in payloads:
        verse_text = str(payload["text"])
        verse = int(str(payload["ref"]).rsplit(":", 1)[1])
        swedish[str(verse)] = [
            {
                "text": row["text"],
                "offset": row["offset"],
                "length": row["length"],
            }
            for row in payload["swedish"]  # type: ignore[union-attr]
        ]
        for word in payload["source"]:  # type: ignore[union-attr]
            rows = word["rows"]
            done_rows = [
                row
                for row in rows
                if row["status"] in ("draft", "reviewed", "stale")
                and payload_has_target(row)
            ]
            if done_rows:
                for row in done_rows:
                    done.append(
                        {
                            "verse": verse,
                            "src": word["id"],
                            "offset": row["offset"],
                            "length": row["length"],
                            "text": row["text"],
                            "status": row["status"],
                        }
                    )
                continue

            suggestions = word["suggestions"]
            is_function = payload_word_is_function(word)
            chosen: tuple[dict[str, object], dict[str, int]] | None = None
            if not is_function:
                for suggestion in suggestions:
                    occurrences = suggestion.get("occurrences") or []
                    if len(occurrences) != 1:
                        continue
                    occurrence = occurrences[0]
                    start = int(occurrence["offset"])
                    length = int(occurrence["length"])
                    if verse_text[start : start + length] == suggestion["text"]:
                        chosen = (suggestion, occurrence)
                        break
            if chosen is not None:
                suggestion, occurrence = chosen
                items.append(
                    {
                        "verse": verse,
                        "src": word["id"],
                        "offset": occurrence["offset"],
                        "length": occurrence["length"],
                        "text": suggestion["text"],
                    }
                )
                continue

            item: dict[str, object] = {
                "verse": verse,
                "src": word["id"],
                "text": None,
                "form": word.get("form"),
                "lemma": word.get("lemma"),
                "morph": word.get("morph"),
                "strongs": word.get("strongs"),
                "suggestions": suggestions,
            }
            if is_function:
                item["functionWord"] = True
            items.append(item)

    return plan


def cmd_view(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    index_path = mapping_index_path(args.data_dir)
    entries, index_note, index_built = ensure_mapping_index(args.data_dir)
    index_info = {
        "path": str(index_path),
        "available": index_path.exists(),
        "entries": len(entries),
        "built": index_built,
        "message": index_note,
    }
    suggestion_index = model.SuggestionIndex.from_entries(entries)

    specs: list[str] = args.ref
    keys: list[tuple[int, int, int]] = []
    seen: set[tuple[int, int, int]] = set()
    for spec in specs:
        for key in resolve_ref_keys(fsb, spec):
            if key not in seen:
                seen.add(key)
                keys.append(key)
    keys.sort()
    if not keys:
        raise ToolError("--ref gav inga verser")
    ref_label = scope_ref_label(fsb, specs, set(keys))

    refs = load_refs_for_keys(args.data_dir, set(keys))
    refs_by_key: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for ref in refs:
        refs_by_key[(ref.book, ref.chapter, ref.verse)].append(ref)

    payloads: list[dict[str, object]] = []
    for book, chapter, verse in keys:
        source_words = sources.source_words_for_ref(book, chapter, verse)
        payloads.append(
            build_verse_view(
                fsb,
                book,
                chapter,
                verse,
                refs_by_key.get((book, chapter, verse), []),
                source_words,
                suggestion_index,
                index_info,
                BUILD_SUGGESTION_LIMIT,
            )
        )

    if args.format == "plan":
        plan = plan_from_payloads(payloads, ref_label)
        print(
            json.dumps(
                plan,
                ensure_ascii=False,
                indent=2 if args.pretty else None,
                separators=None if args.pretty else (",", ":"),
            )
        )
        return 0

    data: dict[str, object]
    if len(keys) == 1:
        data = payloads[0]
    elif len(specs) == 1:
        try:
            book, chapter = fsb.resolve_chapter_ref(specs[0])
        except ValueError:
            data = {"ref": ref_label, "verses": payloads}
        else:
            data = {"chapter": fsb.chapter_label(book, chapter), "verses": payloads}
    else:
        data = {"ref": ref_label, "verses": payloads}
    if args.format == "json":
        return finish("view", args, data, "")

    full = args.full or (len(keys) == 1 and not args.compact)
    text: list[str] = []
    if full:
        for payload in payloads:
            text.extend(
                verbose_view_lines(payload, entries, index_note, index_path)
            )
    else:
        for payload in payloads:
            text.append(view_summary_line(payload))
    return finish("view", args, data, text)


def validate_items_arguments(args: argparse.Namespace) -> None:
    """``--items`` owns the per-item span, so single-word flags must be absent."""
    if args.items is None:
        return
    conflicts: list[str] = []
    if args.src:
        conflicts.append("--src")
    if args.offset is not None:
        conflicts.append("--offset")
    if args.length is not None:
        conflicts.append("--length")
    if args.text:
        conflicts.append("--text")
    if args.occurrence is not None:
        conflicts.append("--occurrence")
    if conflicts:
        raise ToolError(
            "--items kan inte kombineras med " + ", ".join(conflicts)
            + "; spannet anges i varje post"
        )


def cmd_link(args: argparse.Namespace) -> int:
    validate_items_arguments(args)
    fsb = sources.load_fsb()
    if args.items is not None:
        return cmd_batch(args, fsb, "set")

    book, chapter, verse = fsb.resolve_verse_ref(args.ref)
    path = refs_path_for_book(args.data_dir, book)
    keys = {(book, chapter, verse)}
    verse_refs = model.load_refs_for_keys(path, keys)
    reference, kept = build_reference(args, fsb, verse_refs, replace=True)
    synced = 0
    if not args.dry_run:
        model.replace_refs(path, keys, kept)
        if args.sync:
            synced, _sync_items, _sync_skip = auto_sync_reference(
                args, fsb, reference, kept
            )
    label = fsb.label(reference.book, reference.chapter, reference.verse)
    data = {
        "ref": label,
        "reference": asdict(reference),
        "syncedSuggestions": synced,
        "dryRun": args.dry_run,
    }
    status_suffix = (
        f" ({reference.status})" if reference.status == "draft" else ""
    )
    prefix = "Torrkörning: " if args.dry_run else ""
    text = [
        f"{prefix}{label}: {reference.src} -> {reference_text(reference)}"
        f"{status_suffix}"
    ]
    if args.dry_run:
        text.append("Torrkörning: inget skrevs och ingen synk kördes.")
    elif args.sync:
        text.append(f"Synkade {synced} suggested-förslag i hela bibeln.")
    else:
        text.append(sync_hint([args.ref]))
    return finish("link", args, data, text)


def cmd_add(args: argparse.Namespace) -> int:
    validate_items_arguments(args)
    fsb = sources.load_fsb()
    if args.items is not None:
        return cmd_batch(args, fsb, "add")

    book, chapter, verse = fsb.resolve_verse_ref(args.ref)
    path = refs_path_for_book(args.data_dir, book)
    keys = {(book, chapter, verse)}
    verse_refs = model.load_refs_for_keys(path, keys)
    reference, kept = build_reference(args, fsb, verse_refs, replace=False)
    synced = 0
    if not args.dry_run:
        model.replace_refs(path, keys, kept)
        if args.sync:
            synced, _sync_items, _sync_skip = auto_sync_reference(
                args, fsb, reference, kept
            )
    label = fsb.label(reference.book, reference.chapter, reference.verse)
    data = {
        "ref": label,
        "reference": asdict(reference),
        "syncedSuggestions": synced,
        "dryRun": args.dry_run,
    }
    status_suffix = (
        f" ({reference.status})" if reference.status == "draft" else ""
    )
    prefix = "Torrkörning: " if args.dry_run else ""
    text = [
        f"{prefix}{label}: lade till {reference.src} -> "
        f"{reference_text(reference)}{status_suffix}"
    ]
    if args.dry_run:
        text.append("Torrkörning: inget skrevs och ingen synk kördes.")
    elif args.sync:
        text.append(f"Synkade {synced} suggested-förslag i hela bibeln.")
    else:
        text.append(sync_hint([args.ref]))
    return finish("add", args, data, text)


def parse_remove_items(
    args: argparse.Namespace, fsb: sources.FsbData
) -> list[dict[str, object]]:
    """Validate a whole ``remove --items`` batch before anything is written."""
    raw_items = read_batch_items(args.items)
    if not raw_items:
        raise ToolError("--items innehåller inga poster")

    book, chapter, base_verse, kind, allowed_verses = batch_ref_mode(
        fsb, args.ref
    )
    verse_mode = kind == "verse"
    chapter_verses = set(fsb.chapter_verses(book, chapter))
    chapter_label = fsb.chapter_label(book, chapter)
    parsed: list[dict[str, object]] = []

    for number, raw in enumerate(raw_items, start=1):
        where = f"post {number}"
        if not isinstance(raw, dict):
            raise ToolError(f"{where}: måste vara ett JSON-objekt")

        src = raw.get("src")
        if not isinstance(src, str) or not src.strip():
            raise ToolError(f"{where}: 'src' saknas eller är tomt")
        src = src.strip()

        verse_value = optional_item_int(raw, "verse", where)
        if verse_value is None:
            if not verse_mode:
                raise ToolError(
                    f"{where}: 'verse' krävs när --ref är ett kapitel eller "
                    "intervall"
                )
            assert base_verse is not None
            verse = base_verse
        else:
            verse = verse_value
            if verse_mode and verse != base_verse:
                raise ToolError(
                    f"{where}: anger vers {verse}, men --ref pekar på "
                    f"{fsb.label(book, chapter, base_verse)}"
                )
            if verse not in chapter_verses:
                raise ToolError(
                    f"{where}: {chapter_label} har ingen vers {verse}"
                )
            if verse not in allowed_verses:
                raise ToolError(
                    f"{where}: vers {verse} ligger utanför --ref {args.ref!r}"
                )

        source_by_id = sources.source_words_by_id(book, chapter, verse)
        if src not in source_by_id:
            raise ToolError(
                f"{where}: källords-id {src!r} finns inte i "
                f"{fsb.label(book, chapter, verse)}."
                + missing_source_hint(src, source_by_id)
            )

        offset = optional_item_int(raw, "offset", where)
        length = optional_item_int(raw, "length", where)
        text = raw.get("text", "")
        if text is None:
            text = ""
        if not isinstance(text, str):
            raise ToolError(f"{where}: 'text' måste vara en sträng")

        mode = "src"
        if offset is not None or length is not None or text:
            verse_text = fsb.verse_text(book, chapter, verse)
            try:
                offset, length, text, warnings = model.resolve_target(
                    verse_text, text=text, offset=offset, length=length
                )
            except ValueError as exc:
                raise ToolError(f"{where}: {exc}") from exc
            for warning in warnings:
                print(f"Varning: {where}: {warning}", file=sys.stderr)
            mode = "span"

        parsed.append(
            {
                "book": book,
                "chapter": chapter,
                "verse": verse,
                "src": src,
                "offset": offset,
                "length": length,
                "text": text,
                "mode": mode,
            }
        )
    return parsed


def remove_batch_items(
    args: argparse.Namespace,
    fsb: sources.FsbData,
    items: list[dict[str, object]],
) -> tuple[list[dict[str, object]], int]:
    """Remove a validated batch atomically and write once per testament."""
    grouped: dict[tuple[int, int, int], list[dict[str, object]]] = defaultdict(
        list
    )
    for item in items:
        key = (
            int(item["book"]),
            int(item["chapter"]),
            int(item["verse"]),
        )
        grouped[key].append(item)

    rows_by_key: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for ref in load_refs_for_keys(args.data_dir, set(grouped)):
        rows_by_key[(ref.book, ref.chapter, ref.verse)].append(ref)

    working: dict[tuple[int, int, int], list[Reference]] = {}
    summaries: list[dict[str, object]] = []
    total = 0
    for key in sorted(grouped):
        book, chapter, verse = key
        label = fsb.label(book, chapter, verse)
        rows = list(rows_by_key.get(key, []))
        removed_here = 0
        for item in grouped[key]:
            src = str(item["src"])
            if item["mode"] == "src":
                matches = [
                    ref for ref in rows if ref.src == src and ref.has_target
                ]
            else:
                matches = [
                    ref
                    for ref in rows
                    if ref.src == src
                    and ref.offset == item["offset"]
                    and ref.length == item["length"]
                    and ref.has_target
                ]
            if not matches:
                if not args.if_present:
                    raise ToolError(
                        f"{label}: hittade ingen target-referens att ta bort "
                        f"för {src}"
                    )
                if not any(ref.src == src for ref in rows):
                    rows.append(
                        model.empty_reference(book, chapter, verse, src)
                    )
                continue
            rows = [ref for ref in rows if ref not in matches]
            removed_here += len(matches)
            if not any(ref.src == src for ref in rows):
                rows.append(model.empty_reference(book, chapter, verse, src))
        working[key] = rows
        total += removed_here
        summaries.append(
            {"ref": label, "removed": removed_here, "srcs": len(grouped[key])}
        )

    changed = {
        key
        for key, rows in working.items()
        if [ref.to_row() for ref in rows]
        != [ref.to_row() for ref in rows_by_key.get(key, [])]
    }
    ot_path, nt_path = refs_paths(args.data_dir)
    for path, first_book, last_book in ((ot_path, 1, 39), (nt_path, 40, 66)):
        write_keys = {
            key for key in changed if first_book <= key[0] <= last_book
        }
        if not write_keys:
            continue
        subset: list[Reference] = []
        for key in sorted(write_keys):
            subset.extend(working[key])
        model.replace_refs(path, write_keys, subset)

    return summaries, total


def resolve_target_for_scope(
    args: argparse.Namespace,
    verse_text: str,
    allow_missing: bool,
) -> tuple[int, int, str] | None:
    """Resolve target args for one verse in a verse/chapter/range scope.

    In a multi-verse scope a textual target may simply not occur in every
    verse, so those verses are skipped. A single-verse scope keeps the strict
    behaviour: a missing target is an error.
    """
    if allow_missing:
        if args.text and args.offset is None:
            if not model.find_occurrences(verse_text, args.text):
                return None
        if args.offset is not None:
            length = args.length if args.length is not None else len(args.text or "")
            if args.text and verse_text[args.offset : args.offset + length] != args.text:
                return None
    return resolve_target_args(args, verse_text)


def cmd_remove(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()

    if args.items is not None:
        conflicts: list[str] = []
        if args.all:
            conflicts.append("--all")
        if args.src:
            conflicts.append("--src")
        if args.offset is not None:
            conflicts.append("--offset")
        if args.length is not None:
            conflicts.append("--length")
        if args.text:
            conflicts.append("--text")
        if conflicts:
            raise ToolError(
                "--items kan inte kombineras med "
                + ", ".join(conflicts)
                + "; spannet anges i varje post"
            )
        items = parse_remove_items(args, fsb)
        summaries, total = remove_batch_items(args, fsb, items)
        book, chapter, base_verse, kind, _allowed = batch_ref_mode(
            fsb, args.ref
        )
        if kind == "verse":
            ref_label = fsb.label(book, chapter, base_verse)
        elif kind == "chapter":
            ref_label = fsb.chapter_label(book, chapter)
        else:
            ref_label = args.ref
        data = {
            "ref": ref_label,
            "removed": total,
            "status": "empty",
            "verses": summaries,
            "items": [
                {
                    "src": item["src"],
                    "offset": item["offset"],
                    "length": item["length"],
                    "text": item["text"],
                }
                for item in items
            ],
        }
        text = [
            f"{summary['ref']}: tog bort {summary['removed']} target(s); "
            "tomma rader behölls."
            for summary in summaries
        ]
        return finish("remove", args, data, text)

    keys = set(resolve_ref_keys(fsb, args.ref))
    scope_refs = load_refs_for_keys(args.data_dir, keys)
    refs_by_verse: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for ref in scope_refs:
        refs_by_verse[(ref.book, ref.chapter, ref.verse)].append(ref)

    allow_missing = len(keys) > 1
    removed_refs: list[Reference] = []
    kept_refs: list[Reference] = []
    summaries: list[dict[str, object]] = []

    for key in sorted(keys):
        book, chapter, verse = key
        verse_text = fsb.verse_text(book, chapter, verse)
        verse_refs = refs_by_verse.get(key, [])
        source_words = sources.source_words_for_ref(book, chapter, verse)

        if args.all:
            removed_here = [ref for ref in verse_refs if ref.has_target]
            kept_here = [
                model.empty_reference(book, chapter, verse, word.id)
                for word in source_words
            ]
        else:
            matches: list[Reference] = []
            if args.src:
                if args.text or args.offset is not None:
                    resolved = resolve_target_for_scope(
                        args, verse_text, allow_missing
                    )
                    if resolved is not None:
                        offset, length, _text = resolved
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
                resolved = resolve_target_for_scope(
                    args, verse_text, allow_missing
                )
                if resolved is not None:
                    offset, length, _text = resolved
                    matches = [
                        ref
                        for ref in verse_refs
                        if ref.offset == offset and ref.length == length
                    ]
            else:
                raise ToolError("ange --src, --text/--offset eller --all")

            matches = [ref for ref in matches if ref.has_target]
            if matches:
                removed_here = matches
                kept_here = [ref for ref in verse_refs if ref not in matches]
                affected_srcs = {ref.src for ref in matches}
                for src in affected_srcs:
                    still_there = any(
                        ref.book == book
                        and ref.chapter == chapter
                        and ref.verse == verse
                        and ref.src == src
                        for ref in kept_here
                    )
                    if not still_there:
                        kept_here.append(
                            model.empty_reference(book, chapter, verse, src)
                        )
            else:
                removed_here = []
                kept_here = list(verse_refs)

        removed_refs.extend(removed_here)
        kept_refs.extend(kept_here)
        if removed_here:
            summaries.append(
                {
                    "ref": fsb.label(book, chapter, verse),
                    "removed": len(removed_here),
                }
            )

    if not args.all and not removed_refs:
        if not args.if_present:
            raise ToolError("hittade ingen target-referens att ta bort")
        if not allow_missing and args.src and not any(
            ref.src == args.src for ref in kept_refs
        ):
            book, chapter, verse = next(iter(keys))
            kept_refs.append(
                model.empty_reference(book, chapter, verse, args.src)
            )

    def row_signature(row: dict[str, object]) -> tuple[str, ...]:
        return tuple(
            "" if row.get(column) is None else str(row.get(column))
            for column in model.COLUMNS
        )

    if sorted(row_signature(ref.to_row()) for ref in kept_refs) != sorted(
        row_signature(ref.to_row()) for ref in scope_refs
    ):
        ot_path, nt_path = refs_paths(args.data_dir)
        ot_keys = {key for key in keys if key[0] <= 39}
        nt_keys = {key for key in keys if key[0] >= 40}
        if ot_keys:
            model.replace_refs(
                ot_path,
                ot_keys,
                [ref for ref in kept_refs if ref.book <= 39],
            )
        if nt_keys:
            model.replace_refs(
                nt_path,
                nt_keys,
                [ref for ref in kept_refs if ref.book >= 40],
            )

    if len(keys) == 1:
        label = fsb.label(*next(iter(keys)))
        data = {"ref": label, "removed": len(removed_refs), "status": "empty"}
        text = [
            f"{label}: tog bort {len(removed_refs)} target(s); "
            "tomma rader behölls."
        ]
    else:
        label = scope_ref_label(fsb, [args.ref], keys)
        data = {
            "ref": label,
            "removed": len(removed_refs),
            "status": "empty",
            "verses": summaries,
        }
        text = [
            f"{summary['ref']}: tog bort {summary['removed']} target(s); "
            "tomma rader behölls."
            for summary in summaries
        ] or [f"{label}: tog bort 0 target(s); tomma rader behölls."]
    return finish("remove", args, data, text)


def validate_refs_per_verse(
    refs: Sequence[Reference],
    fsb: sources.FsbData,
    strict: bool = False,
) -> model.ValidationResult:
    """Validate verse by verse so the warning cap applies per verse.

    ``model.validate_refs`` limits the "svenskt ord utan referens" warnings to
    five per call. Calling it for the whole Bible therefore hid warnings in
    later verses. One call per verse keeps up to five warnings per verse and
    lets the CLI report the true total.
    """
    grouped: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for ref in refs:
        grouped[(ref.book, ref.chapter, ref.verse)].append(ref)
    if not grouped:
        return model.validate_refs(
            [], fsb, sources.source_words_for_ref, strict=strict
        )

    merged = model.ValidationResult()
    totals: Counter[str] = Counter()
    for key in sorted(grouped):
        result = model.validate_refs(
            grouped[key],
            fsb,
            sources.source_words_for_ref,
            strict=strict,
        )
        merged.issues.extend(result.issues)
        for name, value in result.stats.items():
            totals[name] += value
    totals["errors"] = len(merged.errors)
    totals["warnings"] = len(merged.warnings)
    merged.stats = dict(totals)
    return merged


def print_validate_text(result: model.ValidationResult) -> None:
    for issue in result.errors:
        print(f"FEL: {issue.ref}: {issue.message}")

    warnings_by_ref: dict[str, list[model.Issue]] = defaultdict(list)
    for issue in result.warnings:
        warnings_by_ref[issue.ref].append(issue)
    for ref, issues in warnings_by_ref.items():
        for issue in issues[:5]:
            print(f"VARNING: {ref}: {issue.message}")
        hidden = len(issues) - 5
        if hidden > 0:
            print(
                f"  ... ({hidden} fler varningar i versen döljs; "
                "se --format json)"
            )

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

    result = validate_refs_per_verse(refs, fsb, strict=args.strict)
    data = {
        "valid": result.ok,
        "stats": result.stats,
        "warningTotal": result.stats.get(
            "warnings", len(result.warnings)
        ),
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
        print_validate_text(result)
    return 0 if result.ok else 1


def cmd_stats(args: argparse.Namespace) -> int:
    fsb = sources.load_fsb()
    refs = load_refs_for_specs(args.data_dir, args.ref, fsb)
    result = validate_refs_per_verse(refs, fsb)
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


def add_common(
    parser: argparse.ArgumentParser,
    formats: tuple[str, ...] = ("text", "json"),
) -> None:
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help=f"datakatalog (standard: {DEFAULT_DATA_DIR})",
    )
    parser.add_argument(
        "--format",
        choices=formats,
        default="text",
        help="utdataformat",
    )
    parser.add_argument(
        "--pretty", action="store_true", help="indentera JSON-utdata"
    )


def add_target_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--ref",
        required=True,
        help="vers, intervall eller kapitel, t.ex. 'Matt 1:1', "
        "'Matt 1:9-12' eller 'Matt 1'",
    )
    parser.add_argument(
        "--src",
        help="källords-id, t.ex. G:40:1:1:1 (krävs utan --items)",
    )
    parser.add_argument(
        "--offset",
        type=int,
        help="startoffset i versen (0-baserat)",
    )
    parser.add_argument(
        "--length",
        type=int,
        help="spannets längd i kodpunkter",
    )
    parser.add_argument(
        "--text",
        default="",
        help="exakt svensk text; kan vara flera ord",
    )
    parser.add_argument(
        "--occurrence",
        type=int,
        help="vilken förekomst av --text (1-baserad) när texten finns flera gånger",
    )
    parser.add_argument(
        "--status",
        choices=("draft", "reviewed"),
        default="draft",
        help="status för skrivna rader (standard: draft)",
    )
    parser.add_argument(
        "--items",
        help=(
            "JSON-array med poster {verse, src, offset, length, text, status, "
            "add} eller en plan från view --format plan; värdet kan vara en "
            "sökväg, '-' för stdin eller inline JSON. Sätt \"add\": true för "
            "ett extra spann när samma src redan finns i versen"
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validera och rapportera utan att skriva eller synka",
    )
    parser.add_argument(
        "--sync",
        action="store_true",
        help="synka mönstret till hela bibeln efter skrivningen",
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
    init_parser.add_argument(
        "--testament",
        choices=("nt", "ot"),
        help="begränsa till Nya eller Gamla testamentet",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="skriv om befintliga rader",
    )
    init_parser.set_defaults(func=cmd_init)

    sources_parser = subparsers.add_parser(
        "sources", help="visa källord för en vers"
    )
    add_common(sources_parser)
    sources_parser.add_argument("--ref", required=True, help="t.ex. 'Matt 1:1'")
    sources_parser.set_defaults(func=cmd_sources)

    view_parser = subparsers.add_parser(
        "view",
        help="visa en vers ur svensk och grekisk synvinkel med förslag",
    )
    add_common(view_parser, formats=("text", "json", "plan"))
    view_parser.add_argument(
        "--ref",
        action="append",
        required=True,
        help=(
            "vers, intervall eller kapitel, t.ex. 'Matt 1:1', 'Matt 1:9-12' "
            "eller 'Matt 1'; kan upprepas"
        ),
    )
    view_parser.add_argument(
        "--full",
        action="store_true",
        help="visa den detaljerade vyn per vers även för flera verser",
    )
    view_parser.add_argument(
        "--compact",
        action="store_true",
        help="kort textutskrift: en sammanfattningsrad per vers",
    )
    view_parser.set_defaults(func=cmd_view)

    accept_parser = subparsers.add_parser(
        "accept",
        help="acceptera suggested-rader i en eller flera verser/kapitel",
    )
    add_common(accept_parser)
    accept_parser.add_argument(
        "--ref",
        action="append",
        required=True,
        help=(
            "vers, intervall eller kapitel, t.ex. 'Matt 1:5', 'Matt 1:5-9' "
            "eller 'Matt 1'; kan upprepas"
        ),
    )
    accept_parser.add_argument(
        "--only",
        action="append",
        metavar="SRC[,SRC...]",
        help=(
            "acceptera bara dessa källords-id; kan upprepas. Ett okänt src "
            "som inte finns bland förslagen ger fel"
        ),
    )
    accept_parser.add_argument(
        "--status",
        choices=("draft", "reviewed"),
        default="draft",
        help="status för accepterade rader (default: draft)",
    )
    accept_parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "visa exakt vad som skulle accepteras utan att skriva eller "
            "synka"
        ),
    )
    accept_parser.add_argument(
        "--sync",
        action="store_true",
        help="synka de accepterade mönstren till hela bibeln",
    )
    accept_parser.set_defaults(func=cmd_accept)

    index_parser = subparsers.add_parser(
        "index", help="bygg mappningsindex (ordlista) från ifyllda rader"
    )
    add_common(index_parser)
    index_parser.add_argument(
        "--out",
        type=Path,
        help="utdatafil (default: <data-dir>/mapping-index.tsv)",
    )
    index_parser.set_defaults(func=cmd_index)

    sync_parser = subparsers.add_parser(
        "sync",
        help="synka bekräftade mönster som suggested-förslag",
    )
    add_common(sync_parser)
    sync_parser.add_argument(
        "--ref",
        action="append",
        help=(
            "vers, intervall eller kapitel, t.ex. 'Matt 1:5', 'Matt 1:5-9' "
            "eller 'Matt 1'; kan upprepas"
        ),
    )
    sync_parser.add_argument(
        "--testament",
        choices=("nt", "ot"),
        help="begränsa till Nya eller Gamla testamentet",
    )
    sync_parser.add_argument(
        "--all",
        action="store_true",
        help="synka hela bibeln (krävs om varken --ref eller --testament anges)",
    )
    sync_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="beräkna och rapportera utan att skriva",
    )
    sync_parser.add_argument(
        "--reset-suggested",
        action="store_true",
        help=(
            "rensa alla suggested-rader i området och synka sedan om från "
            "kvarvarande draft/reviewed-rader"
        ),
    )
    sync_parser.set_defaults(func=cmd_sync)

    link_parser = subparsers.add_parser(
        "link", help="skriv eller ersätt en referens"
    )
    add_common(link_parser)
    add_target_arguments(link_parser)
    link_parser.set_defaults(func=cmd_link)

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
    remove_parser.add_argument(
        "--ref",
        required=True,
        help="vers eller kapitel, t.ex. 'Matt 1:1' eller 'Matt 1'",
    )
    remove_parser.add_argument("--src", default="")
    remove_parser.add_argument("--offset", type=int)
    remove_parser.add_argument("--length", type=int)
    remove_parser.add_argument("--text", default="")
    remove_parser.add_argument(
        "--all",
        action="store_true",
        help="nollställ alla target-spann i versen",
    )
    remove_parser.add_argument(
        "--items",
        help=(
            "JSON-array med poster {verse, src, offset, length, text}; "
            "värdet kan vara en sökväg, '-' för stdin eller inline JSON"
        ),
    )
    remove_parser.add_argument(
        "--if-present",
        action="store_true",
        help=(
            "om ingen target-referens matchar: gör inget och behåll en tom "
            "rad i stället för att felanropa"
        ),
    )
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
