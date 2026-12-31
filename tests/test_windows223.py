"""Windows diagnostic ZIP and verify-stage regressions. All data is synthetic."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from installer import windows_diagnostics as diag
from installer.windows_core import VERSION


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for folder in ('Config', 'Logs'):
            (self.root / folder).mkdir()
        self.log = self.root / 'Logs/installation.log'

    def test_whole_logs_on_failure_and_after_restart(self):
        raw = ('[2026-12-31 10:11:12] start\n' + 'installing tiktoken==0.11.0\n'*22000 +
               'Authorization: Bearer LEAK_1\r\nCookie: LEAK_2\n--password LEAK_3\n'
               '{"access_token":"LEAK_4"}\nhttps://local/?code=LEAK_5\n'
               'hf_LEAK_6\nsk-LEAK_7\nhttps://admin:LEAK_8@example.test/test\n'
               '-----BEGIN PRIVATE KEY-----\nLEAK_9\n-----END PRIVATE KEY-----\n'
               'api_key=LEAK_10\n{"transcript": "LEAK_11"}\n'
               'File "/opt/kienzledoku-server/installer/verify.py", line 204, in main\n'
               'HTTP Error 502: Bad Gateway\nlast')
        self.log.write_bytes(raw.encode())
        (self.root/'Logs/service.log').write_text('service start\npassword=LEAK_12\nend')
        (self.root/'Config/installation.log').write_text('configuration\nCookie: LEAK_13')
        (self.root/'Config/client.token').write_text('LEAK_14')
        (self.root/'Logs/other.log').write_text('LEAK_15')
        history = self.root/'history.zip'
        with patch.object(diag,'shell',side_effect=[str(history),'{}']),patch.object(
                diag.windows_logs,'machine_root',return_value=self.root):
            diag.save('mock',VERSION,dict(history_only=True),None,'127.0.0.1',[])
        status = dict(stage='service',phase='verify',error=raw[-141:])
        for data in (history.read_bytes(),diag.archive(VERSION,self.root,status,{},[])):
            with ZipFile(io.BytesIO(data)) as z:
                self.assertIsNone(z.testzip())
                self.assertNotIn(b'LEAK_',b''.join(z.read(n) for n in z.namelist()))
                self.assertIn(b'service start',z.read('Logs/service.log'))
                self.assertIn(b'configuration',z.read('Config/installation.log'))
                filtered = z.read('Logs/installation.log').decode()
                self.assertEqual(len(filtered.splitlines()),len(raw.splitlines()))
                self.assertEqual(filtered.count('tiktoken'),22000)
                self.assertIn('] start',filtered)
                self.assertTrue(filtered.endswith('last'))
                self.assertIn('verify.py", line 204',filtered)
                if 'Fehler.json' in z.namelist():
                    fault=json.loads(z.read('Fehler.json'))
                    self.assertEqual((fault['Fehlercode'],fault['verify.py']),('HTTP 502',204))
        self.assertEqual(self.log.read_bytes(),raw.encode())

    def test_linked_files_are_skipped(self):
        payload=self.root/'unknown'
        payload.write_text('LEAK')
        self.log.hardlink_to(payload)
        (self.root/'Logs/service.log').symlink_to(payload)
        with ZipFile(io.BytesIO(diag.archive(VERSION,self.root,{}, {},[]))) as z:
            self.assertNotIn('Logs/installation.log',z.namelist())
            self.assertNotIn('Logs/service.log',z.namelist())
            self.assertNotIn(b'LEAK',b''.join(z.read(n) for n in z.namelist()))

    def test_verify_failure_roundtrip(self):
        msg = ('Systemeinrichtung, Zeile 504 • Prüfung Dokumentation • Modell qwen4-q4 • Durchlauf 3 '
               '• Ungültige Chatvorlage • HTTP 502 • Backend HTTP 400 • Ursache=template • GPU0=7123/16375MiB')
        state=dict(error=msg,stage='service',phase='verify',attempt='f'*32)
        diag.remember(self.root,VERSION,state)
        records=diag.history(self.root,self.root/'unused')
        with ZipFile(io.BytesIO(diag.archive(VERSION,self.root,state,{},[],records))) as z:
            for err in (json.loads(z.read('Fehler.json')),json.loads(z.read('Fehlerverlauf.json'))[0]):
                self.assertEqual([err[k] for k in ('Prüfung','Modell','Durchlauf','Ursache','Fehlercode','Backend-HTTP','VRAM')],
                    ['Dokumentation','qwen4-q4',3,'template','HTTP 502',400,['GPU0=7123/16375MiB']])
