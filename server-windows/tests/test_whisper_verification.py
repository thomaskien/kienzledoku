"""Windows/WSL post-install verification of resident and on-demand Whisper."""
import os
import runpy
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'linux'))
import verify
from kienzledoku_commander.worker import Controller, close_control, serve_control
from kienzledoku_commander import worker


def int8_status(model, loaded):
    return dict(pid=103, ready=loaded, loaded=loaded, backend='CTranslate2/faster-whisper',
                backend_version='4.8.1', actual_model=model if loaded else None,
                precision='int8_float32' if loaded else None, device='cuda' if loaded else None)


class WhisperVerificationTests(unittest.TestCase):
    def test_current_worker_entrypoint_and_verifier_agree(self):
        for folder, model in (('whisper', 'large-v3'), ('whisper-turbo', 'large-v3-turbo')):
            with self.subTest(model=model), tempfile.TemporaryDirectory() as temp:
                path = str(Path(temp) / folder)
                backend = Mock(model=Mock(compute_type='int8_float32', device='cuda'))
                loader = Mock(return_value=backend)
                def exercise(control, name):
                    parked = control.operate({'operation': 'status'})
                    loaded = control.operate({'operation': 'load'})
                    loader.assert_called_once_with(path, device='cuda', device_index=0,
                                                   compute_type='int8_float32', local_files_only=True)
                    self.assertEqual(loaded['actual_model'], model)
                    verify.check_worker(parked, loaded, True, model)
                    verify.check_worker(loaded, control.operate({'operation': 'park'}), False, model)
                    verify.check_worker(loaded, control.operate({'operation': 'load'}), True, model)
                with (patch.dict(os.environ, KIENZLEDOKU_WHISPER_MODEL=path),
                      patch.dict(sys.modules, {'faster_whisper': SimpleNamespace(WhisperModel=loader)}),
                      patch('kienzledoku_commander.model_evidence.verified_whisper', return_value=model),
                      patch('importlib.metadata.version', return_value='4.8.1'),
                      patch.object(worker, 'serve_control', side_effect=exercise),
                      patch('http.server.HTTPServer')):
                    runpy.run_path(str(Path(verify.__file__).parent / 'runtime/turbo_asr.py'), run_name='__main__')

    def test_large_and_turbo_resident_on_demand_and_reload(self):
        for model in ('large-v3', 'large-v3-turbo'):
            parked = int8_status(model, False)
            loaded = int8_status(model, True)
            for before, after in ((parked, parked), (parked, loaded), (loaded, parked), (loaded, loaded)):
                with self.subTest(model=model, before=before['loaded'], after=after['loaded']):
                    verify.check_worker(before, after, after['loaded'], model)
            # The model fingerprint is optional when file verification is disabled.
            unknown = dict(loaded, actual_model=None)
            verify.check_worker(unknown, unknown, True, model)
            with self.assertRaisesRegex(ValueError, 'geladen'):
                verify.check_worker(parked, parked, True, model)
            with self.assertRaisesRegex(ValueError, 'Erwartet'):
                other = 'large-v3' if model.endswith('turbo') else 'large-v3-turbo'
                verify.check_worker(parked, int8_status(other, True), False, model)

    def test_restart_drift_and_incomplete_status_have_readable_errors(self):
        original = int8_status('large-v3', True)
        for key, changed in (('pid', 104), ('actual_model', 'large-v3-turbo'),
                             ('precision', 'float32'), ('device', 'cpu')):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                verify.check_worker(original, dict(original, **{key: changed}), True)
        with self.assertRaisesRegex(ValueError, 'Bereitschaft'):
            verify.check_worker(original, dict(original, ready=False), True)
        damaged = original.copy()
        del damaged['actual_model']
        with self.assertRaisesRegex(ValueError, 'Fehlende Felder: actual_model'):
            verify.check_worker(original, damaged, True)

    def test_legacy_workers_keep_their_original_identity_guarantees(self):
        legacy = dict(pid=99, ready=True, loaded=True, ct2_object_id=11, shared_object_id=12, ct2_loaded=True)
        verify.check_worker(legacy, legacy, True)
        for key in ('ct2_object_id', 'shared_object_id'):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                verify.check_worker(legacy, dict(legacy, **{key: 13}), True)
        with self.assertRaisesRegex(ValueError, 'geladen'):
            verify.check_worker(legacy, dict(legacy, ct2_loaded=False), True)
        old_int8 = dict(pid=100, ready=False, loaded=False, model='whisper-large-v3-turbo', compute_type='int8_float32')
        verify.check_worker(old_int8, old_int8, False)
        with self.assertRaisesRegex(ValueError, 'model'):
            verify.check_worker(old_int8, dict(old_int8, model='whisper-large-v3'), False)

    def test_waits_for_a_stable_control_socket_status(self):
        control = Controller(lambda: None, lambda request: None, lambda: {'precision': 'int8_float32'})
        with tempfile.TemporaryDirectory() as temp:
            server = serve_control(control, 'whisper.sock', temp)
            try:
                control.gate.operation.acquire()
                with patch.object(verify.time, 'sleep', side_effect=lambda delay: control.gate.operation.release()) as wait:
                    status = verify.whisper_status(temp)
                self.assertTrue(status['ready'])
                self.assertEqual(status['precision'], 'int8_float32')
                wait.assert_called_once()
            finally:
                close_control(server)
