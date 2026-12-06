"""Exercise native model selection, switches, benchmark gates, and explicit cleanup."""
import hashlib
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

if sys.platform == 'win32' or sys.version_info < (3, 12):
    raise unittest.SkipTest('Native Linux Commander tests need Python 3.12+ on Unix.')

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'server-windows/linux'), str(ROOT/'server-windows/linux/runtime')]
from model_cleanup import cleanup_files, cleanup_prompt, remove_models
from serial_server import SerialCommander, SerialSettings
from kienzledoku_commander.api import API
from kienzledoku_commander.errors import InvalidRequest
from kienzledoku_commander_client import CommanderClient
from test_commander import RuntimeDouble, eventually


class LinuxAnalysisTests(unittest.TestCase):
    def make(self, free=5000, policy='if_needed', mode='with_asr', separate=False):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        def profile(mid, resident=False):
            path = root/mid
            path.touch()
            return dict(path=str(path), label=mid, grade='sehr_gruendlich', backend='llama.cpp',
                        context=8192, slots=1, kv='q8_0', gpu_layers=999,
                        vram_mib=3500, mode='parallel' if resident else 'serial')
        cfg = SerialSettings(profiles={mid:profile(mid, mid=='resident') for mid in ('large','resident','small')},
                             resident_quality='resident', default_quality='sehr_gruendlich',
                             quality_models={'sehr_gruendlich':'large'}, auth_enabled=False,
                             gpu_uuids={'asr':'B' if separate else 'A','llm':'A','diar':'A'},
                             reanalysis_unload=policy, diarization_mode=mode, prompt_path=str(ROOT/'prompt_documentation.txt'))
        rt = RuntimeDouble(cfg)
        rt.free_llm_vram = Mock(side_effect=lambda: free if rt.loaded['llm'] is None else self.fail('Altes LLM noch geladen'))
        observed = []
        def infer(job):
            observed.append(dict(rt.loaded))
            return {'documentation':{'anamnese':'Test'}}
        rt.infer = infer
        cmd = SerialCommander(cfg, rt)
        self.addCleanup(cmd.close)
        eventually(lambda: cmd.status()['loaded'] == dict(asr=True,diar=mode!='serial',llm='@resident') and not cmd._transition)
        rt.events.clear()
        return cfg, cmd, rt, observed

    def test_record_selects_specific_installed_model_with_resident_as_default(self):
        cfg, cmd, rt, observed = self.make()
        server = API(('127.0.0.1',0),cmd)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(lambda:(server.shutdown(),thread.join(),server.server_close()))
        client = CommanderClient('http://127.0.0.1:%d' % server.server_port, default_quality='sehr_gruendlich')
        profiles = client.profiles()
        self.assertEqual({p['id'] for p in profiles},{'@resident','@large','@small'})
        self.assertTrue(all('Sehr gründlich · ' in p['label'] for p in profiles))
        self.assertEqual([p['id'] for p in profiles if p['default']],['@resident'])
        self.assertEqual(rt.events,[])
        for selected, expected in [('auto','@resident'),('@small','@small')]:
            _, meta = client.extract('Synthetischer Text',selected,profiles,recording_finalized=True,
                                     fields=['anamnese'],reanalysis=selected!='auto')
            self.assertEqual(meta['used_quality'],expected)
            self.assertEqual(observed[-1],dict(asr=True,diar=True,llm=expected))
        eventually(lambda:cmd.status()['loaded']['llm']=='@resident')
        Path(cfg.profiles['large']['path']).unlink()
        self.assertNotIn('@large',[p['id'] for p in client.profiles()])
        with self.assertRaises(InvalidRequest):
            cmd.submit('llm',{},'@foreign')

    def test_threshold_uses_free_target_gpu_after_stop_and_respects_audio_policy(self):
        for free, policy, mode, separate, expected in [
                (4524,'if_needed','with_asr',False,(True,True)), (4523,'if_needed','with_asr',False,(False,False)),
                (100,'if_needed','resident',False,(False,True)), (100,'if_needed','with_asr',True,(True,False)),
                (9999,'always','with_asr',False,(False,False)), (9999,'if_needed','serial',False,(True,False))]:
            with self.subTest(free=free,policy=policy,mode=mode,separate=separate):
                cfg,cmd,rt,observed = self.make(free,policy,mode,separate)
                result = cmd.submit('llm',{'reanalysis':True},'@small').future.result(4)
                self.assertEqual(result['commander']['requested_quality'],'@small')
                self.assertEqual((observed[-1]['asr'],observed[-1]['diar']),expected)
                self.assertEqual(rt.free_llm_vram.call_count, int(policy=='if_needed'))
                eventually(lambda:cmd.status()['loaded']['llm']=='@resident')
                cmd.submit('llm',{'reanalysis':True},'@resident').future.result(4)
                self.assertEqual(observed[-1]['asr'],True)

    def test_session_override_covers_whisper_and_restores_verified_worker_state(self):
        cfg,cmd,rt,_ = self.make()
        with self.assertRaises(InvalidRequest):
            cmd.benchmark_begin('resident','serial',120,'true')
        for mode in ('serial','parallel'):
            session = cmd.benchmark_begin('resident',mode,120,True)
            sid = session['id']
            eventually(lambda:cmd.benchmark_status(sid)['loaded']['diar'] is False)
            cmd.submit('asr',{},benchmark_session=sid).future.result(4)
            self.assertFalse(rt.loaded['diar'])
            self.assertTrue(cmd.benchmark_status(sid)['unload_diarization'])
            cmd.benchmark_end(sid)
            eventually(lambda:cmd.benchmark_status(sid)['state']=='completed')
            self.assertIsNone(cmd.benchmark_status(sid)['restoration_error'])
            self.assertTrue(rt.loaded['diar'])


class CleanupTests(unittest.TestCase):
    def test_only_confirmed_catalog_files_are_removed(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        folder=root/'models';folder.mkdir()
        def entry(name):
            (folder/name).write_bytes(b'old')
            return {'path':'models/'+name,'bytes':3,'sha256':hashlib.sha256(b'old').hexdigest()}
        keep, common, remove, modified, symlink = (entry(name) for name in ('keep','common','remove','modified','symlink'))
        catalog={'a':dict(label='Keep',files=[keep,common]),'b':dict(label='Remove',files=[common,remove,modified,symlink])}
        (folder/'modified').write_bytes(b'new')
        (folder/'symlink').unlink()
        (folder/'symlink').symlink_to(folder/'keep')
        self.assertEqual(cleanup_prompt(root,catalog,['a'],lambda *args:False),[])
        confirms=Mock(side_effect=[True,True,True])
        self.assertEqual(cleanup_prompt(root,catalog,['a'],confirms),['b'])
        with self.assertRaises(ValueError):cleanup_files(catalog,['a'],['a'])
        remove_models(root,catalog,['a'],['b'])
        self.assertFalse((folder/'remove').exists())
        self.assertEqual({p.name for p in folder.iterdir()},{'keep','common','modified','symlink'})
