import copy
import http.client
import json
import os
import re
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.parse

import kienzledoku as record
import kienzledoku_config as config
import kienzledoku_settings as settings
from kienzledoku_http import configure_server
from kienzledoku_speech import SpeechRecognitionManager

class ConfigurationTests(unittest.TestCase):
    def test_windows_credential_lookup_still_reads_its_encrypted_key(self):
        with tempfile.TemporaryDirectory() as d:
            directory=Path(d)
            (directory/'direct-key.dpapi').write_bytes(b'synthetic-encrypted-data')
            with mock.patch('kienzledoku_config.sys.platform','win32'), mock.patch.object(config,'config_dir',return_value=directory), mock.patch.object(config,'_windows_crypt',return_value=b'synthetic-api-key') as decrypt:
                self.assertEqual(config.read_windows_key(),'synthetic-api-key')
                decrypt.assert_called_once_with(b'synthetic-encrypted-data',False)

    def test_windows_protocol_uri_cannot_inject_record_cli_options(self):
        import kienzledoku_launch as launcher
        with mock.patch.object(launcher.record, 'run_session') as launch, mock.patch.object(launcher.record, 'safe_log'), mock.patch('kienzledoku_launch.sys.platform', 'linux'):
            for args in (['kienzledoku-record://record', '--settings'], ['--import-config', 'untrusted.toml']):
                self.assertEqual(launcher.main(args),1)
            launch.assert_not_called()
            self.assertEqual(launcher.main(['kienzledoku-record://record?synthetic=context']),0)
            launch.assert_called_once_with('kienzledoku-record://record?synthetic=context')
    def test_fresh_install_preserves_local_ai_preseed_but_never_overwrites_an_update(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'KIENZLEDOKU_CONFIG_DIR':d, 'KIENZLEDOKU_INSTALL_ASR_HOST':'ai.local'}):
            config.initialize_installation()
            self.assertEqual(config.load()['services']['asr'], 'http://ai.local:8179')
            with mock.patch.dict(os.environ, {'KIENZLEDOKU_INSTALL_ASR_HOST':'changed.local'}):
                config.initialize_installation()
            self.assertEqual(config.load()['services']['asr'], 'http://ai.local:8179')
    def test_toml_roundtrip_and_both_modes(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'config.toml'
            for mode in ('direct','connect'):
                cfg=config.defaults();cfg['connection']['mode']=mode
                cfg['record']['microphone']='Mikrofon "Ä" :: WASAPI'
                config.save(cfg,path)
                self.assertEqual(cfg,config.load(path))
                self.assertNotIn('API-Key',path.read_text())
    def test_legacy_import_retains_services_and_is_read_only(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ,{'KIENZLEDOKU_CONFIG_DIR':d}):
            old={'t2med':{'fhir_host':'t2med.local'},'services':config.defaults()['services']}
            path=Path(d)/'config.json';path.write_text(json.dumps(old))
            cfg=config.load()
            self.assertEqual(cfg['connection']['mode'],'direct')
            self.assertTrue(cfg['connection']['allow_insecure_tls'])
            self.assertFalse((Path(d)/'config.toml').exists())
            self.assertEqual(json.loads(path.read_text()),old)
    def test_exact_target_rejects_other_host_port_path_and_credentials(self):
        cfg=config.defaults()
        for target in ('https://127.0.0.1:9999/aps/fhir/api/r4', 'https://other/aps/fhir/api/r4',
                       'https://127.0.0.1:16567/aps/fhir/api/r4/../private',
                       'https://u:p@127.0.0.1:16567/aps/fhir/api/r4'):
            with self.assertRaises(ValueError):config.validate_target(target,cfg)
    def test_direct_client_has_no_connect_process(self):
        cfg=config.defaults();cfg['connection']['mode']='direct'
        with mock.patch('kienzledoku.ConnectProxy') as proxy:
            client=record.T2medFhirClient(cfg['connection']['target'],'context','oauth','own-key',cfg['connection'])
            self.assertEqual(client._headers()['X-API-Key'],'own-key')
            proxy.assert_not_called();client.close()
    def test_connect_does_not_replace_oauth_and_no_failure_fallback(self):
        cfg=config.defaults();cfg['connection']['mode']='connect'
        with mock.patch('kienzledoku.ConnectProxy',side_effect=RuntimeError('not available')):
            with self.assertRaisesRegex(RuntimeError,'not available'):
                record.T2medFhirClient(cfg['connection']['target'],'context','oauth','old-key',cfg['connection'])
        with mock.patch('kienzledoku.ConnectProxy') as proxy:
            proxy.return_value.token='local-capability'
            client=record.T2medFhirClient(cfg['connection']['target'],'context','oauth','old-key',cfg['connection'])
            headers=client._headers()
            self.assertEqual(headers['Authorization'],'Bearer oauth')
            self.assertEqual(headers['X-Kienzledoku-Connect-Token'],'local-capability')
            client.close();proxy.return_value.close.assert_called_once()

class SessionStartupTests(unittest.TestCase):
    def test_windows_protocol_grants_only_the_started_webview_focus_before_sending_url(self):
        import ctypes
        for foreground in (False, True):
            with self.subTest(foreground=foreground), tempfile.TemporaryDirectory() as tmp:
                helper = Path(tmp) / 'kienzledoku_window.exe'
                helper.touch(mode=0o700)
                events = []
                process = mock.Mock(pid=753)
                process.stdin.write.side_effect = lambda _: events.append('url')
                with mock.patch.object(record.sys, 'platform', 'win32'), \
                     mock.patch.object(record, 'session_dir', return_value=tmp), \
                     mock.patch.object(record.subprocess, 'Popen', return_value=process) as popen, \
                     mock.patch.object(ctypes, 'windll', create=True) as dlls:
                    dlls.user32.AllowSetForegroundWindow.side_effect = events.append
                    actual, kind = record.open_ui_window('http://127.0.0.1:8123/test', tmp, foreground=foreground)
                self.assertIs(process, actual)
                self.assertEqual('native-webview2', kind)
                self.assertEqual('--foreground-url-stdin' if foreground else '--url-stdin', popen.call_args.args[0][1])
                self.assertEqual([753, 'url'] if foreground else ['url'], events)

    def make_state(self):
        state = record.SessionState({'context_id': 'synthetic', 'fhir_base_url': config.defaults()['connection']['target']}, mock.Mock(), 'test')
        state.speech = mock.Mock()
        return state

    def test_capture_starts_before_patient_read_and_ui_lock_remains_available(self):
        state = self.make_state()
        entered = threading.Event()
        finish = threading.Event()
        def get_patient():
            state.speech.start.assert_called_once_with()
            entered.set()
            self.assertTrue(finish.wait(3))
            return {'resourceType': 'Patient', 'id': 'synthetic'}
        state.client.get_patient_by_context.side_effect = get_patient
        worker = record.start_initial_work(state)
        try:
            self.assertTrue(entered.wait(1))
            self.assertTrue(state.lock.acquire(timeout=0.2))
            state.lock.release()
            self.assertIsNone(state.patient)
            record.start_initial_work(state)
            record.start_patient_load(state)
            state.speech.start.assert_called_once_with()
            state.client.get_patient_by_context.assert_called_once_with()
        finally:
            finish.set()
            worker.join(3)
        self.assertEqual(state.patient['id'], 'synthetic')
        self.assertEqual(state.t2med_status, 'ok')
        # Reloading patient data after a manual stop must never resume recording.
        state.speech.start.reset_mock()
        state.client.get_patient_by_context.side_effect = None
        state.client.get_patient_by_context.return_value = state.patient
        record.start_patient_load(state).join(3)
        state.speech.start.assert_not_called()

    def test_failed_patient_read_keeps_fresh_ram_capture_running(self):
        state = self.make_state()
        state.client.get_patient_by_context.side_effect = record.FhirError('Synthetic read failure')
        record.start_initial_work(state).join(3)
        state.speech.start.assert_called_once_with()
        state.speech.stop.assert_not_called()
        self.assertEqual(state.t2med_status, 'error')
        self.assertEqual(state.patient_error, 'Synthetic read failure')
        self.assertIsNone(state.patient)

    def test_closed_session_does_not_accept_late_patient_result(self):
        state = self.make_state()
        def closing_read():
            state.closing = True
            return {'resourceType': 'Patient', 'id': 'synthetic'}
        state.client.get_patient_by_context.side_effect = closing_read
        record.start_initial_work(state).join(3)
        self.assertIsNone(state.patient)
        self.assertFalse(state.patient_loading)

class LocalHTTPTests(unittest.TestCase):
    def setUp(self):
        self.client=mock.Mock()
        self.state=record.SessionState({'context_id':'test','fhir_base_url':config.defaults()['connection']['target']},self.client,'test')
        self.state.patient={'resourceType':'Patient','id':'demo','name':[{'family':'Test'}]}
        self.state.speech=SpeechRecognitionManager(str(Path(record.__file__).parent))
        self.server=record.ThreadingHTTPServer(('127.0.0.1',0),record.make_handler(self.state))
        self.url=configure_server(self.server)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.port=self.server.server_address[1]
        self.cookie='record_%d=%s'%(self.port,self.server.ui_token)
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def request(self,method,path,body=None,headers=None):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=3)
        c.request(method,path,body,headers or {})
        response=c.getresponse();result=(response.status,response.read(),dict(response.getheaders()));c.close();return result
    def post(self,values):
        values['csrf']=self.state.csrf
        return self.request('POST','/action',urllib.parse.urlencode(values),{'Cookie':self.cookie,'Content-Type':'application/x-www-form-urlencoded'})
    def test_gets_require_capability(self):
        self.assertEqual(self.request('GET','/')[0],403)
        self.assertEqual(self.request('GET','/status')[0],403)
        path=urllib.parse.urlsplit(self.url).path+'?'+urllib.parse.urlsplit(self.url).query
        reply=self.request('GET',path)
        self.assertEqual(reply[0],200)
        self.assertNotIn('Location',reply[2])
        self.assertIn('HttpOnly',reply[2]['Set-Cookie'])
        self.assertIn('SameSite=Strict',reply[2]['Set-Cookie'])
        self.assertIn(b'window.location.replace("/")',reply[1])
        self.assertNotIn(self.server.ui_token.encode(),reply[1])
        self.assertIn("frame-ancestors 'none'",reply[2]['Content-Security-Policy'])
        nonce=re.search(rb'<script nonce="([^"]+)"',reply[1]).group(1).decode()
        self.assertIn("script-src 'nonce-%s'" % nonce,reply[2]['Content-Security-Policy'])
        self.assertEqual(self.request('GET','/open?token=wrong')[0],403)
        self.assertEqual(self.request('GET','/open')[0],403)
        self.assertEqual(self.request('GET','/',headers={'Cookie':self.cookie})[0],200)
        self.assertEqual(self.request('GET','/',headers={'Cookie':self.cookie,'Host':'evil.local'})[0],403)
    def test_microphone_before_enumeration_and_after_resume(self):
        manager = self.state.speech
        fixed = json.dumps(['Diktatmikrofon', 'Windows WASAPI'])
        manager.selected_device = fixed
        with mock.patch.object(manager, 'start') as start:
            self.post({'do':'speech_start'})
            start.assert_called_once()
            self.assertEqual(manager.selected_device, fixed)
            self.post({'do':'speech_start', 'audio_device':fixed})
            self.assertEqual(manager.selected_device, fixed)
            self.post({'do':'speech_start', 'audio_device':''})
            self.assertEqual(manager.selected_device, '')
            manager._handle_event({'type':'audio_devices', 'devices':[{'index':fixed,'name':'Diktat'}], 'selected':fixed})
            self.assertEqual(manager.snapshot()['selected_device_name'], 'Diktat')
            self.assertEqual(manager.snapshot()['selected_device'], '')
            self.post({'do':'speech_start', 'audio_device':''})
            self.assertEqual(manager.selected_device, '')
            self.assertEqual(start.call_count,4)

    def test_review_is_required_again_after_resume_and_regeneration(self):
        def page():
            return self.request('GET', '/', headers={'Cookie': self.cookie})[1].decode()
        write = {'do': 'write', 'anamnese': 'Synthetische Dokumentation', 'review_revision': '0'}
        self.assertIn('id="write-button" type="submit" disabled', page())
        self.post(dict(write))
        self.client.write_documentation.assert_not_called()
        write['reviewed'] = 'yes'
        for action, method in [('speech_start', 'start'), ('llm_regenerate', 'regenerate')]:
            write['review_revision'] = str(self.state.review_revision)
            with mock.patch.object(self.state.speech, method):
                self.post({'do': action})
            self.post(dict(write))
            self.client.write_documentation.assert_not_called()
        write['review_revision'] = str(self.state.review_revision)
        self.client.write_documentation.return_value = (201, {}, ['A'])
        self.post(dict(write))
        self.client.write_documentation.assert_called_once()

    def test_uncertain_write_cannot_be_repeated_without_explicit_resolution(self):
        self.client.write_documentation.side_effect=record.FhirError('response lost')
        self.post({'do':'write','reviewed':'yes','review_revision':str(self.state.review_revision),'anamnese':'Synthetic documentation'})
        self.assertTrue(self.state.write_uncertain)
        self.post({'do':'write','reviewed':'yes','review_revision':str(self.state.review_revision),'anamnese':'Synthetic documentation'})
        self.assertEqual(self.client.write_documentation.call_count,1)
        self.post({'do':'write_resolved'})
        self.post({'do':'write','reviewed':'yes','review_revision':str(self.state.review_revision),'anamnese':'Synthetic documentation'})
        self.assertEqual(self.client.write_documentation.call_count,2)
    def test_confirmed_rollback_keeps_draft_without_uncertainty_or_retry(self):
        uncertain_during_call = []
        def rejected_write(document, mode, code, fields):
            uncertain_during_call.append(self.state.write_uncertain)
            record.validate_transaction_response({
                'resourceType': 'Bundle', 'type': 'transaction-response', 'entry': [
                    {'response': {'status': '200 OK', 'outcome': {
                        'resourceType': 'OperationOutcome', 'issue': [{'severity': 'error',
                        'diagnostics': 'Behandlungsort ist nicht gesetzt.'}]}}}
                ]}, ['Anamnese'])
        self.client.write_documentation.side_effect = rejected_write
        self.post({'do': 'write', 'reviewed':'yes','review_revision':str(self.state.review_revision),'anamnese': 'Synthetic draft'})
        self.assertEqual(uncertain_during_call, [True])
        self.assertEqual(self.client.write_documentation.call_count, 1)
        self.assertFalse(self.state.write_uncertain)
        self.assertFalse(self.state.completed_event.is_set())
        self.assertEqual(self.state.documentation['anamnese'], 'Synthetic draft')
        page = self.request('GET', '/', headers={'Cookie': self.cookie})[1].decode()
        self.assertIn('Nicht gespeichert: T2med', page)
        self.assertNotIn('Schreibausgang unklar.', page)
        self.post({'do': 'write', 'reviewed':'yes','review_revision':str(self.state.review_revision),'anamnese': 'Synthetic draft'})
        self.assertEqual(self.client.write_documentation.call_count, 2)
    def test_cross_origin_and_bad_csrf_cannot_write(self):
        self.request('POST','/action','do=write',{'Cookie':self.cookie,'Origin':'https://untrusted.example'})
        self.assertEqual(self.request('POST','/action','do=write',{'Cookie':self.cookie,'Origin':'null'})[0],403)
        self.request('POST','/action','do=write&csrf=wrong',{'Cookie':self.cookie})
        self.client.write_documentation.assert_not_called()

    def test_correction_is_local_and_stop_handles_a_duplicate_pending_click(self):
        manager = self.state.speech
        manager.status = record.STATUS_RECORDING
        manager.stop_event = threading.Event()
        manager._handle_event(dict(type='final_block', block_id=1, text='ASS 101-mal täglich.'))
        entry = manager.snapshot()['live_corrections'][0]
        action = dict(do='speech_correction', id=entry['id'], choice='accept')
        self.assertEqual(self.request('POST','/action',urllib.parse.urlencode(action),
                                     {'Cookie':self.cookie})[0], 403)
        self.assertEqual(self.post(dict(action, id='unknown'))[0], 400)
        self.assertEqual(self.post(dict(action, choice='edit', value='  '))[0], 400)
        self.assertEqual(manager.live_transcript, 'ASS 101-mal täglich.')
        code, result, _ = self.post(dict(action, value='ignored'))
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(result)['live_transcript'], 'ASS 100 einmal täglich.')
        self.post(dict(do='speech_stop', pending_id=entry['id'], pending_choice='accept', pending_value=''))
        self.assertTrue(manager.stop_event.is_set())
        self.assertEqual(manager.live_transcript, 'ASS 100 einmal täglich.')
        self.assertEqual(self.post(dict(action, choice='undo'))[0], 400)
        self.client.write_documentation.assert_not_called()

    def test_status_carries_live_umlauts_and_patient_without_reloading_page(self):
        text = 'Ärztliche Äußerung: Öl, Füße, Übelkeit – α.'
        self.state.speech.live_transcript = text
        self.state.speech.status = record.STATUS_RECORDING
        status, body, headers = self.request('GET', '/status', headers={'Cookie': self.cookie})
        self.assertEqual(status, 200)
        self.assertIn('charset=utf-8', headers['Content-Type'])
        payload = json.loads(body.decode('utf-8'))
        self.assertEqual(payload['live_transcript'], text)
        self.assertEqual(payload['patient']['name'], 'Test')
        # Recording alone never enables writes before a valid patient is loaded.
        self.state.patient = None
        self.state.speech.status = record.STATUS_READY
        self.post({'do': 'write', 'reviewed':'yes','review_revision':str(self.state.review_revision),'anamnese': 'Synthetic draft'})
        self.client.write_documentation.assert_not_called()

