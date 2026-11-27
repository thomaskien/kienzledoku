"""Contract of the optional KienzleFon filter on the MLX final-block endpoint."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

path = Path(__file__).resolve().parents[1] / 'local-ai-macos/asr_server_mlx.py'
spec = importlib.util.spec_from_file_location('mac_whisper', path)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class MacWhisperVadTests(unittest.TestCase):
    def form(self, flag):
        parts = [b'--b\r\nContent-Disposition: form-data; name="file"\r\n\r\nwav\r\n']
        if flag is not None:
            parts.append(b'--b\r\nContent-Disposition: form-data; name="kienzlefon_vad"\r\n\r\n'
                         + flag + b'\r\n')
        parts.append(b'--b--\r\n')
        return worker.parse_multipart('multipart/form-data; boundary=b', b''.join(parts))

    def test_boolean_form_values(self):
        for value, expected in [(None, None), (b'false', False), (b'0', False),
                                (b'TRUE', True), (b'on', True), (b'1', True)]:
            with self.subTest(value=value):
                self.assertEqual(self.form(value), (b'wav', 'de', expected))
        with self.assertRaises(worker.InvalidVadOption):
            self.form(b'unknown')

    def test_disabled_filter_and_legacy_response(self):
        decoder = Mock()
        decoder.transcribe.return_value = {'text': 'Probe'}
        with patch.dict(worker.RUNTIME, mlx_whisper=decoder), patch.object(worker, 'speech_chunks') as detect:
            for flag in (None, False):
                audio = object()
                reply = worker.transcribe_block(audio, 1, 'de', flag)
                self.assertIs(decoder.transcribe.call_args.args[0], audio)
                self.assertNotIn('vad_no_speech', reply)
                if flag is None:
                    self.assertIsInstance(reply['decoder'], str)
                else:
                    self.assertIs(reply['decoder']['vad_filter'], False)
            detect.assert_not_called()

    def test_silence_skips_whisper_and_reports_the_original_duration(self):
        with patch.dict(worker.RUNTIME, clear=True), patch.object(worker, 'speech_chunks', return_value=[]):
            reply = worker.transcribe_block([], 4, 'en', True)
        self.assertIs(reply['vad_no_speech'], True)
        self.assertIs(reply['decoder']['vad_filter'], True)
        self.assertEqual((reply['text'], reply['words'], reply['segments']), ('', [], []))
        self.assertEqual((reply['duration'], reply['language']), (4, 'en'))

    def test_separate_decodes_preserve_repetitions_and_original_word_times(self):
        audio = bytes(80000)
        chunks = [dict(start=16000, end=24000), dict(start=48000, end=64000)]
        decoder = Mock()
        def repeat(samples, **kwargs):
            return dict(text=' Tag', segments=[dict(start=0, end=1, words=[dict(start=.1, end=.4, word=' Tag')])])
        decoder.transcribe.side_effect = repeat
        with patch.dict(worker.RUNTIME, mlx_whisper=decoder), patch.object(worker, 'speech_chunks', return_value=chunks):
            reply = worker.transcribe_block(audio, 5., 'de', True)
            self.assertEqual([len(call.args[0]) for call in decoder.transcribe.call_args_list], [8000,16000])
            self.assertIs(reply['vad_no_speech'], False)
            self.assertEqual((reply['text'], reply['duration']), ('Tag Tag', 5.))
            self.assertEqual([(w['start'], w['end']) for w in reply['words']], [(1.1,1.4), (3.1,3.4)])
            one, two = reply['segments']
            self.assertEqual((one['start'], one['end'], one['words']), (1.,1.5,reply['words'][:1]))
            self.assertEqual((two['start'], two['end'], two['words']), (3.,4.,reply['words'][1:]))

    def test_detected_speech_with_empty_transcript_is_not_silence(self):
        decoder = Mock()
        decoder.transcribe.return_value = dict(text='', segments=[])
        with patch.dict(worker.RUNTIME, mlx_whisper=decoder), patch.object(worker, 'speech_chunks', return_value=[dict(start=0, end=20)]):
            self.assertIs(worker.transcribe_block(bytes(20), .00125, 'de', True)['vad_no_speech'], False)
