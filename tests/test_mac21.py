"""Local-only Mac 2.1 Commander setup and recovery contracts."""
import json
from pathlib import Path
import socket
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from installer import core


class Mac21(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.hw = dict(ram_gib=64, server_supported=True, arch='arm64', platform='darwin')
        self.enterContext(patch.object(core,'huggingface_token',return_value=''))
        self.enterContext(patch.object(core,'SEPARATE_CLIENT',True))
        self.cfg = core.defaults(self.hw, self.home)

    def test_commander_port(self):
        self.cfg.update(listen_port=18185, mode='server')
        self.assertIn('Commander-Port · 18185',core.plan(self.cfg,self.hw)['summary'])
        parsed = tomllib.loads(core.commander_toml(self.cfg,self.home/'version',self.home))
        self.assertEqual(parsed['server']['port'],18185)
        self.assertEqual(parsed['server']['host'],'127.0.0.1')
        for port in (0,-1,'8080',True,1023,65536):
            with self.assertRaises(ValueError):
                core.validate(dict(self.cfg,listen_port=port),self.hw)

    def test_conflict_and_reuse(self):
        with socket.socket() as test:
            test.bind(('127.0.0.1',0))
            test.listen()
            self.cfg['listen_port']=test.getsockname()[1]
            with self.assertRaisesRegex(ValueError,'Port'):
                core.check_port(self.cfg,self.home)
            (self.home/'commander').mkdir()
            (self.home/'commander/config.toml').write_text('[server]\nhost="127.0.0.1"\nport='+str(self.cfg['listen_port']))
            core.check_port(self.cfg,self.home)
        core.check_port(self.cfg,self.home)

    def test_resumption(self):
        self.cfg.update(server_token='example',hf_token='example',listen_port=18212)
        allowed={k:self.cfg[k] for k in core.RESUME_FIELDS}
        path=self.home/core.RESUME_FILE
        core.atomic_write(path,json.dumps(allowed))
        self.assertEqual(core.bootstrap(self.hw,self.home)['resume'],allowed)
        self.assertEqual(path.stat().st_mode & 0o777,0o600)
        self.assertNotIn('example',path.read_text())
        self.assertFalse(set(allowed).intersection((*core.SECRET_FIELDS,'prompt','multilingual_prompt','listen_host','cleanup_models','network','t2med_url')))
        for invalid in [dict(allowed,server_token='forbidden'),dict(allowed,cleanup_confirmed=True),dict(allowed,listen_port=0),dict(allowed,selected_models=['unknown'])]:
            core.atomic_write(path,json.dumps(invalid))
            self.assertIsNone(core.resume_choice(self.home,self.hw))

    def test_lead_and_fields_across_upgrades(self):
        self.assertEqual(self.cfg['asr_lead_ms'], 4000)
        self.assertNotIn('sozialanamnese',self.cfg['fields'])
        choices = {k:self.cfg[k] for k in core.RESUME_FIELDS}
        path = self.home/core.RESUME_FILE
        choices.pop('asr_lead_ms')
        core.atomic_write(path,json.dumps(choices))
        self.assertEqual(core.resume_choice(self.home,self.hw), choices)
        for ms in (700,2000,4000,6000,8000):
            core.atomic_write(path,json.dumps(dict(choices,asr_lead_ms=ms)))
            self.assertEqual(core.resume_choice(self.home,self.hw)['asr_lead_ms'],ms)
        core.atomic_write(path,json.dumps(dict(choices,asr_lead_ms=123)))
        self.assertIsNone(core.resume_choice(self.home,self.hw))
        (self.home/'commander').mkdir()
        fields=['anamnese','sozialanamnese','sonografie']
        cfg=dict(self.cfg,asr_lead_ms=6000,fields=fields)
        (self.home/'commander/config.toml').write_text(core.commander_toml(cfg,self.home/'version',self.home))
        reopened=core.defaults(self.hw,self.home)
        self.assertEqual(reopened['asr_lead_ms'],6000)
        self.assertEqual(reopened['fields'],fields)

    def test_update_retains_port(self):
        core.atomic_write(self.home/'installer.json',json.dumps({'listen_port':19191,'server_token':'forbidden'}))
        cfg=core.defaults(self.hw,self.home)
        self.assertEqual(cfg['listen_port'],19191)
        self.assertNotEqual(cfg['server_token'],'forbidden')
