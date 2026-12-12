#!/usr/bin/env python3
"""Reference model, TSV storage and validation.

A reference points from one original-language word to a span in the Swedish
verse. The span is stored as ``offset`` and ``length`` in Unicode code points,
plus the exact Swedish ``text``. The text is a checksum: if the verse changes
and the slice no longer matches, the reference is stale and must be reviewed.

The table is deliberately small. It is a link table, not a translation note
store::

    book  chapter  verse  src  offset  length  text  status

Every source word has at least one row. A generated row has an empty target.
Additional rows with the same ``src`` are additional (possibly discontinuous)
spans.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from sources import FUNCTION_MORPH_PREFIXES, FUNCTION_MORPH_VALUES

COLUMNS = (
    "book",
    "chapter",
    "verse",
    "src",
    "offset",
    "length",
    "text",
    "status",
)

STATUSES = ("empty", "draft", "reviewed", "suggested", "stale")

SOURCE_ID_RE = re.compile(r"^([GH]):(\d+):(\d+):(\d+):(\d+)$")
WORD_RE = re.compile(
    r"[0-9]+(?:[.,:][0-9]+)*|[^\W\d_]+(?:['’\-][^\W\d_]+)*",
    re.UNICODE,
)


@dataclass
class Reference:
    book: int
    chapter: int
    verse: int
    src: str
    offset: int | None = None
    length: int | None = None
    text: str = ""
    status: str = "empty"

    @property
    def has_target(self) -> bool:
        return self.offset is not None or self.length is not None or bool(self.text)

    @property
    def target_end(self) -> int | None:
        if self.offset is None or self.length is None:
            return None
        return self.offset + self.length

    def src_sort_key(self) -> tuple:
        """Return a numeric source-word key for stable table sorting.

        The generated table orders ``G:40:1:20:10`` after ``G:40:1:20:2``.
        Comparing the whole id as a string would instead put ``:10`` first and
        make every rewrite reorder the verse. Invalid ids fall back to the raw
        string so sorting never raises.
        """
        match = SOURCE_ID_RE.match(self.src)
        if match:
            testament, book, chapter, verse, position = match.groups()
            return (
                0,
                testament,
                int(book),
                int(chapter),
                int(verse),
                int(position),
            )
        return (1, self.src)

    def sort_key(self) -> tuple:
        return (
            self.book,
            self.chapter,
            self.verse,
            self.src_sort_key(),
            -1 if self.offset is None else self.offset,
            self.length or 0,
        )

    @classmethod
    def from_row(cls, row: dict[str, str], where: str = "") -> "Reference":
        def optional_int(column: str) -> int | None:
            value = (row.get(column) or "").strip()
            return int(value) if value else None

        try:
            return cls(
                book=int((row.get("book") or "").strip()),
                chapter=int((row.get("chapter") or "").strip()),
                verse=int((row.get("verse") or "").strip()),
                src=(row.get("src") or "").strip(),
                offset=optional_int("offset"),
                length=optional_int("length"),
                text=(row.get("text") or ""),
                status=(row.get("status") or "empty").strip() or "empty",
            )
        except ValueError as exc:
            raise ValueError(f"{where}: ogiltigt heltal") from exc

    def to_row(self) -> dict[str, str]:
        return {
            "book": str(self.book),
            "chapter": str(self.chapter),
            "verse": str(self.verse),
            "src": self.src,
            "offset": "" if self.offset is None else str(self.offset),
            "length": "" if self.length is None else str(self.length),
            "text": self.text,
            "status": self.status,
        }


def empty_reference(book: int, chapter: int, verse: int, src: str) -> Reference:
    return Reference(
        book=book,
        chapter=chapter,
        verse=verse,
        src=src,
        status="empty",
    )


@dataclass
class Issue:
    severity: str
    message: str
    ref: str = ""

    def as_dict(self) -> dict[str, str]:
        payload = {"severity": self.severity, "message": self.message}
        if self.ref:
            payload["ref"] = self.ref
        return payload


@dataclass
class ValidationResult:
    issues: list[Issue] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)

    def error(self, message: str, ref: str = "") -> None:
        self.issues.append(Issue("error", message, ref))

    def warning(self, message: str, ref: str = "") -> None:
        self.issues.append(Issue("warning", message, ref))

    @property
    def errors(self) -> list[Issue]:
        return [issue for issue in self.issues if issue.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [issue for issue in self.issues if issue.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors


def load_refs(path: Path, create: bool = False) -> list[Reference]:
    if not path.exists():
        if create:
            return []
        raise FileNotFoundError(f"referensfilen {path} finns inte")
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(
                f"{path}: fel kolumner, väntade {COLUMNS}, fick {reader.fieldnames}"
            )
        return [
            Reference.from_row(row, f"{path}:{line_number}")
            for line_number, row in enumerate(reader, start=2)
            if any((value or "").strip() for value in row.values())
        ]


def _open_writer(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    handle = temporary.open("w", encoding="utf-8", newline="")
    writer = csv.DictWriter(
        handle,
        fieldnames=COLUMNS,
        delimiter="\t",
        lineterminator="\n",
    )
    writer.writeheader()
    return temporary, handle, writer


def _commit(temporary: Path, handle) -> None:
    handle.close()
    temporary.replace(temporary.with_name(temporary.name.removesuffix(".tmp")))


def write_refs(path: Path, refs: Iterable[Reference]) -> None:
    rows = sorted(refs, key=lambda ref: ref.sort_key())
    temporary, handle, writer = _open_writer(path)
    for ref in rows:
        writer.writerow(ref.to_row())
    _commit(temporary, handle)


def write_refs_stream(path: Path, refs: Iterable[Reference]) -> None:
    """Write rows in the given order without sorting.

    Used when generating the whole Bible, where the iteration order is already
    book/chapter/verse/source-word order and sorting hundreds of thousands of
    rows would waste memory.
    """
    temporary, handle, writer = _open_writer(path)
    for ref in refs:
        writer.writerow(ref.to_row())
    _commit(temporary, handle)


def format_row(ref: Reference) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=COLUMNS,
        delimiter="\t",
        lineterminator="\n",
    )
    writer.writerow(ref.to_row())
    return buffer.getvalue()


def _line_key(line: str) -> tuple[int, int, int] | None:
    parts = line.split("\t", 3)
    if len(parts) < 3:
        return None
    try:
        return int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        return None


def load_refs_for_keys(
    path: Path, keys: set[tuple[int, int, int]]
) -> list[Reference]:
    """Load only the rows for the given verse keys.

    The reference table is large after the whole Bible has been generated, so
    editing tools must not parse all 400k+ rows. This reads the file linearly
    and only hands matching lines to the CSV parser.
    """
    if not path.exists() or not keys:
        return []
    matching: list[str] = []
    with path.open(encoding="utf-8", newline="") as handle:
        header = handle.readline()
        for line in handle:
            if not line.strip():
                continue
            key = _line_key(line)
            if key in keys:
                matching.append(line)
    if not matching:
        return []
    reader = csv.DictReader([header, *matching], delimiter="\t")
    return [
        Reference.from_row(row, str(path))
        for row in reader
    ]


def replace_refs(
    path: Path,
    keys: set[tuple[int, int, int]],
    rows: Iterable[Reference],
) -> None:
    """Replace all rows for the given verse keys, in their existing places.

    Each key is replaced on the spot where its first row occurs in the file;
    the key's remaining rows are skipped. Keys that are not present are
    appended at the end in numeric verse order. The original header is kept
    and the file is written atomically.

    This keeps an unchanged table byte-identical: replacing a single verse
    must not move later verses or reorder source words.
    """
    path.parent.mkdir(parents=True, exist_ok=True)

    grouped: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for ref in rows:
        grouped[(ref.book, ref.chapter, ref.verse)].append(ref)

    lines = (
        path.read_text(encoding="utf-8").splitlines(keepends=True)
        if path.exists()
        else []
    )
    if lines:
        header = lines[0]
        body = lines[1:]
        if not header.endswith(("\n", "\r")):
            header += "\n"
    else:
        header = "\t".join(COLUMNS) + "\n"
        body = []

    out = [header]
    written: set[tuple[int, int, int]] = set()
    for line in body:
        if not line.strip():
            out.append(line)
            continue
        key = _line_key(line)
        if key is not None and key in keys:
            if key not in written:
                replacement = sorted(
                    grouped.get(key, []), key=lambda ref: ref.sort_key()
                )
                out.extend(format_row(ref) for ref in replacement)
                written.add(key)
            continue
        out.append(line)

    for key in sorted(keys):
        if key in written:
            continue
        replacement = sorted(grouped.get(key, []), key=lambda ref: ref.sort_key())
        out.extend(format_row(ref) for ref in replacement)

    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text("".join(out), encoding="utf-8")
    temporary.replace(path)


def text_hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_nfc(text: str) -> bool:
    return unicodedata.normalize("NFC", text) == text


def has_combining(text: str) -> bool:
    return any(unicodedata.combining(char) for char in text)


def is_bmp(text: str) -> bool:
    return all(ord(char) <= 0xFFFF for char in text)


def target_word_spans(text: str) -> list[tuple[int, int]]:
    return [(match.start(), match.end()) for match in WORD_RE.finditer(text)]


# ---------------------------------------------------------------------------
# Derived mapping index (glossary)
# ---------------------------------------------------------------------------

INDEX_COLUMNS = (
    "testament",
    "strongs_root",
    "lemma",
    "morph",
    "target",
    "count",
    "examples",
)

# Äldre indexfiler saknar morfologikolumnen. De läses fortfarande så att en
# gammal fil inte kraschar ``view``; morfologin tolkas då som tom.
LEGACY_INDEX_COLUMNS = (
    "testament",
    "strongs_root",
    "lemma",
    "target",
    "count",
    "examples",
)


@dataclass(frozen=True)
class IndexEntry:
    """One learned link: a source word's lexical identity -> Swedish text.

    The index is derived from filled rows. It is a glossary, not a source of
    truth: the reference table still decides what a verse contains. ``morph``
    bevarar den morfologiska formen så att exakta formträffar kan prioriteras
    före enbart Strong-nummer eller lemma.
    """

    testament: str
    strongs_root: str
    lemma: str
    morph: str = ""
    target: str = ""
    count: int = 0
    examples: tuple[str, ...] = ()

    def sort_key(self) -> tuple:
        return (
            self.testament,
            self.strongs_root,
            self.lemma,
            self.morph,
            -self.count,
            self.target,
        )

    def to_row(self) -> dict[str, str]:
        return {
            "testament": self.testament,
            "strongs_root": self.strongs_root,
            "lemma": self.lemma,
            "morph": self.morph,
            "target": self.target,
            "count": str(self.count),
            "examples": ";".join(self.examples),
        }

    @classmethod
    def from_row(cls, row: dict[str, str], where: str = "") -> "IndexEntry":
        try:
            count = int((row.get("count") or "0").strip() or 0)
        except ValueError as exc:
            raise ValueError(f"{where}: ogiltigt count") from exc
        examples = tuple(
            part.strip()
            for part in (row.get("examples") or "").split(";")
            if part.strip()
        )
        return cls(
            testament=(row.get("testament") or "").strip(),
            strongs_root=(row.get("strongs_root") or "").strip(),
            lemma=(row.get("lemma") or "").strip(),
            morph=(row.get("morph") or "").strip(),
            target=(row.get("target") or ""),
            count=count,
            examples=examples,
        )


def build_mapping_index(
    refs: Iterable[Reference],
    source_loader: Callable[[int, int, int], Sequence[Any]],
    max_examples: int = 5,
) -> list[IndexEntry]:
    """Aggregate filled references into a source-word glossary.

    Only ``draft`` and ``reviewed`` rows with a target are used. Empty,
    suggested and stale rows are ignored so the glossary never learns from
    unverified links.
    """
    grouped: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for ref in refs:
        if ref.status not in ("draft", "reviewed"):
            continue
        if (
            not ref.has_target
            or ref.offset is None
            or ref.length is None
            or not ref.text
        ):
            continue
        grouped[(ref.book, ref.chapter, ref.verse)].append(ref)

    totals: Counter[tuple[str, str, str, str, str]] = Counter()
    examples: dict[tuple[str, str, str, str, str], list[str]] = defaultdict(list)
    for (book, chapter, verse), rows in sorted(grouped.items()):
        words = {word.id: word for word in source_loader(book, chapter, verse)}
        for ref in rows:
            word = words.get(ref.src)
            if word is None:
                continue
            root = (word.strongs_root or word.strongs or "").strip()
            lemma = (word.lemma or "").strip()
            morph = (getattr(word, "morph", "") or "").strip()
            key = (word.testament, root, lemma, morph, ref.text)
            totals[key] += 1
            bucket = examples[key]
            if len(bucket) < max_examples and ref.src not in bucket:
                bucket.append(ref.src)

    entries = [
        IndexEntry(
            testament=testament,
            strongs_root=root,
            lemma=lemma,
            morph=morph,
            target=target,
            count=count,
            examples=tuple(examples[(testament, root, lemma, morph, target)]),
        )
        for (testament, root, lemma, morph, target), count in totals.items()
    ]
    return sorted(entries, key=lambda entry: entry.sort_key())


def write_mapping_index(path: Path, entries: Iterable[IndexEntry]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=INDEX_COLUMNS,
            delimiter="\t",
            lineterminator="\n",
        )
        writer.writeheader()
        for entry in sorted(entries, key=lambda item: item.sort_key()):
            writer.writerow(entry.to_row())
    temporary.replace(path)


def load_mapping_index(path: Path) -> list[IndexEntry]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fieldnames = tuple(reader.fieldnames or ())
        if fieldnames not in (INDEX_COLUMNS, LEGACY_INDEX_COLUMNS):
            raise ValueError(
                f"{path}: fel kolumner, väntade {INDEX_COLUMNS} eller äldre "
                f"{LEGACY_INDEX_COLUMNS}, fick {reader.fieldnames}"
            )
        return [
            IndexEntry.from_row(row, f"{path}:{line_number}")
            for line_number, row in enumerate(reader, start=2)
            if any((value or "").strip() for value in row.values())
        ]


# Tecken som binder ihop ett svenskt ord. Bindestreck räknas medvetet inte
# hit, så att ett mål kan matcha över en sammansättningsgräns som "Gud-Fader".
WORD_CHAR_EXTRA = ("'", "’")


def _is_word_char(char: str) -> bool:
    """Return True for a character that can belong to a word.

    Alphanumerics (including ``åäö``) and apostrophes are word characters.
    Hyphens are separators. Whether an apostrophe actually joins two parts of
    a word is context-dependent; see ``_continues_word``.
    """
    return char.isalnum() or char in WORD_CHAR_EXTRA


def _continues_word(text: str, index: int) -> bool:
    """Return True if ``text[index]`` continues a word across the boundary.

    An apostrophe only joins a word when it sits between two word characters,
    as in ``rock'n'roll``. A quotation apostrophe (``'Bered``, ``vägen'``) is a
    separator, so a target next to it is still a whole word.
    """
    if not 0 <= index < len(text):
        return False
    char = text[index]
    if char.isalnum():
        return True
    if char not in WORD_CHAR_EXTRA:
        return False
    return (
        0 < index < len(text) - 1
        and text[index - 1].isalnum()
        and text[index + 1].isalnum()
    )


def find_occurrences(
    text: str, target: str, whole_words: bool = True
) -> list[tuple[int, int]]:
    """Return every occurrence of ``target`` in ``text``.

    With ``whole_words`` (the default) an occurrence must not start or end
    inside a word: the character before and after the span may not continue a
    word (alphanumeric, ``åäö`` or an apostrophe between two word characters).
    A target that begins or ends with punctuation only checks the side that is
    a word character, so ``"Gud,"`` still matches. Hyphens are separators, so
    ``Gud`` matches in ``Gud-Fader`` but not in ``Guds``. Quotation apostrophes
    are separators too, so ``Bered`` matches in ``'Bered``. Pass
    ``whole_words=False`` for the old plain substring behaviour.
    """
    if not target:
        return []
    require_start = _is_word_char(target[0])
    require_end = _is_word_char(target[-1])
    spans: list[tuple[int, int]] = []
    start = 0
    while True:
        found = text.find(target, start)
        if found < 0:
            break
        end = found + len(target)
        if not whole_words or (
            (
                not require_start
                or found == 0
                or not _continues_word(text, found - 1)
            )
            and (
                not require_end
                or end == len(text)
                or not _continues_word(text, end)
            )
        ):
            spans.append((found, end))
        start = found + 1
    return spans


@dataclass
class SuggestionIndex:
    """Lookup structure for the derived glossary.

    The glossary can contain thousands of entries, so building the lookup once
    and reusing it is important when a whole chapter or Bible is auto-filled.
    Uppslagen prövas i prioritetsordning: exakt Strong-nummer + morfologi,
    enbart Strong-nummer, lemma + morfologi och till sist enbart lemma.
    """

    by_root_morph: dict[tuple[str, str, str], list[IndexEntry]]
    by_root: dict[tuple[str, str], list[IndexEntry]]
    by_lemma_morph: dict[tuple[str, str, str], list[IndexEntry]]
    by_lemma: dict[tuple[str, str], list[IndexEntry]]
    size: int

    @classmethod
    def from_entries(cls, entries: Sequence[IndexEntry]) -> "SuggestionIndex":
        by_root_morph: dict[tuple[str, str, str], list[IndexEntry]] = defaultdict(
            list
        )
        by_root: dict[tuple[str, str], list[IndexEntry]] = defaultdict(list)
        by_lemma_morph: dict[tuple[str, str, str], list[IndexEntry]] = defaultdict(
            list
        )
        by_lemma: dict[tuple[str, str], list[IndexEntry]] = defaultdict(list)
        for entry in entries:
            if entry.strongs_root:
                by_root[(entry.testament, entry.strongs_root)].append(entry)
                if entry.morph:
                    by_root_morph[
                        (entry.testament, entry.strongs_root, entry.morph)
                    ].append(entry)
            if entry.lemma:
                by_lemma[(entry.testament, entry.lemma)].append(entry)
                if entry.morph:
                    by_lemma_morph[
                        (entry.testament, entry.lemma, entry.morph)
                    ].append(entry)
        return cls(
            by_root_morph=dict(by_root_morph),
            by_root=dict(by_root),
            by_lemma_morph=dict(by_lemma_morph),
            by_lemma=dict(by_lemma),
            size=len(entries),
        )

    def suggest(
        self,
        word: Any,
        verse_text: str = "",
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        testament = getattr(word, "testament", "")
        root = (
            getattr(word, "strongs_root", "")
            or getattr(word, "strongs", "")
            or ""
        ).strip()
        lemma = (getattr(word, "lemma", "") or "").strip()
        morph = (getattr(word, "morph", "") or "").strip()

        candidates: list[tuple[list[IndexEntry], str]] = []
        if root and morph:
            candidates.append(
                (
                    self.by_root_morph.get((testament, root, morph), []),
                    "strongs+morph",
                )
            )
        if root:
            candidates.append(
                (self.by_root.get((testament, root), []), "strongs")
            )
        if lemma and morph:
            candidates.append(
                (
                    self.by_lemma_morph.get((testament, lemma, morph), []),
                    "lemma+morph",
                )
            )
        if lemma:
            candidates.append(
                (self.by_lemma.get((testament, lemma), []), "lemma")
            )

        chosen: list[IndexEntry] = []
        matched_by = ""
        for entries, label in candidates:
            if entries:
                chosen = entries
                matched_by = label
                break
        if not chosen:
            return []

        totals: Counter[str] = Counter()
        for entry in chosen:
            totals[entry.target] += entry.count

        ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
        suggestions: list[dict[str, Any]] = []
        for target, count in ranked[:limit]:
            suggestions.append(
                {
                    "text": target,
                    "count": count,
                    "matchedBy": matched_by,
                    "occurrences": [
                        {"offset": start, "length": end - start}
                        for start, end in find_occurrences(verse_text, target)
                    ],
                }
            )
        return suggestions


def suggest_targets(
    entries: Sequence[IndexEntry],
    word: Any,
    verse_text: str = "",
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Suggest Swedish target texts for one source word.

    A match on ``strongs_root`` plus exact ``morph`` is preferred, then the
    root alone, then lemma plus morph, and finally the lemma alone. Occurrences
    are word-boundary-aware hits in the current verse, so a suggestion can be
    used directly as ``--text`` when it occurs once.
    """
    return SuggestionIndex.from_entries(entries).suggest(
        word, verse_text, limit
    )


