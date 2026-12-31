"""Linux suite 2.1.3. Temporary files, no real system services."""
from contextlib import ExitStack, redirect_stdout
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

from installer import linux_adoption as adoption, linux_system as admin
from installer.linux_plan import plan
from installer.linux_package import PackageError


class Handoff(unittest.TestCase):
    def test_keep_nonstandard_port_and_no_legacy_settings(self):
        inventory = {"datenpflege.server": {"publicUrl": "https://10.2.1.3:9100",
                     "allowedNetworks": "10.2.1.4/32", "port": 9100, "bind": "10.2.1.3"}}
        p = plan({"intent": "update", "server": {"datenpflege": {"workstations": []}}}, inventory)
        self.assertEqual(p["listeners"][0]["port"], 9100)
        self.assertEqual(p["actions"][0]["settings"], {"allowedNetworks": "10.2.1.4/32"})
        self.assertEqual(p["roles"], [{"module":"datenpflege", "role":"service", "enabled":True}])

    def test_management_access(self):
        def access(**options):
            p = plan({"server": {"datenpflege": dict(publicUrl="https://10.1.2.3", **options)}})
            return p["actions"][0]["settings"]["allowedNetworks"]
        self.assertEqual(access(), "")
        self.assertEqual(access(allowedNetworks=""), "")
        self.assertEqual(access(allowedNetworks="10.1.1.3,192.168.3.0/24"),"10.1.1.3/32,192.168.3.0/24")
        for value in ("0.0.0.0/0","8.8.8.8","10.1.1.1\nRequire all granted", " ", [], False, None):
            with self.assertRaises(ValueError):
                access(allowedNetworks=value)

    def test_confirm_single_installation(self):
        for name, version, option in [("sumup","1.4.1","adoptExisting"),("sumup","1.5","adoptExisting"),
                                      ("datenpflege","1.0","migrateStandalone"),("datenpflege","1.0.2","migrateStandalone"),
                                      ("datenpflege","1.1.0","migrateStandalone"),("datenpflege","1.1.1","migrateStandalone")]:
            info = dict(status="present", managed=False, installedVersion=version,
                        configured=True, installation="standalone")
            with self.assertRaises(ValueError):
                adoption.adoption(info, name, "update", {}, lambda _:False)
            self.assertEqual(adoption.adoption(info,name,"install",{},lambda _:True),("update",{option:True}))
            self.assertEqual(adoption.adoption(dict(info,managed=True),name,"update",{},None),("update",{}))
            with self.assertRaises(ValueError):
                adoption.adoption(dict(info,installedVersion="9.5"),name,"update",{},lambda _:True)

    def test_exact_retry_only_on_own_certificate(self):
        entry = dict(schema=1,id="sumup",role="server",version="1.5.2")
        task = dict(key="sumup.server",settings={"publicUrl":"https://10.1.1.5:8446"})
        info = dict(status="present",managed=False,installedVersion="1.4.1",configured=True)
        for code in ("foreign_file","certificate_mismatch"):
            with patch.object(admin, "tty_confirm", return_value=True), patch.object(admin,"renew_sumup") as renew, \
                patch.object(admin,"invoke",side_effect=[info,PackageError("conflict",code),dict(status="unchanged")]) as run:
                if code=="foreign_file":
                    with self.assertRaises(PackageError):
                        admin.run_adapter(None,entry,task,"update",None)
                    renew.assert_not_called()
                else:
                    admin.run_adapter(None,entry,task,"update",None)
                    renew.assert_called_once()
                    self.assertTrue(run.call_args.args[2]["settings"]["adoptExisting"])
                    self.assertEqual(run.call_args_list[1].args[2], run.call_args.args[2])


@unittest.skipUnless(shutil.which("openssl"),"OpenSSL required")
class Certificate(unittest.TestCase):
    def setUp(self):
        ctx = ExitStack()
        self.addCleanup(ctx.close)
        self.root=Path(ctx.enter_context(tempfile.TemporaryDirectory())).resolve()
        ctx.enter_context(redirect_stdout(io.StringIO()))
        ctx.enter_context(patch.object(adoption, "SUMUP", self.root))
        ctx.enter_context(patch.object(admin,"STATE",self.root/"state"))
        ctx.enter_context(patch.object(admin,"ensure_folder",side_effect=lambda d,*x:d.mkdir(parents=True,exist_ok=True)))
        self.tx=admin.Transaction("kd"+"a"*24)
        self.key=self.root/"server.key"
        self.crt=self.root/"server.crt"
        subprocess.run(["openssl","req","-new","-x509","-newkey","rsa:2048","-nodes","-days","2",
                        "-subj","/CN=10.37.54.120","-addext","subjectAltName=IP:10.37.54.120",
                        "-keyout",self.key,"-out",self.crt],capture_output=True,check=True)
        self.key.chmod(0o600)
        self.old=self.crt.read_bytes()
        self.saved_key=self.key.read_bytes()
        self.settings={"publicUrl":"https://10.0.83.120:8446"}

    def test_reissue_then_rollback(self):
        adoption.renew_sumup(self.settings,self.tx,lambda _:True)
        self.assertNotEqual(self.old,self.crt.read_bytes())
        subprocess.run(["openssl","verify","-CAfile",self.crt,"-verify_ip","10.0.83.120",self.crt],
                       capture_output=True,check=True)
        self.tx.rollback(None,{})
        self.assertEqual(self.crt.read_bytes(),self.old)
        self.assertEqual(self.saved_key,self.key.read_bytes())

    def test_refusal_protects_files(self):
        with self.assertRaises(ValueError):
            adoption.renew_sumup(self.settings,self.tx,lambda _:False)
        self.assertEqual(self.crt.read_bytes(),self.old)
        self.assertEqual(self.saved_key,self.key.read_bytes())

    def test_foreign_chain_not_replaced(self):
        self.crt.write_bytes(self.old+self.old)
        confirm = Mock(return_value=True)
        with self.assertRaises(ValueError):
            adoption.renew_sumup(self.settings,self.tx,confirm)
        confirm.assert_not_called()
        self.assertEqual(self.crt.read_bytes(),self.old+self.old)

