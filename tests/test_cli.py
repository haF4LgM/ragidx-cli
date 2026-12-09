import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from ragidx.cli import main


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.notes = self.root / 'notes'
        self.notes.mkdir()
        (self.notes / 'ssh.md').write_text(
            '# SSH config\nSet Host and IdentityFile.\n',
            encoding='utf-8',
        )
        self.db = self.root / 'idx.db'

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, argv):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_build_then_query_json(self):
        code, output, _ = self.run_cli(['build', str(self.notes), '--db', str(self.db)])
        self.assertEqual(code, 0)
        self.assertIn('indexed 1 notes', output)

        code, output, _ = self.run_cli(
            ['query', 'ssh host', '--db', str(self.db), '--top', '1', '--json']
        )
        self.assertEqual(code, 0)
        payload = json.loads(output)
        self.assertEqual(payload[0]['path'], 'ssh.md')
        self.assertEqual(payload[0]['title'], 'SSH config')

    def test_empty_query_prints_no_matches(self):
        self.run_cli(['build', str(self.notes), '--db', str(self.db)])
        code, output, _ = self.run_cli(['query', 'the and', '--db', str(self.db)])
        self.assertEqual(code, 0)
        self.assertIn('no matches', output)

    def test_missing_index_returns_two(self):
        code, _, err = self.run_cli(
            ['query', 'ssh', '--db', str(self.root / 'missing.db')]
        )
        self.assertEqual(code, 2)
        self.assertIn('index not found', err)
