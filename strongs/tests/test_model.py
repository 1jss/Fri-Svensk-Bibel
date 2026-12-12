#!/usr/bin/env python3
"""Unit tests for the independent Strong's reference tool."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

import model  # noqa: E402
import sources  # noqa: E402
from books import split_chapter_reference, split_verse_reference  # noqa: E402


class TargetResolutionTests(unittest.TestCase):
    def test_code_point_offsets_for_swedish_letters(self) -> None:
        offset, length, text, warnings = model.resolve_target(
            "x åäö y", text="åäö"
        )
        self.assertEqual((offset, length, text), (2, 3, "åäö"))
        self.assertEqual(warnings, [])

    def test_duplicate_text_requires_offset(self) -> None:
        with self.assertRaises(ValueError) as context:
            model.resolve_target("son och son", text="son")
        self.assertIn("2 gånger", str(context.exception))

    def test_offset_and_length_are_validated(self) -> None:
        text = "han ska snabbt göra det"
        offset, length, actual, _warnings = model.resolve_target(
            text, text="snabbt", offset=8, length=6
        )
        self.assertEqual((offset, length, actual), (8, 6, "snabbt"))

        with self.assertRaises(ValueError):
            model.resolve_target(text, text="snabbt", offset=9, length=6)

    def test_target_word_spans_use_swedish_letters(self) -> None:
        spans = model.target_word_spans("åäö test, 3:16.")
        words = ["åäö", "test", "3:16"]
        self.assertEqual(
            [("åäö test, 3:16."[start:end]) for start, end in spans], words
        )


class FindOccurrencesTests(unittest.TestCase):
    def test_does_not_match_inside_word(self) -> None:
        self.assertEqual(model.find_occurrences("Josef", "se"), [])
        self.assertEqual(model.find_occurrences("tills", "till"), [])

    def test_matches_whole_words(self) -> None:
        self.assertEqual(model.find_occurrences("till dig", "till"), [(0, 4)])
        self.assertEqual(
            model.find_occurrences("Davids son kom", "Davids son"),
            [(0, 10)],
        )

    def test_hyphen_is_a_separator(self) -> None:
        self.assertEqual(
            model.find_occurrences("Gud-Fader", "Gud"), [(0, 3)]
        )

    def test_does_not_match_genitive(self) -> None:
        self.assertEqual(model.find_occurrences("Guds", "Gud"), [])

    def test_punctuation_only_requires_boundary_on_word_side(self) -> None:
        self.assertEqual(
            model.find_occurrences("Gud, vår Fader", "Gud,"), [(0, 4)]
        )

    def test_whole_words_false_restores_substring_matching(self) -> None:
        self.assertEqual(
            model.find_occurrences("Josef", "se", whole_words=False), [(2, 4)]
        )
        self.assertEqual(
            model.find_occurrences("tills", "till", whole_words=False),
            [(0, 4)],
        )
        self.assertEqual(
            model.find_occurrences("Guds", "Gud", whole_words=False),
            [(0, 3)],
        )

    def test_empty_target_has_no_occurrences(self) -> None:
        self.assertEqual(model.find_occurrences("Josef", ""), [])

    def test_resolve_target_text_lookup_is_word_boundary_aware(self) -> None:
        with self.assertRaises(ValueError):
            model.resolve_target("Josef", text="se")
        offset, length, text, _warnings = model.resolve_target(
            "Gud-Fader", text="Gud"
        )
        self.assertEqual((offset, length, text), (0, 3, "Gud"))

    def test_quotation_apostrophe_is_a_separator(self) -> None:
        self.assertEqual(
            model.find_occurrences("'Bered vägen'", "Bered"), [(1, 6)]
        )
        self.assertEqual(
            model.find_occurrences("'Bered vägen'", "vägen"), [(7, 12)]
        )
        offset, length, text, warnings = model.resolve_target(
            "'Bered vägen'", text="Bered"
        )
        self.assertEqual((offset, length, text), (1, 5, "Bered"))
        self.assertEqual(warnings, [])
        _offset, _length, _text, warnings = model.resolve_target(
            "'Bered vägen'", text="vägen"
        )
        self.assertEqual(warnings, [])

    def test_intra_word_apostrophe_still_joins(self) -> None:
        self.assertEqual(model.find_occurrences("rock'n'roll", "n"), [])
        self.assertEqual(model.find_occurrences("rock'n'roll", "rock"), [])
        self.assertEqual(
            model.find_occurrences("rock'n'roll", "rock'n'roll"), [(0, 11)]
        )
        _offset, _length, _text, warnings = model.resolve_target(
            "rock'n'roll", text="rock", offset=0, length=4
        )
        self.assertIn("spannen slutar inuti ett ord", warnings)

    def test_suggestions_and_sync_do_not_link_inside_words(self) -> None:
        entry = model.IndexEntry(
            testament="G",
            strongs_root="2400",
            lemma="ἰδού",
            target="se",
            count=1,
        )
        word = SimpleNamespace(
            id="G:40:1:1:1",
            testament="G",
            strongs_root="2400",
            strongs="2400",
            lemma="ἰδού",
            morph="",
            position=1,
        )
        suggestions = model.suggest_targets([entry], word, "Josef")
        self.assertEqual(suggestions[0]["text"], "se")
        self.assertEqual(suggestions[0]["occurrences"], [])

        pattern = model.SyncPattern(("G:2400",), "se", 1)
        self.assertEqual(
            model.pattern_links_for_verse(pattern, "Josef", [word]), {}
        )


class StorageTests(unittest.TestCase):
    def test_tsv_round_trip(self) -> None:
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                offset=9,
                length=5,
                text="boken",
                status="draft",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:2",
                status="empty",
            ),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nt.tsv"
            model.write_refs(path, refs)
            loaded = model.load_refs(path)
        self.assertEqual(
            [ref.to_row() for ref in loaded], [ref.to_row() for ref in refs]
        )

    def test_load_for_keys_and_replace_verse(self) -> None:
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                status="empty",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:2",
                status="empty",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=2,
                src="G:40:1:2:1",
                status="empty",
            ),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nt.tsv"
            model.write_refs(path, refs)
            only_verse_2 = model.load_refs_for_keys(path, {(40, 1, 2)})
            self.assertEqual([ref.src for ref in only_verse_2], ["G:40:1:2:1"])

            new_rows = [
                model.Reference(
                    book=40,
                    chapter=1,
                    verse=2,
                    src="G:40:1:2:1",
                    offset=0,
                    length=1,
                    text="D",
                    status="draft",
                )
            ]
            model.replace_refs(path, {(40, 1, 2)}, new_rows)
            loaded = model.load_refs(path)
            self.assertEqual(len(loaded), 3)
            verse_2 = [ref for ref in loaded if ref.verse == 2]
            self.assertEqual(len(verse_2), 1)
            self.assertEqual(verse_2[0].text, "D")
            self.assertEqual(verse_2[0].status, "draft")

    def _empty_refs(
        self, chapter: int, verse: int, positions: range
    ) -> list[model.Reference]:
        return [
            model.Reference(
                book=40,
                chapter=chapter,
                verse=verse,
                src=f"G:40:{chapter}:{verse}:{position}",
                status="empty",
            )
            for position in positions
        ]

    def test_replace_refs_preserves_numeric_src_order(self) -> None:
        refs = self._empty_refs(1, 20, range(1, 13))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nt.tsv"
            model.write_refs(path, refs)
            original = path.read_text(encoding="utf-8").splitlines(
                keepends=True
            )
            loaded = model.load_refs(path)
            changed = next(
                ref for ref in loaded if ref.src == "G:40:1:20:2"
            )
            changed.offset = 0
            changed.length = 1
            changed.text = "X"
            changed.status = "draft"
            model.replace_refs(path, {(40, 1, 20)}, loaded)
            after = path.read_text(encoding="utf-8").splitlines(keepends=True)

        self.assertEqual(after[0], original[0])
        self.assertEqual(len(after), len(original))
        positions = [
            int(line.split("\t")[3].split(":")[-1])
            for line in after[1:]
            if line.strip()
        ]
        self.assertEqual(positions, list(range(1, 13)))
        diffs = [
            index
            for index, (before, now) in enumerate(zip(original, after))
            if before != now
        ]
        self.assertEqual(diffs, [2])

    def test_replace_refs_unchanged_table_is_byte_identical(self) -> None:
        refs = self._empty_refs(1, 3, range(1, 13))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nt.tsv"
            model.write_refs(path, refs)
            original = path.read_text(encoding="utf-8")
            loaded = model.load_refs(path)
            model.replace_refs(path, {(40, 1, 3)}, loaded)
            after = path.read_text(encoding="utf-8")
        self.assertEqual(after, original)

    def test_replace_refs_keeps_multiple_verses_in_place(self) -> None:
        refs = (
            self._empty_refs(1, 1, range(1, 4))
            + self._empty_refs(1, 2, range(1, 4))
            + self._empty_refs(1, 3, range(1, 4))
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nt.tsv"
            model.write_refs(path, refs)
            original = path.read_text(encoding="utf-8").splitlines(
                keepends=True
            )
            loaded = model.load_refs(path)
            first = next(ref for ref in loaded if ref.src == "G:40:1:1:2")
            first.offset = 0
            first.length = 1
            first.text = "A"
            first.status = "draft"
            second = next(ref for ref in loaded if ref.src == "G:40:1:2:3")
            second.offset = 2
            second.length = 1
            second.text = "B"
            second.status = "draft"
            model.replace_refs(path, {(40, 1, 1), (40, 1, 2)}, loaded)
            after = path.read_text(encoding="utf-8").splitlines(keepends=True)

        diffs = [
            index
            for index, (before, now) in enumerate(zip(original, after))
            if before != now
        ]
        self.assertEqual(diffs, [2, 6])
        self.assertEqual(len(after), len(original))
        self.assertEqual(after[7:], original[7:])

    def test_replace_refs_appends_new_key_last(self) -> None:
        refs = self._empty_refs(1, 1, range(1, 3))
        new_refs = self._empty_refs(1, 9, range(1, 3))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nt.tsv"
            model.write_refs(path, refs)
            original = path.read_text(encoding="utf-8").splitlines(
                keepends=True
            )
            model.replace_refs(path, {(40, 1, 9)}, new_refs)
            after = path.read_text(encoding="utf-8").splitlines(keepends=True)

        self.assertEqual(after[: len(original)], original)
        self.assertEqual(len(after), len(original) + 2)
        self.assertEqual(
            [line.split("\t")[3] for line in after[-2:]],
            ["G:40:1:9:1", "G:40:1:9:2"],
        )

    def test_invalid_src_sort_key_does_not_crash(self) -> None:
        invalid = model.Reference(
            book=40, chapter=1, verse=1, src="inte-ett-källords-id"
        )
        second = model.Reference(
            book=40, chapter=1, verse=1, src="G:40:1:20:2"
        )
        tenth = model.Reference(
            book=40, chapter=1, verse=1, src="G:40:1:20:10"
        )
        ordered = sorted([invalid, tenth, second], key=lambda ref: ref.sort_key())
        self.assertEqual(
            [ref.src for ref in ordered],
            ["G:40:1:20:2", "G:40:1:20:10", "inte-ett-källords-id"],
        )
        self.assertEqual(invalid.src_sort_key(), (1, "inte-ett-källords-id"))

    def test_stream_writer_preserves_order(self) -> None:
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:2",
                status="empty",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                status="empty",
            ),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nt.tsv"
            model.write_refs_stream(path, refs)
            loaded = model.load_refs(path)
        self.assertEqual([ref.src for ref in loaded], [
            "G:40:1:1:2",
            "G:40:1:1:1",
        ])


class MappingIndexTests(unittest.TestCase):
    def _word(
        self,
        src: str,
        strongs_root: str = "976",
        lemma: str = "βίβλος",
        testament: str = "G",
        morph: str = "",
    ) -> SimpleNamespace:
        return SimpleNamespace(
            id=src,
            testament=testament,
            strongs_root=strongs_root,
            strongs=strongs_root,
            lemma=lemma,
            morph=morph,
        )

    def _entries(self) -> list[model.IndexEntry]:
        return [
            model.IndexEntry(
                testament="G",
                strongs_root="976",
                lemma="βίβλος",
                target="boken",
                count=2,
            ),
            model.IndexEntry(
                testament="G",
                strongs_root="976",
                lemma="βίβλος",
                target="böcker",
                count=1,
            ),
        ]

    def test_build_aggregates_only_filled_rows(self) -> None:
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                offset=9,
                length=5,
                text="boken",
                status="draft",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=2,
                src="G:40:1:2:1",
                offset=0,
                length=5,
                text="boken",
                status="reviewed",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:2",
                status="empty",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:3",
                offset=0,
                length=5,
                text="gammal",
                status="stale",
            ),
        ]
        words = {
            (40, 1, 1): [
                self._word("G:40:1:1:1"),
                self._word("G:40:1:1:2"),
                self._word("G:40:1:1:3"),
            ],
            (40, 1, 2): [self._word("G:40:1:2:1")],
        }
        entries = model.build_mapping_index(
            refs, lambda book, chapter, verse: words[(book, chapter, verse)]
        )
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual((entry.strongs_root, entry.target, entry.count), (
            "976", "boken", 2
        ))
        self.assertEqual(
            entry.examples, ("G:40:1:1:1", "G:40:1:2:1")
        )

    def test_build_groups_by_morph(self) -> None:
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                offset=0,
                length=5,
                text="boken",
                status="draft",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=2,
                src="G:40:1:2:1",
                offset=0,
                length=6,
                text="böcker",
                status="reviewed",
            ),
        ]
        words = {
            (40, 1, 1): [self._word("G:40:1:1:1", morph="N-NSF")],
            (40, 1, 2): [self._word("G:40:1:2:1", morph="N-NSM")],
        }
        entries = model.build_mapping_index(
            refs, lambda book, chapter, verse: words[(book, chapter, verse)]
        )
        self.assertEqual(
            {(entry.morph, entry.target) for entry in entries},
            {("N-NSF", "boken"), ("N-NSM", "böcker")},
        )

    def test_mapping_index_tsv_round_trip(self) -> None:
        entries = self._entries()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping-index.tsv"
            model.write_mapping_index(path, entries)
            loaded = model.load_mapping_index(path)
        self.assertEqual(
            [entry.to_row() for entry in loaded],
            [entry.to_row() for entry in sorted(entries, key=lambda e: e.sort_key())],
        )

    def test_suggestions_prefer_morph_then_root_then_lemma(self) -> None:
        entries = [
            model.IndexEntry(
                testament="G",
                strongs_root="976",
                lemma="βίβλος",
                morph="N-NSF",
                target="boken",
                count=1,
            ),
            model.IndexEntry(
                testament="G",
                strongs_root="976",
                lemma="βίβλος",
                target="böcker",
                count=99,
            ),
            model.IndexEntry(
                testament="G",
                strongs_root="3056",
                lemma="λόγος",
                morph="N-NSM",
                target="ordet",
                count=1,
            ),
            model.IndexEntry(
                testament="G",
                strongs_root="3056",
                lemma="λόγος",
                target="ord",
                count=1,
            ),
        ]

        exact = self._word("G:40:1:1:1", morph="N-NSF")
        suggestions = model.suggest_targets(entries, exact, "boken")
        self.assertEqual(suggestions[0]["text"], "boken")
        self.assertEqual(suggestions[0]["matchedBy"], "strongs+morph")

        root_only = self._word("G:40:1:1:1", morph="N-ASF")
        suggestions = model.suggest_targets(entries, root_only, "böcker")
        self.assertEqual(suggestions[0]["text"], "böcker")
        self.assertEqual(suggestions[0]["matchedBy"], "strongs")

        lemma_morph = self._word(
            "G:40:1:1:1",
            strongs_root="9999",
            lemma="λόγος",
            morph="N-NSM",
        )
        suggestions = model.suggest_targets(entries, lemma_morph, "ordet")
        self.assertEqual(suggestions[0]["text"], "ordet")
        self.assertEqual(suggestions[0]["matchedBy"], "lemma+morph")

        lemma_only = self._word(
            "G:40:1:1:1",
            strongs_root="9999",
            lemma="λόγος",
        )
        suggestions = model.suggest_targets(entries, lemma_only, "ord")
        self.assertEqual(suggestions[0]["matchedBy"], "lemma")

    def test_legacy_mapping_index_without_morph_loads(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping-index.tsv"
            path.write_text(
                "testament\tstrongs_root\tlemma\ttarget\tcount\texamples\n"
                "G\t976\tβίβλος\tboken\t2\tG:40:1:1:1\n",
                encoding="utf-8",
            )
            loaded = model.load_mapping_index(path)
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].morph, "")
        self.assertEqual(loaded[0].target, "boken")
        self.assertEqual(loaded[0].count, 2)

    def test_suggestions_prefer_strongs_root_and_find_occurrences(self) -> None:
        word = self._word("G:40:1:1:1")
        suggestions = model.suggest_targets(
            self._entries(), word, "Detta är boken med boken."
        )
        self.assertEqual(
            suggestions[0]["text"], "boken"
        )
        self.assertEqual(suggestions[0]["matchedBy"], "strongs")
        self.assertEqual(
            suggestions[0]["occurrences"],
            [
                {"offset": 9, "length": 5},
                {"offset": 19, "length": 5},
            ],
        )

    def test_suggestions_fall_back_to_lemma(self) -> None:
        word = self._word("G:40:1:1:1", strongs_root="999")
        suggestions = model.suggest_targets(self._entries(), word, "boken")
        self.assertEqual(suggestions[0]["text"], "boken")
        self.assertEqual(suggestions[0]["matchedBy"], "lemma")

    def test_no_suggestions_for_unknown_word(self) -> None:
        word = self._word("G:40:1:1:1", strongs_root="111", lemma="ἄλλος")
        self.assertEqual(model.suggest_targets(self._entries(), word, "x"), [])

    def test_suggested_status_is_valid(self) -> None:
        ref = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            offset=9,
            length=5,
            text="boken",
            status="suggested",
        )
        fsb = SimpleNamespace(
            label=lambda book, chapter, verse: f"Matt {chapter}:{verse}",
            verse_text=lambda book, chapter, verse: "Detta är boken",
        )
        loader = lambda book, chapter, verse: [
            SimpleNamespace(id="G:40:1:1:1")
        ]
        result = model.validate_refs([ref], fsb, loader)
        self.assertTrue(result.ok, [issue.message for issue in result.errors])
        self.assertEqual(result.stats["suggested"], 1)


class AcceptSuggestionsTests(unittest.TestCase):
    def _fsb(self, text: str = "Detta är boken") -> SimpleNamespace:
        return SimpleNamespace(
            label=lambda book, chapter, verse: f"Matt {chapter}:{verse}",
            verse_text=lambda book, chapter, verse: text,
        )

    def test_accept_promotes_matching_suggestions(self) -> None:
        suggested = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            offset=9,
            length=5,
            text="boken",
            status="suggested",
        )
        empty = model.Reference(
            book=40, chapter=1, verse=1, src="G:40:1:1:2", status="empty"
        )
        manual = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:3",
            offset=0,
            length=5,
            text="Detta",
            status="reviewed",
        )
        output, accepted, issues = model.accept_suggestions(
            [suggested, empty, manual], self._fsb()
        )
        by_src = {ref.src: ref for ref in output}
        self.assertEqual(by_src[suggested.src].status, "draft")
        self.assertEqual(by_src[empty.src].status, "empty")
        self.assertEqual(by_src[manual.src].status, "reviewed")
        self.assertEqual(len(accepted), 1)
        self.assertEqual(issues, [])

    def test_accept_skips_mismatching_suggestion(self) -> None:
        suggested = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            offset=9,
            length=5,
            text="Boken",
            status="suggested",
        )
        output, accepted, issues = model.accept_suggestions(
            [suggested], self._fsb()
        )
        self.assertEqual(output[0].status, "suggested")
        self.assertEqual(accepted, [])
        self.assertEqual(len(issues), 1)


class SyncPatternTests(unittest.TestCase):
    def _word(
        self,
        src: str,
        position: int,
        root: str,
        morph: str = "N-NSM",
        testament: str = "G",
    ) -> SimpleNamespace:
        return SimpleNamespace(
            id=src,
            testament=testament,
            strongs_root=root,
            strongs=root,
            lemma="",
            position=position,
            morph=morph,
        )

    def test_build_groups_article_and_head_word(self) -> None:
        article = self._word("G:40:1:1:1", 1, "3588", "T-NSM")
        noun = self._word("G:40:1:1:2", 2, "2424")
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src=article.id,
                offset=0,
                length=5,
                text="Jesus",
                status="draft",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src=noun.id,
                offset=0,
                length=5,
                text="Jesus",
                status="reviewed",
            ),
        ]
        patterns = model.build_sync_patterns(
            refs, lambda book, chapter, verse: [article, noun]
        )
        self.assertEqual(len(patterns), 1)
        self.assertEqual(patterns[0].identities, ("G:3588", "G:2424"))
        self.assertEqual(
            patterns[0].morph_identities,
            ("G:3588:T-NSM", "G:2424:N-NSM"),
        )
        self.assertEqual(patterns[0].target, "Jesus")

    def _loaded(
        self, *words: SimpleNamespace
    ) -> Callable[[int, int, int], list[SimpleNamespace]]:
        return lambda book, chapter, verse: list(words)

    def test_identity_is_function(self) -> None:
        self.assertTrue(model.identity_is_function("G:3588:T-NSM"))
        self.assertTrue(model.identity_is_function("G:1161:CONJ"))
        self.assertTrue(model.identity_is_function("G:1722:P-ASN"))
        self.assertFalse(model.identity_is_function("G:3588"))
        self.assertFalse(model.identity_is_function("G:976:N-NSF"))
        self.assertFalse(model.identity_is_function("H:7225"))
        self.assertFalse(model.identity_is_function(None))

    def test_build_excludes_single_greek_function_word_by_default(self) -> None:
        conjunction = self._word("G:40:1:1:1", 1, "1161", "CONJ")
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src=conjunction.id,
                offset=0,
                length=3,
                text="och",
                status="draft",
            )
        ]
        patterns = model.build_sync_patterns(refs, self._loaded(conjunction))
        self.assertEqual(patterns, [])

    def test_build_keeps_function_word_that_shares_span(self) -> None:
        article = self._word("G:40:1:1:1", 1, "3588", "T-NSM")
        noun = self._word("G:40:1:1:2", 2, "2424")
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src=article.id,
                offset=0,
                length=5,
                text="Jesus",
                status="draft",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src=noun.id,
                offset=0,
                length=5,
                text="Jesus",
                status="draft",
            ),
        ]
        patterns = model.build_sync_patterns(refs, self._loaded(article, noun))
        self.assertEqual(len(patterns), 1)
        self.assertEqual(patterns[0].identities, ("G:3588", "G:2424"))

    def test_build_keeps_single_hebrew_word(self) -> None:
        hebrew = self._word(
            "H:1:1:1:1", 1, "7225", morph="", testament="H"
        )
        refs = [
            model.Reference(
                book=1,
                chapter=1,
                verse=1,
                src=hebrew.id,
                offset=0,
                length=3,
                text="ord",
                status="draft",
            )
        ]
        patterns = model.build_sync_patterns(refs, self._loaded(hebrew))
        self.assertEqual(len(patterns), 1)
        self.assertEqual(patterns[0].identities, ("H:7225",))

    def test_build_can_keep_single_function_word_when_disabled(self) -> None:
        conjunction = self._word("G:40:1:1:1", 1, "1161", "CONJ")
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src=conjunction.id,
                offset=0,
                length=3,
                text="och",
                status="draft",
            )
        ]
        patterns = model.build_sync_patterns(
            refs,
            self._loaded(conjunction),
            exclude_function_only=False,
        )
        self.assertEqual(len(patterns), 1)
        self.assertEqual(patterns[0].identities, ("G:1161",))

    def test_build_keeps_wildcard_for_unlinked_word_between(self) -> None:
        article = self._word("G:40:1:1:1", 1, "3588", "T-NSM")
        adjective = self._word("G:40:1:1:2", 2, "18")
        noun = self._word("G:40:1:1:3", 3, "2424")
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src=article.id,
                offset=0,
                length=5,
                text="Jesus",
                status="draft",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src=noun.id,
                offset=0,
                length=5,
                text="Jesus",
                status="draft",
            ),
        ]
        patterns = model.build_sync_patterns(
            refs,
            lambda book, chapter, verse: [article, adjective, noun],
        )
        self.assertEqual(
            patterns[0].identities, ("G:3588", None, "G:2424")
        )

    def test_find_pattern_groups_requires_adjacency(self) -> None:
        article = self._word("G:40:1:1:1", 1, "3588", "T-NSM")
        other = self._word("G:40:1:1:2", 2, "999")
        noun = self._word("G:40:1:1:3", 3, "2424")
        identities = ("G:3588", "G:2424")
        self.assertEqual(
            model.find_pattern_groups([article, other, noun], identities), []
        )
        self.assertEqual(
            model.find_pattern_groups(
                [article, other, noun],
                ("G:3588", None, "G:2424"),
            ),
            [[article, other, noun]],
        )

    def test_find_pattern_groups_prefers_morph_and_falls_back(self) -> None:
        lexical = ("G:3588", "G:2424")
        morphological = ("G:3588:T-NSM", "G:2424:N-NSM")

        article = self._word("G:40:1:1:1", 1, "3588", "T-NSM")
        noun = self._word("G:40:1:1:2", 2, "2424", "N-NSM")
        self.assertEqual(
            model.find_pattern_groups([article, noun], lexical, morphological),
            [[article, noun]],
        )

        other_form = self._word("G:40:1:1:2", 2, "2424", "N-ASM")
        self.assertEqual(
            model.find_pattern_groups(
                [article, other_form], lexical, morphological
            ),
            [[article, other_form]],
        )

    def test_pattern_for_span_fills_both_identities(self) -> None:
        article = self._word("G:40:1:1:1", 1, "3588", "T-NSM")
        noun = self._word("G:40:1:1:2", 2, "2424", "N-NSM")
        rows = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src=article.id,
                offset=0,
                length=5,
                text="Jesus",
                status="draft",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src=noun.id,
                offset=0,
                length=5,
                text="Jesus",
                status="reviewed",
            ),
        ]
        pattern = model.pattern_for_span(
            rows, [article, noun], 0, 5, "Jesus"
        )
        self.assertIsNotNone(pattern)
        assert pattern is not None
        self.assertEqual(pattern.identities, ("G:3588", "G:2424"))
        self.assertEqual(
            pattern.morph_identities,
            ("G:3588:T-NSM", "G:2424:N-NSM"),
        )

    def test_pattern_links_many_to_one_and_repetition(self) -> None:
        article1 = self._word("G:40:1:1:1", 1, "3588", "T-NSM")
        noun1 = self._word("G:40:1:1:2", 2, "2424")
        article2 = self._word("G:40:1:1:3", 3, "3588", "T-NSM")
        noun2 = self._word("G:40:1:1:4", 4, "2424")
        pattern = model.SyncPattern(
            identities=("G:3588", "G:2424"),
            target="Jesus",
            count=2,
        )
        links = model.pattern_links_for_verse(
            pattern,
            "Jesus och Jesus",
            [article1, noun1, article2, noun2],
        )
        self.assertEqual(links[article1.id]["offset"], 0)
        self.assertEqual(links[noun1.id]["offset"], 0)
        self.assertEqual(links[article2.id]["offset"], 10)
        self.assertEqual(links[noun2.id]["offset"], 10)

    def test_apply_sync_patterns_fills_and_preserves_manual(self) -> None:
        article = self._word("G:40:1:1:1", 1, "3588", "T-NSM")
        noun = self._word("G:40:1:1:2", 2, "2424")
        pattern = model.SyncPattern(("G:3588", "G:2424"), "Jesus", 1)
        fsb = SimpleNamespace(
            label=lambda book, chapter, verse: f"Matt {chapter}:{verse}",
            verse_text=lambda book, chapter, verse: "Jesus",
        )
        refs = [
            model.Reference(
                book=40, chapter=1, verse=1, src=article.id, status="empty"
            ),
            model.Reference(
                book=40, chapter=1, verse=1, src=noun.id, status="empty"
            ),
        ]
        output, applied = model.apply_sync_patterns(
            refs,
            fsb,
            lambda book, chapter, verse: [article, noun],
            [pattern],
        )
        by_src = {ref.src: ref for ref in output}
        self.assertEqual(by_src[article.id].status, "suggested")
        self.assertEqual(by_src[noun.id].status, "suggested")
        self.assertEqual(by_src[article.id].offset, 0)
        self.assertEqual(by_src[noun.id].offset, 0)
        self.assertEqual(len(applied), 2)

        manual = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src=article.id,
            offset=0,
            length=5,
            text="Jesus",
            status="draft",
        )
        output, applied = model.apply_sync_patterns(
            [manual],
            fsb,
            lambda book, chapter, verse: [article, noun],
            [pattern],
        )
        self.assertEqual(len(applied), 1)
        self.assertEqual(applied[0]["src"], noun.id)
        by_src = {ref.src: ref for ref in output}
        self.assertEqual(by_src[article.id].status, "draft")
        self.assertEqual(by_src[noun.id].status, "suggested")

    def test_function_word_detection(self) -> None:
        self.assertTrue(
            sources.is_function_word(
                SimpleNamespace(testament="G", morph="T-NSM")
            )
        )
        self.assertTrue(
            sources.is_function_word(
                SimpleNamespace(testament="G", morph="CONJ")
            )
        )
        self.assertFalse(
            sources.is_function_word(
                SimpleNamespace(testament="G", morph="N-NSM")
            )
        )
        self.assertFalse(
            sources.is_function_word(
                SimpleNamespace(testament="H", morph="")
            )
        )


class FillRowsWithLinksTests(unittest.TestCase):
    def _words(self, *ids: str) -> list[SimpleNamespace]:
        return [SimpleNamespace(id=src) for src in ids]

    def test_overwrite_suggested_replaces_link_but_keeps_manual_rows(self) -> None:
        words = self._words(
            "G:40:1:1:1", "G:40:1:1:2", "G:40:1:1:3", "G:40:1:1:4"
        )
        rows = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                offset=0,
                length=1,
                text="X",
                status="suggested",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:2",
                offset=0,
                length=1,
                text="X",
                status="draft",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:3",
                offset=0,
                length=1,
                text="X",
                status="reviewed",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:4",
                offset=0,
                length=1,
                text="X",
                status="stale",
            ),
        ]
        links = {
            word.id: {"offset": 5, "length": 1, "text": "Y"}
            for word in words
        }
        output, applied = model.fill_rows_with_links(
            40,
            1,
            1,
            rows,
            words,
            links,
            overwrite_suggested=True,
        )
        by_src = {ref.src: ref for ref in output}
        self.assertEqual(len(output), 4)
        self.assertEqual(
            (by_src["G:40:1:1:1"].status, by_src["G:40:1:1:1"].text),
            ("suggested", "Y"),
        )
        self.assertEqual(by_src["G:40:1:1:1"].offset, 5)
        for src, status in (
            ("G:40:1:1:2", "draft"),
            ("G:40:1:1:3", "reviewed"),
            ("G:40:1:1:4", "stale"),
        ):
            self.assertEqual(by_src[src].status, status)
            self.assertEqual(by_src[src].text, "X")
            self.assertEqual(by_src[src].offset, 0)
        self.assertEqual(len(applied), 1)
        self.assertEqual(applied[0]["src"], "G:40:1:1:1")
        self.assertTrue(applied[0]["overwritten"])

    def test_repeated_overwrite_of_same_span_converges(self) -> None:
        words = self._words("G:40:1:1:1")
        rows = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                offset=0,
                length=1,
                text="X",
                status="suggested",
            )
        ]
        links = {"G:40:1:1:1": {"offset": 5, "length": 1, "text": "Y"}}
        first, first_applied = model.fill_rows_with_links(
            40, 1, 1, rows, words, links, overwrite_suggested=True
        )
        self.assertTrue(first_applied[0]["overwritten"])
        second, second_applied = model.fill_rows_with_links(
            40, 1, 1, first, words, links, overwrite_suggested=True
        )
        self.assertEqual(second_applied, [])
        self.assertEqual(
            [(ref.offset, ref.text) for ref in second], [(5, "Y")]
        )

    def test_missing_link_keeps_existing_suggestion(self) -> None:
        words = self._words("G:40:1:1:1")
        rows = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                offset=0,
                length=1,
                text="X",
                status="suggested",
            )
        ]
        output, applied = model.fill_rows_with_links(
            40,
            1,
            1,
            rows,
            words,
            {},
            overwrite_suggested=True,
        )
        self.assertEqual(
            [(ref.status, ref.offset, ref.text) for ref in output],
            [("suggested", 0, "X")],
        )
        self.assertEqual(applied, [])


class ValidationTests(unittest.TestCase):
    def _fsb(self, text: str = "Detta är boken") -> SimpleNamespace:
        return SimpleNamespace(
            label=lambda book, chapter, verse: f"Matt {chapter}:{verse}",
            verse_text=lambda book, chapter, verse: text,
        )

    def _source_loader(self):
        return lambda book, chapter, verse: [
            SimpleNamespace(id="G:40:1:1:1"),
            SimpleNamespace(id="G:40:1:1:2"),
        ]

    def _validate(self, refs, text="Detta är boken", strict=False):
        return model.validate_refs(
            refs, self._fsb(text), self._source_loader(), strict=strict
        )

    def test_valid_draft_reference(self) -> None:
        ref = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            offset=9,
            length=5,
            text="boken",
            status="draft",
        )
        result = self._validate([ref])
        self.assertTrue(result.ok, [issue.message for issue in result.errors])
        self.assertEqual(result.stats["source_words_with_row"], 1)
        self.assertEqual(result.stats["target_words_covered"], 1)

    def test_empty_row_is_valid(self) -> None:
        ref = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            status="empty",
        )
        result = self._validate([ref])
        self.assertTrue(result.ok, [issue.message for issue in result.errors])
        self.assertEqual(result.stats["empty"], 1)

    def test_draft_without_target_is_an_error(self) -> None:
        ref = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            status="draft",
        )
        result = self._validate([ref])
        self.assertFalse(result.ok)
        self.assertTrue(any("kräver ett målspann" in issue.message for issue in result.errors))

    def test_suggested_without_target_is_an_error(self) -> None:
        ref = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            status="suggested",
        )
        result = self._validate([ref])
        self.assertFalse(result.ok)
        self.assertTrue(any("kräver ett målspann" in issue.message for issue in result.errors))

    def test_stale_mismatch_is_an_error_for_draft(self) -> None:
        ref = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            offset=9,
            length=5,
            text="Boken",
            status="draft",
        )
        result = self._validate([ref])
        self.assertFalse(result.ok)
        self.assertTrue(any("stale" in issue.message for issue in result.errors))

    def test_marked_stale_mismatch_is_only_a_warning(self) -> None:
        ref = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            offset=9,
            length=5,
            text="Boken",
            status="stale",
        )
        result = self._validate([ref])
        self.assertTrue(result.ok)
        self.assertTrue(any("känd stale" in issue.message for issue in result.warnings))

    def test_stale_status_with_matching_text_warns(self) -> None:
        ref = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            offset=9,
            length=5,
            text="boken",
            status="stale",
        )
        result = self._validate([ref])
        self.assertTrue(result.ok)
        self.assertTrue(any("texten matchar" in issue.message for issue in result.warnings))

    def test_empty_and_target_cannot_coexist(self) -> None:
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                offset=9,
                length=5,
                text="boken",
                status="draft",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                status="empty",
            ),
        ]
        result = self._validate(refs)
        self.assertFalse(result.ok)
        self.assertTrue(
            any("både tom rad" in issue.message for issue in result.errors)
        )

    def test_multiple_spans_for_one_source_word_are_allowed(self) -> None:
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                offset=0,
                length=8,
                text="Detta är",
                status="draft",
            ),
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                offset=9,
                length=5,
                text="boken",
                status="draft",
            ),
        ]
        result = self._validate(refs)
        self.assertTrue(result.ok, [issue.message for issue in result.errors])

    def test_duplicate_rows_are_an_error(self) -> None:
        ref = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            offset=9,
            length=5,
            text="boken",
            status="draft",
        )
        duplicate = model.Reference(
            book=40,
            chapter=1,
            verse=1,
            src="G:40:1:1:1",
            offset=9,
            length=5,
            text="boken",
            status="draft",
        )
        result = self._validate([ref, duplicate])
        self.assertFalse(result.ok)
        self.assertTrue(any("dubbelrad" in issue.message for issue in result.errors))

    def test_missing_row_warns(self) -> None:
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                status="empty",
            )
        ]
        result = self._validate(refs)
        self.assertTrue(result.ok)
        self.assertEqual(result.stats["source_words_missing"], 1)
        self.assertTrue(any("saknar rad" in issue.message for issue in result.warnings))

    def test_strict_promotes_warnings(self) -> None:
        refs = [
            model.Reference(
                book=40,
                chapter=1,
                verse=1,
                src="G:40:1:1:1",
                status="empty",
            )
        ]
        result = self._validate(refs, strict=True)
        self.assertFalse(result.ok)


class SourceLoadingTests(unittest.TestCase):
    def test_greek_source_words_for_matt_1_1(self) -> None:
        words = sources.source_words_for_ref(40, 1, 1)
        self.assertEqual(len(words), 8)
        self.assertEqual(words[0].id, "G:40:1:1:1")
        self.assertTrue(words[0].form.startswith("Β"))
        self.assertTrue(words[0].form.endswith("λος"))
        self.assertTrue(words[0].lemma.startswith("β"))
        self.assertEqual(words[0].strongs_root, "976")
        self.assertEqual(words[0].morph, "N-NSF")

    def test_hebrew_source_words_for_gen_1_1(self) -> None:
        words = sources.source_words_for_ref(1, 1, 1)
        self.assertEqual(len(words), 7)
        self.assertEqual(words[0].id, "H:1:1:1:1")
        self.assertEqual(words[0].display_strongs, "H7225G")

    def test_book_reference_parsing(self) -> None:
        self.assertEqual(split_verse_reference("Matt 1:1"), ("Matt", 1, 1))
        self.assertEqual(
            split_verse_reference("1 Johannes 3:5"), ("1 Johannes", 3, 5)
        )
        self.assertEqual(split_chapter_reference("1 Mose 1"), ("1 Mose", 1))

    def test_fsb_resolves_swedish_names(self) -> None:
        fsb = sources.load_fsb()
        self.assertEqual(fsb.resolve_verse_ref("Matt 1:1"), (40, 1, 1))
        self.assertEqual(fsb.resolve_verse_ref("1 Mose 1:1"), (1, 1, 1))
        self.assertEqual(fsb.resolve_verse_ref("Ps 23:1"), (19, 23, 1))


if __name__ == "__main__":
    unittest.main()