# ---------------------------------------------------------------------------
# Aggressive sync from confirmed verse alignments
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SyncPattern:
    """A confirmed source-word group that maps to one Swedish span.

    A pattern is built from a fully/partly filled draft verse. ``identities``
    is the ordered list of lexical source words linked to the same Swedish
    span. For example, a Greek article and its head noun produce the pattern
    ``("G:3588", "G:976") -> "boken"``. ``morph_identities`` is the matching
    template with morphology included (``("G:3588:T-NSM", "G:976:N-NSM")``).
    Syncing first tries the morphological template and falls back to the
    lexical one, so a form-level match wins without losing recall.
    """

    identities: tuple[str | None, ...]
    target: str
    count: int = 1
    examples: tuple[str, ...] = ()
    morph_identities: tuple[str | None, ...] = ()

    def sort_key(self) -> tuple:
        return (
            -self.count,
            self.target,
            tuple("" if identity is None else identity for identity in self.identities),
            tuple(
                "" if identity is None else identity
                for identity in self.morph_identities
            ),
        )


def source_identity(word: Any, include_morph: bool = False) -> str:
    """Return the lexical identity used by sync patterns.

    With ``include_morph`` the stripped morphology is appended, for example
    ``G:976:N-NSF``. A word without morphology keeps its lexical identity.
    """
    testament = getattr(word, "testament", "") or ""
    root = (
        getattr(word, "strongs_root", "")
        or getattr(word, "strongs", "")
        or ""
    ).strip()
    if root:
        base = f"{testament}:{root}"
    else:
        lemma = (getattr(word, "lemma", "") or "").strip()
        if lemma:
            base = f"{testament}:lemma:{lemma}"
        else:
            return f"{testament}:id:{getattr(word, 'id', '')}"
    morph = (getattr(word, "morph", "") or "").strip()
    if include_morph and morph:
        return f"{base}:{morph}"
    return base


