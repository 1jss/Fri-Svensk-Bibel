#!/usr/bin/env python3
"""Vocabulary statistics for the FSB translation.

The tool counts unique words, frequency percentiles and text coverage in the
canonical FSB text and compares the result with a baseline read from git, so
the comparison never depends on a hand-maintained copy of the text. The New
Testament baseline is recorded in ``data/translation/baseline.json`` and the
Old Testament baseline in ``data/translation/baseline-ot.json``. With
``--scope ot`` the OT baseline is used.

Machine interface (default): JSON on stdout. Human interface:
``--format text``.

Examples:
    python3 scripts/wordstats.py report
    python3 scripts/wordstats.py report --scope nt --format text
    python3 scripts/wordstats.py chapters --format text
    python3 scripts/wordstats.py chapters --book "Matteus" --all --format text
    python3 scripts/wordstats.py chapters --book "Esra" --scope ot --all --changed-only --format text
    python3 scripts/wordstats.py chapter "Matt 5" --format text
    python3 scripts/wordstats.py chapter "Matt 5" --changes-only --format text
    python3 scripts/wordstats.py chapter "Esra 1" --sort delta --all-words --format text
    python3 scripts/wordstats.py chapter "Esra 1" --max-frequency 5 --format text
    python3 scripts/wordstats.py watch --format text
    python3 scripts/wordstats.py compare --limit 30 --format text
    python3 scripts/wordstats.py compare --scope nt --min-delta 5 --format text
    python3 scripts/wordstats.py compare --baseline-rev HEAD~1 --format text
    python3 scripts/wordstats.py report --baseline-file /tmp/FSB.xml --format text
    python3 scripts/wordstats.py chapter "Matt 5" --format json --pretty

``chapter --changes-only`` visar alla ändrade ord som standard. Utan
``--changes-only`` visas högst 40 ord. Ett uttryckligt ``--limit`` gäller i
båda fallen (``--limit 0`` betyder alla).

JSON-schema för ``chapter`` (övriga kommandon har motsvarande fält):
    data.book                  objekt: number, swedish_name
    data.chapter               int
    data.scope, data.scope_label
    data.baseline              revision, path, label, commit_date, description
    data.chapter_profile       tokens, unique_words, hapax (aktuellt kapitel)
    data.baseline_chapter_profile  samma fält för baslinjens kapitel
    data.corpus                tokens, unique_words för hela scopet
    data.summary.shown         antal ord i data.words
    data.summary.matching      antal ord som matchar filtren före --limit
    data.summary.new_words     antal nya ord bland de ord som filtren
                               släpper igenom
    data.summary.removed_words antal borttagna ord bland de ord som filtren
                               släpper igenom
    data.summary.filters       content_only, changes_only, max_frequency,
                               sort, limit (0 = alla)
    data.words                 lista: word, chapter_count, corpus_count,
                               corpus_rank, percentile, baseline_chapter_count,
                               baseline_corpus_count, delta, status, stopword
    data.removed               lista: word, baseline_chapter_count,
                               baseline_corpus_count, current_corpus_count
    data.removed_truncated     true om data.removed kapats av --limit

The tool only reports. It never changes the biblical text.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from biblelib import (
    FSB_PATH,
    ROOT,
    STATUS_LABELS,
    chapter_state,
    is_old_testament,
    load_dataset,
    load_notes,
    load_status,
    resolve_book,
    split_reference,
    testament_chapters,
)
from cli import JsonArgumentParser, add_output_options, emit_failure, print_json, success

BASELINE_CONFIG_PATH = ROOT / "data" / "translation" / "baseline.json"
BASELINE_OT_CONFIG_PATH = ROOT / "data" / "translation" / "baseline-ot.json"
DEFAULT_BASELINE_PATH = "data/bibles/FSB.xml"
# Letters plus internal hyphens. A trailing hyphen (as in ``mat- och
# dryckoffer``) is not followed by a letter and is therefore not part of the
# match, while ``Bet-Lehem`` is matched as a single word.
WORD_RE = re.compile(r"[a-zåäöáéíóúü]+(?:-[a-zåäöáéíóúü]+)*")
COVERAGE_PERCENTAGES = (10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 99, 99.9)
FREQUENCY_PERCENTAGES = (10, 25, 50, 75, 90, 95, 99)
FREQUENCY_BUCKETS = (
    ("1 gång", 1, 1),
    ("2–5 gånger", 2, 5),
    ("6–10 gånger", 6, 10),
    ("11–50 gånger", 11, 50),
    ("51–100 gånger", 51, 100),
    ("101–500 gånger", 101, 500),
    ("501–1 000 gånger", 501, 1000),
    ("1 000+ gånger", 1001, None),
)
LENGTH_BUCKETS = (
    ("2–3 bokstäver", 2, 3),
    ("4–6 bokstäver", 4, 6),
    ("7–9 bokstäver", 7, 9),
    ("10–12 bokstäver", 10, 12),
    ("13+ bokstäver", 13, None),
)

# Modern function words. Archaic function words such as ``icke``, ``ty``,
# ``såsom``, ``eder`` and ``samt`` are deliberately left out so that they stay
# visible in the rare-word lists.
STOPWORDS = frozenset(
    """
    all alla allt alltid aldrig annan annat andra att av
    bara bland blev bli blivit båda
    de dem den denna denne detta dessa dess dig din dina ditt dock du där då
    efter egen eget egna eller en enligt er era ert ett
    fast fick fler flera flest fram från får för
    genom ger gav gett gjorde gick gått gör göra
    hade haft han hans har hela helt henne hennes hon honom hos hur här
    i ibland igen ingen inget inga in innan inte
    jag ju
    kan kanske kom kommit kring kunde
    lika liksom längs
    man med medan mellan men mer mest mig min mina mindre minst mitt mot mycket måste många
    ned ner ni nu någon något några
    och om oss också
    på
    redan runt
    sa sagt samma sedan sett sig sin sina sitt själv ska skulle som stor stora så
    tagit tar till tillbaka tog trots
    under upp ur ut
    vad var vara varit varje vem vi vid ville vill
    vår våra vårt
    är
    åt
    över
    """.split()
)

# Words that the language guide explicitly asks the translator to avoid. The
# list is a reading aid, not an automatic replacement table.
GUIDE_WATCHLIST = {
    "sade": "sa",
    "ty": "för",
    "såsom": "som",
    "icke": "inte",
    "samt": "och",
}
# Pronoun forms such as ``eder``, ``edra`` and ``edert`` are deliberately not
# counted here: ``eder`` is also a regular noun (plural of ``ed``, "oath"), so
# a bare word count would produce false positives. Check those forms in context.


@dataclass
class Corpus:
    label: str
    source: str
    counts: Counter[str]
    chapters: dict[tuple[int, int], Counter[str]]
    books: dict[int, str]

    @property
    def tokens(self) -> int:
        return sum(self.counts.values())

    @property
    def unique(self) -> int:
        return len(self.counts)


def format_int(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def format_percent(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def tokenize(text: str) -> list[str]:
    """Return lower-case Swedish words with internal hyphens normalised away.

    Tags are already removed by the XML parser. Punctuation is stripped and
    one-letter words are ignored, as in ``archive/legacy-analysis``.

    Hyphens inside a word are removed so that ``Bet-Lehem`` and ``Betlehem``
    count as the same word; the FSB alternates between the two spellings. A
    hyphen at the end of a word (``mat- och dryckoffer``) is not followed by a
    letter, so the token becomes ``mat`` exactly as before. A leading hyphen is
    skipped because a token must start with a letter, which keeps empty or
    punctuation-only tokens out of the result.
    """
    words = []
    for match in WORD_RE.findall(text.lower()):
        word = match.replace("-", "") if "-" in match else match
        if len(word) > 1:
            words.append(word)
    return words


def parse_fsb_text(text: str, label: str, source: str) -> Corpus:
    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"kunde inte läsa XML från {source}: {exc}") from exc

    counts: Counter[str] = Counter()
    chapters: dict[tuple[int, int], Counter[str]] = {}
    books: dict[int, str] = {}

    for book_element in root.findall("BIBLEBOOK"):
        try:
            book_number = int(book_element.get("bnumber", "0"))
            chapter_element_list = book_element.findall("CHAPTER")
        except (TypeError, ValueError):
            continue
        books[book_number] = (
            book_element.get("bsname") or book_element.get("bname") or str(book_number)
        )
        for chapter_element in chapter_element_list:
            try:
                chapter_number = int(chapter_element.get("cnumber", "0"))
            except (TypeError, ValueError):
                continue
            chapter_counts: Counter[str] = Counter()
            for verse_element in chapter_element.findall("VERS"):
                chapter_counts.update(tokenize("".join(verse_element.itertext())))
            chapters[(book_number, chapter_number)] = chapter_counts
            counts.update(chapter_counts)

    return Corpus(label=label, source=source, counts=counts, chapters=chapters, books=books)


def parse_fsb_file(path: Path, label: str | None = None) -> Corpus:
    text = path.read_text(encoding="utf-8-sig")
    return parse_fsb_text(text, label or str(path), str(path))


def load_baseline_config(path: Path = BASELINE_CONFIG_PATH) -> dict:
    if not path.exists():
        raise ValueError(f"baslinjekonfigurationen {path} finns inte")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"kunde inte läsa {path}: {exc}") from exc
    if not isinstance(data, dict) or not data.get("revision"):
        raise ValueError(f"{path} saknar fältet revision")
    return data


def git_show(revision: str, path: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"{revision}:{path}"],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(
            f"kunde inte läsa {path} från git-revisionen {revision}: {detail}"
        )
    return result.stdout.decode("utf-8-sig")


def load_corpora(args: argparse.Namespace) -> tuple[Corpus, Corpus, dict]:
    current = parse_fsb_file(FSB_PATH, "aktuell FSB")

    if getattr(args, "baseline_file", None):
        path = Path(args.baseline_file)
        baseline = parse_fsb_file(path)
        metadata = {
            "revision": None,
            "path": str(path),
            "label": f"fil: {path.name}",
            "commit_date": None,
            "description": "Extern baslinjefil.",
        }
        return current, baseline, metadata

    config_path = (
        BASELINE_OT_CONFIG_PATH
        if getattr(args, "scope", None) == "ot"
        else BASELINE_CONFIG_PATH
    )
    config = load_baseline_config(config_path)
    revision = getattr(args, "baseline_rev", None) or config["revision"]
    path = config.get("path", DEFAULT_BASELINE_PATH)
    text = git_show(revision, path)
    baseline = parse_fsb_text(
        text,
        config.get("label", f"baslinje {revision}"),
        f"{revision}:{path}",
    )
    metadata = {
        "revision": revision,
        "path": path,
        "label": config.get("label", f"baslinje {revision}"),
        "commit_date": config.get("commit_date"),
        "description": config.get("description", ""),
    }
    return current, baseline, metadata


def in_scope(book_number: int, scope: str) -> bool:
    if scope == "all":
        return True
    if scope == "ot":
        return is_old_testament(book_number)
    return not is_old_testament(book_number)


def scoped_counts(corpus: Corpus, scope: str) -> Counter[str]:
    if scope == "all":
        return corpus.counts
    counts: Counter[str] = Counter()
    for (book_number, _chapter), chapter_counts in corpus.chapters.items():
        if in_scope(book_number, scope):
            counts.update(chapter_counts)
    return counts


def scope_label(scope: str) -> str:
    return {
        "all": "hela bibeln",
        "nt": "Nya testamentet",
        "ot": "Gamla testamentet",
    }[scope]


def rank_and_percentile_maps(counts: Counter[str]) -> tuple[dict[int, int], dict[int, float]]:
    """Return dense frequency rank and percentile for every frequency value.

    ``rank`` is 1 for the most common frequency. Ties share the same rank.
    ``percentile`` is the share of unique words with the same or a lower
    frequency. A rare word therefore has a low percentile.
    """
    frequencies = Counter(counts.values())
    total = len(counts)
    ranks: dict[int, int] = {}
    percentiles: dict[int, float] = {}

    running = 1
    for frequency in sorted(frequencies, reverse=True):
        ranks[frequency] = running
        running += frequencies[frequency]

    cumulative = 0
    for frequency in sorted(frequencies):
        cumulative += frequencies[frequency]
        percentiles[frequency] = 100.0 * cumulative / total if total else 0.0
    return ranks, percentiles


def nearest_percentile(sorted_values: list[int], percentage: float) -> int:
    if not sorted_values:
        return 0
    index = math.ceil(percentage / 100 * len(sorted_values)) - 1
    index = min(max(index, 0), len(sorted_values) - 1)
    return sorted_values[index]


def build_profile(counts: Counter[str]) -> dict:
    tokens = sum(counts.values())
    unique = len(counts)
    frequencies = sorted(counts.values(), reverse=True)
    hapax = sum(1 for count in frequencies if count == 1)
    rare = sum(1 for count in frequencies if 2 <= count <= 5)

    coverage = []
    for percentage in COVERAGE_PERCENTAGES:
        target = tokens * percentage / 100
        cumulative = 0
        words_needed = 0
        for count in frequencies:
            cumulative += count
            words_needed += 1
            if cumulative >= target:
                break
        coverage.append({"percent": percentage, "words": words_needed})

    frequency_percentiles = {
        f"p{percentage}": nearest_percentile(sorted(frequencies), percentage)
        for percentage in FREQUENCY_PERCENTAGES
    }

    frequency_buckets = []
    for label, minimum, maximum in FREQUENCY_BUCKETS:
        selected = [
            count
            for count in frequencies
            if count >= minimum and (maximum is None or count <= maximum)
        ]
        frequency_buckets.append(
            {
                "label": label,
                "min": minimum,
                "max": maximum,
                "words": len(selected),
                "tokens": sum(selected),
            }
        )

    length_buckets = []
    for label, minimum, maximum in LENGTH_BUCKETS:
        selected = [
            count
            for word, count in counts.items()
            if len(word) >= minimum and (maximum is None or len(word) <= maximum)
        ]
        length_buckets.append(
            {
                "label": label,
                "min": minimum,
                "max": maximum,
                "words": len(selected),
                "tokens": sum(selected),
            }
        )

    top_words = [
        {"word": word, "count": count}
        for word, count in counts.most_common(10)
    ]

    return {
        "tokens": tokens,
        "unique_words": unique,
        "average_occurrences": round(tokens / unique, 2) if unique else 0,
        "hapax": hapax,
        "hapax_share": round(100 * hapax / unique, 2) if unique else 0,
        "rare_2_5": rare,
        "rare_2_5_share": round(100 * rare / unique, 2) if unique else 0,
        "top_words": top_words,
        "coverage": coverage,
        "frequency_percentiles": frequency_percentiles,
        "frequency_buckets": frequency_buckets,
        "length_buckets": length_buckets,
    }


def word_change(current_count: int, baseline_count: int) -> str:
    if baseline_count == 0 and current_count > 0:
        return "ny"
    if current_count == 0 and baseline_count > 0:
        return "borttagen"
    if current_count != baseline_count:
        return "ändrad"
    return "oförändrad"


def build_delta(
    current: Counter[str],
    baseline: Counter[str],
    limit: int = 20,
    min_delta: int = 1,
) -> dict:
    current_words = set(current)
    baseline_words = set(baseline)
    new_words = current_words - baseline_words
    removed_words = baseline_words - current_words
    common = current_words & baseline_words

    new_items = [
        {"word": word, "current_count": current[word], "baseline_count": 0}
        for word in new_words
    ]
    new_items.sort(key=lambda item: (-item["current_count"], item["word"]))

    removed_items = [
        {"word": word, "current_count": 0, "baseline_count": baseline[word]}
        for word in removed_words
    ]
    removed_items.sort(key=lambda item: (-item["baseline_count"], item["word"]))

    changed_items = []
    for word in common:
        delta = current[word] - baseline[word]
        if abs(delta) >= min_delta:
            changed_items.append(
                {
                    "word": word,
                    "current_count": current[word],
                    "baseline_count": baseline[word],
                    "delta": delta,
                }
            )
    increased = sorted(
        (item for item in changed_items if item["delta"] > 0),
        key=lambda item: (-item["delta"], item["word"]),
    )
    decreased = sorted(
        (item for item in changed_items if item["delta"] < 0),
        key=lambda item: (item["delta"], item["word"]),
    )

    def section(items: list[dict], sort_key) -> dict:
        ordered = sorted(items, key=sort_key)
        return {
            "total": len(ordered),
            "tokens": sum(
                item["current_count"] if item["current_count"] else item["baseline_count"]
                for item in ordered
            ),
            "items": ordered[:limit] if limit else ordered,
            "truncated": bool(limit) and len(ordered) > limit,
        }

    return {
        "new": section(new_items, lambda item: (-item["current_count"], item["word"])),
        "removed": section(
            removed_items, lambda item: (-item["baseline_count"], item["word"])
        ),
        "increased": section(increased, lambda item: (-item["delta"], item["word"])),
        "decreased": section(decreased, lambda item: (item["delta"], item["word"])),
        "summary": {
            "new_words": len(new_words),
            "new_word_tokens": sum(current[word] for word in new_words),
            "removed_words": len(removed_words),
            "removed_word_tokens": sum(baseline[word] for word in removed_words),
            "changed_words": len(changed_items),
        },
    }


def build_report(current: Corpus, baseline: Corpus, scope: str, metadata: dict) -> dict:
    current_counts = scoped_counts(current, scope)
    baseline_counts = scoped_counts(baseline, scope)
    current_profile = build_profile(current_counts)
    baseline_profile = build_profile(baseline_counts)
    delta = build_delta(current_counts, baseline_counts, limit=10)
    return {
        "scope": scope,
        "scope_label": scope_label(scope),
        "baseline": metadata,
        "current": current_profile,
        "baseline_profile": baseline_profile,
        "delta": delta["summary"],
        "top_new": delta["new"]["items"],
        "top_removed": delta["removed"]["items"],
        "top_increased": delta["increased"]["items"],
        "top_decreased": delta["decreased"]["items"],
    }


def build_compare(
    current: Corpus,
    baseline: Corpus,
    scope: str,
    metadata: dict,
    limit: int,
    min_delta: int,
) -> dict:
    current_counts = scoped_counts(current, scope)
    baseline_counts = scoped_counts(baseline, scope)
    delta = build_delta(current_counts, baseline_counts, limit=limit, min_delta=min_delta)
    return {
        "scope": scope,
        "scope_label": scope_label(scope),
        "baseline": metadata,
        "current": {
            "tokens": sum(current_counts.values()),
            "unique_words": len(current_counts),
        },
        "baseline_profile": {
            "tokens": sum(baseline_counts.values()),
            "unique_words": len(baseline_counts),
        },
        "summary": delta["summary"],
        "new_words": delta["new"],
        "removed_words": delta["removed"],
        "increased_words": delta["increased"],
        "decreased_words": delta["decreased"],
    }


def build_chapter(
    current: Corpus,
    baseline: Corpus,
    book,
    chapter: int,
    scope: str,
    metadata: dict,
    limit: int,
    include_all_words: bool,
    changes_only: bool,
    sort_mode: str,
    max_frequency: int | None,
) -> dict:
    current_chapter = current.chapters.get((book.number, chapter), Counter())
    baseline_chapter = baseline.chapters.get((book.number, chapter), Counter())
    current_counts = scoped_counts(current, scope)
    baseline_counts = scoped_counts(baseline, scope)
    ranks, percentiles = rank_and_percentile_maps(current_counts)

    items = []
    for word, count in current_chapter.items():
        if not include_all_words and word in STOPWORDS:
            continue
        corpus_count = current_counts.get(word, 0)
        if max_frequency is not None and corpus_count > max_frequency:
            continue
        baseline_chapter_count = baseline_chapter.get(word, 0)
        if changes_only and count == baseline_chapter_count:
            continue
        items.append(
            {
                "word": word,
                "chapter_count": count,
                "corpus_count": corpus_count,
                "corpus_rank": ranks.get(corpus_count),
                "percentile": round(percentiles.get(corpus_count, 0.0), 1),
                "baseline_chapter_count": baseline_chapter_count,
                "baseline_corpus_count": baseline_counts.get(word, 0),
                "delta": count - baseline_chapter_count,
                "status": word_change(count, baseline_chapter_count),
                "stopword": word in STOPWORDS,
            }
        )

    sorters = {
        "rare": lambda item: (item["corpus_count"], -item["chapter_count"], item["word"]),
        "frequent": lambda item: (-item["corpus_count"], -item["chapter_count"], item["word"]),
        "chapter": lambda item: (-item["chapter_count"], item["corpus_count"], item["word"]),
        "word": lambda item: item["word"],
        "delta": lambda item: (-abs(item["delta"]), item["word"]),
    }
    items.sort(key=sorters[sort_mode])
    total_before_limit = len(items)
    selected_items = items[:limit] if limit else items

    removed = []
    for word, count in baseline_chapter.items():
        if word in current_chapter:
            continue
        if not include_all_words and word in STOPWORDS:
            continue
        baseline_corpus_count = baseline_counts.get(word, 0)
        if max_frequency is not None and baseline_corpus_count > max_frequency:
            continue
        removed.append(
            {
                "word": word,
                "baseline_chapter_count": count,
                "baseline_corpus_count": baseline_corpus_count,
                "current_corpus_count": current_counts.get(word, 0),
            }
        )
    removed.sort(key=lambda item: (-item["baseline_chapter_count"], item["word"]))
    removed_total = len(removed)
    removed = removed[:limit] if limit else removed

    new_in_chapter = [
        item for item in items if item["baseline_chapter_count"] == 0
    ]

    def chapter_profile(counter: Counter[str]) -> dict:
        tokens = sum(counter.values())
        unique = len(counter)
        hapax = sum(1 for count in counter.values() if count == 1)
        return {"tokens": tokens, "unique_words": unique, "hapax": hapax}

    return {
        "book": {"number": book.number, "swedish_name": book.swedish_name},
        "chapter": chapter,
        "scope": scope,
        "scope_label": scope_label(scope),
        "baseline": metadata,
        "chapter_profile": chapter_profile(current_chapter),
        "baseline_chapter_profile": chapter_profile(baseline_chapter),
        "corpus": {
            "tokens": sum(current_counts.values()),
            "unique_words": len(current_counts),
        },
        "summary": {
            "shown": len(selected_items),
            "matching": total_before_limit,
            "new_words": len(new_in_chapter),
            "removed_words": removed_total,
            "filters": {
                "content_only": not include_all_words,
                "changes_only": changes_only,
                "max_frequency": max_frequency,
                "sort": sort_mode,
                "limit": limit,
            },
        },
        "words": selected_items,
        "removed": removed,
        "removed_truncated": len(removed) < removed_total,
    }


def format_book_reference(book_name: str, chapter: int) -> str:
    return f"{book_name} {chapter}"


def render_report(data: dict) -> str:
    current = data["current"]
    baseline = data["baseline_profile"]
    delta = data["delta"]
    meta = data["baseline"]
    lines = [
        f"Ordstatistik – {data['scope_label']}",
        "",
        f"  Aktuell FSB: {format_int(current['tokens'])} ord, "
        f"{format_int(current['unique_words'])} unika ord.",
        f"  Baslinje: {meta.get('label', 'okänd')} "
        f"({meta.get('revision') or meta.get('path', '')}"
        f"{', ' + meta['commit_date'] if meta.get('commit_date') else ''}).",
        f"  Förändring: {format_int(delta['new_words'])} nya unika ord, "
        f"{format_int(delta['removed_words'])} borttagna unika ord.",
        "",
        "Unika ord och ovanlighet",
        f"  Hapax (1 gång): {format_int(current['hapax'])} "
        f"({format_percent(current['hapax_share'])} % av unika orden)",
        f"  Ord 2–5 gånger: {format_int(current['rare_2_5'])} "
        f"({format_percent(current['rare_2_5_share'])} %)",
        f"  Genomsnitt: {str(current['average_occurrences']).replace('.', ',')} "
        "förekomster per unikt ord.",
        f"  Vanligaste ordet: {current['top_words'][0]['word']} "
        f"({format_int(current['top_words'][0]['count'])} gånger)"
        if current["top_words"]
        else "  Inga ord.",
        "",
        "Täckning (hur många av de vanligaste orden som behövs)",
    ]
    for row in current["coverage"]:
        lines.append(
            f"  {format_percent(float(row['percent']))} % av orden: "
            f"{format_int(row['words'])} vanligaste ord"
        )

    lines.append("")
    lines.append("Frekvenspercentiler (förekomster per unikt ord)")
    lines.append(
        "  p50 är medianordet. Ett högt p-värde betyder att orden i den delen"
    )
    lines.append("  av ordförrådet är vanliga.")
    lines.append(
        "  "
        + ", ".join(
            f"{key}: {format_int(value)}"
            for key, value in current["frequency_percentiles"].items()
        )
    )

    lines.append("")
    lines.append("Frekvensfördelning")
    for row in current["frequency_buckets"]:
        lines.append(
            f"  {row['label']}: {format_int(row['words'])} ord "
            f"({format_int(row['tokens'])} förekomster)"
        )

    lines.append("")
    lines.append("Ordlängd")
    for row in current["length_buckets"]:
        lines.append(
            f"  {row['label']}: {format_int(row['words'])} ord "
            f"({format_int(row['tokens'])} förekomster)"
        )

    lines.append("")
    lines.append("Jämförelse mot baslinjen")
    lines.append(
        f"  Unika ord: {format_int(baseline['unique_words'])} → "
        f"{format_int(current['unique_words'])} "
        f"({current['unique_words'] - baseline['unique_words']:+d})"
    )
    lines.append(
        f"  Hapax: {format_int(baseline['hapax'])} → "
        f"{format_int(current['hapax'])} "
        f"({current['hapax'] - baseline['hapax']:+d})"
    )
    lines.append(
        f"  Nya ord: {format_int(delta['new_words'])} "
        f"({format_int(delta['new_word_tokens'])} förekomster)"
    )
    lines.append(
        f"  Borttagna ord: {format_int(delta['removed_words'])} "
        f"({format_int(delta['removed_word_tokens'])} förekomster)"
    )

    if data["top_new"]:
        lines.append("")
        lines.append("Nya ord i urval")
        for item in data["top_new"][:10]:
            lines.append(f"  {item['word']} ({format_int(item['current_count'])})")
    if data["top_removed"]:
        lines.append("")
        lines.append("Borttagna ord i urval")
        for item in data["top_removed"][:10]:
            lines.append(f"  {item['word']} ({format_int(item['baseline_count'])})")
    return "\n".join(lines)


def render_compare(data: dict) -> str:
    meta = data["baseline"]
    summary = data["summary"]
    lines = [
        f"Ordjämförelse mot baslinjen – {data['scope_label']}",
        f"  Baslinje: {meta.get('label', 'okänd')} "
        f"({meta.get('revision') or meta.get('path', '')}"
        f"{', ' + meta['commit_date'] if meta.get('commit_date') else ''})",
        "",
        f"  Nya unika ord: {format_int(summary['new_words'])} "
        f"({format_int(summary['new_word_tokens'])} förekomster)",
        f"  Borttagna unika ord: {format_int(summary['removed_words'])} "
        f"({format_int(summary['removed_word_tokens'])} förekomster)",
        f"  Ändrade ord: {format_int(summary['changed_words'])}",
    ]

    def add_section(title: str, section: dict) -> None:
        lines.append("")
        lines.append(f"{title} ({format_int(section['total'])} st)")
        if not section["items"]:
            lines.append("  Inga.")
            return
        for item in section["items"]:
            lines.append(
                f"  {item['word']:<24} nu {format_int(item['current_count']):>7}  "
                f"bas {format_int(item['baseline_count']):>7}"
            )
        if section["truncated"]:
            lines.append("  … fler finns i JSON-utdata.")

    add_section("Nya ord", data["new_words"])
    add_section("Borttagna ord", data["removed_words"])
    add_section("Ökade ord", data["increased_words"])
    add_section("Minskade ord", data["decreased_words"])
    return "\n".join(lines)


def render_chapter(data: dict) -> str:
    book_name = data["book"]["swedish_name"]
    chapter = data["chapter"]
    profile = data["chapter_profile"]
    baseline_profile = data["baseline_chapter_profile"]
    meta = data["baseline"]
    summary = data["summary"]
    lines = [
        f"{format_book_reference(book_name, chapter)} – ordstatistik",
        f"  Kapitel: {format_int(profile['tokens'])} ord, "
        f"{format_int(profile['unique_words'])} unika, "
        f"{format_int(profile['hapax'])} hapax.",
        f"  Baslinje: {format_int(baseline_profile['tokens'])} ord, "
        f"{format_int(baseline_profile['unique_words'])} unika, "
        f"{format_int(baseline_profile['hapax'])} hapax.",
        f"  Globalt ({data['scope_label']}): {format_int(data['corpus']['tokens'])} ord, "
        f"{format_int(data['corpus']['unique_words'])} unika.",
        f"  Baslinje: {meta.get('label', 'okänd')} "
        f"({meta.get('revision') or meta.get('path', '')}"
        f"{', ' + meta['commit_date'] if meta.get('commit_date') else ''}).",
        "",
    ]
    filters = summary["filters"]
    shown = summary["shown"]
    matching = summary["matching"]
    qualifiers = (
        (" (ändrade sedan baslinjen)" if filters["changes_only"] else "")
        + ("" if filters["content_only"] else " (inklusive funktionsord)")
    )
    if matching == 0:
        lines.append("  Inga ord matchar filtren.")
    elif shown == matching:
        lines.append(f"  Visar alla {format_int(matching)} ord{qualifiers}.")
    else:
        lines.append(
            f"  Visar {format_int(shown)} av {format_int(matching)} ord"
            f"{qualifiers}. Använd --limit 0 för att visa alla."
        )
    if filters["max_frequency"] is not None:
        lines.append(
            f"  Endast ord som förekommer högst {filters['max_frequency']} "
            "gånger i hela texten."
        )
    lines.append("")
    lines.append(
        "  Percentil = andel unika ord med samma eller lägre frekvens; "
        "låg percentil betyder ovanligare ord."
    )
    lines.append(
        f"  {'Ord':<22} {'Kap':>4} {'Hela':>6} {'Rank':>6} "
        f"{'Perc.':>6} {'Bas':>5} {'Δ':>5}"
    )
    for item in data["words"]:
        status = ""
        if item["status"] == "ny":
            status = " +"
        elif item["status"] == "ändrad":
            status = " ~"
        lines.append(
            f"  {item['word']:<22} {format_int(item['chapter_count']):>4} "
            f"{format_int(item['corpus_count']):>6} "
            f"{format_int(item['corpus_rank'] or 0):>6} "
            f"{format_percent(item['percentile']):>6} "
            f"{format_int(item['baseline_chapter_count']):>5} "
            f"{item['delta']:+5d}{status}"
        )

    if data["removed"]:
        lines.append("")
        lines.append(
            f"  Ord i baslinjens kapitel som inte längre används "
            f"({format_int(summary['removed_words'])}):"
        )
        for item in data["removed"]:
            lines.append(
                f"  {item['word']:<22} bas {format_int(item['baseline_chapter_count']):>4} "
                f"(hela {format_int(item['baseline_corpus_count'])})"
            )
        if data["removed_truncated"]:
            lines.append("  … fler finns i JSON-utdata.")
    return "\n".join(lines)


def render_chapters(data: dict) -> str:
    meta = data["baseline"]
    lines = [
        f"Kapitelöversikt – ordstatistik mot baslinjen ({data['scope_label']})",
        f"  Baslinje: {meta.get('label', 'okänd')} "
        f"({meta.get('revision') or meta.get('path', '')}"
        f"{', ' + meta['commit_date'] if meta.get('commit_date') else ''})",
        "",
    ]
    if not data["chapters"]:
        lines.append("  Inga kapitel matchar filtret.")
        return "\n".join(lines)

    name_width = max(
        len("Kapitel"), *(len(item["reference"]) for item in data["chapters"])
    )
    status_width = max(
        len("Status"), *(len(item["status_label"]) for item in data["chapters"])
    )
    lines.append(
        f"  {'Kapitel':<{name_width}}  {'Status':<{status_width}}  "
        f"{'Ord':>6}  {'Unika':>5}  {'Hapax':>5}  {'Δunika':>6}  "
        f"{'Nya':>4}  {'Borta':>5}"
    )
    for item in data["chapters"]:
        current = item["chapter_profile"]
        baseline = item["baseline_chapter_profile"]
        lines.append(
            f"  {item['reference']:<{name_width}}  "
            f"{item['status_label']:<{status_width}}  "
            f"{format_int(current['tokens']):>6}  "
            f"{format_int(current['unique_words']):>5}  "
            f"{format_int(current['hapax']):>5}  "
            f"{current['unique_words'] - baseline['unique_words']:+6d}  "
            f"{item['new_words']:>4}  {item['removed_words']:>5}"
        )
    lines.append("")
    lines.append(
        "  Δunika = skillnad i unika ord mot baslinjen. "
        "Nya/Borta = ord som bara finns i det ena kapitlet."
    )
    return "\n".join(lines)


def build_chapters(
    current: Corpus,
    baseline: Corpus,
    dataset,
    metadata: dict,
    book_filter,
    status_filter: str,
    include_all: bool,
    changed_only: bool,
    scope: str = "nt",
) -> dict:
    status_data = load_status()
    notes_rows = load_notes()
    rows = []
    for book, chapter in sorted(
        ((book, chapter) for book, chapter in testament_chapters(dataset, scope)),
        key=lambda pair: (pair[0].number, pair[1]),
    ):
        if book_filter is not None and book.number != book_filter.number:
            continue
        status = chapter_state(
            dataset, status_data, book.number, chapter, notes_rows=notes_rows
        )
        if status_filter == "started":
            if status == "not_started" and not include_all:
                continue
        elif status_filter != "all":
            if status != status_filter:
                continue
        elif not include_all and status == "not_started":
            continue
        current_chapter = current.chapters.get((book.number, chapter), Counter())
        baseline_chapter = baseline.chapters.get((book.number, chapter), Counter())
        current_unique = len(current_chapter)
        baseline_unique = len(baseline_chapter)
        new_words = len(set(current_chapter) - set(baseline_chapter))
        removed_words = len(set(baseline_chapter) - set(current_chapter))
        changed = (
            new_words
            or removed_words
            or current_unique != baseline_unique
            or sum(current_chapter.values()) != sum(baseline_chapter.values())
        )
        if changed_only and not changed:
            continue
        rows.append(
            {
                "book": {
                    "number": book.number,
                    "swedish_name": book.swedish_name,
                },
                "chapter": chapter,
                "reference": format_book_reference(book.swedish_name, chapter),
                "status": status,
                "status_label": STATUS_LABELS.get(status, status),
                "chapter_profile": {
                    "tokens": sum(current_chapter.values()),
                    "unique_words": current_unique,
                    "hapax": sum(1 for count in current_chapter.values() if count == 1),
                },
                "baseline_chapter_profile": {
                    "tokens": sum(baseline_chapter.values()),
                    "unique_words": baseline_unique,
                    "hapax": sum(1 for count in baseline_chapter.values() if count == 1),
                },
                "new_words": new_words,
                "removed_words": removed_words,
            }
        )
    return {
        "baseline": metadata,
        "scope": scope,
        "scope_label": scope_label(scope),
        "filters": {
            "book": book_filter.swedish_name if book_filter else None,
            "status": status_filter,
            "include_all": include_all,
            "changed_only": changed_only,
        },
        "count": len(rows),
        "chapters": rows,
    }


def build_watch(
    current: Corpus,
    baseline: Corpus,
    scope: str,
    metadata: dict,
    include_all: bool,
    limit: int,
) -> dict:
    current_counts = scoped_counts(current, scope)
    baseline_counts = scoped_counts(baseline, scope)
    rows = []
    for word in sorted(GUIDE_WATCHLIST):
        current_count = current_counts.get(word, 0)
        baseline_count = baseline_counts.get(word, 0)
        if not include_all and current_count == 0 and baseline_count == 0:
            continue
        references = []
        for (book_number, chapter), chapter_counts in current.chapters.items():
            if not in_scope(book_number, scope):
                continue
            count = chapter_counts.get(word, 0)
            if count:
                references.append(
                    {
                        "book": {
                            "number": book_number,
                            "swedish_name": current.books.get(
                                book_number, str(book_number)
                            ),
                        },
                        "chapter": chapter,
                        "count": count,
                    }
                )
        references.sort(
            key=lambda item: (
                -item["count"],
                item["book"]["number"],
                item["chapter"],
            )
        )
        rows.append(
            {
                "word": word,
                "preferred": GUIDE_WATCHLIST[word],
                "current_count": current_count,
                "baseline_count": baseline_count,
                "delta": current_count - baseline_count,
                "chapters_total": len(references),
                "chapters": references[:limit] if limit else references,
                "truncated": bool(limit) and len(references) > limit,
            }
        )
    rows.sort(key=lambda item: (-item["current_count"], item["word"]))
    return {
        "scope": scope,
        "scope_label": scope_label(scope),
        "baseline": metadata,
        "summary": {
            "terms": len(rows),
            "current_occurrences": sum(item["current_count"] for item in rows),
            "baseline_occurrences": sum(item["baseline_count"] for item in rows),
        },
        "words": rows,
    }


def render_watch(data: dict) -> str:
    meta = data["baseline"]
    lines = [
        f"Språkguidens uppmärksamhetsord – {data['scope_label']}",
        f"  Baslinje: {meta.get('label', 'okänd')} "
        f"({meta.get('revision') or meta.get('path', '')}"
        f"{', ' + meta['commit_date'] if meta.get('commit_date') else ''})",
        "",
    ]
    if not data["words"]:
        lines.append("  Inga uppmärksamhetsord finns i texten.")
        return "\n".join(lines)

    lines.append(
        f"  {'Ord':<10} {'Nu':>7} {'Bas':>7} {'Δ':>7}  Föredraget"
    )
    for item in data["words"]:
        lines.append(
            f"  {item['word']:<10} {format_int(item['current_count']):>7} "
            f"{format_int(item['baseline_count']):>7} "
            f"{item['delta']:+7d}  {item['preferred']}"
        )
    lines.append("")
    for item in data["words"]:
        if not item["chapters"]:
            continue
        references = ", ".join(
            f"{reference['book']['swedish_name']} {reference['chapter']} "
            f"({reference['count']})"
            for reference in item["chapters"]
        )
        if item["truncated"]:
            references += ", …"
        lines.append(f"  {item['word']}: {references}")
    lines.append("")
    lines.append(
        "  Listan är ett underlag. Byt bara när grundtexten och språkguiden stöder det."
    )
    return "\n".join(lines)


def add_baseline_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--baseline-rev",
        help=(
            "git-revision att använda i stället för baslinjefilen "
            "(t.ex. HEAD~1)"
        ),
    )
    parser.add_argument(
        "--baseline-file",
        type=Path,
        help=(
            "läs baslinjen från en XML-fil i stället för git; har företräde "
            "framför --baseline-rev"
        ),
    )


def add_scope_option(
    parser: argparse.ArgumentParser, default: str = "all"
) -> None:
    parser.add_argument(
        "--scope",
        choices=("all", "nt", "ot"),
        default=default,
        help=(
            "räkna på hela bibeln (all), Nya testamentet (nt) eller Gamla "
            "testamentet (ot)"
        ),
    )


def main() -> int:
    parser = JsonArgumentParser(
        tool="wordstats",
        description="Ordstatistik och jämförelse mot FSB-baslinjen.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Baslinjerna är FSB.xml före NT-revisionen respektive GT-arbetets\n"
            "början. Revisionerna anges i data/translation/baseline.json och\n"
            "data/translation/baseline-ot.json.\n"
            "\n"
            "--baseline-rev läser en annan git-revision, t.ex.\n"
            "    --baseline-rev HEAD~1\n"
            "--baseline-file läser en sparad XML-fil i stället för git och har\n"
            "företräde framför --baseline-rev, t.ex.\n"
            "    --baseline-file /tmp/FSB.xml\n"
            "--pretty gör JSON-utdata läsbar (endast tillsammans med\n"
            "standardformatet json):\n"
            "    python3 scripts/wordstats.py chapter \"Matt 5\" --pretty\n"
            "\n"
            "JSON-schema för chapter (data-fältet i svaret):\n"
            "    words                    lista med word, chapter_count,\n"
            "                             corpus_count, corpus_rank, percentile,\n"
            "                             baseline_chapter_count,\n"
            "                             baseline_corpus_count, delta, status,\n"
            "                             stopword. status: ny, ändrad eller\n"
            "                             oförändrad.\n"
            "    removed                  lista med word,\n"
            "                             baseline_chapter_count,\n"
            "                             baseline_corpus_count,\n"
            "                             current_corpus_count.\n"
            "    removed_truncated        true om removed kapats av --limit.\n"
            "    summary.shown            antal ord i words.\n"
            "    summary.matching         antal matchande ord före --limit.\n"
            "    summary.new_words        nya ord bland de filtrerade orden.\n"
            "    summary.removed_words    borttagna ord bland de filtrerade\n"
            "                             orden.\n"
            "    summary.filters          content_only, changes_only,\n"
            "                             max_frequency, sort, limit (0 = alla).\n"
            "    chapter_profile          tokens, unique_words, hapax.\n"
            "    baseline_chapter_profile samma fält för baslinjen.\n"
            "    corpus                   tokens, unique_words för hela scopet.\n"
            "    baseline                 revision, path, label, commit_date,\n"
            "                             description.\n"
            "\n"
            "chapter --changes-only visar alla ändrade ord som standard.\n"
            "Utan --changes-only visas högst 40 ord. Ett uttryckligt --limit\n"
            "gäller i båda fallen (--limit 0 = alla)."
        ),
    )
    subparsers = parser.add_subparsers(dest="command")

    report_parser = subparsers.add_parser(
        "report", help="sammanfattande ordstatistik och jämförelse"
    )
    add_baseline_options(report_parser)
    add_scope_option(report_parser)
    add_output_options(report_parser)

    compare_parser = subparsers.add_parser(
        "compare", help="lista nya, borttagna och ändrade ord"
    )
    add_baseline_options(compare_parser)
    add_scope_option(compare_parser)
    compare_parser.add_argument(
        "--limit", type=int, default=50, help="max antal ord per lista (0 = alla)"
    )
    compare_parser.add_argument(
        "--min-delta",
        type=int,
        default=1,
        help=(
            "minsta ändring för att ett ord som finns i både nuvarande text "
            "och baslinje ska listas som ändrat (standard: 1); nya och "
            "borttagna ord påverkas inte"
        ),
    )
    add_output_options(compare_parser)

    watch_parser = subparsers.add_parser(
        "watch", help="språkguidens kända arkaismer och deras förekomster"
    )
    add_baseline_options(watch_parser)
    add_scope_option(watch_parser)
    watch_parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="max antal kapitelreferenser per ord (0 = alla)",
    )
    watch_parser.add_argument(
        "--all",
        action="store_true",
        help="visa även ord som inte förekommer i texten",
    )
    add_output_options(watch_parser)

    chapter_parser = subparsers.add_parser(
        "chapter",
        help="ordstatistik för ett kapitel",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "JSON (data-fältet): words, removed, removed_truncated,\n"
            "summary.shown/matching/new_words/removed_words/filters,\n"
            "chapter_profile, baseline_chapter_profile, corpus, baseline.\n"
            "Se python3 scripts/wordstats.py --help för fältdetaljer.\n"
            "\n"
            "Exempel:\n"
            "    chapter \"Matt 5\" --changes-only --format text\n"
            "    chapter \"Esra 1\" --scope ot --sort delta --all-words\n"
            "    chapter \"Esra 1\" --max-frequency 5 --format text\n"
            "    chapter \"Matt 5\" --format json --pretty"
        ),
    )
    chapter_parser.add_argument("reference", help="t.ex. 'Matt 5'")
    chapter_parser.add_argument("chapter", nargs="?", type=int)
    add_baseline_options(chapter_parser)
    add_scope_option(chapter_parser)
    chapter_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help=(
            "max antal ord (0 = alla). Standard: 40, men alla ord när "
            "--changes-only används. Ett uttryckligt värde gäller alltid"
        ),
    )
    chapter_parser.add_argument(
        "--all-words",
        action="store_true",
        help="ta med funktionsord (annars filtreras moderna funktionsord bort)",
    )
    chapter_parser.add_argument(
        "--changes-only",
        action="store_true",
        help=(
            "visa bara ord vars antal ändrats sedan baslinjen; visar alla "
            "sådana ord om --limit inte anges"
        ),
    )
    chapter_parser.add_argument(
        "--sort",
        choices=("rare", "frequent", "chapter", "word", "delta"),
        default="rare",
        help=(
            "sortering: rare (ovanligast först, standard), frequent "
            "(vanligast), chapter (flest i kapitlet), word (alfabetiskt) "
            "eller delta (störst ändring först)"
        ),
    )
    chapter_parser.add_argument(
        "--max-frequency",
        type=int,
        default=None,
        metavar="N",
        help=(
            "visa bara ord som förekommer högst N gånger i hela texten; för "
            "borttagna ord räknas baslinjen (t.ex. 5 för sällsynta ord)"
        ),
    )
    add_output_options(chapter_parser)

    chapters_parser = subparsers.add_parser(
        "chapters", help="kapitelöversikt per testamente eller bok"
    )
    add_baseline_options(chapters_parser)
    add_scope_option(chapters_parser, default="nt")
    chapters_parser.add_argument("--book", help="begränsa till en bok, t.ex. 'Matteus'")
    chapters_parser.add_argument(
        "--status",
        choices=(
            "started",
            "all",
            "not_started",
            "in_progress",
            "self_checked",
            "stale",
        ),
        default="started",
        help="filtrera på status (standard: påbörjade kapitel)",
    )
    chapters_parser.add_argument(
        "--all",
        action="store_true",
        help="ta med kapitel som inte påbörjats",
    )
    chapters_parser.add_argument(
        "--changed-only",
        action="store_true",
        help="visa bara kapitel vars ordprofil ändrats",
    )
    add_output_options(chapters_parser)

    args = parser.parse_args()
    if args.command is None:
        args.command = "report"
        args.baseline_rev = None
        args.baseline_file = None
        args.scope = "all"
        args.format = "json"
        args.pretty = False

    # ``chapter`` visar alla ändrade ord som standard, men högst 40 ord i den
    # vanliga vyn. Ett uttryckligt --limit vinner i båda fallen.
    if args.command == "chapter" and args.limit is None:
        args.limit = 0 if args.changes_only else 40

    if getattr(args, "limit", 0) is not None and getattr(args, "limit", 0) < 0:
        return emit_failure(
            "wordstats", "invalid_argument", "--limit får inte vara negativt"
        )
    if getattr(args, "min_delta", 0) < 0:
        return emit_failure(
            "wordstats", "invalid_argument", "--min-delta får inte vara negativt"
        )
    if getattr(args, "max_frequency", None) is not None and args.max_frequency < 1:
        return emit_failure(
            "wordstats", "invalid_argument", "--max-frequency måste vara minst 1"
        )

    # ``chapters`` accepts a status value "started" that is not a real status.
    status_filter = getattr(args, "status", "all")
    include_all = getattr(args, "all", False)

    try:
        current, baseline, metadata = load_corpora(args)
    except (OSError, ValueError) as exc:
        return emit_failure("wordstats", "baseline_error", str(exc))

    try:
        if args.command == "report":
            data = build_report(current, baseline, args.scope, metadata)
            if args.format == "text":
                print(render_report(data))
            else:
                print_json(success("wordstats", data), pretty=args.pretty)
            return 0

        if args.command == "compare":
            data = build_compare(
                current,
                baseline,
                args.scope,
                metadata,
                args.limit,
                args.min_delta,
            )
            if args.format == "text":
                print(render_compare(data))
            else:
                print_json(success("wordstats", data), pretty=args.pretty)
            return 0

        if args.command == "watch":
            data = build_watch(
                current,
                baseline,
                args.scope,
                metadata,
                args.all,
                args.limit,
            )
            if args.format == "text":
                print(render_watch(data))
            else:
                print_json(success("wordstats", data), pretty=args.pretty)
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
                return emit_failure("wordstats", "invalid_reference", str(exc))
            if chapter not in book.chapters:
                return emit_failure(
                    "wordstats",
                    "chapter_not_found",
                    f"{book.swedish_name} har inget kapitel {chapter}",
                    {"available_chapters": sorted(book.chapters)},
                )
            if args.scope != "all" and not in_scope(book.number, args.scope):
                return emit_failure(
                    "wordstats",
                    "invalid_argument",
                    f"--scope {args.scope} kan inte användas för "
                    f"{book.swedish_name}",
                )
            data = build_chapter(
                current,
                baseline,
                book,
                chapter,
                args.scope,
                metadata,
                args.limit,
                args.all_words,
                args.changes_only,
                args.sort,
                args.max_frequency,
            )
            if args.format == "text":
                print(render_chapter(data))
            else:
                print_json(success("wordstats", data), pretty=args.pretty)
            return 0

        if args.command == "chapters":
            dataset = load_dataset()
            book_filter = None
            if args.book:
                try:
                    book_filter = resolve_book(dataset, args.book)
                except ValueError as exc:
                    return emit_failure("wordstats", "invalid_reference", str(exc))
                if args.scope != "all" and not in_scope(
                    book_filter.number, args.scope
                ):
                    return emit_failure(
                        "wordstats",
                        "invalid_argument",
                        f"{book_filter.swedish_name} ingår inte i scope "
                        f"{args.scope}",
                    )
            data = build_chapters(
                current,
                baseline,
                dataset,
                metadata,
                book_filter,
                status_filter,
                include_all,
                args.changed_only,
                args.scope,
            )
            if args.format == "text":
                print(render_chapters(data))
            else:
                print_json(success("wordstats", data), pretty=args.pretty)
            return 0
    except (OSError, ValueError) as exc:
        return emit_failure("wordstats", "data_error", str(exc))

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
