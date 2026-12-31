"""Kein Netzwerk, keine produktiven Systempfade oder GPU. Nur temporäre Testdaten."""

import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch, Mock

from installer.linux_plan import plan, summary
from installer.linux_package import package, invoke, strict, sha, ACTIONS, PackageError
from installer import linux_suite as suite, linux_system as admin, linux_desktop as desktop

ROOT = Path(__file__).resolve().parents[1]


class LinuxSelection(unittest.TestCase):
    def example(self, key):
        return json.loads((ROOT / "examples" / (key + ".json")).read_bytes())

    def test_befundwand_only_no_record_or_ai(self):
        p = plan(self.example("befundwand"))
        self.assertEqual(p["actions"], [])
        self.assertTrue(p["desktop"] and p["connect"])
        self.assertFalse(p["gpu"] or p["commander"] or p["record"])
        self.assertEqual([x["name"] for x in p["components"]], ["connect", "befundwand"])

    def test_reception(self):
        p = plan(self.example("empfang"))
        self.assertFalse(p["gpu"] or p["record"])
        self.assertEqual([a["key"] for a in p["actions"]], ["sms.workstation"])
        self.assertEqual(len(p["roles"]), 3)
        self.assertTrue(
            any(r.get("adapter") == "/opt/kienzledoku-sms/kienzledoku-sms" for r in p["roles"])
        )
        self.assertNotIn("ipad-links", json.dumps(summary(p)))

    def test_all_services_without_ai(self):
        p = plan(self.example("praxisserver"))
        self.assertFalse(p["desktop"] or p["record"] or p["gpu"])
        self.assertEqual({i["port"] for i in p["listeners"]}, {8443, 8444, 8445, 8446, 18765})
        self.assertEqual(len(p["actions"]), 4)
        self.assertTrue(all(r["role"] == "service" and r["account"] for r in p["roles"]))

    def test_combined_same_server(self):
        p = plan(self.example("kombiniert"))
        self.assertEqual(len(p["roles"]), 4)
        self.assertTrue(p["actions"][0]["settings"]["workstation"])
        for name in ("ocr", "befundwand"):
            self.assertEqual(
                {r["role"] for r in p["roles"] if r["module"] == name}, {"service", "workstation"}
            )
        self.assertEqual(len(p["actions"]), 2)

    def test_preserve_legacy_ports_and_write_flag(self):
        p = plan(
            {"intent": "update", "server": {"ocr": {}, "sumup": {}}},
            {
                "sumup.server": {"publicUrl": "https://test.invalid:7868"},
                "ocr.server": {"publicUrl": "https://test.invalid:8443"},
            },
        )
        self.assertIn(7868, [i["port"] for i in p["listeners"]])
        self.assertNotIn("writeEnabled", p["actions"][0]["settings"])
        self.assertIn("OCR • Betriebsart beibehalten", p["warnings"])
        self.assertIn(
            "OCR • Schreibbetrieb mit Einzelbestätigung", plan(self.example("kombiniert"))["warnings"]
        )

    def test_explicit_test_mode(self):
        req = self.example("kombiniert")
        req["server"]["ocr"]["writeEnabled"] = False
        self.assertIn("OCR • Testbetrieb", plan(req)["warnings"])

    def test_commander_only(self):
        p = plan({"server": {"commander": {}}})
        self.assertFalse(p["connect"] or p["desktop"])
        self.assertTrue(p["gpu"])
        self.assertEqual(p["listeners"][0]["port"], 8185)

    def test_diktat_user_dependency_and_removal(self):
        self.assertTrue(plan({"workstation": {"diktat": {}}})["record"])
        self.assertFalse(plan({"workstation": {"diktat": {}}}, {"record": True})["record"])
        with self.assertRaises(ValueError):
            plan({"intent": "remove", "workstation": {"record": {}}}, {"diktat": True})

    def test_bad_input_and_collisions(self):
        for req in [
            {"server": {"foo": {}}},
            {"workstation": {"commander": {}}},
            {"schema": 2},
            {},
            {"server": {"ocr": {"publicUrl": "https://test.invalid", "token": "NO"}}},
            {"workstation": {"ocr": {"url": "http://test.invalid"}}},
            {"workstation": {"sumup": {"url": "https://name:pw@test.invalid"}}},
            {"workstation": {"datenpflege": {"url": "http://t.invalid"}}},
            {"server": {"commander": {}, "ocr": {"publicUrl": "https://test.invalid:8185"}}},
        ]:
            with self.subTest(req=req), self.assertRaises(ValueError):
                plan(req)
        req = self.example("kombiniert")
        req["server"]["befundwand"]["listenPort"] = 8443
        with self.assertRaisesRegex(ValueError, "8443"):
            plan(req)
        req["server"]["ocr"]["bindAddress"] = "10.1.1.4"
        plan(req)
        with self.assertRaises(ValueError):
            strict('{"schema":1,"schema":1}')

    def test_remote_removal_only_removes_role(self):
        p = plan({"intent": "remove", "workstation": {"sumup": {}}})
        self.assertFalse(p["roles"][0]["enabled"])
        self.assertEqual(p["actions"], [])

    def test_selective_service_disable(self):
        p = plan({"intent": "disable", "server": {"ocr": {}}})
        self.assertEqual(p["actions"], [])
        self.assertEqual(p["roles"], [dict(module="ocr", role="service", enabled=False)])

    def test_existing_t2med_never_silently_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "k.toml"
            cfg.write_text('[t2med]\ntarget="https://one.invalid/aps/fhir/api/r4"\n')
            legacy = Mock()
            legacy.client_config.config_path.return_value = cfg
            legacy.client_config.load.return_value = {
                "connection": {"target": "https://two.invalid/aps/fhir/api/r4", "mode": "connect"}
            }
            req = {"workstation": {"record": {}}}
            with patch.object(suite, "CONFIG", cfg), self.assertRaisesRegex(ValueError, "weichen"):
                suite.prepare_connection(req, plan(req), legacy, False)

    def test_connect_manages_tablets_without_local_key(self):
        req = self.example("empfang")
        req["workstation"]["datenpflege"].update(workstation="old", devices=[], default_device="1")
        role = next(r for r in plan(req)["roles"] if r["module"] == "datenpflege")
        self.assertEqual(role, dict(module="datenpflege", role="workstation", url="https://praxis.invalid:8444",
                                    enabled=True, mode="server", adapter=""))
        self.assertFalse(hasattr(suite,"read_device_key"))


