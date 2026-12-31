"""Langer Vorlauf bei Deutsch: Whisper hört den Zusammenhang, jedes Wort bleibt einmalig."""
import asyncio
from array import array
import io
from types import SimpleNamespace, ModuleType
import tempfile
import threading
import unittest
from unittest import mock
import wave

import kienzledoku_asr_v6 as asr
import kienzledoku_speech as speech
from kienzledoku_vad import AudioControls


def options(**changes):
    values = dict(pause_seconds=.8, short_block_pause_seconds=1.5,
        min_block_seconds=4., max_block_seconds=20., context_seconds=.7, lead_context_seconds=8.,
        segment_frame_ms=30, audio_controls=AudioControls(False, -50),
        asr='http://synthetic.invalid:8185', commander=None, language='de',
        asr_api_key=None, asr_timeout=2., audio_chunk_ms=100, status_seconds=5.,
        input_wav=None, replay_speed=1., device=None, wav='', json='', ram_only=True,
        quiet=True, stop_event=threading.Event(), event_callback=lambda event: None)
    values.update(changes)
    return SimpleNamespace(**values)


def numbered(seconds):
    """Jede Sekunde trägt ihre Nummer als Pegel; None ist eine Sekunde Stille."""
    samples = array('h')
    for number in seconds:
        level = 0 if number is None else 1000 + 100 * number
        samples.extend([level, -level] * (asr.SR // 2))
    return samples.tobytes()


def read_numbers(wav):
    """Synthetisches Whisper: ein Wort je Sekundennummer mit den Zeiten aus dem Ton."""
    with wave.open(io.BytesIO(wav)) as source:
        samples = array('h', source.readframes(source.getnframes()))
    words, step = [], asr.SR // 100
    for index in range(0, len(samples) - step + 1, step):
        level = max(samples[index:index + step])
        if level < 1000 or level % 100:
            continue
        text, at = ' %d' % ((level - 1000) // 100), index / asr.SR
        if words and words[-1]['word'] == text:
            words[-1]['end'] = at + .01
        else:
            words.append({'word': text, 'start': at, 'end': at + .01})
    return len(samples) / asr.SR, {'text': ''.join(w['word'] for w in words), 'words': words, 'segments': []}


class LeadContextTests(unittest.TestCase):
    def record(self, talk, **changes):
        args, sent = options(**changes), []

        class Stream:
            active = True
            def __init__(self, append): self.append = append
            def start(self): self.append(talk); args.stop_event.set()
            def stop(self): self.active = False
            def close(self): pass

        def transcribe(_url, wav, *rest):
            length, result = read_numbers(wav)
            sent.append((length, result['text'].split()))
            return dict(result, multilingual=rest[-1])
        fake = ModuleType('kienzledoku_audio')
        fake.create_input = lambda _sd, _device, append, _emit, _ms: (Stream(append), [])
        with mock.patch.dict('sys.modules', {'sounddevice': ModuleType('sounddevice'), 'kienzledoku_audio': fake}), \
                mock.patch.object(asr, 'transcribe_final_block_http', side_effect=transcribe):
            payload = asyncio.run(asr.run_recording(args))
        self.assertEqual(0, payload['metrics']['failed'])
        return payload, sent

    # 5 s Sprache, 1 s Pause, 12 s Sprache, 1 s Pause, 25 s Sprache ohne Pause
    TALK = numbered(list(range(5)) + [None] + list(range(5, 17)) + [None] + list(range(17, 42)))

    def test_lead_carries_context_but_every_word_appears_once(self):
        expected = ' '.join(str(number) for number in range(42))
        short, short_sent = self.record(self.TALK, lead_context_seconds=.7)
        long, long_sent = self.record(self.TALK)
        self.assertEqual(expected, short['transcript'])
        self.assertEqual(expected, long['transcript'])
        self.assertEqual([(b['core_start'], b['core_end']) for b in short['blocks']],
                         [(b['core_start'], b['core_end']) for b in long['blocks']])
        self.assertEqual('5', [n for n in long_sent[1][1] if n not in long_sent[0][1]][0])
        self.assertEqual(['0', '1', '2', '3', '4'], long_sent[1][1][:5])
        self.assertNotIn('0', short_sent[1][1])
        self.assertLessEqual(max(length for length, _ in long_sent), 30)
        self.assertEqual(8., long['segmentation']['lead_context_seconds'])

    def test_audio_length_and_transcript_for_all_presets(self):
        talk = numbered(range(47))
        for lead in (.7, 2., 4., 6., 8.):
            with self.subTest(lead=lead):
                payload, sent = self.record(talk, lead_context_seconds=lead)
                core = payload['blocks'][1]
                expected = core['core_end'] - core['core_start'] + lead + .7
                self.assertAlmostEqual(expected, sent[1][0], places=3)
                self.assertEqual(' '.join(map(str, range(47))), payload['transcript'])

    def test_record_uses_commander_and_legacy_settings(self):
        from kienzledoku_commander_client import CommanderClient, CommanderRequestError
        with tempfile.TemporaryDirectory() as directory:
            manager = speech.SpeechRecognitionManager(directory)
            manager.commander = client = CommanderClient('http://127.0.0.1:8185')
            config = dict(prompt='Test', prompt_template='Test', fields=['anamnese'])
            for lead in (700, 2000, 4000, 6000, 8000, None):
                reply = dict(config, asr_lead_ms=lead) if lead else config
                with mock.patch.object(client, 'request', return_value=reply):
                    manager.load_documentation_settings()
                args = manager._recording_args()
                self.assertEqual((lead or 700)/1000, args.lead_context_seconds)
                self.assertEqual(.7, args.context_seconds)
            for bad in (True, '4000', 4000., 0, 1, 9000):
                with mock.patch.object(client, 'request', return_value=dict(config, asr_lead_ms=bad)):
                    with self.assertRaises(RuntimeError):
                        manager.load_documentation_settings()
            with mock.patch.object(client, 'request', side_effect=CommanderRequestError('legacy', status=404)):
                manager.load_documentation_settings()
            self.assertEqual(.7, manager._recording_args().lead_context_seconds)

    def test_multilingual_keeps_short_lead(self):
        short, short_sent = self.record(self.TALK, lead_context_seconds=.7, audio_controls=AudioControls(False, -50, True))
        long, long_sent = self.record(self.TALK, audio_controls=AudioControls(False, -50, True))
        self.assertEqual(short['transcript'], long['transcript'])
        self.assertEqual([words for _, words in short_sent], [words for _, words in long_sent])
        for (a, _), (b, _) in zip(short_sent, long_sent):
            self.assertAlmostEqual(a, b, places=3)

    def test_speech_only_in_long_lead_never_sends_a_silent_core(self):
        # Schnitt nach 20 s: Die letzten 0,7 s sind still, in den 8 s davor wird gesprochen.
        talk = numbered(range(20))[:int(19.26 * asr.SR) * 2] + bytes(26 * asr.SR * 2)
        for lead in (.7, 8.):
            payload, sent = self.record(talk, lead_context_seconds=lead)
            self.assertEqual('failsafe_max', payload['blocks'][0]['reason'])
            self.assertEqual(' '.join(map(str, range(20))), payload['transcript'])
            self.assertEqual(1, len(sent))

    def test_vad_span_only_in_lead_is_skipped_and_offsets_stay_absolute(self):
        job = {'core_start': 20., 'core_end': 30., 'short_start': 19.3, 'is_final': True}
        spans = [{'start': 0, 'end': 5 * asr.SR}, {'start': 7 * asr.SR, 'end': 18 * asr.SR}]
        reply = {'words': [{'word': ' davor', 'start': .2, 'end': .6}, {'word': ' danach', 'start': 2., 'end': 2.4}]}
        for multilingual, begin in ((False, 19.), (True, 26.3)):
            args = options(audio_controls=AudioControls(True, -50, multilingual))
            with mock.patch('kienzledoku_vad.speech_spans', return_value=[dict(s) for s in spans]) as detect, \
                    mock.patch.object(asr, 'transcribe_final_block_http', return_value=dict(reply, multilingual=True)):
                result = asyncio.run(asr.transcribe_vad_block(args, 'synthetic', numbered([1] * 18), job, 12.))
            self.assertEqual((18 if not multilingual else 10.7) * asr.SR * 2, len(detect.call_args.args[0]))
            self.assertAlmostEqual(begin + 2., 12. + result['words'][-1]['start'], places=3)
            _, words, _, _ = asr._select_result_for_core(result, 12., 20., 30., True)
            self.assertNotIn(' davor', [w['text'] for w in words if w['start'] < 20])

    def test_lead_fits_the_whisper_window(self):
        args = options()
        self.assertAlmostEqual(32., asr.lead_start(args, 40., 60.))
        self.assertAlmostEqual(35.7, asr.lead_start(args, 40., 65.))
        self.assertAlmostEqual(39.3, asr.lead_start(args, 40., 80.))
        self.assertEqual(0., asr.lead_start(args, 3., 9.))
        del args.lead_context_seconds
        self.assertAlmostEqual(39.3, asr.lead_start(args, 40., 60.))

    def test_record_uses_four_seconds_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            args = speech.SpeechRecognitionManager(directory)._recording_args()
        self.assertEqual((.7, 4.), (args.context_seconds, args.lead_context_seconds))
        self.assertLessEqual(args.lead_context_seconds + args.max_block_seconds + args.context_seconds, asr.ASR_WINDOW_SECONDS)


if __name__ == '__main__':
    unittest.main()