def pattern_identities(
    span_words: Sequence[Any],
    include_morph: bool = False,
) -> tuple[str | None, ...]:
    """Build a structural template for source words linked to one span.

    Linked words keep their identity; unlinked words between them become
    ``None`` wildcards. This preserves the shape of the confirmed alignment
    without treating every intervening word as irrelevant. With
    ``include_morph`` each identity also carries its morphology.
    """
    by_position = {word.position: word for word in span_words}
    if not by_position:
        return ()
    first, last = min(by_position), max(by_position)
    return tuple(
        source_identity(by_position[position], include_morph=include_morph)
        if position in by_position
        else None
        for position in range(first, last + 1)
    )


def identity_is_function(identity: str | None) -> bool:
    """Return True when a sync identity is a Greek function word.

    ``identity`` is the lexical key with optional morphology that
    :func:`source_identity` produces, for example ``G:3588:T-NSM`` or
    ``G:1161:CONJ``. The morphology rules match
    :func:`sources.is_function_word`: articles, pronouns, conjunctions and
    particles are function words, while Hebrew words are not (UXLC attaches
    Hebrew prefixes to the word). An identity without morphology cannot be
    classified and returns ``False``.
    """
    if not identity:
        return False
    parts = identity.split(":")
    if len(parts) < 3 or parts[0] != "G":
        return False
    if parts[1] == "id":
        # ``source_identity`` never appends morphology to an id fallback.
        return False
    if parts[1] == "lemma":
        if len(parts) < 4:
            return False
        morph = parts[3]
    else:
        morph = parts[2]
    morph = morph.upper()
    if not morph:
        return False
    if morph in FUNCTION_MORPH_VALUES:
        return True
    return any(morph.startswith(prefix) for prefix in FUNCTION_MORPH_PREFIXES)


