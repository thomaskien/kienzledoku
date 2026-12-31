#!/usr/bin/env python3
"""Synthetic WAV -> ASR -> diarization -> LLM, repeated return-to-ASR checks."""
from pathlib import Path
import json
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from urllib.error import HTTPError

STATE=Path('/var/lib/kienzledoku-server')
CONFIG=Path('/etc/kienzledoku-server')
http=urllib.request.build_opener(urllib.request.ProxyHandler({}))

def expected_baseline(cfg):
    resident=cfg.get('resident_quality')
    if resident is None:
        resident=cfg['default_quality'] if cfg['profiles'].get(cfg['default_quality'],{}).get('mode','serial')=='parallel' else ''
    if cfg.get('remote_llm_url'): resident = ''
    asr = 'asr' in cfg.get('enabled_roles',('asr','diar','llm')) and not cfg.get('asr_on_demand',False)
    mode = cfg.get('diarization_mode')
    diar = True if mode == 'resident' else asr if mode == 'with_asr' else False if mode == 'serial' else bool(resident)
    if cfg.get('remote_diar_url') or 'diar' not in cfg.get('enabled_roles',('asr','diar','llm')):diar=False
    return {'asr':asr,'diar':diar,'llm':(('@' if cfg.get('quality_models') else '')+resident) if resident else None}

def whisper_status(directory):
    deadline = time.monotonic() + 600
    while True:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(10)
            connection.connect(str(Path(directory) / 'whisper.sock'))
            connection.sendall(b'{"operation":"status"}\n')
            with connection.makefile('rb') as stream:
                reply = json.loads(stream.readline(65537))
        if reply.get('ok') is not True:
            raise ValueError('Der Whisper-Dienst konnte seinen Status nicht liefern.')
        state = reply['state']
        if not state.get('changing'):
            return state
        if time.monotonic() >= deadline:
            raise ValueError('Whisper hat den Modellwechsel innerhalb von zehn Minuten nicht abgeschlossen.')
        time.sleep(.5)


def check_worker(before, current, require_loaded, expected_model=None):
    fields = before.keys() | current.keys()
    stable = ['pid']
    required = {'ready', 'loaded'}
    if fields.intersection(('ct2_object_id', 'shared_object_id', 'ct2_loaded')):
        # This worker retains both objects even when the weights are parked.
        stable.extend(('ct2_object_id', 'shared_object_id'))
        required.add('ct2_loaded')
    elif 'compute_type' in fields:
        # Earlier INT8 workers always reported the configured model and precision.
        stable.extend(('model', 'compute_type'))
    else:
        stable.extend(('backend', 'backend_version'))
        # INT8 workers release the model object when parked. Its observed
        # properties are comparable only when both snapshots have a loaded model.
        observed = ('actual_model', 'precision', 'device')
        required.update(observed)
        if before.get('loaded') and current.get('loaded'):
            stable.extend(observed)

    required.update(stable)
    for state in (before, current):
        missing = required.difference(state)
        if missing:
            raise ValueError('Whisper-Status unvollständig. Fehlende Felder: ' + ', '.join(sorted(missing)))
        if type(state['loaded']) is not bool or state['ready'] is not state['loaded']:
            raise ValueError('Whisper meldet widersprüchliche Werte für Ladezustand und Bereitschaft.')
        actual_model = state.get('actual_model')
        if state['loaded'] and expected_model and actual_model is not None and actual_model != expected_model:
            raise ValueError(f'Whisper meldet das Modell {actual_model}. Erwartet wird {expected_model}.')
    for key in stable:
        if before[key] != current[key]:
            raise ValueError(f'Whisper-Prozess oder Modell hat sich während der Abschlussprüfung geändert ({key}).')
    if require_loaded and not (current['loaded'] and current.get('ct2_loaded', True)):
        raise ValueError('Whisper sollte nach der Audioprüfung wieder geladen und bereit sein.')


STEPS={'/v1/asr/final-block':'Whisper','/v1/diarize':'Sprechertrennung',
       '/v1/documentation/extract':'Dokumentation','/v1/runtime/profiles':'Modellübersicht',
       '/v1/runtime/status':'Bereitschaft'}
