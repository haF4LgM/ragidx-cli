import tempfile
import unittest
from pathlib import Path

from ragidx.store import build_index, collect_notes, query_index, tokenize


class TokenizeTests(unittest.TestCase):
    def test_lowercases_and_splits(self):
        self.assertEqual(tokenize('SSH Config'), ['ssh', 'config'])

    def test_drops_stopwords_and_short_tokens(self):
        self.assertEqual(tokenize('the a x ssh and key'), ['ssh', 'key'])


class CollectNotesTests(unittest.TestCase):
    def test_reads_supported_files_and_titles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'ssh.md').write_text('# SSH setup\nUse a key.\n', encoding='utf-8')
            (root / 'notes.txt').write_text('plain notes\n', encoding='utf-8')
            (root / 'image.png').write_bytes(b'not text')
            notes = collect_notes(root)
            self.assertEqual([note[0] for note in notes], ['notes.txt', 'ssh.md'])
            self.assertEqual(notes[1][1], 'SSH setup')


class IndexQueryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.notes = self.root / 'notes'
        self.notes.mkdir()
        self.db = self.root / 'idx.db'
        (self.notes / 'ssh.md').write_text(
            '# SSH config\nSet Host and IdentityFile for the bastion.\n',
            encoding='utf-8',
        )
        (self.notes / 'python.md').write_text(
            '# Python notes\nUse pathlib to list files.\n',
            encoding='utf-8',
        )
        (self.notes / 'cooking.md').write_text(
            '# Bread\nMix flour and water.\n',
            encoding='utf-8',
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_index_counts_notes(self):
        self.assertEqual(build_index(self.notes, self.db), 3)

    def test_query_ranks_matching_note_first(self):
        build_index(self.notes, self.db)
        results = query_index(self.db, 'ssh host config', top_k=3)
        self.assertEqual(results[0]['path'], 'ssh.md')
        self.assertIn('bastion', results[0]['snippet'])

    def test_top_k_limits_results(self):
        build_index(self.notes, self.db)
        results = query_index(self.db, 'ssh python bread', top_k=2)
        self.assertEqual(len(results), 2)

    def test_empty_query_returns_empty_list(self):
        build_index(self.notes, self.db)
        self.assertEqual(query_index(self.db, 'the and', top_k=3), [])

    def test_missing_index_raises(self):
        with self.assertRaises(FileNotFoundError):
            query_index(self.root / 'missing.db', 'ssh')

    def test_rebuild_replaces_old_documents(self):
        build_index(self.notes, self.db)
        (self.notes / 'cooking.md').unlink()
        self.assertEqual(build_index(self.notes, self.db), 2)
        results = query_index(self.db, 'bread', top_k=3)
        self.assertEqual(results, [])