def build_sync_patterns(
    refs: Iterable[Reference],
    source_loader: Callable[[int, int, int], Sequence[Any]],
    max_examples: int = 5,
    exclude_function_only: bool = True,
) -> list[SyncPattern]:
    """Build sync patterns from ``draft``/``reviewed`` rows.

    Rows that share a target span form one pattern. That is what makes
    many-to-one alignments work: an article and a head noun linked to the same
    Swedish word propagate together.

    A pattern with exactly one identity is skipped when that identity is a
    Greek function word (see :func:`identity_is_function`). A lone conjunction
    such as δέ is far too ambiguous to propagate across the Bible: accepting
    one such link once spread a single pattern to thousands of ``suggested``
    rows. Function words that share a span with a content word (for example an
    article plus its head noun) are kept, because the group is specific enough
    to match. Pass ``exclude_function_only=False`` to restore the old
    behaviour, which tests and the built-in protection in ``strongs.py`` rely
    on.
    """
    grouped: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for ref in refs:
        if ref.status not in ("draft", "reviewed"):
            continue
        if (
            not ref.has_target
            or ref.offset is None
            or ref.length is None
            or not ref.text
        ):
            continue
        grouped[(ref.book, ref.chapter, ref.verse)].append(ref)

    counts: Counter[
        tuple[tuple[str | None, ...], tuple[str | None, ...], str]
    ] = Counter()
    examples: dict[
        tuple[tuple[str | None, ...], tuple[str | None, ...], str],
        list[str],
    ] = defaultdict(list)
    for (book, chapter, verse), rows in sorted(grouped.items()):
        words = {word.id: word for word in source_loader(book, chapter, verse)}
        spans: dict[tuple[int, int, str], dict[str, Any]] = defaultdict(dict)
        for ref in rows:
            word = words.get(ref.src)
            if word is None:
                continue
            spans[(ref.offset, ref.length, ref.text)][word.id] = word  # type: ignore[index]

        for (_offset, _length, target), span_words in spans.items():
            ordered = sorted(span_words.values(), key=lambda word: word.position)
            identities = pattern_identities(ordered)
            morph_identities = pattern_identities(ordered, include_morph=True)
            key = (identities, morph_identities, target)
            counts[key] += 1
            bucket = examples[key]
            if len(bucket) < max_examples:
                source = f"{book}:{chapter}:{verse}"
                if source not in bucket:
                    bucket.append(source)

    patterns = [
        SyncPattern(
            identities=identities,
            target=target,
            count=count,
            examples=tuple(examples[(identities, morph_identities, target)]),
            morph_identities=morph_identities,
        )
        for (identities, morph_identities, target), count in counts.items()
        if not (
            exclude_function_only
            and len(identities) == 1
            # The lexical identity has no morphology, so use the morph
            # template when it is available.
            and identity_is_function(
                morph_identities[0] if morph_identities else identities[0]
            )
        )
    ]
    return sorted(patterns, key=lambda pattern: pattern.sort_key())


