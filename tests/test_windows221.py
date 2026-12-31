"""Synthetic migration diagnostics. Do not query or change a real workstation."""
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from installer import windows_diagnostics as diag


class Windows221(unittest.TestCase):
    def archive(self, raw):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)
            (base/'Logs').mkdir()
            (base/'Logs/migration.json').write_text(raw)
            status=dict(stage='service',phase='migration',
                        error='Wsl/Service/RegisterDistro/MountDisk/HCS/E_ACCESSDENIED secret-user')
            data=diag.archive('2.2.1',base,status,{},[])
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                content={k:z.read(k).decode('utf8') for k in z.namelist()}
                self.assertNotIn('secret-user',str(content))
                self.assertNotIn('S-1-5-',str(content))
                return content

    def test_scoped_acl_and_failure(self):
        raw=dict(Version='2.7.3.0',Owner=True,PreviousOwner=False,Modify=True,WriteDac=True,
                 PreviousWriteDac=False,PreviousModify=True,Check='verified',Lock='held',
                 Registration='absent',Copy='reuse',Code='E_ACCESSDENIED',System=True,Admins=True,
                 Account='S-1-5-21-99',Request='secret-user',Path=r'C:\Users\secret-user',Hash='secret-user')
        data=self.archive(json.dumps(raw))
        setup=json.loads(data['Setup.json'])
        self.assertEqual(setup['Phase'],'migration')
        self.assertEqual(setup['Fehlercode'],'E_ACCESSDENIED')
        detail=json.loads(data['WSL-Migration.json'])
        self.assertEqual(detail['WSL'],'2.7.3.0')
        self.assertTrue(detail['WriteDac'])
        self.assertFalse(detail['PreviousWriteDac'])
        self.assertEqual(detail['Copy'],'reuse')
        self.assertNotIn('Account',detail)

    def test_untrusted_or_truncated_report(self):
        for raw in ('{','{}','[]',json.dumps(dict(Version='secret-user',Check='secret-user',
                 Owner=1,Lock=['secret-user'],Modify='true',Code='E_ACCESSDENIED secret-user'))):
            self.assertNotIn('WSL-Migration.json',self.archive(raw))

    def test_packaged_setup_has_single_gated_import(self):
        root=Path(__file__).resolve().parents[1]
        migration=(root/'server-windows/windows/Migration.ps1').read_text(encoding='utf-8-sig')
        bridge=(root/'windows/WizardBridge.ps1').read_text(encoding='utf-8-sig')
        service=(root/'server-windows/windows/Service.ps1').read_text(encoding='utf-8-sig')
        admin=(root/'windows/Admin.ps1').read_text(encoding='utf-8-sig')
        for s in (migration,bridge,service,admin):
            self.assertNotIn('--unregister',s)
            self.assertNotIn('--shutdown',s)
        self.assertNotIn('--import-in-place',service)
        self.assertIn("Invoke-WslManagement @('--import-in-place','kienzledoku-server',$Path)",migration)
        self.assertIn('$permit.Boot -eq $boot',migration)
        self.assertLess(service.index('Initialize-KdServiceDisk'),service.index('Assert-BefundwandServices'))
        self.assertLess(service.index('Assert-BefundwandServices'),service.index('Ready=$true'))
        self.assertIn('$inactive.Boot -eq $last.Boot',bridge)
        self.assertIn('if($oldRunning -and $oldStopped -and $safeToRestore)',bridge)
        self.assertLess(admin.index('Wait-KdDiskProbe'),admin.index("Save-KdMigration $transfer 'accepted'"))
        self.assertNotIn('Copy-Item -LiteralPath $old.FullName',admin)
