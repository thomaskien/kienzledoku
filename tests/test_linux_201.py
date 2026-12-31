"""Linux 2.0.1 regression checks, using temporary directories and synthetic inputs."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from installer import linux_cli, linux_dialog, linux_package, linux_suite, linux_system
from installer.linux_plan import plan
from linux import install_bench

ROOT = Path(__file__).resolve().parents[1]


class Linux201(unittest.TestCase):
    def test_auto_bench(self):
        for intent in ("install", "repair", "configure", "update"):
            for options in (dict(workstation={"record": {}}), dict(server={"commander": {}}),
                            dict(workstation={"diktat": {}}),
                            dict(server={"commander": {}}, workstation={"record": {}}, tools={"bench": {}})):
                result = plan(dict(options, intent=intent))
                self.assertEqual([c["name"] for c in result["components"]].count("bench"), 1)
        for intent in ("remove", "disable", "enable", "check"):
            self.assertFalse(plan(dict(workstation={"record": {}}, intent=intent))["bench"])
        self.assertFalse(plan(dict(workstation={"sms": {}}))["bench"])

    def test_auto_bench_dialog(self):
        for answers in (["workstation", ["record"]], ["server", ["commander"]],
                        ["both", ["commander"], ["record"]]):
            with redirect_stdout(io.StringIO()), patch.object(linux_dialog, "choose", side_effect=answers), \
                    patch.object(linux_dialog, "ask", return_value="8185"), \
                    patch.object(linux_dialog, "yes", side_effect=AssertionError("unexpected question")):
                self.assertTrue(plan(linux_dialog.select({}, "install"))["bench"])

    def test_one_copy_for_both_roles(self):
        with patch.object(linux_suite.os, "getuid", return_value=1001), \
                patch.object(linux_suite.os, "geteuid", return_value=1001), \
                patch.object(linux_suite.subprocess, "run") as run:
            for ws, owners in (({}, ["server"]), ({"record": {}}, ["server", "client-1001"])):
                request = plan(dict(server={"commander": {}}, workstation=ws))
                linux_suite.tool(request, ROOT, {}, False)
                run.assert_called_once()
                self.assertEqual(run.call_args.args[0][-len(owners):], owners)
                run.reset_mock()
        prefix = Path(self.enterContext(tempfile.TemporaryDirectory()))
        install_bench.register("install", owners, ROOT, prefix)
        program = prefix / "bin/kienzlebench"
        install_bench.register("remove", "server", ROOT, prefix)
        self.assertTrue(program.is_file())
        install_bench.register("remove", "client-1001", ROOT, prefix)
        self.assertFalse(program.is_symlink())

    def test_old_default_and_custom_prompt(self):
        new = (ROOT / "prompt_documentation.txt").read_text()
        self.assertNotIn("Wirkstärke und Einnahmehäufigkeit", new)
        old = (ROOT / "tests/fixtures/prompt_before_record_corrections.txt").read_text()
        for existing in (old, old.replace("\n", "\r\n"), None):
            self.assertEqual(linux_cli.migrate_prompt(existing), new)
        self.assertEqual(linux_cli.migrate_prompt(old + "Eigener Text"), old + "Eigener Text")

    def test_sms_prerequisites(self):
        req = plan(dict(workstation={"sms": {}}))
        with patch.object(linux_suite.subprocess, "run", return_value=Mock(stdout=b"missing")) as run, \
                patch.object(linux_suite, "sms_preflight") as preflight, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "libwebkitgtk-6.0-4"):
                linux_suite.prerequisites(req, True)
            self.assertTrue(all(c.args[0][0] == "dpkg-query" for c in run.call_args_list))
            linux_suite.prerequisites(req, False)
            args = run.call_args.args[0]
            self.assertTrue(set(linux_suite.SMS_PACKAGES + ["pkexec"]).issubset(args))
            self.assertNotIn("chromium", args)
            preflight.assert_called_once()

    def test_sms_error_hides_private_values(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ident = dict(schema=1, id="sms", role="workstation")
        (root / "module.json").write_text(json.dumps(ident))
        error = dict(ident, status="blocked", changed=False, code="linux_window",
                     message="PRIVATE", missing=["libwebkitgtk-6.0-4", "https://private.invalid"])
        with patch.object(linux_package.subprocess, "run", return_value=Mock(
                returncode=3, stdout=json.dumps(error).encode(), stderr=b"private")):
            with self.assertRaisesRegex(linux_package.PackageError, "WebKitGTK") as caught:
                linux_package.invoke(root, "plan", ident)
        self.assertNotIn("private", str(caught.exception).lower())

    def test_repackaged_befundwand_is_updated(self):
        for role in ("server", "workstation"):
            entry = dict(schema=1, id="befundwand", role=role, version="1.6.3")
            task = dict(key="befundwand." + role, settings={})
            with patch.object(linux_system, "invoke", side_effect=[
                dict(status="present", managed=True, installedVersion="1.6.3"),
                dict(status="unchanged")]) as invoke, patch.object(linux_system, "show_changes"):
                linux_system.run_adapter(None, entry, task, "install", None)
                self.assertEqual(invoke.call_args.args[2]["intent"], "update")