def _find_pattern_groups(
    words: Sequence[Any],
    identities: Sequence[str | None],
    include_morph: bool,
) -> list[list[Any]]:
    """Match one identity template against non-overlapping word windows."""
    if not identities:
        return []
    ordered = sorted(words, key=lambda word: word.position)
    width = len(identities)
    matches: list[list[Any]] = []
    index = 0
    while index + width <= len(ordered):
        window = ordered[index : index + width]
        if all(
            identity is None
            or source_identity(word, include_morph=include_morph) == identity
            for identity, word in zip(identities, window)
        ):
            matches.append(window)
            index += width
        else:
            index += 1
    return matches


def find_pattern_groups(
    words: Sequence[Any],
    identities: Sequence[str | None],
    morph_identities: Sequence[str | None] = (),
) -> list[list[Any]]:
    """Find non-overlapping source-word windows matching a pattern.

    ``None`` identities are wildcards that accept any one source word. The
    window length is fixed by the confirmed alignment, so an article and noun
    that were adjacent in the confirmed verse only match adjacent source words
    elsewhere. This avoids linking an unrelated article several words away.

    Matching is a two-pass operation: first the morphological template
    (``morph_identities``) is tried, then the lexical ``identities``. The
    lexical pass is a fallback, so an exact form match wins but a verse that
    only shares Strong-nummer/lemma still gets a suggestion.
    """
    if morph_identities:
        matches = _find_pattern_groups(words, morph_identities, include_morph=True)
        if matches:
            return matches
    return _find_pattern_groups(words, identities, include_morph=False)


def pattern_links_for_verse(
    pattern: SyncPattern,
    verse_text: str,
    words: Sequence[Any],
) -> dict[str, dict[str, Any]]:
    """Return ``src -> link`` for one pattern in one verse.

    Pattern groups and target occurrences are paired in source/Swedish order.
    If the counts differ, the extra side is left without a suggestion. Words in
    the same group (e.g. article + noun) all point to the same span.
    """
    occurrences = find_occurrences(verse_text, pattern.target)
    if not occurrences:
        return {}
    groups = find_pattern_groups(
        words, pattern.identities, pattern.morph_identities
    )
    if not groups:
        return {}

    links: dict[str, dict[str, Any]] = {}
    for group, (start, end) in zip(groups, occurrences):
        for word in group:
            links[word.id] = {
                "offset": start,
                "length": end - start,
                "text": pattern.target,
                "count": pattern.count,
                "matchedBy": "pattern",
            }
    return links


