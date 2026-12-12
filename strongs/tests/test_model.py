#!/usr/bin/env python3
"""Unit tests for the independent Strong's reference tool."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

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
    ) -> SimpleNamespace:
        return SimpleNamespace(
            id=src,
            testament=testament,
            strongs_root=strongs_root,
            strongs=strongs_root,
            lemma=lemma,
        )

    def _entries(self) -> list[model.IndexEntry]:
        return [
            model.IndexEntry("G", "976", "βίβλος", "boken", 2),
            model.IndexEntry("G", "976", "βίβλος", "böcker", 1),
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

    def test_suggestions_prefer_strongs_root_and_find_occurrences(self) -> None:
        word = self._word("G:40:1:1:1")
        suggestions = model.suggest_targets(
            self._entries(), word, "Detta är boken med boken."
        )
        self.assertEqual(
            suggestions[0]["text"], "boken"
        )
        self.assertEqual(suggestions[0]["matchedBy"], "strongs_root")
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
        self.assertEqual(patterns[0].target, "Jesus")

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
