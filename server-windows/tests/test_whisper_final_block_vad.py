"""Multipart requests to the WSL service used by both INT8 Whisper models."""
from http.client import HTTPConnection
from http.server import HTTPServer
from importlib.util import find_spec
import io
import json
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch
import wave

import turbo_asr


@unittest.skipUnless(find_spec('numpy'), 'Whisper audio processing requires numpy')
class FinalBlockVadTests(unittest.TestCase):
    def setUp(self):
        self.model = self.enterContext(patch.object(turbo_asr, 'MODEL', Mock()))
        self.enterContext(patch.object(turbo_asr, 'CONTROL', Mock(), create=True))
        self.server = self.enterContext(HTTPServer(('127.0.0.1', 0), turbo_asr.Handler))
        thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.01})
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        audio = io.BytesIO()
        with wave.open(audio, 'wb') as wav:
            wav.setparams((1, 2, 16000, 0, 'NONE', ''))
            wav.writeframes(bytes(32000))
        self.wav = audio.getvalue()

    def post(self, flag=None):
        body = b'--test\r\nContent-Disposition: form-data; name="file"; filename="synthetic.wav"\r\nContent-Type: audio/wav\r\n\r\n'
        body += self.wav + b'\r\n'
        if flag is not None:
            body += b'--test\r\nContent-Disposition: form-data; name="kienzlefon_vad"\r\n\r\n' + flag + b'\r\n'
        client = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            client.request('POST', '/v1/asr/final-block', body + b'--test--\r\n',
                           {'Content-Type': 'multipart/form-data; boundary=test'})
            response = client.getresponse()
            return response.status, json.load(response)
        finally:
            client.close()

    def test_silence_and_default_requests_are_independent(self):
        segments = MagicMock()
        segments.__iter__.side_effect = AssertionError('Whisper decoded a block with no speech')
        self.model.transcribe.return_value = (segments, SimpleNamespace(language='de', duration_after_vad=0))
        status, silence = self.post(b'true')
        self.assertEqual(status, 200)
        self.assertIs(self.model.transcribe.call_args.kwargs['vad_filter'], True)
        self.assertIs(silence['decoder']['vad_filter'], True)
        self.assertIs(silence['vad_no_speech'], True)
        self.assertEqual((silence['text'], silence['segments'], silence['words']), ('', [], []))

        segment = SimpleNamespace(text=' Beispiel', start=0., end=1., words=[])
        self.model.transcribe.return_value = ([segment], SimpleNamespace(language='de'))
        for flag in (None, b'false'):
            with self.subTest(flag=flag):
                status, result = self.post(flag)
                self.assertEqual(status, 200)
                self.assertIs(self.model.transcribe.call_args.kwargs['vad_filter'], False)
                self.assertEqual(result['text'], 'Beispiel')
                self.assertEqual(result['decoder'], turbo_asr.DECODER)
                self.assertNotIn('vad_no_speech', result)

    def test_detected_speech_is_independent_of_transcript(self):
        word = SimpleNamespace(start=0., end=0.5, word=' Hallo', probability=0.9)
        segment = SimpleNamespace(text=' Hallo', start=0., end=0.5, words=[word])
        for parts in ([segment], []):
            with self.subTest(parts=parts):
                self.model.transcribe.return_value = (parts, SimpleNamespace(language='de', duration_after_vad=0.5))
                status, result = self.post(b'true')
                self.assertEqual(status, 200)
                self.assertIs(result['vad_no_speech'], False)
                self.assertIs(result['decoder']['vad_filter'], True)
                self.assertEqual(result['text'], 'Hallo' if parts else '')
                self.assertEqual(result['words'], [vars(word)] if parts else [])

    def test_invalid_flag_rejected_before_inference(self):
        status, result = self.post(b'unknown')
        self.assertEqual((status, result['error']), (422, 'invalid_kienzlefon_vad'))
        self.model.transcribe.assert_not_called()
