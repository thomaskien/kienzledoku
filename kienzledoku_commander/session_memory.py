"""One bounded sampler per exclusive session. No poll of the public API drives it."""
from copy import deepcopy
import threading
import time

from .hardware import timestamp
from .telemetry import memory


class SessionMemory:
    def __init__(self, commander, session, expected):
        self.cmd = commander
        self.expected = expected
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.final = threading.Event()
        self.done = threading.Event()
        self.rows = {}
        self.info = dict(commander_instance=commander.instance_id,session_id=session['id'],model_id=session['model_id'],mode=session['mode'],
                         kind='observed_samples',started_at=timestamp(),ended_at=None,
                         samples=0,failed_samples=0,excluded_samples=0,dropped_series=0)
        self.thread = threading.Thread(target=self._loop,name='commander-benchmark-memory',daemon=True)
        self.thread.start()

    def observe(self, sample):
        llm = sample['components'].get('llm',{})
        # Exclude the outgoing normal model, including its contribution to host totals.
        present_model = llm.get('actual_model') or llm.get('configured_model')
        if llm.get('state') == 'changing' or (self.expected and llm.get('state') != 'unloaded' and present_model != self.expected):
            self.info['excluded_samples'] += 1
            return
        self.info['samples'] += 1
        now = sample['measured_at']
        for role, entry in [('system',sample['system']),*sample['components'].items()]:
            state = entry.get('state','ready')
            if state == 'unloaded':
                continue
            for device, metric in [('ram',entry['ram']),*entry['gpus'].items()]:
                key = (role,entry.get('configured_model'),entry.get('process_instance'),device,metric['source'])
                row = self.rows.get(key)
                if row is not None and row['actual_model'] and entry.get('actual_model') not in (None,row['actual_model']):
                    key += (entry['actual_model'],)
                    row = self.rows.get(key)
                if row is None:
                    if len(self.rows)>=512:
                        self.info['dropped_series'] += 1
                        continue
                    row = self.rows[key] = dict(component=role,configured_model=entry.get('configured_model'),
                        actual_model=None,process_instance=entry.get('process_instance'),device=device,source=metric['source'],
                        first_sample_at=now,last_sample_at=now,valid_samples=0,failed_samples=0,
                        minimum_loaded_bytes=None,minimum_at=None,maximum_observed_bytes=None,maximum_at=None)
                if entry.get('actual_model'):
                    row['actual_model'] = entry['actual_model']
                row['last_sample_at'] = now
                val = metric['bytes']
                if val is None:
                    row['failed_samples'] += 1
                    continue
                row['valid_samples'] += 1
                if row['maximum_observed_bytes'] is None or val>row['maximum_observed_bytes']:
                    row['maximum_observed_bytes'],row['maximum_at'] = val,now
                if state in ('ready','working') and (row['minimum_loaded_bytes'] is None or val<row['minimum_loaded_bytes']):
                    row['minimum_loaded_bytes'],row['minimum_at'] = val,now

    def _loop(self):
        try:
            while True:
                self.wake.clear()
                finishing = self.final.is_set()
                start = time.monotonic()
                try:
                    sample = memory(self.cmd)
                    with self.lock:
                        self.observe(sample)
                except Exception:
                    with self.lock:
                        self.info['failed_samples'] += 1
                if finishing:
                    return
                self.wake.wait(max(0,1-(time.monotonic()-start)))
                # Coalesce rapid scheduler boundaries instead of spawning extra probes.
                self.final.wait(max(0,.12-(time.monotonic()-start)))
        finally:
            with self.lock:
                self.info['ended_at'] = timestamp()
            self.done.set()

    def finish(self):
        self.final.set()
        self.wake.set()

    def view(self):
        with self.lock:
            return dict(self.info,series=deepcopy(list(self.rows.values())))
