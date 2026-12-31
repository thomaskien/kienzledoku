import unittest, tempfile
from pathlib import Path
from installer import core

class PromptTests(unittest.TestCase):
    def test_migration(self):
        with tempfile.TemporaryDirectory() as home:
            p = Path(home)/'commander/prompt.txt'
            hw = {'ram_gib':32,'server_supported': True}
            def read(): return core.defaults(hw,Path(home))['prompt']
            new = read()
            self.assertNotIn('402-mal', new)
            p.parent.mkdir()
            old=(Path(__file__).parent/'fixtures/prompt_before_record_corrections.txt').read_text()
            self.assertIn('402-mal',old)
            p.write_text(old)
            self.assertEqual(read(),new)
            for custom in [old+' ', ' Sondertext\r\n\r\n', 'individuell']:
                p.write_bytes(custom.encode())
                self.assertEqual(read(),custom)

    def test_second_prompt_retains_individual_bytes(self):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home)/'commander'
            folder.mkdir()
            hw = {'ram_gib':32,'server_supported': True}
            def read(): return core.defaults(hw,Path(home))
            first='Eigene Vorgabe\r\n'
            (folder/'prompt.txt').write_bytes(first.encode())
            self.assertTrue(read()['multilingual_prompt'].startswith('Eigene Vorgabe'))
            second=' Andere Vorgabe\r\n\r\n'
            (folder/'prompt_multilingual.txt').write_bytes(second.encode())
            self.assertEqual(read()['multilingual_prompt'],second)
            self.assertEqual(read()['prompt'],first)
