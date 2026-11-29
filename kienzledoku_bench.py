"""Open the Mac client's bundled KienzleBench in the default browser."""
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import tempfile
import threading

from kienzledoku_config import config_dir


class BenchLauncher:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.url = None

    def open(self):
        with self.lock:
            if self.process is None or self.process.poll() is not None:
                self.start()
            if subprocess.run(['/usr/bin/open', self.url], stderr=subprocess.DEVNULL).returncode:
                raise RuntimeError('Der Standardbrowser konnte nicht geöffnet werden.')

    def start(self):
        source = Path(__file__).resolve().parents[2] / 'Helpers' / 'KienzleBench'
        # The portable program stores settings and reports beside its executable.
        directory = config_dir() / 'KienzleBench'
        directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        executable = directory / 'KienzleBench'
        tmp = tempfile.NamedTemporaryFile(dir=directory, delete=False)
        try:
            with tmp, source.open('rb') as bundled:
                shutil.copyfileobj(bundled, tmp)
                os.fchmod(tmp.fileno(), 0o700)
            os.replace(tmp.name, executable)
        finally:
            Path(tmp.name).unlink(missing_ok=True)

        proc = subprocess.Popen([executable, '-no-open'], cwd=directory, start_new_session=True,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            with proc.stdout as stream:
                ready, _, _ = select.select([stream], [], [], 10)
                line = stream.readline(512) if ready else b''
            match = re.fullmatch(rb'Kienzlebench [\w.]+ .*? (http://127\.0\.0\.1:\d+/[a-f0-9]+/)\r?\n', line)
            if not match:
                raise RuntimeError('KienzleBench hat keine lokale Startadresse gemeldet.')
            self.url = match[1].decode('ascii')
            self.process = proc
        except Exception:
            proc.kill()
            proc.wait()
            raise
