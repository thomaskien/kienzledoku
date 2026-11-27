import json
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from kienzledoku_commander.hardware import HardwareProbe
from kienzledoku_commander.memory_probe import collect_memory, counter
from kienzledoku_commander.model_evidence import verified_whisper, weight_fingerprint, whisper_architecture
from kienzledoku_commander.session_memory import SessionMemory
from kienzledoku_commander.telemetry import components, memory
from kienzledoku_commander.config import Settings
from kienzledoku_commander.scheduler import Commander
from test_commander import RuntimeDouble, eventually
from kienzledoku_commander.api import API
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from dataclasses import replace


PROMPT = Path(__file__).resolve().parents[1]/'prompt_documentation.txt'


class SensorTests(unittest.TestCase):
    def test_process_tree_multiple_cards_and_wsl_missing_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def proc(pid,ppid,pss):
                d=root/'proc'/str(pid); d.mkdir(parents=True)
                (d/'stat').write_text(f'{pid} (name ) ok) S {ppid} '+'0 '*17+'100 0')
                (d/'smaps_rollup').write_text(f'Pss: {pss} kB\n')
            proc(10,1,100);proc(20,10,200);proc(21,20,11);proc(30,10,300)
            (root/'proc/meminfo').write_text('MemTotal: 1000 kB\nMemAvailable: 200 kB\n')
            def runner(args,timeout):
                self.assertGreater(timeout,0)
                return (b'0, GPU-a, 500\n1, GPU-b, 700\n' if '--query-gpu' in args[1]
                        else b'GPU-a, 20, 31\nGPU-b, 21, 42\nGPU-a, 30, N/A\n')
            probe=HardwareProbe('Linux',root,runner)
            roots={'commander':10,'asr':20,'llm':30,'diar':None}
            data=collect_memory(roots,probe)
            self.assertEqual(data['components']['commander']['ram']['bytes'],100*1024)
            self.assertEqual(data['components']['asr']['ram']['bytes'],211*1024)
            self.assertEqual(data['components']['asr']['gpus']['nvidia:1']['bytes'],42*1024**2)
            self.assertIsNone(data['components']['llm']['gpus']['nvidia:0']['bytes'])
            self.assertIsNone(data['components']['diar']['ram']['bytes'])
            self.assertEqual(data['system']['ram']['bytes'],800*1024)
            self.assertEqual(data['system']['gpus']['nvidia:0']['bytes'],500*1024**2)
            f=root/'proc/sys/kernel/osrelease';f.parent.mkdir(parents=True);f.write_text('microsoft-standard-WSL2')
            self.assertEqual(collect_memory(roots,probe)['components']['asr']['gpus']['nvidia:1']['reason'],
                             'wsl_host_pid_mapping_unverified')

    def test_mac_missing_sensors_and_unified_counters(self):
        def run(args,_):
            if args[0]=='ps':return b'10 1 100 Fri Nov 27 12:00:00 2026\n20 10 22 Fri Nov 27 12:00:02 2026'
            if args[0]=='vm_stat':return b'Mach Virtual Memory Statistics: (page size of 4096 bytes)\nPages free: 10.\n'
            return b'1048576'
        with patch('platform.machine',return_value='arm64'):
            data=collect_memory({'commander':10,'asr':20},HardwareProbe('Darwin',runner=run))
        self.assertTrue(data['ram_gpu_overlap'])
        self.assertEqual(data['components']['asr']['ram']['bytes'],22*1024)
        self.assertEqual(data['system']['ram']['bytes'],1048576-10*4096)
        self.assertIsNone(data['components']['asr']['gpus']['metal:0']['bytes'])

    def test_replaced_weight_never_inherits_installer_identity(self):
        with tempfile.TemporaryDirectory(prefix='large-v3-turbo') as tmp:
            path=Path(tmp)/'model.bin';path.write_bytes(b'fixture')
            self.assertIsNone(verified_whisper(tmp))
            (path.parent/'.kienzledoku-verified.json').write_text(json.dumps(dict(
                fingerprint=weight_fingerprint(path),sha256='69f74147e3334731bc3a76048724833325d2ec74642fb52620eda87352e3d4f1')))
            self.assertEqual(verified_whisper(tmp),'large-v3')
            path.write_bytes(b'changed fixture')
            self.assertIsNone(verified_whisper(tmp))
        for layers,expected in [(32,'large-v3'),(4,'large-v3-turbo'),(19,None)]:
            dims=SimpleNamespace(n_mels=128,n_audio_layer=32,n_text_layer=layers,n_text_state=1280)
            self.assertEqual(whisper_architecture(SimpleNamespace(dims=dims)),expected)