def fill_rows_with_links(
    book: int,
    chapter: int,
    verse: int,
    rows: Sequence[Reference],
    words: Sequence[Any],
    links_by_src: dict[str, dict[str, Any]],
    force: bool = False,
    label: str = "",
    overwrite_suggested: bool = False,
) -> tuple[list[Reference], list[dict[str, Any]]]:
    """Fill empty source words with the given links.

    Manual rows (``draft``/``reviewed``/``stale``) are never touched. Suggested
    rows are kept unless ``force`` is set. With ``overwrite_suggested`` a link
    replaces an earlier suggestion even when it points at a different span;
    source words without a link keep their suggested rows. A source word with
    no target keeps one empty row.

    An applied link is marked ``"overwritten": True`` when it replaced an
    existing suggested row with a different span.
    """
    word_ids = {word.id for word in words}
    by_src: dict[str, list[Reference]] = defaultdict(list)
    for ref in rows:
        by_src[ref.src].append(ref)

    output: list[Reference] = []
    applied: list[dict[str, Any]] = []
    for word in words:
        src_rows = by_src.get(word.id, [])
        manual = [
            ref
            for ref in src_rows
            if ref.has_target and ref.status in ("draft", "reviewed", "stale")
        ]
        if manual:
            output.extend(src_rows)
            continue

        suggested_rows = [
            ref
            for ref in src_rows
            if ref.has_target and ref.status == "suggested"
        ]
        link = links_by_src.get(word.id)

        if link is None:
            # Utan länk lämnas suggested-rader orörda, även när
            # overwrite_suggested är satt. ``force`` behåller sitt gamla
            # beteende och nollställer i stället raden.
            if not force and suggested_rows:
                output.extend(src_rows)
                continue
            empty_rows = [ref for ref in src_rows if not ref.has_target]
            if empty_rows:
                for ref in empty_rows:
                    ref.status = "empty"
                output.extend(empty_rows)
            else:
                output.append(empty_reference(book, chapter, verse, word.id))
            continue

        same_suggestion = any(
            ref.offset == link["offset"]
            and ref.length == link["length"]
            and ref.text == link["text"]
            for ref in suggested_rows
        )
        if not force and suggested_rows:
            if not overwrite_suggested or same_suggestion:
                output.extend(src_rows)
                continue

        overwritten = bool(
            overwrite_suggested and suggested_rows and not same_suggestion
        )
        output.append(
            Reference(
                book=book,
                chapter=chapter,
                verse=verse,
                src=word.id,
                offset=link["offset"],
                length=link["length"],
                text=link["text"],
                status="suggested",
            )
        )
        item: dict[str, Any] = {
            "ref": label or f"{book}:{chapter}:{verse}",
            "src": word.id,
            "offset": link["offset"],
            "length": link["length"],
            "text": link["text"],
            "count": link.get("count"),
            "matchedBy": link.get("matchedBy", "pattern"),
        }
        if overwritten:
            item["overwritten"] = True
        applied.append(item)

    # Preserve rows whose src is not a source word in this verse. They are
    # invalid, but validation should report them rather than this command
    # silently deleting data.
    for ref in rows:
        if ref.src not in word_ids:
            output.append(ref)

    output.sort(key=lambda ref: ref.sort_key())
    return output, applied


def pattern_for_span(
    rows: Sequence[Reference],
    source_words: Sequence[Any],
    offset: int,
    length: int,
    text: str,
) -> SyncPattern | None:
    """Build the confirmed pattern for one target span in one verse."""
    words_by_id = {word.id: word for word in source_words}
    span_words: dict[str, Any] = {}
    for ref in rows:
        if (
            ref.status in ("draft", "reviewed")
            and ref.has_target
            and ref.offset == offset
            and ref.length == length
            and ref.text == text
        ):
            word = words_by_id.get(ref.src)
            if word is not None:
                span_words[word.id] = word
    if not span_words:
        return None
    ordered = sorted(span_words.values(), key=lambda word: word.position)
    return SyncPattern(
        identities=pattern_identities(ordered),
        target=text,
        morph_identities=pattern_identities(ordered, include_morph=True),
    )


def apply_sync_patterns(
    refs: Sequence[Reference],
    fsb: Any,
    source_loader: Callable[[int, int, int], Sequence[Any]],
    patterns: Sequence[SyncPattern],
    force: bool = False,
    overwrite_suggested: bool = False,
) -> tuple[list[Reference], list[dict[str, Any]]]:
    """Apply sync patterns to the verses present in ``refs``.

    This is the in-memory core used by tests and by callers that already have
    the relevant rows loaded. The CLI pre-scans verses before loading rows so
    it can avoid rewriting the whole Bible for a single new pattern.
    ``overwrite_suggested`` is forwarded to :func:`fill_rows_with_links`.
    """
    grouped: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for ref in refs:
        grouped[(ref.book, ref.chapter, ref.verse)].append(ref)

    patterns_by_target: dict[str, list[SyncPattern]] = defaultdict(list)
    for pattern in patterns:
        patterns_by_target[pattern.target].append(pattern)

    output: list[Reference] = []
    applied: list[dict[str, Any]] = []
    for (book, chapter, verse), rows in sorted(grouped.items()):
        label = fsb.label(book, chapter, verse)
        verse_text = fsb.verse_text(book, chapter, verse)
        words = list(source_loader(book, chapter, verse))
        links_by_src: dict[str, dict[str, Any]] = {}
        for target, target_patterns in patterns_by_target.items():
            if target not in verse_text:
                continue
            for pattern in target_patterns:
                for src, link in pattern_links_for_verse(
                    pattern, verse_text, words
                ).items():
                    links_by_src.setdefault(src, link)
        new_rows, verse_applied = fill_rows_with_links(
            book,
            chapter,
            verse,
            rows,
            words,
            links_by_src,
            force=force,
            label=label,
            overwrite_suggested=overwrite_suggested,
        )
        output.extend(new_rows)
        applied.extend(verse_applied)

    output.sort(key=lambda ref: ref.sort_key())
    return output, applied