class PackageContract(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.manifest = dict(
            schema=1,
            id="ocr",
            version="4.1.2",
            os="linux",
            arch="x86_64",
            role="server",
            scope="system",
            requires=[{"id": "connect"}],
            actions=sorted(ACTIONS),
            entrypoint=["bin/module-installer"],
        )
        self.path = self.root / "adapter.tar.gz"

    def make(self, extra=(), starter=b"#!/bin/sh\nexit 1\n"):
        with tarfile.open(self.path, "w:gz") as t:
            for name, data in [
                ("module.json", json.dumps(self.manifest).encode()),
                ("bin/module-installer", starter),
                *extra,
            ]:
                i = tarfile.TarInfo(name)
                i.mode = 0o755
                if data is None:
                    i.type = tarfile.SYMTYPE
                    i.linkname = "/etc/passwd"
                    data = b""
                i.size = len(data)
                t.addfile(i, io.BytesIO(data))
        return dict(
            self.manifest,
            file=self.path.name,
            size=self.path.stat().st_size,
            sha256=sha(self.path.read_bytes()),
        )

    def test_corruption(self):
        e = self.make()
        for bad in (dict(e, sha256="0" * 64), dict(e, size=e["size"] + 1), dict(e, role="workstation")):
            with self.assertRaises(ValueError):
                package(self.path, bad, self.root / "dest")
            self.assertFalse((self.root / "dest").exists())

    def test_unsafe_archives(self):
        for path, data in [
            ("../oops", b"x"),
            ("/abs", b"x"),
            ("link", None),
            ("module.json", b"x"),
            ("bin", b"x"),
        ]:
            e = self.make([(path, data)])
            with self.assertRaises(PackageError):
                package(self.path, e)
        self.assertFalse((self.root.parent / "oops").is_file())

    def test_verified_invocation(self):
        req = admin.identity(self.manifest)
        result = dict(req, status="absent", changed=False)
        e = self.make(
            starter=(
                '#!/bin/sh\ntest "$1" = detect || exit 1\ncat >/dev/null\necho '
                + repr(json.dumps(result))
                + "\n"
            ).encode()
        )
        folder = self.root / "output"
        package(self.path, e, folder)
        self.assertEqual(invoke(folder, "detect", req), result)
        with self.assertRaises(PackageError):
            invoke(folder, "detect", dict(req, id="sumup"))
        with self.assertRaises(PackageError):
            invoke(folder, "apply", req)

    def test_module_status_protection(self):
        req = admin.identity(self.manifest)
        for i, b in enumerate(
            (
                b"private-credential",
                json.dumps(dict(req, status="ok", changed=True)).encode(),
                json.dumps(dict(req, status="blocked", changed=False)).encode(),
            )
        ):
            e = self.make(starter=b"#!/bin/sh\necho '" + b + b"'\n")
            folder = self.root / str(i)
            package(self.path, e, folder)
            with self.assertRaises(PackageError) as err:
                invoke(folder, "detect", req)
            self.assertNotIn("private-credential", str(err.exception))

    def test_revision_and_rollback(self):
        tx = Mock()
        tx.id = "kdx"
        tx.data = {"modules": []}
        task = dict(key="ocr.server", settings={"writeEnabled": True})
        results = [
            dict(status="absent"),
            dict(status="ready", changes=["file"], revision="a" * 64),
            dict(status="ok", changed=True),
        ]
        with (
            patch.object(admin, "invoke", side_effect=results) as api,
            patch.object(admin, "tty_confirm", return_value=True),
        ):
            admin.run_adapter(self.root, self.manifest, task, "install", tx)
        self.assertEqual([c.args[1] for c in api.call_args_list], ["detect", "plan", "apply"])
        self.assertEqual(api.call_args_list[-1].args[2]["revision"], "a" * 64)
        self.assertEqual(tx.data["modules"], [["ocr.server", "kdx-ocr-server"]])

    def test_no_apply_after_decline(self):
        with (
            patch.object(
                admin,
                "invoke",
                side_effect=[
                    dict(status="absent"),
                    dict(status="ready", changes=["file"], revision="a" * 64),
                ],
            ) as api,
            patch.object(admin, "tty_confirm", return_value=False),
        ):
            with self.assertRaisesRegex(ValueError, "abgebrochen"):
                admin.run_adapter(
                    self.root, self.manifest, dict(key="ocr.server", settings={}), "install", Mock()
                )
            self.assertEqual(api.call_count, 2)

    def test_recover_files_and_block_external_edits(self):
        with (
            patch.object(admin, "STATE", self.root),
            patch.object(
                admin, "ensure_folder", side_effect=lambda p, *a: p.mkdir(parents=True, exist_ok=True)
            ),
        ):
            previous = self.root / "settings"
            previous.write_text("old")
            tx = admin.Transaction("kd" + "a" * 24)
            tx.write(previous, b"new", 0o600)
            previous.write_text("external change")
            with self.assertRaisesRegex(ValueError, "geändert"):
                tx.rollback(self.root, {})
            self.assertEqual(previous.read_text(), "external change")
            previous.write_text("new")
            tx.rollback(self.root, {})
            self.assertEqual(previous.read_text(), "old")

    def test_desktop_handler_rollback(self):
        env = {
            "HOME": str(self.root),
            "XDG_DATA_HOME": str(self.root / "data"),
            "XDG_STATE_HOME": str(self.root / "state"),
        }
        with (
            patch.dict(os.environ, env),
            patch.object(desktop, "association", side_effect=["old.desktop", desktop.HANDLER]),
            patch.object(desktop, "refresh"),
            patch.object(desktop, "switch") as swap,
        ):
            handler = desktop.desktop_paths()["handler"]
            handler.parent.mkdir(parents=True)
            (handler.parent / "old.desktop").write_text("[Desktop Entry]")
            folder = desktop.journal("kd" + "a" * 24)
            handler.write_text(desktop.TAG)
            desktop.finish(folder)
            desktop.restore(folder)
            self.assertFalse(handler.exists())
            swap.assert_called_once_with("old.desktop")


if __name__ == "__main__":
    unittest.main()
