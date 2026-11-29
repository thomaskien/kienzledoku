"""Exercise component registration and ownership of the shared Linux command."""
from pathlib import Path
import tempfile
import unittest

from linux import install_bench as bench


ROOT = Path(__file__).resolve().parents[1]


class BenchRegistrationTests(unittest.TestCase):
    def setUp(self):
        self.prefix = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def register(self, action, owner):
        bench.register(action, owner, ROOT, self.prefix)

    def test_command_remains_until_last_component_is_removed(self):
        command = self.prefix/'bin/kienzlebench'
        for owner in ('client-1000', 'server', 'client-1001', 'server'):
            self.register('install', owner)
        self.assertTrue(command.is_symlink())
        for owner in ('server', 'server', 'client-1000'):
            self.register('remove', owner)
            self.assertTrue(command.is_file())
        self.register('remove', 'client-1001')
        self.assertFalse(command.is_symlink())
        self.assertFalse((self.prefix/'lib/kienzledoku-bench').exists())

    def test_foreign_command_and_broken_symlink_are_preserved(self):
        command = self.prefix/'bin/kienzlebench'
        command.parent.mkdir()
        command.write_text('other tool')
        with self.assertRaises(ValueError):
            self.register('install', 'server')
        self.assertEqual(command.read_text(), 'other tool')
        command.unlink()
        command.symlink_to(self.prefix/'missing')
        with self.assertRaises(ValueError):
            self.register('install', 'server')
        self.assertEqual(command.readlink(), self.prefix/'missing')
