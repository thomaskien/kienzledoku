"""Reproduce the Windows installer failures with synthetic, deliberately sensitive input."""
import ast
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import installer
from installer import windows_core as core, windows_diagnostics as diag


def unpack(blob):
    with ZipFile(io.BytesIO(blob)) as archive:
        return {k:json.loads(archive.read(k)) for k in archive.namelist() if k.endswith('.json')}


class FailureTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.public=self.base/'public'
        self.support=self.base/'support'

    def test_incomplete_service_does_not_guess_which_part_is_missing(self):
        for config,disk,service in ((True,False,True),(False,True,True),(False,False,True),(True,True,False)):
            meta=dict(file='Migration.ps1',line=69,kind='RuntimeException',inventory=dict(
                service=service,config=config,disk=disk,managed=True,token='SECRET'))
            status=dict(stage='windows',phase='ready',diagnostic=meta,
                        error='Der eingerichtete Dienst ist unvollständig. SECRET')
            files=unpack(diag.archive(core.VERSION,None,status,{},[]))
            report=files['Fehler.json']
            self.assertEqual('SERVICE_INCOMPLETE',files['Setup.json']['Fehlercode'])
            self.assertEqual('windows',files['Setup.json']['Phase'])
            self.assertEqual(report['Fehlt'],[diag.PARTS[k] for k in diag.PARTS if not meta['inventory'][k]])
            self.assertNotIn('SECRET',str(files))
        old=dict(stage='windows',line=64,error='Der eingerichtete Dienst ist unvollständig.')
        self.assertNotIn('Fehlt',diag.failure_record(old,None,None,None))

    def test_first_failure_survives_retry_restart_legacy_files_and_redaction(self):
        with patch.dict(os.environ,LOCALAPPDATA=str(self.base)):
            wizard=core.Installer()
        wizard.support=self.support
        wizard.update(stage='service',running=True)
        wizard.finish_failure('Install',attempt='a'*32,helper_exit=1,error=(
            'Systemeinrichtung, Zeile 490 • WSL SECRET\nExitcode 1\n'
            'File "/opt/SECRET/installer/linux_system.py", line 81, in connect\n'
            'Connect • --suite-apply fehlgeschlagen. SECRET'),
            details='SECRET WizardBridge.ps1 (Zeile 250)')
        state=wizard.snapshot()
        self.assertTrue(state['saved_failure'])
        self.assertFalse(state['running'])
        self.assertNotIn('SECRET',next((self.support/'Fehler').glob('*.json')).read_text())
        wizard.finish_failure('Install',attempt='b'*32,error='Zugriff verweigert SECRET')
        for n in ('a','c','d','e'):
            folder=self.public/(n*32)
            folder.mkdir(parents=True)
            (folder/'result.json').write_text(json.dumps(dict(ok=n=='d',stage='windows',line=64,
                error='Der eingerichtete Dienst ist unvollständig. SECRET')))
        (self.public/('e'*32)/'result.json').write_text('{')
        secret=self.base/'secret'
        secret.write_text('{"ok":false,"error":"SECRET"}')
        (self.public/('f'*32)).mkdir()
        (self.public/('f'*32)/'result.json').hardlink_to(secret)
        records=diag.history(self.support,self.public)
        self.assertEqual(len(records),3)
        saved={r['Vorgang']:r for r in records}['a'*32]
        self.assertEqual((saved['Connect'],saved['Zeile'],saved['linux_system.py'],saved['WizardBridge-Zeile']),
                         ('--suite-apply',490,81,250))
        self.assertEqual(saved['Exitcode'],1)
        records[0]['Meldung']='SECRET'
        files=unpack(diag.archive(core.VERSION,None,dict(history_only=True),{},[],records))
        self.assertNotIn('SECRET',str(files))
        self.assertEqual(len(files['Fehlerverlauf.json']),3)
        self.assertNotIn('Erfolg',files['Setup.json'])
        legacy=diag.history(self.base/'gone',self.public)
        self.assertEqual(len(legacy),2)
        self.assertTrue(all('Version' not in row and 'Dateizeit' in row['Quelle'] for row in legacy))

    def test_unknown_exception_and_full_disk(self):
        with patch.dict(os.environ,LOCALAPPDATA=str(self.base)):
            wizard=core.Installer()
        with patch.object(diag,'remember',side_effect=OSError('full')):
            wizard.finish_failure('Install',error='unknown SECRET',helper_exit=5,
                diagnostic=dict(file='Admin.ps1',line=998,kind='IOException',hresult='0x80070070'))
        state=wizard.snapshot()
        self.assertFalse(state['saved_failure'])
        self.assertEqual(state['error'],'unknown SECRET')
        files=unpack(diag.archive(core.VERSION,None,state,{},[]))
        self.assertNotIn('SECRET',str(files))
        self.assertTrue(files['Setup.json']['Fehlercode'])
        failure=files['Fehler.json']
        self.assertEqual((failure['Zeile'],failure['Typ'],failure['HRESULT'],failure['Helfer-Exitcode']),
                         (998,'IOException','0x80070070',5))

    def test_wsl_connect_preserves_revision_and_only_exports_known_errors(self):
        source=Path(__file__).resolve().parents[1]/'server-windows/windows/suite_wsl.py'
        program=next(n.value.value for n in ast.walk(ast.parse(source.read_text())) if isinstance(n,ast.Assign)
                     and getattr(n.targets[0],'id',None)=='program')
        for reason,expected in [('Die Zertifikatsprüfung ist nicht mehr aktuell. Bitte Verbindung erneut prüfen.','TLS_REVIEW'),
                                ('Keine Schreibrechte im Konfigurationsordner. Administratorrechte prüfen.','CONNECT_WRITE'),
                                ('Die Konfiguration wurde inzwischen geändert. Bitte neu laden.','CONNECT_CONFLICT'),
                                ('unbekannt','CONNECT_APPLY')]:
            system=types.SimpleNamespace(CONNECT='connect',strict=json.loads)
            def main():
                plan=system.connect(['--suite-plan'],dict(changes=[]))
                system.connect(['--suite-apply'],dict(revision=plan['revision']))
            system.main=main
            calls=[subprocess.CompletedProcess([],0,b'{"revision":"abc"}'),
                   subprocess.CompletedProcess([],7,b'',('SECRET '+reason).encode())]
            with patch.object(installer,'linux_system',system,create=True),patch.object(sys,'argv',['-c','dummy']), \
                    patch.object(sys,'path',list(sys.path)),patch.dict(os.environ,KD_SUMUP_INPUT='{}'), \
                    patch.object(subprocess,'run',side_effect=calls) as run:
                with self.assertRaises(ValueError) as err:exec(program,{})
                self.assertEqual(json.loads(run.call_args.kwargs['input']),{'revision':'abc'})
                self.assertEqual(run.call_count,2)
                self.assertNotIn('SECRET',str(err.exception))
                rec=diag.failure_record(dict(error=str(err.exception)),None,None,None)
                self.assertEqual((rec['Fehlercode'],rec['Connect-Exitcode']),(expected,7))
