"""The Linux settings action uses the installed command and keeps settings open."""
from contextlib import contextmanager
import os
from pathlib import Path
import queue
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import kienzledoku_settings as settings
from test_settings_test_patient import LocalPage


@contextmanager
def settings_page(setup=False):
    urls = queue.Queue()
    def opened(url, directory):
        urls.put(url)
        return None, 'test'
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, KIENZLEDOKU_CONFIG_DIR=tmp), \
            patch.object(settings.sys, 'platform', 'linux'):
        thread = threading.Thread(target=settings.run_settings, kwargs={'window_opener':opened, 'setup':setup}, daemon=True)
        thread.start()
        page = LocalPage(urls.get(timeout=5))
        try:
            yield page, Path(tmp)
        finally:
            page.post('/', action='close')
            thread.join(5)
            assert not thread.is_alive()


class SettingsBenchTests(unittest.TestCase):
    def test_launch_requires_csrf_and_repeated_clicks_share_process(self):
        with settings_page() as (page, directory), patch.object(settings.subprocess, 'Popen') as start:
            self.assertIn('id="bench">KienzleBench starten',page.get())
            start.return_value.poll.return_value = None
            csrf, page.csrf = page.csrf, 'incorrect'
            with self.assertRaises(HTTPError) as failure:
                page.post('/',action='start_bench')
            self.assertEqual(failure.exception.code, 403)
            start.assert_not_called()
            page.csrf = csrf
            self.assertIn('startet', page.post('/',action='start_bench'))
            self.assertIn('läuft bereits', page.post('/',action='start_bench'))
            self.assertEqual(start.call_count, 1)
            self.assertEqual(start.call_args.args, (['/usr/local/bin/kienzlebench'],))
            self.assertFalse((directory/'config.toml').exists())
            start.return_value.poll.return_value = 0
            start.side_effect = FileNotFoundError()
            self.assertIn('Linux-Installer', page.post('/',action='start_bench'))
            self.assertIn('Einstellungen', page.get())

    def test_setup_does_not_launch_bench(self):
        with settings_page(setup=True) as (page, _), patch.object(settings.subprocess, 'Popen') as start:
            self.assertNotIn('id="bench">', page.get())
            page.post('/',action='start_bench')
            start.assert_not_called()
