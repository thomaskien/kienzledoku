"""Lokale Auswahl für zusammengezogene Dosierungen in Record. Nur erfundene Sätze."""
import importlib.util
import tempfile

import kienzledoku_asr_v6 as asr
import kienzledoku_speech as speech
import threading
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


turbo = module('merged_doses_turbo', 'server-windows/linux/runtime/turbo_asr.py')
mlx = module('merged_doses_mlx', 'local-ai-macos/asr_server_mlx.py')

# Wortlisten, wie Whisper sie zerlegt, und der erwartete Text.
MERGED = [
    ((' Ibuprofen', ' 402', ' Mal', ' am', ' Tag.'), ' Ibuprofen 400 zweimal am Tag.'),
    ((' ASS', ' 101', '-mal', ' täglich'), ' ASS 100 einmal täglich'),
    ((' ASS', ' 101-mal', ' täglich'), ' ASS 100 einmal täglich'),
    ((' Ramipril', ' 2', ',52', ' mal', ' täglich.'), ' Ramipril 2,5 zweimal täglich.'),
    ((' Metformin', ' 1002', ' mal', ' täglich,', ' ASS', ' 101', ' mal', ' täglich'),
     ' Metformin 1000 zweimal täglich, ASS 100 einmal täglich'),
    ((' Metformin', ' 1.002', ' mal', ' täglich'), ' Metformin 1.000 zweimal täglich'),
    ((' Gabapentin', ' 303', ' mal', ' pro', ' Tag'), ' Gabapentin 300 dreimal pro Tag'),
    ((' Novaminsulfon', ' 504', ' mal', ' tgl.'), ' Novaminsulfon 500 viermal tgl.'),
]
UNCHANGED = [
    'Ich inhaliere 10 mal am Tag',
    '12 mal am Tag',
    'Ich huste 50 mal am Tag',
    'Der Puls ist 102, der Blutdruck 140',
    'Das habe ich 102 mal gesagt',
    '3 mal täglich 1,5 Tabletten',
    'Ibuprofen 400 zweimal täglich',
    'Übung 15 mal, dreimal am Tag',
    'Fieber 38,4, 3 mal täglich gemessen',
    'Insulin 10 Einheiten 3 mal täglich zum Essen',
    'Ibuprofen 405 mal täglich',        # fünfmal täglich ist nicht Teil der Regel
    'Ibuprofen 412 mal täglich',
]


def words(*texts):
    return [dict(start=float(i), end=float(i + 1), word=text, probability=.9) for i, text in enumerate(texts)]


def joined(items):
    return ''.join(item['word'] for item in items)


