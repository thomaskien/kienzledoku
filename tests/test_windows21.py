"""Non-destructive checks for the Windows wizard and the service hand-off."""
import importlib.util
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from installer import windows_profiles as profile, windows_review as tls, windows_suite as suite

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('bridge',ROOT/'server-windows/windows/suite_wsl.py')
bridge=importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class Windows21(unittest.TestCase):
    def setUp(self):
        self.hw=dict(info=dict(hardware=dict(Build=26100)),lan_addresses=['10.0.83.140'])
        self.cfg=suite.additional({},self.hw)
        self.cfg.update(mode='server',commander=False,services=['ocr'],listen_host='10.0.83.140',
                        t2med_url='https://praxis:16567/aps/fhir/api/r4')
        self.cfg['module_urls']['ocr']='https://praxis:8443'
        self.review=tls.Review('connect.exe')
        self.data=dict(reports=[dict(address='praxis:'+str(port),module=name,sha256='a'*64,can_pin=True)
                               for port,name in [(16567,'t2med'),(16570,'cdn')]],
                       revision='b'*64,reviewed=int(time.time()))

    def request(self):
        with patch.object(tls.subprocess,'run',return_value=SimpleNamespace(stdout=json.dumps(self.data))) as run:
            data=self.review.preview(self.cfg)
            self.assertEqual(run.call_args.args[0][-1],'--suite-certificates')
            self.assertEqual(set(json.loads(run.call_args.kwargs['input'])),{'t2med'})
            self.cfg['tls_review']=dict(id=data['id'],modules=['t2med','cdn'])

    def test_decision_is_explicit_and_never_accepted_from_profile(self):
        with self.assertRaises(ValueError):self.review.approval(self.cfg)
        self.request()
        d=self.review.approval(self.cfg)
        self.assertEqual(d['review_revision'],self.data['revision'])
        self.assertEqual([p['address'] for p in d['approved_pins']],['praxis:16567','praxis:16570'])
        self.cfg['tls_review']['modules']=[]
        self.assertEqual(self.review.approval(self.cfg)['approved_pins'],[])
        self.cfg['cdn_port']+=1
        with self.assertRaises(ValueError):self.review.approval(self.cfg)

    def test_unavailable_changed_and_stale(self):
        self.data['reports'][1]['error']='offline'
        self.request()
        with self.assertRaises(ValueError):self.review.approval(self.cfg)
        self.cfg['tls_review']['modules']=['t2med']
        self.assertEqual(len(self.review.approval(self.cfg)['approved_pins']),1)
        with patch.object(time,'time',return_value=self.data['reviewed']+301):
            with self.assertRaises(ValueError):self.review.approval(self.cfg)
        self.cfg['tls_review']['id']='not-from-connect'
        with self.assertRaises(ValueError):self.review.approval(self.cfg)

    def test_matching_windows_pin_requires_separate_service_consent(self):
        self.data['reports'][0].update(previous='a'*64,allowed=True,can_pin=False)
        self.request()
        d=self.review.approval(self.cfg)
        self.assertEqual(len(d['approved_pins']),1)
        self.assertEqual(len(d['service_pins']),2)
        with patch.object(bridge.subprocess,'run',return_value=SimpleNamespace(stdout=json.dumps(self.data))):
            self.assertEqual(bridge.service_pins(ROOT,{},d['service_pins'],'b'*64),d['approved_pins'])

    def test_commander_only(self):
        self.cfg.update(services=[],commander=True)
        self.assertFalse(tls.required(self.cfg))
        self.assertEqual(self.review.approval(self.cfg)['approved_pins'],[])
        self.cfg['mode']='combined'
        self.assertTrue(tls.required(self.cfg))

    def test_profile_allow_list(self):
        self.cfg.update(module_keys='secret',server_token='secret',ca_file='secret',gpu_index=73,
                        tls_review={'id':'secret'},role_actions={'services':{'ocr':'remove'}})
        out=profile.export_profile(self.cfg)
        self.assertNotIn('secret',json.dumps(out))
        self.assertNotIn('remove',json.dumps(out))
        out['selection']['services'].clear()
        self.assertEqual(self.cfg['services'],['ocr'])
        for key,value in [('pins',[]),('cdn_port',True),('services',['ocr','ocr']),('record',1),
                          ('services',['other']),('mode','arbitrary'),('module_urls',{'ocr':'x'}),
                          ('t2med_url','https://user:pw@server/aps/fhir/api/r4'),
                          ('t2med_url','https://server/aps/fhir/api/r4?token=secret')]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                profile.import_profile(dict(out,selection={**out['selection'],key:value}))

    def test_resume_220_commander_selection(self):
        self.cfg.update(commander=True,server_role='full',fields=['anamnese','sozialanamnese','sonografie'],
                        prompt='private',multilingual_prompt='private',server_token='private')
        with tempfile.TemporaryDirectory() as td:
            for ms in (700,2000,4000,6000,8000):
                self.cfg['asr_lead_ms']=ms
                profile.checkpoint(Path(td),self.cfg)
                result=profile.previous(Path(td))
                self.assertEqual(result['asr_lead_ms'],ms)
                self.assertEqual(result['fields'],self.cfg['fields'])
                self.assertNotIn('private',json.dumps(result))
        legacy=dict(format=profile.LEGACY_FORMAT,selection={k:result[k] for k in profile.FIELDS})
        self.assertEqual(set(profile.import_profile(legacy)),set(profile.FIELDS))
        for key,value in [('asr_lead_ms',True),('asr_lead_ms',3000),('server_role','unknown'),
                          ('fields',[]),('fields',['bad']),('fields',None),('token','private')]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                profile.import_profile(dict(format=profile.FORMAT,selection={**result,key:value}))
        for role in ('asr','diar','llm','llm_diar'):
            self.cfg['server_role']=role
            chosen=profile.export_profile(self.cfg)['selection']
            self.assertEqual('asr_lead_ms' in chosen,role=='asr')
            self.assertEqual('fields' in chosen,role in ('llm','llm_diar'))
        self.cfg.update(mode='client')
        self.assertEqual(set(profile.export_profile(self.cfg)['selection']),set(profile.FIELDS))

    def test_recovery_requires_new_review(self):
        self.request()
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            profile.checkpoint(folder,self.cfg)
            selection=profile.previous(folder)
            self.assertEqual(selection['services'],['ocr'])
            self.assertNotIn('tls_review',selection)
            self.assertNotIn('listen_host',selection)
            (folder/profile.PENDING).write_text('{"format":3}')
            self.assertIsNone(profile.previous(folder))

    def test_cidr(self):
        self.assertEqual(suite.networks([dict(IPAddress='10.0.83.140',PrefixLength=21),
                                          dict(IPAddress='127.0.0.1'),dict(IPAddress='bad')])[0]['network'],'10.0.80.0/21')
        self.assertEqual(suite.networks([dict(IPAddress='10.0.0.1')])[0]['network'],'')

    def test_ports_ignore_owned_check_in_wsl(self):
        self.hw['info']['listeners']=[dict(LocalPort=8443,LocalAddress='::')]
        with self.assertRaisesRegex(ValueError,'8443'):suite.prepare(self.cfg,self.hw)
        self.hw['info']['previous']={'Commander':False,'Services':{'ocr':{}}}
        self.cfg['role_actions']['services']['ocr']='keep'
        self.assertEqual(suite.prepare(self.cfg,self.hw)['ports'],[8443])

    def test_sumup_and_protected_input(self):
        self.cfg.update(services=['sumup'],commander=False)
        self.cfg['module_urls']['sumup']='https://server'
        val={'sumup':dict(mode='live',reader_id='',merchant_code='x',app_id='a')}
        def prepare():
            self.cfg['module_settings']=json.dumps(dict(server=dict(sumup=val)))
            return suite.prepare(self.cfg,self.hw)
        with self.assertRaisesRegex(ValueError,'Terminal-ID'):prepare()
        val['sumup']['reader_id']='terminal1'
        with self.assertRaisesRegex(ValueError,'Schlüssel'):prepare()
        val['secretRefs']={'sumup.api_key':'kd-a','sumup.affiliate_key':'kd-b'}
        self.cfg['module_keys']=json.dumps(dict.fromkeys(val['secretRefs'],'opaque-only'))
        self.assertNotIn('opaque-only',json.dumps(prepare()['modules']))
        self.assertNotIn('opaque-only',str(suite.summary(self.cfg,self.hw)))
        val['sumup']['api_key']='bad'
        with self.assertRaisesRegex(ValueError,'Zugänge'):prepare()

    def test_wsl_must_match_approved_leaf(self):
        self.request()
        pins=self.review.approval(self.cfg)['approved_pins']
        def check():
            with patch.object(bridge.subprocess,'run',return_value=SimpleNamespace(stdout=json.dumps(self.data))):
                return bridge.service_pins(ROOT,{},pins,'b'*64)
        self.assertEqual(check(),pins)
        for k in ('address','previous','sha256','error'):
            self.data['reports'][1][k]='changed'
            with self.assertRaises(ValueError):check()
            self.data['reports'][1]=dict(address='praxis:16570',module='cdn',sha256='a'*64,can_pin=True)
        self.data['revision']='changed'
        with self.assertRaises(ValueError):check()

    def test_sms_scope_and_post_install_check(self):
        text=(ROOT/'windows/Admin.ps1').read_text()
        acl=text.split('function Set-SmsProgramAccess {')[1].split('function Setup-Workstation')[0]
        self.assertIn("Join-Path $env:ProgramFiles 'KienzleDoku SMS'",acl)
        self.assertNotIn('LOCALAPPDATA',acl)
        self.assertIn('Check-Path $path',acl)
        self.assertEqual(acl.count('FRFX;;;BU'),2)
        self.assertNotIn('FA;;;BU',acl)
        self.assertLess(text.index('Machine-Command $sms check'),text.index('Set-SmsProgramAccess',text.index('function Setup-Workstation')))
        checks=(ROOT/'windows/WizardBridge.ps1').read_text()
        self.assertLess(checks.index('[IO.File]::OpenRead'),checks.index("Menu-Link 'KienzleDoku SMS'"))

    def test_befundwand_upgrade_and_legacy_site(self):
        hw=self.hw
        saved=dict(publicUrl='https://praxis:8445', bindAddress='10.0.83.140',
                   allowedNetworks='10.0.80.0/21',listenPort=18765)
        old=dict(Commander=False,Services={'befundwand':saved},ModuleAddress='10.0.83.140')
        hw['info']['previous']=old
        cfg=suite.additional(old,hw)
        cfg.update(mode='server',listen_host=old['ModuleAddress'],t2med_url=self.cfg['t2med_url'])
        prepared=suite.prepare(cfg,hw)
        self.assertEqual(prepared['ports'],[8445])
        self.assertEqual(prepared['modules']['server']['befundwand'],saved)
        self.assertEqual(suite.LABELS['befundwand'],'Befundwand 1.6.4')
        req=dict(install=prepared['modules'],changes={'befundwand':'keep'})
        with tempfile.TemporaryDirectory() as folder, patch.object(bridge,'transaction') as tx:
            site=Path(folder)/'kienzledoku-befundwand.conf'
            with patch.object(bridge,'LEGACY_SITE',site):
                site.write_text('original')
                with self.assertRaisesRegex(ValueError,'System-Apache'):
                    bridge.apply(Path(folder),req,{})
                tx.assert_not_called()
                self.assertEqual(site.read_text(),'original')
                bridge.apply(Path(folder),dict(install=dict(server=dict(ocr={})),changes={}),{})
                tx.assert_called_once()
                site.unlink()
                bridge.apply(Path(folder),req,{})
                self.assertEqual(tx.call_count,2)

    def test_synthetic_connect_tls(self):
        import os
        import ssl
        import subprocess
        import threading
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        binary=os.environ.get('KIENZLEDOKU_TEST_CONNECT')
        if not binary:
            self.skipTest('Connect go test -c executable required')
        with tempfile.TemporaryDirectory() as td:
            cert=ROOT/'tests/fixtures/localhost-cert.pem'
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(cert,ROOT/'tests/fixtures/localhost-key.pem')
            ports=[]
            for _ in range(2):
                server=ThreadingHTTPServer(('127.0.0.1',0),BaseHTTPRequestHandler)
                server.socket=ctx.wrap_socket(server.socket,server_side=True)
                self.addCleanup(server.server_close)
                threading.Thread(target=server.serve_forever,daemon=True).start()
                self.addCleanup(server.shutdown)
                ports.append(server.server_port)
            with patch.dict(os.environ,KD_TEST_SYSTEM_FILE=str(Path(td)/'test.toml')):
                cfg=dict(self.cfg,mode='combined',t2med_url=f'https://127.0.0.1:{ports[0]}/aps/fhir/api/r4',cdn_port=ports[1])
                session=tls.Review(binary)
                seen=session.preview(cfg)
                self.assertTrue(all(r['can_pin'] for r in seen['reports']))
                cfg['tls_review']=dict(id=seen['id'],modules=['t2med','cdn'])
                result=session.approval(cfg)
                request=dict(changes=[],t2med=tls.connection(cfg),pins=result['approved_pins'],reviewed_revision=result['review_revision'])
                def command(action):
                    return subprocess.run([binary,action],input=json.dumps(request).encode(),capture_output=True,check=True)
                request['revision']=json.loads(command('--suite-plan').stdout)['revision']
                command('--suite-apply')
                after=session.preview(cfg)
                self.assertTrue(all(r['allowed'] and r['previous']==r['sha256'] for r in after['reports']))
                with self.assertRaises(subprocess.CalledProcessError):
                    command('--suite-apply')