class SettingsHTTPTests(unittest.TestCase):
    def test_installer_setup_prefills_preserves_unshown_options_and_requires_save(self):
        for save in (True, False):
            with self.subTest(save=save), tempfile.TemporaryDirectory() as directory, mock.patch.dict(
                    os.environ, {'KIENZLEDOKU_CONFIG_DIR': directory}):
                initial = config.defaults()
                initial['services']['asr'] = 'http://existing.local:8179'
                initial['record']['microphone'] = 'Äußeres Mikrofon'
                initial['record']['output_mode'] = 'single'
                initial['record']['single_code'] = 'Ä'
                initial['connection']['mode'] = 'connect'
                config.save(initial)
                def open_window(url, _script_dir):
                    parsed = urllib.parse.urlsplit(url)
                    connection = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=3)
                    def request(method, path, form=None, headers=None):
                        connection.request(method, path, urllib.parse.urlencode(form) if form else None, headers or {})
                        response = connection.getresponse()
                        return response.status, response.read().decode('utf-8'), dict(response.getheaders())
                    try:
                        _, _, headers = request('GET', parsed.path + '?' + parsed.query)
                        cookie = headers['Set-Cookie'].split(';', 1)[0]
                        headers = {'Cookie': cookie, 'Origin': 'http://' + parsed.netloc,
                                   'Content-Type': 'application/x-www-form-urlencoded'}
                        status, page, _ = request('GET', '/', headers=headers)
                        self.assertEqual(status, 200)
                        self.assertIn('Server für die Installation einrichten', page)
                        self.assertIn(config.DEFAULT_COMMANDER_URL, page)
                        self.assertNotIn('http://existing.local:8179', page)
                        self.assertNotIn('name="commander.enabled"', page)
                        self.assertNotIn('name="services.', page)
                        self.assertNotIn('name="record.microphone"', page)
                        self.assertNotIn('name="direct_key"', page)
                        csrf = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
                        form = {'csrf': csrf, 'action': 'save' if save else 'close'}
                        for section, key, _label, kind in settings.FIELDS:
                            if section not in ('connection', 'commander'):
                                continue
                            value = initial[section][key]
                            if kind != 'checkbox' or value:
                                form[section + '.' + key] = 'on' if kind == 'checkbox' else value
                        form['services.asr'] = 'http://new.local:8180'
                        form['commander.url'] = 'http://new-commander.local:8185'
                        form['commander.enabled'] = ''
                        form['commander.enabled-present'] = '1'
                        # The setup endpoint cannot silently replace hidden options or keys.
                        form['record.microphone'] = 'overwrite attempt'
                        form['direct_key'] = 'synthetic-injected-key'
                        if save:
                            invalid = dict(form, **{'connection.target': 'http://invalid.local'})
                            _, page, _ = request('POST', '/', invalid, headers)
                            self.assertIn('Nicht gespeichert:', page)
                            self.assertEqual(config.load(), initial)
                        self.assertEqual(request('POST', '/', form, headers)[0], 200)
                    finally:
                        connection.close()
                    return None, 'test'
                with mock.patch.object(config, 'store_direct_key') as key_store:
                    self.assertEqual(settings.run_settings(window_opener=open_window, setup=True), save)
                    key_store.assert_not_called()
                expected = copy.deepcopy(initial)
                if save:
                    expected['commander']['url'] = 'http://new-commander.local:8185'
                self.assertEqual(config.load(), expected)

    def test_initial_page_save_and_close_use_real_session_cookie(self):
        # Exercise the actual settings handler; the old tests never rendered it.
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(
                os.environ, {'KIENZLEDOKU_CONFIG_DIR': directory}):
            initial = config.defaults()
            initial['record']['microphone'] = 'Test <Mikrofon> "Ä"'
            config.save(initial)

            def open_window(url, _script_dir):
                parsed = urllib.parse.urlsplit(url)

                def request(method, path, body=None, headers=None):
                    connection = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=3)
                    try:
                        connection.request(method, path, body, headers or {})
                        response = connection.getresponse()
                        return response.status, response.read().decode('utf-8'), dict(response.getheaders())
                    finally:
                        connection.close()

                self.assertEqual(request('GET', '/')[0], 403)
                status, _body, headers = request('GET', parsed.path + '?' + parsed.query)
                self.assertEqual(status, 200)
                cookie = headers['Set-Cookie'].split(';', 1)[0]
                status, page, page_headers = request('GET', '/', headers={'Cookie': cookie})
                self.assertEqual(status, 200)
                self.assertEqual(page_headers['Referrer-Policy'], 'same-origin')
                self.assertIn('width:100%;', page)
                self.assertIn('Test &lt;Mikrofon&gt; &quot;Ä&quot;', page)
                self.assertNotIn('name="commander.enabled"', page)
                self.assertNotIn('name="services.', page)
                csrf = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
                form = {'csrf': csrf, 'action': 'save'}
                for section, key, _label, kind in settings.FIELDS:
                    value = initial[section][key]
                    if kind != 'checkbox' or value:
                        form[section + '.' + key] = 'on' if kind == 'checkbox' else value
                form['connection.mode'] = 'direct'
                post_headers = {'Cookie': cookie, 'Content-Type': 'application/x-www-form-urlencoded',
                                'Origin': 'http://' + parsed.netloc}
                # Bad CSRF must not write settings even with a valid session.
                bad_form = dict(form, csrf='wrong')
                self.assertEqual(request('POST', '/', urllib.parse.urlencode(bad_form), post_headers)[0], 403)
                self.assertEqual(request('POST', '/', urllib.parse.urlencode(form), dict(post_headers, Origin='null'))[0], 403)
                self.assertEqual(config.load(), initial)
                status, page, _headers = request('POST', '/', urllib.parse.urlencode(form), post_headers)
                self.assertEqual(status, 200)
                self.assertIn('Gespeichert.', page)
                self.assertEqual(config.load()['connection']['mode'], 'direct')
                status, page, _headers = request('POST', '/', urllib.parse.urlencode(
                    {'csrf': csrf, 'action': 'close'}), post_headers)
                self.assertEqual(status, 200)
                self.assertIn('Einstellungen geschlossen.', page)
                return None, 'test'

            settings.run_settings(window_opener=open_window)