class RuleTests(unittest.TestCase):
    def test_only_accepted_matches_change(self):
        for parts, expected in MERGED:
            raw = ''.join(parts).strip()
            with self.subTest(raw=raw):
                local = speech.LiveCorrections()
                local.add_block(1, raw, [])
                self.assertEqual(raw, local.preview(''))
                self.assertTrue(local.rows)
                for row in local.rows:
                    local.choose(row['id'], 'accept')
                self.assertEqual(expected.strip(), local.preview(''))
                self.assertEqual(raw, local.raw)

    def test_no_suggestions_outside_pattern_or_across_gaps(self):
        for text in UNCHANGED + ['22 mal täglich', '402 mal morgens', '101 mal täglichkeitsbedingt',
                                 'Ibuprofen 402\n[S2] mal täglich', '102 mal\nam Tag',
                                 '402\nmal täglich', 'Messung 1,405 mal täglich']:
            with self.subTest(text=text):
                local = speech.LiveCorrections()
                local.add_block(1, text, [])
                self.assertFalse(local.matches)
        local = speech.LiveCorrections()
        local.add_block(1, 'Ibuprofen 402', [])
        local.add_block(3, 'mal täglich', [])
        self.assertFalse(local.matches)
        local.add_block(2, '', [])
        self.assertFalse(local.matches)

    def test_no_context_free_replacement(self):
        raw = 'Ich huste 102 Mal am Tag.'
        local = speech.LiveCorrections()
        local.add_block(1, raw, [])
        self.assertEqual(raw, local.preview(''))
        self.assertEqual((raw, raw, False), local.finalize(raw, raw, []))

    def test_foreign_tokens_with_identical_text(self):
        phrase = '402 mal täglich'
        text = phrase + ' ' + phrase
        tokens = [dict(text=phrase, language='en'), dict(text=phrase)]
        local = speech.LiveCorrections()
        local.add_block(1, text, asr.foreign_spans(text, tokens))
        self.assertEqual(text, local.preview(''))
        self.assertEqual([len(phrase)+1], [row['start'] for row in local.rows])
        self.assertEqual([(0, len(text))], asr.foreign_spans(text, [dict(text='wrong', language='en')]))

    def test_duplicate_anchors_offsets_and_speakers(self):
        local = speech.LiveCorrections()
        phrase = '102 mal täglich'
        local.add_block(1, phrase, [])
        local.add_block(2, phrase, [])
        prefix = 'Ärzte 👩‍⚕️'
        text = local.preview(prefix)
        first, second = local.rows
        local.choose(first['id'], 'edit', 'eigene Angabe')
        text = local.preview(prefix)
        self.assertEqual(phrase, text[local.rows[1]['start']:local.rows[1]['end']])
        local.choose(second['id'], 'accept')
        local.choose(first['id'], 'undo')
        local.choose(first['id'], 'keep')
        local.add_block(3, 'Ende.', [])
        self.assertEqual(prefix + '\n\n102 mal täglich 100 zweimal täglich Ende.', local.preview(prefix))
        paragraphs = [dict(speaker='A', text=phrase), dict(speaker='B', text=phrase+' Ende.')]
        rendered = '[A] ' + phrase + '\n[B] ' + phrase + ' Ende.'
        self.assertEqual(('102 mal täglich 100 zweimal täglich Ende.',
                          '[A] 102 mal täglich\n[B] 100 zweimal täglich Ende.', False),
                         local.finalize(local.raw, rendered, paragraphs))
        self.assertTrue(local.finalize(local.raw, rendered.replace('102', '103'), paragraphs)[2])
        self.assertTrue(local.finalize('Zusatz ' + local.raw, rendered, paragraphs)[2])

    def test_stale_actions_and_invalid_manual_input(self):
        local = speech.LiveCorrections()
        local.add_block(1, '402 mal täglich', [])
        local.preview('')
        identifier = local.rows[0]['id']
        for invalid in ('  ', 'a\nb', 'X'*121, '\t', 'a\x00b'):
            with self.assertRaises(ValueError):
                local.choose(identifier, 'edit', invalid)
        for action in ('undo', 'unknown'):
            with self.assertRaises(ValueError):
                local.choose(identifier, action)
        local.choose(identifier, 'keep')
        with self.assertRaises(ValueError):
            local.choose(identifier, 'accept')
        local.add_block(1, '102 mal täglich', [])
        with self.assertRaises(ValueError):
            local.choose(identifier, 'accept')


class RecordTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.manager = speech.SpeechRecognitionManager(tmp.name)
        self.manager.commander = mock.Mock(url='http://synthetic.invalid', timeout=1)
        self.manager.quality_profiles = [{'id':'basis'}]
        self.manager.commander.extract.return_value = ({'anamnese':'Test'},
            dict(notice='', requested_quality='basis', used_quality='basis'))
        self.manager.record_options['diarization'] = True
        self.payload = dict(transcript='Ibuprofen 402 mal täglich.', recording_finalized=True,
                            _audio_wav=b'synthetic', segments=[], words=[
            dict(text=t,start=i,end=i+1) for i,t in enumerate((' Ibuprofen',' 402',' mal',' täglich.'))])
        self.single = [dict(start=0, end=23, speaker='A')]

    def record(self, speakers, choice=None, *, late=False, **overrides):
        manager = self.manager
        manager.status = speech.STATUS_RECORDING
        manager.stop_event = threading.Event()

        async def recording(args):
            args.event_callback(dict(type='final_block', text='Ibuprofen 402', block_id=1))
            self.assertFalse(manager.snapshot()['live_corrections'])
            if late:
                manager.stop()
            args.event_callback(dict(type='final_block', text='mal täglich.', block_id=2))
            rows = manager.snapshot()['live_corrections']
            if late:
                self.assertFalse(rows)
            else:
                self.assertEqual(1, len(rows))
                if choice:
                    manager.choose_correction(rows[0]['id'], choice, 'manuelle Angabe')
                manager.stop()
                with self.assertRaises(ValueError):
                    manager.choose_correction(rows[0]['id'], 'accept')
            manager.commander.extract.assert_not_called()
            return dict(self.payload, **overrides)

        with mock.patch.object(speech, 'run_recording', new=recording), \
                mock.patch.object(speech, 'diarize_audio', return_value=dict(segments=speakers)), \
                mock.patch.dict('os.environ', KIENZLEDOKU_NO_DIARIZATION=''):
            manager._run_ram_pipeline('', '', False)
        self.assertEqual('ready', manager.status, manager.message)
        self.assertFalse(manager.snapshot()['live_corrections'])
        self.assertFalse(manager.corrections.matches)
        sent = manager.commander.extract.call_args.args[0]
        self.assertEqual(manager.diarized_text, sent)
        return sent

    def test_original_without_click(self):
        self.assertEqual('[A] Ibuprofen 402 mal täglich.', self.record(self.single))

    def test_late_block_after_stop(self):
        self.assertEqual('[A] Ibuprofen 402 mal täglich.', self.record(self.single, late=True))

    def test_keep(self):
        self.assertEqual('[A] Ibuprofen 402 mal täglich.', self.record(self.single, 'keep'))

    def test_manual_edit_with_segment_fallback(self):
        result = self.record(self.single, 'edit', words=[], segments=[dict(w, text=w['text'].strip()) for w in self.payload['words']])
        self.assertEqual('[A] Ibuprofen manuelle Angabe.', result)

    def test_missing_space_at_block_boundary(self):
        self.payload['words'][2]['text'] = 'mal'
        self.assertEqual('[A] Ibuprofen 400 zweimal täglich.', self.record(self.single, 'accept'))

    def test_block_boundary_diarization_and_reanalysis(self):
        self.check_block_boundary('mlx')

    def test_windows_whisper_block_boundary_and_reanalysis(self):
        self.check_block_boundary('wsl')

    def check_block_boundary(self, backend):
        blocks = []
        # First call ends before "täglich". Second sees all words including the lead.
        for start,end,offset in ((0.,20.,0.), (20.,23.,16.)):
            parts = [(' Ibuprofen',18.5,19.1), (' 402',19.45,19.94),
                     (' mal',20.06,20.36), (' täglich.',20.78,21.28)]
            items = [dict(word=t,start=a-offset,end=b-offset) for t,a,b in parts if b <= end+.7]
            if backend == 'wsl':
                segment = SimpleNamespace(start=0., end=end-offset, text=joined(items),
                                          words=[SimpleNamespace(**item, probability=.98) for item in items])
                model = mock.Mock()
                model.transcribe.return_value = (iter([segment]), SimpleNamespace(language='de'))
                with mock.patch.dict('sys.modules', numpy=mock.MagicMock()), mock.patch.object(turbo, 'MODEL', model):
                    result = turbo.transcribe(bytes(int((end-offset)*32000)), 'de')
            else:
                result = mlx.normalize_result(dict(language='de',text=joined(items),segments=[
                    dict(start=0,end=end-offset,text=joined(items),words=items)]),.1,end-offset)
            text, selected, _, _ = asr._select_result_for_core(result,offset,start,end)
            blocks.append(dict(text=text,words=selected))
        self.assertEqual(['Ibuprofen 402','mal täglich.'], [b['text'] for b in blocks])
        sent = self.record(self.single, 'accept', words=blocks[0]['words']+blocks[1]['words'])
        self.assertEqual('[A] Ibuprofen 400 zweimal täglich.', sent)
        self.assertEqual('Ibuprofen 400 zweimal täglich.', self.manager.live_transcript)
        for text in (sent, '[A] Ibuprofen 203 mal täglich.'):
            self.manager.regenerate(text)
            self.manager.thread.join(3)
            self.assertEqual(text, self.manager.commander.extract.call_args.args[0])

    def test_no_merge_between_speakers(self):
        sent = self.record([dict(start=0,end=2,speaker='A'),dict(start=2,end=4,speaker='B')], 'accept')
        self.assertEqual('[A] Ibuprofen 402\n[B] mal täglich.', sent)
        self.assertIn('Originaltext', self.manager.message)

    def test_missing_speakers_keep_raw_text_without_suggestions(self):
        self.assertEqual(self.payload['transcript'], self.record([]))

    def test_without_speaker_assignment(self):
        self.manager.record_options['diarization'] = False
        self.assertEqual('Ibuprofen 400 zweimal täglich.', self.record([], 'accept'))

    def test_accepted_choice_survives_late_results_after_stop(self):
        manager = self.manager
        manager.status = speech.STATUS_RECORDING
        manager.stop_event = threading.Event()
        manager.record_options['diarization'] = False
        async def recording(args):
            args.event_callback(dict(type='final_block', block_id=1, text=self.payload['transcript']))
            row = manager.snapshot()['live_corrections'][0]
            manager.choose_correction(row['id'], 'accept')
            manager.stop()
            args.event_callback(dict(type='final_block', block_id=2, text='ASS 101-mal täglich.'))
            self.assertFalse(manager.snapshot()['live_corrections'])
            return dict(self.payload, transcript=self.payload['transcript']+' ASS 101-mal täglich.')

        with mock.patch.object(speech, 'run_recording', new=recording):
            manager._run_ram_pipeline('', '', False)
        self.assertEqual('ready', manager.status, manager.message)
        self.assertEqual('Ibuprofen 400 zweimal täglich. ASS 101-mal täglich.',
                         manager.commander.extract.call_args.args[0])

    def test_local_llm_path_receives_plain_transcript(self):
        args = SimpleNamespace(llm='http://synthetic.invalid', llm_api_key=None, llm_model='local',
                               prompt_file=ROOT/'prompt_documentation.txt', temperature=0, max_tokens=50)
        response = dict(choices=[dict(message=dict(content='{}'))])
        with mock.patch.object(asr, 'http_json', return_value=response) as http:
            asr.call_llm(args, self.payload['transcript'])
        system, user = http.call_args.kwargs['payload']['messages']
        self.assertNotIn('Korrekturvorschlag', system['content'])
        self.assertNotIn('Einnahmehäufigkeit', system['content'])
        self.assertEqual('TRANSKRIPT:\n\n' + self.payload['transcript'], user['content'])

    def test_cancel_invalidates_click(self):
        self.manager.status = speech.STATUS_RECORDING
        self.manager._handle_event(dict(type='final_block', block_id=1, text=self.payload['transcript']))
        row = self.manager.snapshot()['live_corrections'][0]
        self.manager.cancel()
        with self.assertRaises(ValueError):
            self.manager.choose_correction(row['id'], 'accept')
        self.assertFalse(self.manager.snapshot()['live_corrections'])

    def test_continuation_does_not_rescan_previous_text(self):
        self.record(self.single, 'accept')
        self.manager.set_diarized_text('[A] bearbeitet 102 mal täglich.')
        self.manager.commander.extract.reset_mock()
        async def next_recording(args):
            args.event_callback(dict(type='final_block', block_id=1, text=self.payload['transcript']))
            rows = self.manager.snapshot()['live_corrections']
            self.assertEqual(1, len(rows))
            self.manager.stop()
            return self.payload
        with mock.patch.object(speech, 'run_recording', new=next_recording), \
                mock.patch.object(speech, 'diarize_audio', return_value=dict(segments=self.single)), \
                mock.patch.dict('os.environ', KIENZLEDOKU_NO_DIARIZATION=''):
            self.manager.start()
            self.manager.thread.join(3)
        self.assertEqual('ready', self.manager.status, self.manager.message)
        result = self.manager.commander.extract.call_args.args[0]
        self.assertTrue(result.startswith('[A] bearbeitet 102 mal täglich.'))
        self.assertTrue(result.endswith('[A] Ibuprofen 402 mal täglich.'))

    def test_failed_assignment_keeps_confirmed_wording_for_manual_review(self):
        self.manager.status = speech.STATUS_RECORDING
        self.manager.stop_event = threading.Event()
        async def recording(args):
            args.event_callback(dict(type='final_block', block_id=1, text=self.payload['transcript']))
            row = self.manager.snapshot()['live_corrections'][0]
            self.manager.choose_correction(row['id'], 'accept')
            self.manager.stop()
            return self.payload

        with mock.patch.object(speech, 'run_recording', new=recording), \
                mock.patch.object(speech, 'diarize_audio', side_effect=RuntimeError('offline')), \
                mock.patch.dict('os.environ', KIENZLEDOKU_NO_DIARIZATION=''):
            self.manager._run_ram_pipeline('', '', False)
        self.manager.commander.extract.assert_not_called()
        self.assertEqual('error', self.manager.status)
        self.assertEqual('Ibuprofen 400 zweimal täglich.', self.manager.diarized_text)

    def test_failed_assignment_retains_only_original_for_reanalysis(self):
        async def recording(args):
            return self.payload

        with mock.patch.object(speech, 'run_recording', new=recording), \
                mock.patch.object(speech, 'diarize_audio', side_effect=RuntimeError('offline')), \
                mock.patch.dict('os.environ', KIENZLEDOKU_NO_DIARIZATION=''):
            self.manager._run_ram_pipeline('', '', False)
        self.manager.commander.extract.assert_not_called()
        self.assertEqual(self.payload['transcript'], self.manager.diarized_text)
        self.manager.regenerate(self.manager.diarized_text)
        self.manager.thread.join(3)
        self.assertEqual(self.payload['transcript'], self.manager.commander.extract.call_args.args[0])