REASONS={'template':'Ungültige Chatvorlage', 'context':'Kontextgrenze überschritten',
         'memory':'Speicher erschöpft', 'load':'Modellwechsel fehlgeschlagen',
         'http':'HTTP-Fehler im KI-Dienst', 'connection':'Verbindung zum KI-Dienst fehlgeschlagen',
         'timeout':'Zeitüberschreitung', 'response':'Ungültige Antwort',
         'incomplete':'Unvollständige Modellantwort', 'document':'Ungültiges Dokumentationsformat',
         'backend':'KI-Dienst konnte die Anfrage nicht abschließen', 'transport':'Commander nicht erreichbar'}


def verification_error(exc, step, model, cycle):
    http_status = 0
    backend = 0
    cause = 'transport'
    if isinstance(exc, HTTPError):
        http_status = exc.code
        cause = 'backend'
        try:
            detail = json.loads(exc.read(16384))['error']
            if detail.get('reason') in REASONS:
                cause = detail['reason']
            status = detail.get('backend_status')
            if type(status) is int and 400 <= status <= 599:
                backend = status
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        finally:
            exc.close()
    # Report only fixed classes and counts. Do not copy bodies, headers, commands or exception text.
    memory = []
    try:
        smi = shutil.which('nvidia-smi') or '/usr/lib/wsl/lib/nvidia-smi'
        rows = subprocess.check_output([smi,'--query-gpu=index,memory.used,memory.total',
            '--format=csv,noheader,nounits'],stderr=subprocess.DEVNULL,text=True,timeout=4)
        for row in rows.splitlines():
            idx, used, total = map(int,row.split(','))
            memory.append(f'GPU{idx}={used}/{total}MiB')
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    if not re.fullmatch(r'[@a-zA-Z0-9._-]{1,60}', model):
        model = 'unbekannt'
    message = f'Prüfung {step} • Modell {model} • Durchlauf {cycle} • {REASONS[cause]}'
    if http_status:
        message += f' • HTTP {http_status}'
    if backend:
        message += f' • Backend HTTP {backend}'
    return RuntimeError(message + ' • Ursache=' + cause + ' • ' + (', '.join(memory) or 'VRAM nicht messbar'))


