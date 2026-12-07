import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import urlopen


@unittest.skipUnless(sys.platform == 'darwin', 'The universal helper runs on macOS')
class BenchLauncherTests(unittest.TestCase):
    def test_browser_reopens_running_bench_and_keeps_reports(self):
        import kienzledoku_bench as bench
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            contents = Path(tmp)/'Applications/KienzleDoku.app/Contents'
            helpers = contents/'Helpers'
            helpers.mkdir(parents=True)
            shutil.copy2(root/'bundled/kienzlebench/darwin/Kienzlebench-1.4-macOS.command', helpers/'KienzleBench')
            support = Path(tmp)/'User data'
            data = support/'KienzleBench'
            data.mkdir(parents=True)
            (data/'report.txt').write_text('previous run')
            (data/'KienzleBench').write_text('old version')
            with patch.object(bench, '__file__', str(contents/'Resources/payload/kienzledoku_bench.py')), \
                 patch.object(bench, 'config_dir', return_value=support), \
                 patch.object(bench.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as browser:
                launcher = bench.BenchLauncher()
                try:
                    launcher.open()
                    proc = launcher.process
                    with urlopen(launcher.url+'api/state',timeout=3) as r:
                        self.assertEqual(json.load(r)['version'], '1.4')
                    launcher.open()
                    self.assertIs(launcher.process, proc)
                    self.assertEqual(browser.call_count, 2)
                    self.assertEqual(browser.call_args.args[0], ['/usr/bin/open', launcher.url])
                    self.assertEqual((data/'report.txt').read_text(), 'previous run')
                finally:
                    if launcher.process is not None:
                        launcher.process.terminate()
                        launcher.process.wait(5)

    def test_missing_embedded_tool_preserves_previous_files(self):
        import kienzledoku_bench as bench
        with tempfile.TemporaryDirectory() as tmp:
            support = Path(tmp)
            data = support/'KienzleBench'
            data.mkdir()
            (data/'KienzleBench').write_text('previous executable')
            with patch.object(bench, '__file__', str(support/'unavailable/Contents/Resources/payload/helper.py')), \
                 patch.object(bench, 'config_dir', return_value=support):
                with self.assertRaises(FileNotFoundError):
                    bench.BenchLauncher().open()
            self.assertEqual(list(data.iterdir()), [data/'KienzleBench'])
            self.assertEqual((data/'KienzleBench').read_text(), 'previous executable')