class ReplyTests(unittest.TestCase):
    parts = (' Gabapentin', ' 303', ' mal', ' täglich.')
    cases = (('de', 'Gabapentin 303 mal täglich.'), ('en', 'Gabapentin 303 mal täglich.'))

    def test_turbo_reply(self):
        for language, expected in self.cases:
            segment = SimpleNamespace(start=0.0, end=4.0, text=''.join(self.parts),
                                      words=[SimpleNamespace(**item) for item in words(*self.parts)])
            model = mock.Mock()
            model.transcribe.return_value = (iter([segment]), SimpleNamespace(language=language, duration_after_vad=1))
            with self.subTest(language=language), mock.patch.dict('sys.modules', numpy=mock.MagicMock()), \
                    mock.patch.object(turbo, 'MODEL', model):
                reply = turbo.transcribe(b'\0\0' * 1600, language)
                self.assertEqual(expected, reply['text'])
                self.assertEqual(' ' + expected, reply['segments'][0]['text'])
                self.assertEqual(' ' + expected, joined(reply['words']))

    def test_mlx_reply(self):
        for language, expected in self.cases:
            for vad in (None, False):
                decoded = dict(text=''.join(self.parts), language=language, segments=[
                    dict(start=0.0, end=4.0, text=''.join(self.parts), words=words(*self.parts))])
                decoder = mock.Mock()
                decoder.transcribe.return_value = decoded
                with self.subTest(language=language, vad=vad), mock.patch.dict(mlx.RUNTIME, mlx_whisper=decoder):
                    reply = mlx.transcribe_block(object(), 4, language, vad)
                    self.assertEqual(expected, reply['text'])
                    self.assertEqual(expected, reply['segments'][0]['text'])
                    self.assertEqual(' ' + expected, joined(reply['words']))
                    if vad is not None:
                        self.assertEqual(reply['words'], reply['segments'][0]['words'])


if __name__ == '__main__':
    unittest.main()
