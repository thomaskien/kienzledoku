"""Exercise native Linux migration, including an independently installed VAD hook."""
from contextlib import ExitStack
import difflib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_commander_patch import WHISPER, DIAR

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("linux_patch_workers",
    ROOT / "server-windows/linux/runtime/kienzledoku_commander/patch_workers.py")
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class LinuxVadTests(unittest.TestCase):
    def setUp(self):
        resources = self.enterContext(ExitStack())
        self.root = Path(resources.enter_context(tempfile.TemporaryDirectory()))
        self.paths = {role: self.root / (role + '.py') for role in ('whisper', 'diar')}
        self.paths['whisper'].write_bytes(WHISPER)
        self.paths['diar'].write_bytes(DIAR)
        self.backup = self.root / 'worker-backup'
        self.vad = WHISPER.replace(b'app = FastAPI', b'vad_enabled = True\napp = FastAPI')
        self.hooked = worker.transform('whisper', self.vad)
        self.delta = self.root / 'vad.patch'
        self.delta.write_text(''.join(difflib.unified_diff(WHISPER.decode().splitlines(True),
            self.vad.decode().splitlines(True), 'basic_server.py', 'basic_server.py')))
        resources.enter_context(patch.multiple(worker,
            HASHES={'whisper': worker.digest(WHISPER), 'diar': worker.digest(DIAR)},
            STOCK_HOOKED=worker.digest(worker.transform('whisper', WHISPER)),
            VAD_BASE=worker.digest(self.vad), VAD_HOOKED=worker.digest(self.hooked)))

    def apply(self, check=False):
        return worker.apply(self.paths, self.backup, check=check, vad_patch=self.delta)

    def snapshot(self):
        return {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}

    def test_fresh_or_previous_standard_worker_gets_vad(self):
        self.apply(check=True)
        self.assertFalse(self.backup.exists())
        self.apply()
        self.assertEqual(self.paths['whisper'].read_bytes(), self.hooked)
        worker.rollback(self.backup)
        self.assertEqual(self.paths['whisper'].read_bytes(), WHISPER)
        worker.apply(self.paths, self.backup)
        self.apply()
        self.assertEqual(self.paths['whisper'].read_bytes(), self.hooked)
        self.assertEqual(self.apply(), 'bereits installiert')

    def test_adoption_preserves_external_vad_and_first_backup(self):
        worker.apply(self.paths, self.backup)
        self.paths['whisper'].write_bytes(self.hooked)
        self.paths['diar'].write_bytes(DIAR)
        before = self.snapshot()
        self.apply(check=True)
        self.assertEqual(self.snapshot(), before)
        self.apply()
        self.assertEqual(self.paths['whisper'].read_bytes(), self.hooked)
        self.assertEqual(self.paths['diar'].read_bytes(), worker.transform('diar', DIAR))
        self.assertEqual((self.backup/'whisper.original').read_bytes(), WHISPER)
        self.assertEqual(self.apply(), 'bereits installiert')
        worker.rollback(self.backup)
        self.assertEqual(self.paths['whisper'].read_bytes(), self.vad)
        self.apply()
        self.assertEqual(self.paths['whisper'].read_bytes(), self.hooked)

    def test_drift_on_either_role_leaves_every_file_intact(self):
        worker.apply(self.paths, self.backup)
        for role in self.paths:
            with self.subTest(role=role):
                live = self.paths[role].read_bytes()
                self.paths[role].write_bytes(live+b'\n# unmanaged\n')
                before = self.snapshot()
                with self.assertRaises(ValueError):
                    self.apply()
                self.assertEqual(self.snapshot(), before)
                self.paths[role].write_bytes(live)

    def test_external_vad_requires_the_matching_old_manifest(self):
        worker.apply(self.paths, self.backup)
        self.paths['whisper'].write_bytes(self.hooked)
        path = self.backup/'manifest.json'
        manifest = json.loads(path.read_text())
        manifest['whisper']['patch_revision'] = 'other'
        path.write_text(json.dumps(manifest))
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(self.snapshot(), before)

    def test_vad_base_before_first_commander_install(self):
        self.paths['whisper'].write_bytes(self.vad)
        self.apply()
        worker.rollback(self.backup)
        self.assertEqual(self.paths['whisper'].read_bytes(), self.vad)
