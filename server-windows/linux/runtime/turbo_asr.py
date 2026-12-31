"""On-demand Whisper Large/Turbo INT8/FP32 final-block backend. Audio stays in memory."""
import gc
import io
import json
import os
import time
import wave
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from kienzledoku_commander.worker import Controller, serve_control, close_control

MODEL=None
LOADED_ID=None
MODEL_PATH=os.environ.get('KIENZLEDOKU_WHISPER_MODEL','')
IS_LARGE = os.path.basename(MODEL_PATH.rstrip('/')) == 'whisper'
MODEL_NAME = 'whisper-large-v3' if IS_LARGE else 'whisper-large-v3-turbo'
DECODER = 'faster-whisper-large-int8_float32' if IS_LARGE else 'faster-whisper-turbo-int8_float32'
MAX_BYTES=256*1024*1024
# „Mehrsprachig“ in Record. Liste und Schwelle stehen ebenso in local-ai-macos/asr_server_mlx.py.
MULTILINGUAL_LANGUAGES=('en','fr','it','es','pl','ro','ru','uk','tr','ar')
MULTILINGUAL_MIN_PROBABILITY=0.95

def load(_request):
    global MODEL, LOADED_ID
    if MODEL is None:
        from kienzledoku_commander.model_evidence import verified_whisper
        before = verified_whisper(MODEL_PATH)
        from faster_whisper import WhisperModel
        MODEL=WhisperModel(MODEL_PATH,device='cuda',device_index=0,compute_type='int8_float32',local_files_only=True)
        LOADED_ID = before if before and before == verified_whisper(MODEL_PATH) else None

def park():
    global MODEL
    if MODEL is not None:
        MODEL.model.unload_model(to_cpu=False)
        MODEL=None
        gc.collect()


class InvalidVad(ValueError):
    """The request contains an invalid kienzlefon_vad form value."""


def audio_input(content_type,body):
    if not content_type.lower().startswith('multipart/form-data'):raise ValueError()
    msg=BytesParser(policy=policy.default).parsebytes(b'Content-Type: '+content_type.encode('ascii')+b'\r\nMIME-Version: 1.0\r\n\r\n'+body)
    audio=None;language='de'
    vad_filter = False
    multilingual = False
    for part in msg.iter_parts():
        key=part.get_param('name',header='content-disposition')
        if key=='file':audio=part.get_payload(decode=True)
        if key=='language':language=part.get_payload(decode=True).decode().strip() or 'de'
        if key == 'kienzlefon_vad':
            value = part.get_payload(decode=True).lower()
            if value in (b'1', b'true', b't', b'on', b'yes', b'y'):
                vad_filter = True
            elif value in (b'', b'0', b'false', b'f', b'off', b'no', b'n'):
                vad_filter = False
            else:
                raise InvalidVad()
        if key == 'kienzledoku_multilingual':
            value = part.get_payload(decode=True).lower()
            if value not in (b'1', b'true', b'0', b'false'): raise ValueError()
            multilingual = value in (b'1', b'true')
    if multilingual: language = 'auto'
    if not audio or len(language)>16:raise ValueError()
    if language == "whisper-auto": language = None
    with wave.open(io.BytesIO(audio),'rb') as f:
        if (f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getcomptype())!=(1,2,16000,'NONE'):raise ValueError()
        if f.getnframes()>7200*16000:raise ValueError()
        frames=f.readframes(f.getnframes())
        if len(frames)!=f.getnframes()*2:raise ValueError()
    return frames, language, vad_filter


def choose_language(probabilities, duration=0):
    """Keep the original short-answer rule. Broaden detection on longer speech."""
    foreign = {code: probabilities.get(code, 0.0) for code in MULTILINGUAL_LANGUAGES}
    if sum(foreign.values()) >= MULTILINGUAL_MIN_PROBABILITY:
        return max(foreign, key=foreign.get)
    if duration >= 2.0:
        candidates = {code: p for code, p in probabilities.items() if code != 'de'}
        if sum(candidates.values()) >= MULTILINGUAL_MIN_PROBABILITY:
            return max(candidates, key=candidates.get)
    return 'de'


def transcribe(frames, language, vad_filter=False):
    import numpy as np
    started=time.monotonic();audio=np.frombuffer(frames,dtype='<i2').astype(np.float32)/32768.0
    multilingual = language == 'auto'
    if multilingual:
        _best,_probability,ranked=MODEL.detect_language(audio)
        language=choose_language(dict(ranked), len(frames) / 32000)
    parts,info=MODEL.transcribe(audio,language=language,word_timestamps=True,condition_on_previous_text=False,vad_filter=vad_filter,beam_size=5)
    no_speech = vad_filter and info.duration_after_vad == 0
    if no_speech:
        parts = ()
    segments=[];words=[]
    for part in parts:
        segments.append(dict(start=part.start,end=part.end,text=part.text))
        words.extend(dict(start=w.start,end=w.end,word=w.word,probability=w.probability) for w in (part.words or []))
    elapsed=time.monotonic()-started;duration=len(frames)/32000
    result = dict(text=''.join(v['text'] for v in segments).strip(),segments=segments,words=words,
        language=info.language,duration=duration,processing_seconds=elapsed,rtf=elapsed/duration if duration else None,
        decoder=DECODER,model=MODEL_NAME,device='cuda')
    if multilingual:result['multilingual']=True
    if vad_filter:
        result['decoder'] = dict(name=DECODER, vad_filter=True)
        result['vad_no_speech'] = bool(no_speech)
    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def reply(self,status,value):
        raw=json.dumps(value,allow_nan=False).encode();self.send_response(status)
        self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        self.reply(200 if self.path=='/health' else 404,dict(ok=True,resident=CONTROL.loaded))
    def do_POST(self):
        if self.path!='/v1/asr/final-block':self.reply(404,dict(error='not_found'));return
        try:
            if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:raise ValueError()
            length=int(self.headers['Content-Length'])
            if not 0<length<=MAX_BYTES:raise ValueError()
            body=self.rfile.read(length)
            if len(body)!=length:raise ValueError()
            frames, language, vad_filter = audio_input(self.headers.get('Content-Type',''), body)
        except InvalidVad:
            self.reply(422, dict(error='invalid_kienzlefon_vad'))
            return
        except (ValueError,TypeError,wave.Error,UnicodeError):self.reply(400,dict(error='invalid_audio'));return
        if not CONTROL.gate.enter_now():self.reply(503,dict(error='model_standby'));return
        try:self.reply(200,transcribe(frames,language,vad_filter))
        except Exception:self.reply(500,dict(error='asr_failed'))
        finally:CONTROL.gate.leave()


if __name__=='__main__':
    from importlib.metadata import version
    backend_version = version('ctranslate2')
    def describe():
        ct = MODEL.model if MODEL is not None else None
        return dict(actual_model=LOADED_ID if ct else None, backend='CTranslate2/faster-whisper',
                    backend_version=backend_version, precision=getattr(ct,'compute_type',None),
                    device=getattr(ct,'device',None))
    CONTROL=Controller(park,load,describe)
    CONTROL.operate({'operation':'park'})
    control=serve_control(CONTROL,'whisper.sock')
    server=HTTPServer(('127.0.0.1',8179),Handler)
    try:server.serve_forever()
    finally:server.server_close();close_control(control);park()
