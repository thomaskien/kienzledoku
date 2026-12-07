"""Mac release contracts using temporary models and observable local workers."""
import hashlib
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from installer import core, mac_model_cleanup
from kienzledoku_commander.api import API
from kienzledoku_commander.benchmark import inventory
from kienzledoku_commander.config import load_settings
from kienzledoku_commander.runtime import Runtime
from kienzledoku_commander.scheduler import Commander
from kienzledoku_commander_client import CommanderClient
from test_commander import RuntimeDouble, eventually


class MacReleaseTests(unittest.TestCase):
    def make(self, fits=True, policy='if_needed', diar='with_asr'):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        hw = dict(ram_gib=64, server_supported=True, arch='arm64', platform='darwin')
        with patch.object(core, 'huggingface_token', return_value=''), patch.object(core, 'hardware', return_value=hw):
            cfg = core.defaults(hw, root)
            cfg.update(selected_models=['qwen4-q4', '9b-q4', 'qwen4-35b-iq4-xs'],
                       quality_models={'basis': 'qwen4-q4', 'sehr_gruendlich': 'qwen4-35b-iq4-xs'},
                       memory_mode='parallel', parallel_model='9b-q4', default_model='qwen4-q4',
                       asr_on_demand=False, diarization_mode=diar, reanalysis_unload=policy)
            core.validate(cfg, hw)
            path = root/'commander.toml'
            path.write_text(core.commander_toml(cfg, root/'version', root))
            settings = load_settings(path)
        prompt = Path(settings.prompt_path)
        prompt.parent.mkdir(parents=True)
        prompt.write_text('Synthetischer Test')
        for mid, spec in settings.benchmark_models.items():
            dest = Path(spec['path']).parent
            dest.mkdir(parents=True)
            for name in spec['parts']:
                (dest/name).touch()
        runtime = RuntimeDouble(settings)
        def measure(needed):
            self.assertIsNone(runtime.loaded['llm'])
            self.assertGreater(needed, 0)
            return fits
        runtime.mac_audio_fits = Mock(side_effect=measure)
        observed = []
        def infer(job):
            observed.append(dict(runtime.loaded))
            return {'documentation': {field:'Test' for field in settings.enabled_fields}} if job.role=='llm' else {'text':'Test'}
        runtime.infer = infer
        cmd = Commander(settings, runtime)
        self.addCleanup(cmd.close)
        eventually(lambda: not cmd._transition and cmd.status()['loaded']['llm']=='@9b-q4')
        return cmd, runtime, observed

    def test_wire_model_ids_resident_default_and_missing_shard(self):
        cmd, runtime, observed = self.make()
        api = API(('127.0.0.1',0),cmd)
        thread = threading.Thread(target=api.serve_forever)
        thread.start()
        self.addCleanup(lambda: (api.shutdown(),thread.join(),api.server_close()))
        client = CommanderClient('http://127.0.0.1:%d' % api.server_port)
        profiles = client.profiles()
        self.assertEqual(['@9b_q4'], [p['id'] for p in profiles if p['default']])
        option = '@qwen4_35b_iq4_xs'
        self.assertTrue(next(p['label'] for p in profiles if p['id']==option).startswith('Sehr gründlich'))
        _, metadata = client.extract('Test', option, profiles, True, cmd.settings.enabled_fields, reanalysis=True)
        self.assertEqual(option, metadata['used_quality'])
        self.assertEqual({'asr': True,'diar': True,'llm':'sehr_gruendlich'}, observed[-1])
        runtime.mac_audio_fits.assert_called_once()
        eventually(lambda: cmd.status()['loaded']['llm']=='@9b-q4')
        spec = cmd.settings.benchmark_models['qwen4-35b-iq4-xs']
        (Path(spec['path']).parent / spec['parts'][1]).unlink()
        self.assertNotIn(option, [p['id'] for p in client.profiles()])
        self.assertFalse(next(p['available'] for p in inventory(cmd.settings) if p['id']=='qwen4-35b-iq4-xs'))

    def test_pressure_and_forced_policy_restore_audio(self):
        for fits, policy, mode, diar in ((False,'if_needed','with_asr',False), (True,'always','with_asr',False),
                                         (False,'if_needed','resident',True)):
            with self.subTest(policy=policy,mode=mode):
                cmd, rt, observed = self.make(fits,policy,mode)
                cmd.submit('llm',{'reanalysis':True},'@qwen4_35b_iq4_xs').future.result(4)
                self.assertEqual((False,diar), (observed[-1]['asr'],observed[-1]['diar']))
                self.assertEqual(int(policy=='if_needed'), rt.mac_audio_fits.call_count)
                eventually(lambda: cmd.status()['loaded']==dict(asr=True,diar=True,llm='@9b-q4'))

    def test_benchmark_park_with_whisper_and_restore_on_end_and_expiry(self):
        cmd, rt, observed = self.make(diar='resident')
        for reason in ('requested','lease_expired'):
            session = cmd.benchmark_begin('9b-q4','parallel',15,True)
            sid = session['id']
            self.assertTrue(session['unload_diarization'])
            eventually(lambda: cmd.benchmark_status(sid)['loaded']['diar'] is False)
            cmd.submit('asr',{},benchmark_session=sid).future.result(4)
            self.assertFalse(observed[-1]['diar'])
            if reason == 'requested':
                cmd.benchmark_end(sid)
            else:
                with cmd._condition:
                    cmd._benchmark['expires'] = time.monotonic() - 1
                    cmd._condition.notify_all()
            eventually(lambda: cmd.benchmark_status(sid)['state']=='completed')
            status = cmd.benchmark_status(sid)
            self.assertEqual(status['end_reason'],reason)
            self.assertIsNone(status['restoration_error'])
            self.assertTrue(status['loaded']['diar'])
            self.assertTrue(rt.loaded['diar'])

    def test_unified_memory_reserve_and_missing_counters(self):
        for pressure,vm,expected in [('1','page size of 16384 bytes\nPages free: 65536.\nPages inactive: 65536.',True),
                                     ('1','page size of 16384 bytes\nPages free: 65535.\nPages inactive: 65536.',False),
                                     ('2','',False),('1','unknown',False)]:
            with patch('subprocess.check_output', side_effect=[pressure,vm]):
                self.assertEqual(Runtime.mac_audio_fits(None,1024),expected)

    def test_cleanup_only_confirmed_catalog_files_and_saved_settings(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = root/'models'
        data = b'old'
        files = [dict(filename=name,bytes=3,sha256=hashlib.sha256(data).hexdigest())
                 for name in ('valid.gguf','changed.gguf','link.gguf')]
        cat = [dict(id='retired',files=files),dict(id='keep',files=files[:1])]
        for item in cat:
            folder = store/item['id']
            folder.mkdir(parents=True)
            for entry in item['files']:
                (folder/entry['filename']).write_bytes(data)
        (store/'retired/changed.gguf').write_bytes(b'new')
        link = store/'retired/link.gguf'
        link.unlink()
        link.symlink_to(store/'keep/valid.gguf')
        self.assertEqual(mac_model_cleanup.candidates(store,cat,['keep']),{'retired':6})
        with self.assertRaises(ValueError):
            mac_model_cleanup.remove_models(store,cat,['keep'],['keep'])
        mac_model_cleanup.remove_models(store,cat,['keep'],['retired'])
        self.assertTrue(link.is_symlink())
        self.assertEqual((store/'retired/changed.gguf').read_bytes(),b'new')
        self.assertFalse((store/'retired/valid.gguf').exists())
        self.assertEqual((store/'keep/valid.gguf').read_bytes(),data)
        (root/'installer.json').write_text('{"cleanup_models":["retired"],"cleanup_confirmed":true}')
        with patch.object(core,'huggingface_token',return_value=''):
            cfg=core.defaults(dict(ram_gib=32,server_supported=True),root)
        self.assertEqual(([],False),(cfg['cleanup_models'],cfg['cleanup_confirmed']))