def resolve_target(
    verse_text: str,
    text: str = "",
    offset: int | None = None,
    length: int | None = None,
) -> tuple[int, int, str, list[str]]:
    """Resolve a target span and return ``(offset, length, text, warnings)``.

    If ``offset`` is omitted, ``text`` must occur exactly once in the verse.
    This deliberately avoids an occurrence column: offsets are the truth, and a
    duplicate target requires an explicit offset.
    """
    warnings: list[str] = []
    normalized = unicodedata.normalize("NFC", text) if text else ""
    if text and normalized != text:
        warnings.append("text normaliserades till NFC")

    if offset is None:
        if not normalized:
            raise ValueError("ange antingen text eller offset och length")
        matches = [
            start
            for start, _end in find_occurrences(verse_text, normalized)
        ]
        if not matches:
            raise ValueError(f"texten {normalized!r} finns inte i versen")
        if len(matches) > 1:
            raise ValueError(
                f"texten {normalized!r} förekommer {len(matches)} gånger "
                f"(offset {', '.join(str(value) for value in matches)}); "
                "ange offset och length"
            )
        offset = matches[0]
        length = len(normalized)
    else:
        if offset < 0:
            raise ValueError("offset får inte vara negativt")
        if length is None:
            length = len(normalized) if normalized else 0
        if length <= 0:
            raise ValueError("length måste vara större än 0")
        if normalized:
            actual = verse_text[offset : offset + length]
            if actual != normalized:
                raise ValueError(
                    f"texten stämmer inte med offset/length: "
                    f"{actual!r} != {normalized!r}"
                )
        else:
            normalized = verse_text[offset : offset + length]
            if not normalized:
                raise ValueError("spannen är tom")

    assert offset is not None and length is not None
    if offset + length > len(verse_text):
        raise ValueError(
            f"spannen {offset}+{length} går utanför versen "
            f"({len(verse_text)} tecken)"
        )
    actual = verse_text[offset : offset + length]
    if actual != normalized:
        raise ValueError(
            f"texten stämmer inte med offset/length: {actual!r} != {normalized!r}"
        )

    if (
        offset > 0
        and _continues_word(verse_text, offset - 1)
        and _is_word_char(actual[:1])
    ):
        warnings.append("spannen börjar inuti ett ord")
    end = offset + length
    if (
        end < len(verse_text)
        and _continues_word(verse_text, end)
        and _is_word_char(actual[-1:])
    ):
        warnings.append("spannen slutar inuti ett ord")

    return offset, length, normalized, warnings


def parse_source_id(src: str) -> tuple[str, int, int, int, int]:
    match = SOURCE_ID_RE.match(src)
    if not match:
        raise ValueError(
            f"ogiltigt källords-id {src!r}; väntade t.ex. G:40:1:1:1 eller H:1:1:1:1"
        )
    testament, book, chapter, verse, position = match.groups()
    return testament, int(book), int(chapter), int(verse), int(position)