def main():
    cfg=json.loads((CONFIG/'installer.json').read_text())
    token=next(s.split('=',1)[1] for s in (CONFIG/'token.env').read_text().splitlines()
               if s.startswith('KIENZLEDOKU_COMMANDER_TOKEN='))
    host='127.0.0.1' if cfg['host']=='0.0.0.0' else cfg['host']
    base='http://'+host+':'+str(cfg['port'])
    wanted_baseline=expected_baseline(cfg)
    expected_model = {'whisper': 'large-v3', 'whisper-turbo': 'large-v3-turbo'}.get(
        Path(cfg.get('asr_model_path', '')).name)
    cycle=1
    quality=cfg['default_quality']
    def get(path,body=None,content_type='application/json',final=False,auth=True):
        headers={'Content-Type':content_type}
        if auth:headers['Authorization']='Bearer '+token
        if final:headers['X-Kienzledoku-Recording-Finalized']='true'
        request=urllib.request.Request(base+path,data=body,headers=headers)
        route=path.split('?')[0]
        step=STEPS[route]
        model={'Whisper':expected_model or 'Whisper', 'Sprechertrennung':
               'Remote' if cfg.get('remote_diar_url') else 'pyannote-community-1',
               'Dokumentation':'Remote' if cfg.get('remote_llm_url') else
                    cfg.get('quality_models',{}).get(quality,quality)}.get(step,'Commander')
        if model in cfg['profiles']:
            model=Path(cfg['profiles'][model].get('path','')).parent.name or model
        try:
            with http.open(request,timeout=1500) as response:
                return json.load(response)
        except OSError as exc:
            if route=='/v1/runtime/status' or (isinstance(exc,HTTPError) and
                    route=='/v1/documentation/extract' and exc.code==409 and not
                    json.loads(body).get('recording_finalized')):
                raise
            raise verification_error(exc,step,model,cycle) from None
    def baseline():
        deadline=time.monotonic()+600
        while time.monotonic()<deadline:
            try:
                s=get('/v1/runtime/status')
                if ((s['asr_ready'] or cfg.get('asr_on_demand',False) or 'asr' not in cfg.get('enabled_roles',('asr','diar','llm'))) and all(s['loaded'][key]==value for key,value in wanted_baseline.items() if key!='asr' or not cfg.get('asr_on_demand',False) or not wanted_baseline['llm'])
                    and not s['transition_running'] and not s['pending'] and not s['active'] and not s['last_error']):
                    return s
            except (OSError,ValueError):pass
            time.sleep(.5)
        raise AssertionError('ASR-Grundzustand wurde nicht erreicht.')
    before=baseline()
    roles=set(cfg.get('enabled_roles',('asr','diar','llm')))
    if roles!={'asr','diar','llm'} or cfg.get('remote_diar_url') or cfg.get('remote_llm_url'):
        import io,wave
        from install_server import save
        stream=io.BytesIO()
        with wave.open(stream,'wb') as wav:
            wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(16000);wav.writeframes(b'\0\0'*16000)
        audio=stream.getvalue()
        if 'asr' in roles:
            body=b'--verify\r\nContent-Disposition: form-data; name="file"; filename="synthetic.wav"\r\nContent-Type: audio/wav\r\n\r\n'+audio+b'\r\n--verify--\r\n'
            assert isinstance(get('/v1/asr/final-block',body,'multipart/form-data; boundary=verify').get('text'),str)
        if 'diar' in roles:get('/v1/diarize?num_speakers=1',audio,'audio/wav',True)
        if 'llm' in roles:
            value=get('/v1/documentation/extract',json.dumps({'transcript':'Synthetischer Funktionstest. Es wurden keine Beschwerden berichtet.','recording_finalized':True}).encode(),final=True)
            assert isinstance(value.get('documentation'),dict)
        baseline()
        save('verification.json',dict(ok=True,synthetic_only=True,roles=sorted(roles),time=time.time()))
        installed=json.loads((STATE/'installed.json').read_text());installed['verified']=True;save('installed.json',installed)
        print('Ausgewählte Dienste einschließlich Commander-Weiterleitungen geprüft.');return
    group=subprocess.check_output(['systemctl','show','kienzledoku-ai.slice','-p','ControlGroup','--value'],text=True).strip()
    cgroup=Path('/sys/fs/cgroup')/group.lstrip('/')
    memory_events_before=dict(line.split() for line in (cgroup/'memory.events').read_text().splitlines())
    original=whisper_status(cfg['control_dir'])
    profiles=get('/v1/runtime/profiles')
    assert all(p['context_per_slot'] in (8192,32768) and p['slots']==1 for p in profiles['data'])
    if cfg.get('auth_enabled',True):
        try:get('/v1/runtime/status',auth=False)
        except HTTPError as exc:assert exc.code==401
        else:raise AssertionError('Tokenprüfung fehlt.')
    else: get('/v1/runtime/status',auth=False)
    try:get('/v1/documentation/extract',json.dumps({'transcript':'Synthetischer Test.'}).encode())
    except HTTPError as exc:assert exc.code==409
    else:raise AssertionError('Abschlussbestätigung fehlt.')
    samples=[];done=threading.Event()
    devices = set((cfg.get('gpu_uuids') or {}).values()) or {str(cfg['gpu_index'])}
    smi = shutil.which('nvidia-smi') or '/usr/lib/wsl/lib/nvidia-smi'
    def sample():
        while not done.is_set():
            for device in devices:
                try:
                    raw = subprocess.check_output([smi, '-i', device, '--query-gpu=memory.used,memory.total',
                                                   '--format=csv,noheader,nounits'], text=True, timeout=5)
                    used,total = map(float, raw.strip().split(','))
                    samples.append(dict(device=device, used_mib=used, total_mib=total))
                except (OSError,ValueError,subprocess.SubprocessError):
                    pass
            done.wait(.2)
    thread=threading.Thread(target=sample,daemon=True);thread.start()
    result={'started':time.time(),'synthetic_only':True,'profiles':profiles,'baseline_before':before,'cycles':[]}
    try:
        with tempfile.TemporaryDirectory(prefix='kienzledoku-verify-') as temp:
            folder=Path(temp)
            subprocess.run(['espeak-ng','-v','de','-s','145','-w',str(folder/'source.wav'),
                'Seit drei Tagen besteht Husten. Fieber wird verneint. Die Lunge ist frei. '
                'Wir empfehlen ausreichend Flüssigkeit. Bei Verschlechterung erneute Vorstellung.'],check=True)
            subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-y','-i',str(folder/'source.wav'),
                            '-ar','16000','-ac','1',str(folder/'test.wav')],check=True)
            wav=(folder/'test.wav').read_bytes()
            qualities=[p['id'] for p in profiles['data']]
            for number,quality in enumerate(qualities*3):
                cycle=number+1
                print('Prüfe vollständige Audiokette',cycle,flush=True)
                started=time.monotonic();boundary='kienzledoku-verify-boundary'
                multipart=(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="synthetic.wav"\r\n'
                           'Content-Type: audio/wav\r\n\r\n').encode()+wav+(
                           f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="language"\r\n\r\nde\r\n--{boundary}--\r\n').encode()
                asr=get('/v1/asr/final-block',multipart,'multipart/form-data; boundary='+boundary)
                assert isinstance(asr.get('text'),str) and asr['text'].strip()
                # The INT8 endpoint identifies the selected model even if it is
                # parked again before the next status request.
                if expected_model and 'model' in asr and asr['model'] != 'whisper-' + expected_model:
                    raise ValueError(f'Der Whisper-Endpunkt meldet ein anderes Modell als {expected_model}.')
                diar=get('/v1/diarize?num_speakers=1',wav,'audio/wav',True)
                assert diar['ok'] and isinstance(diar['segments'],list) and diar['segments']
                response=get('/v1/documentation/extract',json.dumps(dict(recording_finalized=True,
                    transcript=asr['text'],quality=quality)).encode())
                assert response['commander']['used_quality']==quality and not response['commander']['fallback_used']
                document=response['documentation']
                assert set(document)==set(cfg.get('enabled_fields',['anamnese','befund','therapie','prozedere']))
                assert all(isinstance(v,str) for v in document.values()) and any(document.values())
                restored=baseline();current=whisper_status(cfg['control_dir'])
                check_worker(original,current,wanted_baseline['asr'],expected_model)
                result['cycles'].append(dict(number=number+1,elapsed_s=time.monotonic()-started,
                    asr_characters=len(asr['text']),diar_segments=len(diar['segments']),
                    used_quality=response['commander']['used_quality'],
                    fallback_used=response['commander']['fallback_used'],restored=restored,
                    worker_identity_preserved=True))
        memory_events_after=dict(line.split() for line in (cgroup/'memory.events').read_text().splitlines())
        assert int(memory_events_after['oom'])==int(memory_events_before['oom'])
        assert int(memory_events_after['oom_kill'])==int(memory_events_before['oom_kill'])
        assert int((cgroup/'memory.swap.current').read_text())==0
        by_device = {}
        for device in sorted(devices):
            readings = [s for s in samples if s['device']==device]
            by_device[device] = dict(samples=len(readings),peak_vram_mib=max((s['used_mib'] for s in readings),default=None),
                                     minimum_free_vram_mib=min((s['total_mib']-s['used_mib'] for s in readings),default=None))
        primary = (cfg.get('gpu_uuids') or {}).get('llm',str(cfg['gpu_index']))
        result.update(ok=True,finished=time.time(),gpus=by_device,
                      peak_vram_mib=by_device[primary]['peak_vram_mib'],
                      minimum_free_vram_mib=by_device[primary]['minimum_free_vram_mib'],
                      samples=len(samples),sampling_interval_target_s=.2,
                      stack_cgroup_memory_peak_bytes=int((cgroup/'memory.peak').read_text()),
                      stack_cgroup_memory_max_bytes=int((cgroup/'memory.max').read_text()),
                      stack_cgroup_swap_bytes=int((cgroup/'memory.swap.current').read_text()),
                      memory_events_before=memory_events_before,memory_events_after=memory_events_after)
    except BaseException as exc:
        result.update(ok=False,error_type=type(exc).__name__,finished=time.time())
        raise
    finally:
        done.set();thread.join(timeout=6)
        STATE.mkdir(parents=True,exist_ok=True)
        path=STATE/'verification.json';path.write_text(json.dumps(result,indent=2)+'\n');path.chmod(0o600)
    print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__=='__main__':main()
