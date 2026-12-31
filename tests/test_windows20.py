import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import importlib.util
import kienzledoku_config as client
from installer import windows_core as win, windows_suite as suite

ROOT = Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('transfer',ROOT/'server-windows/windows/transfer_model.py')
transfer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(transfer)


class Suite(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.enterContext(patch.dict(os.environ,LOCALAPPDATA=tmp.name,HF_HOME=tmp.name))
        self.enterContext(patch.object(client,'load',return_value=client.defaults()))
        self.enterContext(patch.object(client,'read_commander_token',return_value=''))
        self.hw=win.hardware(dict(hardware=dict(Architecture='AMD64',Build=26100, RamBytes=12*2**30, Gpus=[],Addresses=[dict(IPAddress='192.168.10.8')])))
        self.cfg=win.defaults(self.hw, self.root)

    def test_whisper_lead_upgrade(self):
        self.assertEqual(4000, self.cfg['asr_lead_ms'])
        self.assertNotIn('sozialanamnese',self.cfg['fields'])
        old_fields=['anamnese','ekg','sonografie']
        self.hw['info']['previous'] = dict(AsrLeadMs=6000, EnabledFields=old_fields)
        self.assertEqual(win.defaults(self.hw, self.root)['fields'],old_fields)
        self.assertEqual(6000, win.defaults(self.hw, self.root)['asr_lead_ms'])
        with self.assertRaisesRegex(ValueError, 'Vorlauf'):
            win.validate(dict(self.cfg, asr_lead_ms=4001), self.hw)

    def test_service_no_nvidia(self):
        c=self.cfg
        c.update(mode='server',commander=False,services=['ocr','befundwand','datenpflege','sumup'],
                 module_settings=json.dumps(dict(server=dict(befundwand=dict(allowedNetworks='192.168.10.0/24')))))
        for k in c['services']: c['module_urls'][k]='https://server.example'
        win.validate(c,self.hw)
        data=suite.prepare(c,self.hw)
        self.assertEqual(sorted(data['ports']),[8443,8444,8445,8446])
        self.assertNotIn('writeEnabled',data['modules']['server']['ocr'])
        self.assertEqual(data['modules']['server']['befundwand']['bindAddress'],c['listen_host'])
        self.assertIn('Einzelbestätigung',str(win.plan(c,self.hw)))
        c['commander']=True
        with self.assertRaisesRegex(ValueError,'NVIDIA'):win.validate(c,self.hw)

    def test_separate_roles_and_defaults(self):
        self.cfg.update(diktat=True,record=False,sms=True,services=['sumup'],workstations=['ocr'])
        self.cfg['module_urls']['ocr']='https://server.example'
        d=suite.prepare(self.cfg,self.hw)
        self.assertTrue(d['record'] and d['sms'])
        self.assertFalse(d['commander'] or d['services'])
        self.assertEqual(d['module_urls']['ocr'],'https://server.example:8443')
        self.assertEqual(self.cfg['install_directory'],r'C:\kienzledoku')
        self.assertTrue(self.cfg['keep_downloads'])
        self.assertEqual(self.cfg['cache_directory'],r'C:\kienzledoku\Modelle')
        self.assertFalse(suite.additional({'KeepDownloads':False},self.hw)['keep_downloads'])
        self.cfg.update(mode='server',install_directory=r'\\share\kienzledoku')
        with self.assertRaisesRegex(ValueError,'Lokales Laufwerk'):suite.prepare(self.cfg,self.hw)

    def test_datenpflege_11_https_only_and_legacy_key_untouched(self):
        c=self.cfg
        c.update(mode='client',workstations=['datenpflege'],module_settings='{"workstation":{"datenpflege":{"workstation":"desk","ca_file":"ca.pem"}}}')
        c['module_urls']['datenpflege']='https://a.example'
        f=self.root/'datenpflege.key'
        f.write_text('old-private-key')
        c['device_key']=str(f)
        req=suite.prepare(c,self.hw)
        self.assertNotIn('key_payload',req)
        self.assertNotIn('device_key',req)
        self.assertEqual(req['module_urls']['datenpflege'],'https://a.example:8444')
        self.assertEqual(req['module_options']['workstation']['datenpflege'],{'ca_file':'ca.pem'})
        self.assertEqual(f.read_text(),'old-private-key')
        c['module_urls']['datenpflege']='https://a.example:9444'
        self.assertEqual(suite.prepare(c,self.hw)['module_urls']['datenpflege'],'https://a.example:9444')

    def test_old_standard_prompts_only(self):
        from kienzledoku_document import multilingual_template
        standard = (Path(__file__).resolve().parents[1]/'prompt_documentation.txt').read_text(encoding='utf-8')
        self.assertNotIn('Einnahmehäufigkeit', standard)
        old = (Path(__file__).parent/'fixtures/prompt_before_record_corrections.txt').read_text(encoding='utf-8')
        for suffix in ('', 'Praxiszusatz'):
            prior = (old + suffix).replace('\n', '\r\n')
            second = multilingual_template(old) + suffix
            self.hw['info']['previous'] = dict(PromptText=prior, MultilingualPromptText=second)
            cfg = win.defaults(self.hw, self.root)
            self.assertEqual(cfg['prompt'], prior if suffix else standard)
            self.assertEqual(cfg['multilingual_prompt'], second if suffix else multilingual_template(standard))

    def test_independent_prompts(self):
        self.hw['info']['previous']={'PromptText':'Eigener Text','MultilingualPromptText':'Deutsch aus Dialog'}
        cfg=win.defaults(self.hw,self.root)
        self.assertEqual(cfg['prompt'],'Eigener Text')
        self.assertEqual(cfg['multilingual_prompt'],'Deutsch aus Dialog')
        self.assertIn('auf Deutsch',self.cfg['multilingual_prompt'])

    def test_remove_and_disable_are_distinct(self):
        self.hw['info'].update(workstation=dict(record=True,workstations=['ocr','datenpflege'],
            settings=json.dumps(dict(workstation=dict(ocr={'ca_file':'a'},datenpflege={'workstation':'desk'})))),
            previous=dict(Commander=False,Services={'ocr':{'publicUrl':'https://s:8443'},'sumup':{'publicUrl':'https://s:8446'}}))
        c=win.defaults(self.hw,self.root)
        c.update(mode='combined',services=[],workstations=[],record=False)
        c['role_actions']['workstations'].update(record='disable',ocr='disable',datenpflege='remove')
        c['role_actions']['services'].update(ocr='remove',sumup='disable')
        d=suite.prepare(c,self.hw)
        self.assertEqual(d['disabled_workstations'],['ocr','record'])
        self.assertEqual(d['ports'],[])
        self.assertEqual(d['module_options']['workstation'],{'ocr':{'ca_file':'a'}})
        self.assertFalse(d['bench'])
        c['role_actions']['services']['invalid']='remove'
        with self.assertRaises(ValueError): suite.prepare(c,self.hw)

    def test_wsl_cleanup_targets_only_named_services(self):
        spec=importlib.util.spec_from_file_location('suite_wsl',ROOT/'server-windows/windows/suite_wsl.py')
        bridge=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)
        req=dict(install={'server':{'ocr':{}}},changes=dict(ocr='keep',datenpflege='remove',sumup='disable'))
        plans=list(bridge.module_requests(req))
        self.assertEqual([(p.get('intent','install'),list(p['server'])) for p in plans],
                         [('install',['ocr']),('disable',['sumup']),('remove',['datenpflege'])])
        req['changes']['ocr']='remove'
        with self.assertRaises(ValueError): list(bridge.module_requests(req))

    def test_transfer_sha_and_failure_preserves_both(self):
        source=self.root/'download'
        source.write_bytes(b'abc')
        dest=self.root/'wsl'
        dest.mkdir()
        (dest/'model').write_bytes(b'old')
        with self.assertRaisesRegex(ValueError,'SHA-256'):
            transfer.transfer(dest,'model',source,'0'*64)
        self.assertEqual((dest/'model').read_bytes(),b'old')
        self.assertEqual(source.read_bytes(),b'abc')
        digest=hashlib.sha256(b'abc').hexdigest()
        self.assertEqual(transfer.transfer(dest,'model',source,digest),digest)
        self.assertEqual((dest/'model').read_bytes(),source.read_bytes())
        with self.assertRaises(ValueError):transfer.transfer(dest,'../file',source,digest)