class SessionTests(unittest.TestCase):
    def test_extrema_loading_missing_restarts_and_separate_host_total(self):
        s=SessionMemory.__new__(SessionMemory)
        s.rows={};s.info={'samples':0,'excluded_samples':0,'dropped_series':0};s.expected='right'
        def add(state,used,instance='1:10',model='right',host=1200):
            row=dict(state=state,process_instance=instance,configured_model=model,
                     actual_model=model if state=='ready' else None,ram=counter(used,'pss'),gpus={})
            s.observe(dict(measured_at='now',components={'llm':row},system=dict(ram=counter(host,'system'),gpus={})))
        add('unloaded',0);add('loading',900);add('ready',500);add('ready',None);add('working',750)
        add('ready',9999,model='outgoing',host=50000);add('ready',20,instance='2:99')
        rows=list(s.rows.values());llms=[x for x in rows if x['component']=='llm']
        self.assertEqual([(r['minimum_loaded_bytes'],r['maximum_observed_bytes']) for r in llms],[(500,900),(20,20)])
        self.assertEqual(llms[0]['failed_samples'],1)
        self.assertEqual(next(r for r in rows if r['component']=='system')['maximum_observed_bytes'],1200)
        self.assertEqual(s.info['excluded_samples'],1)

    def test_busy_mac_worker_keeps_confirmed_identity_without_stale_allocator(self):
        from kienzledoku_commander.errors import BackendFailure
        cfg=Settings(enabled_roles=('asr',),memory_mode='serial',asr_model_path='/models/whisper-turbo').validate()
        rt=RuntimeDouble(cfg)
        cmd=Commander(cfg,rt)
        self.addCleanup(cmd.close)
        eventually(lambda:not cmd._uncertain and not cmd._transition)
        cmd.settings=replace(cfg,platform='macos')
        proc=Mock(pid=os.getpid());proc.poll.return_value=None
        rt.worker_processes={'asr':proc}
        rt.worker_metadata={'asr':(proc,dict(pid=proc.pid,resident=True,actual_model='large-v3-turbo',backend='mlx-whisper'))}
        rt._http=Mock(side_effect=BackendFailure())
        from kienzledoku_commander.telemetry import component_info
        parts,_,allocators=component_info(cmd)
        self.assertEqual(parts['asr']['actual_model'],'large-v3-turbo')
        self.assertNotIn('asr',allocators)
        rt.worker_processes['asr']=Mock(pid=os.getpid()+1)
        rt.worker_processes['asr'].poll.return_value=None
        self.assertIsNone(components(cmd)['components']['asr']['actual_model'])

    def test_http_auth_remote_ownership_and_live_memory(self):
        cfg=Settings(enabled_roles=('asr','llm'),remote_llm_url='http://192.0.2.8:8185',prompt_path=str(PROMPT),auth_enabled=False).validate()
        rt=RuntimeDouble(cfg)
        rt._http=Mock(return_value={'components':{'llm':{'state':'ready'}}})
        cmd=Commander(cfg,rt)
        self.addCleanup(cmd.close)
        cmd.settings=replace(cfg,auth_enabled=True)
        with patch.dict(os.environ,{cfg.token_env:'test-memory-token'}):
            api=API(('127.0.0.1',0),cmd)
        cmd.settings=cfg
        thread=threading.Thread(target=api.serve_forever);thread.start()
        self.addCleanup(lambda:(api.shutdown(),thread.join(),api.server_close()))
        def get(part, token=None):
            headers={'Authorization':'Bearer '+token} if token else {}
            with urlopen(Request('http://127.0.0.1:%d/v1/runtime/%s'%(api.server_port,part),headers=headers),timeout=5) as r:
                return json.load(r)
        with patch.dict(os.environ,{cfg.token_env:'test-memory-token'}):
            for endpoint in ('components','memory'):
                answer=get(endpoint)
                self.assertNotIn('llm',answer['components'])
                self.assertEqual(answer['remote_llm']['source'],cfg.remote_llm_url)
                self.assertIn('llm',answer['remote_llm']['data']['components'])
                cmd.settings=replace(cfg,auth_enabled=True)
                with self.assertRaises(HTTPError) as err:get(endpoint)
                self.assertEqual(err.exception.code,401)
                err.exception.close()
                self.assertEqual(get(endpoint,'test-memory-token')['context']['commander_instance'],cmd.instance_id)
                cmd.settings=cfg
            self.assertTrue(get('capabilities')['benchmark_memory_statistics'])

    def test_parallel_session_final_sample_precedes_restore_and_next_serial_session(self):
        from test_commander_benchmark import BenchmarkTests
        fixture=BenchmarkTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        values={'value':771}
        def sample(_):
            v=values['value']
            part=dict(state='ready',configured_model='chosen',actual_model='chosen',process_instance='one',
                      ram=counter(v,'pss'),gpus={})
            return dict(components={'llm':part},system=dict(ram=counter(v+200,'system'),gpus={}),measured_at='sample')
        with patch('kienzledoku_commander.session_memory.memory',side_effect=sample):
            first=fixture.begin('parallel')
            eventually(lambda:fixture.cmd.benchmark_status(first)['memory_statistics']['samples']>0)
            fixture.finish(first)
            frozen=fixture.cmd.benchmark_status(first)['memory_statistics']
            values['value']=3000
            second=fixture.begin()
            fixture.finish(second)
            last=fixture.cmd.benchmark_status(second)['memory_statistics']
            self.assertEqual([(v['session_id'],v['mode']) for v in (frozen,last)],[(first,'parallel'),(second,'serial')])
            self.assertEqual(next(r for r in frozen['series'] if r['component']=='llm')['maximum_observed_bytes'],771)
            self.assertEqual(next(r for r in last['series'] if r['component']=='llm')['maximum_observed_bytes'],3000)
            self.assertEqual(frozen,fixture.cmd.benchmark_status(first)['memory_statistics'])

    def test_worker_confirmation_fallback_and_session_renewal(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg=Settings(enabled_roles=('asr',),memory_mode='serial',asr_model_path='/private/path/whisper').validate()
            rt=RuntimeDouble(cfg)
            rt.control=Mock(return_value=dict(pid=os.getpid(),loaded=True,ready=True,backend='CTranslate2/faster-whisper',
                                                precision='int8_float32',actual_model='large-v3-turbo'))
            cmd=Commander(cfg,rt)
            try:
                eventually(lambda:not cmd._uncertain and not cmd._transition)
                part=components(cmd)['components']['asr']
                self.assertEqual(part['actual_model'],'large-v3-turbo')
                self.assertEqual(part['identity_source'],'worker_confirmed')
                self.assertNotIn('/private/path',json.dumps(part))
                rt.control.return_value.pop('actual_model')
                self.assertIsNone(components(cmd)['components']['asr']['actual_model'])
                self.assertEqual(components(cmd)['components']['asr']['identity_source'],'configured_only')
                sample=dict(measured_at='stamp',components={'asr':dict(state='ready',actual_model=None,
                    configured_model='whisper',ram=counter(42,'pss'),gpus={})},system=dict(ram=counter(1042,'os'),gpus={}))
                with patch('kienzledoku_commander.session_memory.memory',return_value=sample) as probe:
                    sid=cmd.benchmark_begin(None,'serial')['id']
                    eventually(lambda:probe.call_count>=2)  # No API polling.
                    cmd.benchmark_end(sid)
                    eventually(lambda:cmd.benchmark_status(sid)['state']=='completed')
                    a=cmd.benchmark_status(sid)['memory_statistics']
                    self.assertGreaterEqual(a['samples'],2)
                    other=cmd.benchmark_begin(None,'serial')['id']
                    cmd.benchmark_end(other)
                    eventually(lambda:cmd.benchmark_status(other)['state']=='completed')
                    self.assertEqual(cmd.benchmark_status(sid)['memory_statistics'],a)
                    self.assertNotEqual(sid,other)
                    n=probe.call_count
                    time.sleep(.15)
                    self.assertEqual(probe.call_count,n)
            finally:cmd.close()


if __name__=='__main__':unittest.main()
