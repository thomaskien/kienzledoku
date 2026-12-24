"""Zusammengezogene Dosierungen: „402 mal täglich“ wird wieder „400 zweimal täglich“. Nur erfundene Sätze."""
import importlib.util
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
    def test_both_servers_share_the_rule(self):
        self.assertEqual(turbo.MERGED_DOSE.pattern, mlx.MERGED_DOSE.pattern)
        self.assertEqual(turbo.MERGED_DOSE.flags, mlx.MERGED_DOSE.flags)
        self.assertEqual(turbo.TIMES, mlx.TIMES)

    def test_dose_and_frequency_are_separated(self):
        for server in (turbo, mlx):
            for parts, expected in MERGED:
                with self.subTest(server=server.__name__, text=expected):
                    self.assertEqual(expected, server.split_merged_doses(''.join(parts)))

    def test_possible_frequencies_stay_unchanged(self):
        for server in (turbo, mlx):
            for text in UNCHANGED:
                with self.subTest(server=server.__name__, text=text):
                    self.assertEqual(text, server.split_merged_doses(text))
                    self.assertEqual(words(text), server.split_merged_dose_words(words(text)))

    def test_word_list_matches_the_text_and_keeps_its_times(self):
        for server in (turbo, mlx):
            for parts, expected in MERGED:
                with self.subTest(server=server.__name__, text=expected):
                    found = server.split_merged_dose_words(words(*parts))
                    self.assertEqual(expected, joined(found))
                    self.assertEqual((0.0, float(len(parts))), (found[0]['start'], found[-1]['end']))
                    self.assertEqual(sorted(item['start'] for item in found), [item['start'] for item in found])
            found = server.split_merged_dose_words(words(' Ibuprofen', ' 402', ' Mal', ' täglich'))
            self.assertEqual([(' 400', 1.0, 2.0), (' zweimal', 2.0, 3.0)],
                             [(item['word'], item['start'], item['end']) for item in found[1:3]])


class ReplyTests(unittest.TestCase):
    parts = (' Gabapentin', ' 303', ' mal', ' täglich.')
    cases = (('de', 'Gabapentin 300 dreimal täglich.'), ('en', 'Gabapentin 303 mal täglich.'))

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
