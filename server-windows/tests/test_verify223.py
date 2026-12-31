"""Run the WSL setup verification offline, including its expected 401 and 409 probes."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from kienzledoku_commander.errors import BackendFailure
from kienzledoku_commander.runtime import Runtime

ROOT = Path(os.environ.get('KD_TEST_SERVER_PAYLOAD',Path(__file__).resolve().parents[1]/'linux'))
spec = importlib.util.spec_from_file_location('setup_verify',ROOT/'verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class Verify(unittest.TestCase):
    def run_setup(self, fail=None, turbo=False):
        calls=[]
        quality='basis'
        asr='whisper-turbo' if turbo else 'whisper'
        cfg=dict(host='127.0.0.1',port=8185,default_quality=quality,profiles={'qwen4_q4':dict(
            path='/opt/kienzledoku-server/models/qwen4-q4/file.gguf')},quality_models={quality:'qwen4_q4'},
            resident_quality='',gpu_index=0,control_dir='unused',asr_model_path='/models/'+asr)
        def request(req,timeout):
            path=req.selector.split('?')[0]
            if 'Authorization' not in req.headers:
                raise HTTPError('mock',401,'unauthorized',{},io.BytesIO())
            if path=='/v1/runtime/status':
                reply=dict(asr_ready=True,loaded={'asr':True,'diar':False,'llm':None},
                           transition_running=False,pending=[],active=[],last_error=None)
            elif path=='/v1/runtime/profiles':
                reply={'data':[dict(context_per_slot=32768,slots=1,id=quality,default=True)]}
            elif path=='/v1/documentation/extract' and not json.loads(req.data).get('recording_finalized'):
                raise HTTPError('mock',409,'conflict',{},io.BytesIO())
            else:
                calls.append(path)
                if path==fail:
                    data=dict(error={'message':'PRIVATE_BODY','reason':'template','backend_status':400})
                    raise HTTPError('mock',502,'bad gateway',{},io.BytesIO(json.dumps(data).encode()))
                if path=='/v1/asr/final-block':
                    reply=dict(text='test',model='whisper-large-v3'+('-turbo' if turbo else ''))
                elif path=='/v1/diarize':
                    reply=dict(ok=True,segments=[{}])
                elif path=='/v1/documentation/extract':
                    reply=dict(commander=dict(used_quality=quality,fallback_used=False),
                               documentation=dict(anamnese='Test',befund='',therapie='',prozedere=''))
                else:
                    self.fail('unexpected request '+path)
            return io.BytesIO(json.dumps(reply).encode())
        def external(args,**kw):
            if args[0]=='ffmpeg':Path(args[-1]).write_bytes(b'synthetic')
        read_text=Path.read_text
        def read(p,*a,**kw):
            if p.name=='memory.events':return 'oom 0\noom_kill 0'
            if p.name.startswith('memory.'):return '0'
            return read_text(p,*a,**kw)
        def command(args,**kw):
            return '/test' if args[0]=='systemctl' else '0, 5123, 16375'
        before=dict(pid=1,ready=True,loaded=True,compute_type='int8',model=asr)
        with tempfile.TemporaryDirectory() as d, contextlib.ExitStack() as stack:
            folder=Path(d)
            (folder/'token.env').write_text('KIENZLEDOKU_COMMANDER_TOKEN=synthetic')
            (folder/'installer.json').write_text(json.dumps(cfg))
            for mock in (patch.object(verify,'CONFIG',folder),patch.object(verify,'STATE',folder),
                patch.object(verify.http,'open',request),patch.object(verify,'whisper_status',return_value=before),
                patch.object(Path,'read_text',read),patch.object(verify.subprocess,'run',external),
                patch.object(verify.subprocess,'check_output',command),patch.object(verify.threading,'Thread'),
                contextlib.redirect_stdout(io.StringIO())):
                stack.enter_context(mock)
            verify.main()
            result=json.loads((folder/'verification.json').read_text())
            self.assertTrue(result['ok'])
            self.assertEqual(len(result['cycles']),3)
            self.assertNotIn('context_stress',result)
        self.assertEqual(calls,['/v1/asr/final-block','/v1/diarize','/v1/documentation/extract']*3)

    def test_audio_only_larger_and_turbo(self):
        for turbo in (True,False):self.run_setup(turbo=turbo)

    def test_location_and_vram(self):
        for route,model in [('/v1/asr/final-block','large-v3'),('/v1/diarize','pyannote-community-1'),
                            ('/v1/documentation/extract','qwen4-q4')]:
            with self.assertRaises(RuntimeError) as err:self.run_setup(route)
            message=str(err.exception)
            self.assertNotIn('PRIVATE_BODY',message)
            for part in (model,'HTTP 502','Backend HTTP 400','Ursache=template','GPU0=5123/16375MiB'):
                self.assertIn(part,message)

    def test_backend_does_not_forward_body(self):
        runtime=Runtime(SimpleNamespace(backend_timeout=1))
        err=HTTPError('mock',400,'bad request',{},io.BytesIO(b'PRIVATE_BODY System message must be at the beginning.'))
        with patch.object(runtime.http,'open',side_effect=err),self.assertRaises(BackendFailure) as got:
            runtime._http('http://127.0.0.1/test')
        self.assertEqual((got.exception.status,got.exception.http_status,got.exception.reason),(502,400,'template'))
        self.assertNotIn('PRIVATE_BODY',str(got.exception))