class AudioConversionTests(unittest.TestCase):
    def test_streaming_48khz_stereo_preserves_time_across_chunk_boundaries(self):
        from kienzledoku_audio import PcmConverter
        from array import array
        import math
        samples=array('h')
        for i in range(48000):
            samples.extend([int(8000*math.sin(2*math.pi*440*i/48000))]*2)
        data=samples.tobytes()
        converter=PcmConverter(48000,2)
        result=b''.join(converter.feed(data[n:n+4444]) for n in range(0,len(data),4444))
        self.assertLessEqual(abs(len(result)-32000),2)
        import audioop
        self.assertGreater(audioop.rms(result,2),5000)
        self.assertEqual(result,PcmConverter(48000,2).feed(data))

class RecoveryTests(unittest.TestCase):
    def test_legacy_recovery_is_deleted_and_never_recreated(self):
        from kienzledoku_session import cleanup_legacy_patient_data
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'recovery.json').write_text('old patient data')
            spool = root/'audio-test'; spool.mkdir(); (spool/'aufnahme.wav').write_bytes(b'audio')
            preserved = root/'user-file.txt'; preserved.write_text('keep')
            cleanup_legacy_patient_data(root)
            self.assertFalse((root/'recovery.json').exists())
            self.assertFalse(spool.exists())
            self.assertTrue(preserved.exists())