def validate_refs(
    refs: Sequence[Reference],
    fsb: Any,
    source_loader: Callable[[int, int, int], Sequence[Any]],
    strict: bool = False,
) -> ValidationResult:
    result = ValidationResult()
    stats = {
        "refs": len(refs),
        "verses": 0,
        "empty": 0,
        "draft": 0,
        "reviewed": 0,
        "suggested": 0,
        "stale": 0,
        "source_words": 0,
        "source_words_with_row": 0,
        "source_words_missing": 0,
        "target_words": 0,
        "target_words_covered": 0,
        "target_words_missing": 0,
        "errors": 0,
        "warnings": 0,
    }
    grouped: dict[tuple[int, int, int], list[Reference]] = defaultdict(list)
    for ref in refs:
        grouped[(ref.book, ref.chapter, ref.verse)].append(ref)

    for (book, chapter, verse), rows in sorted(grouped.items()):
        stats["verses"] += 1
        label = fsb.label(book, chapter, verse)
        try:
            verse_text = fsb.verse_text(book, chapter, verse)
        except ValueError as exc:
            result.error(str(exc), label)
            continue

        if not is_nfc(verse_text):
            result.error("verse text is not NFC", label)
        if not is_bmp(verse_text):
            result.error("verse text contains characters outside the BMP", label)
        if has_combining(verse_text):
            result.error("verse text contains combining marks", label)

        source_words = list(source_loader(book, chapter, verse))
        source_by_id = {word.id: word for word in source_words}
        stats["source_words"] += len(source_words)

        rows_by_src: dict[str, list[Reference]] = defaultdict(list)
        covered_spans: list[tuple[int, int]] = []
        seen_rows: dict[tuple, Reference] = {}

        for ref in rows:
            stats[ref.status] = stats.get(ref.status, 0) + 1
            if ref.status not in STATUSES:
                result.error(f"okänd status {ref.status!r}", label)

            if not ref.src:
                result.error("src saknas", label)
                continue
            try:
                testament, src_book, _src_chapter, _src_verse, _position = (
                    parse_source_id(ref.src)
                )
            except ValueError as exc:
                result.error(str(exc), label)
                continue

            if testament == "G" and not 40 <= book <= 66:
                result.error("G-id i en GT-vers", label)
            if testament == "H" and not 1 <= book <= 39:
                result.error("H-id i en NT-vers", label)
            if src_book != book:
                result.error(
                    f"src {ref.src} tillhör bok {src_book}, inte {book}", label
                )
            if ref.src not in source_by_id:
                result.error(f"src {ref.src} finns inte i versen", label)
                continue

            rows_by_src[ref.src].append(ref)

            if not ref.has_target:
                if ref.status != "empty":
                    result.error(
                        f"status {ref.status!r} kräver ett målspann", label
                    )
                continue

            if ref.status == "empty":
                result.error("målspann finns men status är empty", label)
            if ref.offset is None or ref.length is None:
                result.error("både offset och length måste anges", label)
                continue
            if ref.offset < 0:
                result.error("offset får inte vara negativt", label)
                continue
            if ref.length <= 0:
                result.error("length måste vara större än 0", label)
                continue
            if not ref.text:
                result.error("text saknas", label)
                continue
            if not is_nfc(ref.text):
                result.error("text är inte NFC", label)
            if has_combining(ref.text):
                result.error("text innehåller kombinerande tecken", label)
            if not is_bmp(ref.text):
                result.error("text innehåller tecken utanför BMP", label)
            if ref.offset + ref.length > len(verse_text):
                result.error(
                    f"spannen {ref.offset}+{ref.length} går utanför versen "
                    f"({len(verse_text)} tecken)",
                    label,
                )
                continue

            actual = verse_text[ref.offset : ref.offset + ref.length]
            if actual != ref.text:
                if ref.status == "stale":
                    result.warning("känd stale referens", label)
                else:
                    result.error(
                        f"texten stämmer inte: {actual!r} != {ref.text!r} "
                        "(referensen är stale; sätt status stale eller rätta spannet)",
                        label,
                    )
                continue
            if ref.status == "stale":
                result.warning(
                    "status är stale men texten matchar; granska referensen",
                    label,
                )
            covered_spans.append((ref.offset, ref.offset + ref.length))

            row_key = (ref.src, ref.offset, ref.length)
            if row_key in seen_rows:
                result.error(
                    f"dubbelrad för src {ref.src} vid {ref.offset}+{ref.length}",
                    label,
                )
            else:
                seen_rows[row_key] = ref

        for word in source_words:
            src_rows = rows_by_src.get(word.id, [])
            if not src_rows:
                result.warning(f"källord {word.id} saknar rad", label)
                continue
            empty_rows = [row for row in src_rows if not row.has_target]
            target_rows = [row for row in src_rows if row.has_target]
            if len(empty_rows) > 1:
                result.error(
                    f"flera tomma rader för källord {word.id}", label
                )
            if empty_rows and target_rows:
                result.error(
                    f"källord {word.id} har både tom rad och målspann", label
                )

        stats["source_words_with_row"] += len(
            [src for src in rows_by_src if src in source_by_id]
        )
        stats["source_words_missing"] += len(
            [word for word in source_words if word.id not in rows_by_src]
        )

        # Overlapping target spans are allowed for phrases and many-to-one
        # links, but a partial overlap (crossing boundaries) is usually a sign
        # of a bad edit.
        targets = [
            ref
            for ref in rows
            if ref.offset is not None and ref.length is not None and ref.text
        ]
        for index, first in enumerate(targets):
            first_start = first.offset
            first_end = first.offset + first.length  # type: ignore[operator]
            for second in targets[index + 1 :]:
                second_start = second.offset
                second_end = second.offset + second.length  # type: ignore[operator]
                if first_start == second_start and first_end == second_end:
                    continue
                if first_start <= second_start and second_end <= first_end:
                    continue
                if second_start <= first_start and first_end <= second_end:
                    continue
                if first_start < second_end and second_start < first_end:
                    result.warning(
                        f"delvis överlappande spann: "
                        f"{first.src} {first_start}+{first.length} "
                        f"och {second.src} {second_start}+{second.length}",
                        label,
                    )

        words = target_word_spans(verse_text)
        stats["target_words"] += len(words)
        for word_start, word_end in words:
            if any(
                word_start < span_end and span_start < word_end
                for span_start, span_end in covered_spans
            ):
                stats["target_words_covered"] += 1
            else:
                stats["target_words_missing"] += 1
                if stats["target_words_missing"] <= 5:
                    result.warning(
                        f"svenskt ord utan referens: {verse_text[word_start:word_end]!r}",
                        label,
                    )

    if strict:
        for issue in list(result.warnings):
            issue.severity = "error"

    stats["errors"] = len(result.errors)
    stats["warnings"] = len(result.warnings)
    result.stats = stats
    return result


def accept_suggestions(
    refs: Sequence[Reference],
    fsb: Any,
    status: str = "draft",
) -> tuple[list[Reference], list[dict[str, Any]], list[dict[str, Any]]]:
    """Promote ``suggested`` rows to a confirmed status.

    Only rows whose ``text`` still matches the verse are accepted. Empty rows
    and manual rows are left alone. Returns the rows, the accepted rows and
    any mismatching suggestions that need review.
    """
    if status not in ("draft", "reviewed"):
        raise ValueError("status måste vara draft eller reviewed")

    accepted: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    output: list[Reference] = []
    for ref in refs:
        if ref.status != "suggested" or not ref.has_target:
            output.append(ref)
            continue
        label = fsb.label(ref.book, ref.chapter, ref.verse)
        try:
            verse_text = fsb.verse_text(ref.book, ref.chapter, ref.verse)
        except ValueError as exc:
            issues.append({"ref": label, "src": ref.src, "message": str(exc)})
            output.append(ref)
            continue
        if (
            ref.offset is None
            or ref.length is None
            or not ref.text
            or verse_text[ref.offset : ref.offset + ref.length] != ref.text
        ):
            issues.append(
                {
                    "ref": label,
                    "src": ref.src,
                    "message": "texten matchar inte längre; granska förslaget",
                }
            )
            output.append(ref)
            continue
        ref.status = status
        output.append(ref)
        accepted.append(
            {
                "ref": label,
                "src": ref.src,
                "offset": ref.offset,
                "length": ref.length,
                "text": ref.text,
                "status": status,
            }
        )

    output.sort(key=lambda ref: ref.sort_key())
    return output, accepted, issues

