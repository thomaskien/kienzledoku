"""Exercise real text prompts and generated Commander policy without installing."""
from contextlib import ExitStack
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from installer import linux_cli

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'server-windows/linux'),str(ROOT/'server-windows/linux/runtime')]
import install_server
from serial_server import SerialSettings, SerialRuntime, model_command


GPU_A = 'GPU-aaaaaaaa-0000-4000-8000-aaaaaaaaaaaa'
GPU_B = 'GPU-bbbbbbbb-0000-4000-8000-bbbbbbbbbbbb'


class LinuxModeTests(unittest.TestCase):
    def ask_server(self,previous=None,responses=None,vram=24576,tokens='',inventory=None):
        responses=responses or {};prompts=[];output=io.StringIO()
        inventory=inventory or f'0, {GPU_A}, Synthetic NVIDIA GPU, {vram}\n'
        def answer(prompt):
            prompts.append(prompt)
            if len(prompts)>100:
                self.fail('Dialog wiederholt unerwartet: '+prompt)
            for key,value in responses.items():
                if prompt.startswith(key): return value
            if '[' not in prompt:
                if prompt.startswith('Zu installierende Modelle'): return 'qwen4-q4,gemma12-q8,27b-q4'
                if prompt.startswith('Whisper-Modell'): return 'large-v3'
            return ''
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            state=Path(directory)/'settings.json';token_file=Path(directory)/'token.env'
            if previous is not None:state.write_text(json.dumps(previous))
            token_file.write_text(tokens)
            stack.enter_context(mock.patch.object(linux_cli,'SERVER_STATE',state))
            stack.enter_context(mock.patch.object(linux_cli,'SERVER_TOKENS',token_file))
            stack.enter_context(mock.patch.object(linux_cli.subprocess,'check_output',return_value=inventory))
            stack.enter_context(mock.patch.object(linux_cli.os,'sysconf',side_effect=(4096,16*1024*1024)))
            stack.enter_context(mock.patch.dict(os.environ,{'HF_TOKEN':'hf_synthetic'}))
            stack.enter_context(mock.patch('builtins.input',side_effect=answer))
            stack.enter_context(mock.patch.object(linux_cli.getpass,'getpass',return_value=''))
            stack.enter_context(mock.patch('sys.stdout',output))
            result=linux_cli.server_answers()
        cfg=result[0]
        with mock.patch.object(install_server,'ROOT',ROOT/'server-windows'):
            install_server.validate_config(cfg,vram)
            runtime=SerialSettings(**install_server.runtime_settings(cfg,dict(vram_mib=vram)))
            with mock.patch.dict(os.environ,{'KIENZLEDOKU_COMMANDER_TOKEN':'synthetic'}):runtime.validate()
        return cfg,runtime,prompts,output.getvalue(),result[1:]

    def test_social_history_opt_in_and_update(self):
        from kienzledoku_commander.api import technical_contract
        defaults = ['anamnese', 'befund', 'therapie', 'prozedere']
        fresh, runtime, prompts, *_ = self.ask_server()
        question = 'Feld Sozialanamnese (SOZ) verwenden?'
        self.assertTrue(any(p.startswith(question) for p in prompts))
        self.assertEqual(defaults, fresh['EnabledFields'])
        self.assertNotIn('sozialanamnese', technical_contract(runtime.enabled_fields))
        old = dict(fresh, EnabledFields=['anamnese', 'sonografie'])
        self.assertEqual(old['EnabledFields'], self.ask_server(previous=old)[0]['EnabledFields'])
        enabled, runtime, *_ = self.ask_server(previous=old, responses={question: 'j'})
        self.assertEqual(['anamnese', 'sozialanamnese', 'sonografie'], enabled['EnabledFields'])
        self.assertIn('sozialanamnese (Sozialanamnese)', technical_contract(runtime.enabled_fields))
        self.assertEqual(enabled['EnabledFields'], self.ask_server(previous=enabled)[0]['EnabledFields'])
        off, *_ = self.ask_server(previous=enabled, responses={question: 'n'})
        self.assertEqual(old['EnabledFields'], off['EnabledFields'])

    def test_old_standard_prompts_only(self):
        from kienzledoku_document import multilingual_template
        standard = (Path(__file__).resolve().parents[1]/'prompt_documentation.txt').read_text(encoding='utf-8')
        self.assertNotIn('Einnahmehäufigkeit', standard)
        old = (Path(__file__).parent/'fixtures/prompt_before_record_corrections.txt').read_text(encoding='utf-8')
        for suffix in ('', 'Praxiszusatz'):
            prior = (old + suffix).replace('\n', '\r\n')
            second = multilingual_template(old) + suffix
            cfg, *_ = self.ask_server(previous=dict(PromptText=prior, MultilingualPromptText=second))
            self.assertEqual(cfg['PromptText'], prior if suffix else standard)
            self.assertEqual(cfg['MultilingualPromptText'], second if suffix else multilingual_template(standard))

    def test_whisper_lead_in_linux_and_wsl_settings(self):
        self.assertEqual(4000, self.ask_server()[1].asr_lead_ms)
        for choice, ms in [('0,7',700), ('0.7',700), ('2',2000), ('4',4000), ('6',6000), ('8',8000)]:
            cfg, runtime, _, _, _ = self.ask_server(responses={'Whisper-Vorlauf':choice})
            self.assertEqual(ms, cfg['AsrLeadMs'])
            self.assertEqual(ms, runtime.asr_lead_ms)
            self.assertEqual(ms, self.ask_server(previous=cfg)[1].asr_lead_ms)
        for bad in ('4000', 4000., True, -700, 5000):
            with mock.patch.object(install_server,'ROOT',ROOT/'server-windows'):
                with self.assertRaisesRegex(ValueError, 'Vorlauf'):
                    install_server.validate_config(dict(cfg, AsrLeadMs=bad),24576)

    def test_multilingual_prompt_upgrade(self):
        old = {'PromptText': 'Mein Standard'}
        cfg, _, _, _, _ = self.ask_server(previous=old)
        self.assertEqual(cfg['PromptText'], 'Mein Standard')
        self.assertIn('Mein Standard', cfg['MultilingualPromptText'])
        old['MultilingualPromptText'] = 'Eigene Übersetzung'
        cfg, _, _, _, _ = self.ask_server(previous=old)
        self.assertEqual(cfg['MultilingualPromptText'], 'Eigene Übersetzung')

    def test_remote_diar_and_turbo_survive_native_wizard(self):
        cfg,runtime,_,_,_=self.ask_server(responses={
            'Anderer Commander für Sprechertrennung':'http://192.0.2.3:8185',
            'Whisper-Modell':'turbo-int8'})
        self.assertEqual('http://192.0.2.3:8185',runtime.remote_diar_url)
        self.assertEqual('turbo-int8',cfg['AsrModel'])

    def test_new_install_can_choose_normal_serial_instead_of_hardcoded_cold_start(self):
        cfg,runtime,prompts,output,_=self.ask_server(responses={
            'Modellbetrieb:':'seriell','Whisper erst bei Bedarf':'n'})
        self.assertEqual('',cfg['ParallelModel'])
        self.assertFalse(cfg['AsrOnDemand']);self.assertFalse(runtime.asr_on_demand)
        self.assertTrue(all(p['Mode']=='serial' for p in cfg['Profiles'].values()))
        self.assertTrue(any(p.startswith('Modellbetrieb:') for p in prompts))
        self.assertIn('beim Dienststart laden',output)

    def test_parallel_choice_reaches_actual_commander_profile_mapping(self):
        cfg,runtime,_,_,_=self.ask_server(responses={
            'Modellbetrieb:':'parallel','Parallel vorgehaltenes Modell':'gemma12-q8','Whisper erst bei Bedarf':'n',
            'Sprechertrennung: resident':'with_asr'})
        self.assertEqual('gemma12-q8',cfg['ParallelModel'])
        self.assertEqual('parallel',cfg['Profiles']['gemma12-q8']['Mode'])
        self.assertEqual('serial',cfg['Profiles']['27b-q4']['Mode'])
        self.assertEqual('@gemma12_q8',runtime.baseline_llm)
        self.assertEqual('with_asr',runtime.diarization_mode)

    def test_each_available_grade_is_explicitly_confirmed_even_with_one_model(self):
        cfg,_,prompts,output,_=self.ask_server()
        for grade,label in linux_cli.GRADE_LABELS.items():
            self.assertTrue(any(p.startswith(label+' — aktives Modell') for p in prompts),label)
            self.assertEqual(linux_cli.DEFAULTS[grade],cfg['QualityModels'][grade])
        self.assertIn('Modelle den Verarbeitungsstufen zuordnen',output)

    def test_multiple_thorough_models_can_be_installed_and_active_one_selected(self):
        cfg,_,prompts,_,_=self.ask_server(responses={
            'Zu installierende Modelle':'gemma12-q8,9b-q6,27b-q4',
            'Gründlich — aktives Modell':'9b-q6'})
        self.assertEqual(['gemma12-q8','9b-q6','27b-q4'],cfg['Models'])
        self.assertEqual('9b-q6',cfg['QualityModels']['gruendlich'])

    def test_release_19_profiles_through_installer_and_commander(self):
        variants = {'bonsai2-27b-ptq1': ('prism',8192,False),
                    'qwen4-35b-iq3-xxs': ('qwen4',32768,False),
                    'qwen4-35b-iq4-xs': ('qwen4',32768,False),
                    'qwen4-35b-q4-k-m-mtp': ('qwen4',32768,True)}
        for active,(variant,context,mtp) in variants.items():
            with self.subTest(active=active):
                cfg,runtime,_,output,_ = self.ask_server(vram=8192,responses={
                    'Zu installierende Modelle': ','.join(variants),
                    'Sehr gründlich — aktives Modell': active})
                spec = runtime.model('sehr_gruendlich')
                self.assertEqual(cfg['QualityModels']['sehr_gruendlich'], active)
                self.assertEqual((spec.runtime_variant,spec.context,spec.mtp),(variant,context,mtp))
                args = model_command(runtime,spec,'sehr_gruendlich')
                self.assertEqual(args[0],runtime.llama_binary+'-'+variant)
                self.assertEqual(args[args.index('--reasoning')+1],'off')
                self.assertFalse(json.loads(args[args.index('--chat-template-kwargs')+1])['enable_thinking'])
                self.assertEqual('--spec-type' in args,mtp)
                if mtp:
                    self.assertEqual(args[args.index('--spec-type')+1],'draft-mtp')
                    self.assertEqual(args[args.index('--spec-draft-n-max')+1],'3')
                if variant == 'qwen4':
                    self.assertIn('per_layer_token_embd=CPU',args)
                    self.assertIn('00001-of-00002.gguf',spec.path)
                    self.assertIn('ÜBERSTEIGT den physischen VRAM',output)
                item = linux_cli.native_catalog(ROOT/'server-windows')[active]
                self.assertEqual(len(item['files']),2 if variant=='qwen4' else 1)
                for entry in item['files']:
                    self.assertIn('/resolve/'+item['revision']+'/',entry['url'])
                    self.assertRegex(entry['sha256'],r'^[0-9a-f]{64}$')
                with mock.patch.object(install_server,'ROOT',ROOT/'server-windows'), mock.patch.object(install_server,'build_llama') as build:
                    install_server.build_selected_llama(cfg, {'compute_capability':'8.6'})
                    self.assertEqual([call.args[1] for call in build.call_args_list],['prism','qwen4'])

    def test_qwen4_vram_recommendation_on_24_gb(self):
        iq4 = 'qwen4-35b-iq4-xs'
        mtp = 'qwen4-35b-q4-k-m-mtp'
        cfg,_,_,output,_ = self.ask_server(vram=24576, responses={
            'Zu installierende Modelle': iq4+','+mtp,
            'Sehr gründlich — aktives Modell': mtp})
        iq4_line, = [line for line in output.splitlines() if line.startswith(iq4+' —')]
        mtp_line, = [line for line in output.splitlines() if line.startswith(mtp+' —')]
        self.assertIn('19714 MiB',iq4_line)
        self.assertNotIn('>24 GB',iq4_line)
        self.assertIn('>24 GB VRAM empfohlen',mtp_line)
        self.assertIn('23590 MiB',mtp_line)
        self.assertEqual(cfg['QualityModels']['sehr_gruendlich'],mtp)

    def test_oversized_models_are_marked_and_remain_selectable(self):
        cfg,runtime,_,output,_=self.ask_server(vram=4096, responses={
            'Zu installierende Modelle':'gemma12-q8','Modellbetrieb:':'parallel','Whisper-Modell':'large-v3'})
        self.assertEqual('gemma12-q8',cfg['ParallelModel'])
        self.assertEqual('@gemma12_q8',runtime.baseline_llm)
        self.assertIn('ÜBERSTEIGT den physischen VRAM',output)
        self.assertIn(linux_cli.VRAM_CALCULATOR,output)
        self.assertIn('large-v3 INT8/FP32',output)

    def test_both_whisper_models_and_e4b_available_on_4_and_6_gib(self):
        for memory in (4096,6144):
            for whisper in ('large-v3','turbo-int8'):
                with self.subTest(memory=memory,whisper=whisper):
                    cfg,_,_,_,_=self.ask_server(vram=memory,responses={
                        'Zu installierende Modelle':'gemma4-e4b-qat-q4','Whisper-Modell':whisper,
                        'Modellbetrieb:':'parallel','Sprechertrennung: resident':'resident'})
                    self.assertEqual((whisper,'resident','gemma4-e4b-qat-q4'),
                        (cfg['AsrModel'],cfg['DiarizationMode'],cfg['ParallelModel']))

    def test_role_devices_select_same_or_different_cards_and_follow_uuid_after_reorder(self):
        rows = f'0, {GPU_A}, RTX 2070, 8192\n1, {GPU_B}, RTX 3090, 24576'
        cfg,settings,_,output,_=self.ask_server(inventory=rows,responses={
            'GPU-Index für Whisper':'0','GPU-Index für pyannote':'1','GPU-Index für LLM':'1',
            'Zu installierende Modelle':'gemma4-e4b-qat-q4','Whisper-Modell':'turbo-int8'})
        self.assertEqual({'asr':GPU_A,'diar':GPU_B,'llm':GPU_B},cfg['GpuUuids'])
        self.assertEqual(cfg['GpuUuids'],settings.gpu_uuids)
        self.assertIn('LLM: GPU 1 — RTX 3090',output)
        switched = f'1, {GPU_A}, RTX 2070, 8192\n0, {GPU_B}, RTX 3090, 24576'
        updated,_,_,_,_=self.ask_server(previous=cfg,inventory=switched)
        self.assertEqual(cfg['GpuUuids'],updated['GpuUuids'])
        self.assertEqual(0,updated['GpuIndex'])

    def test_single_gpu_legacy_index_and_missing_card_reassignment(self):
        rows = f'0, {GPU_A}, RTX 2070, 8192\n1, {GPU_B}, RTX 3090, 24576'
        cfg,*_=self.ask_server(previous={'GpuIndex':1},inventory=rows)
        self.assertEqual(dict.fromkeys(('llm','asr','diar'),GPU_B),cfg['GpuUuids'])
        new,_,_,out,_=self.ask_server(previous=cfg,responses={'GPU-Index für':'0'})
        self.assertIn('fehlt',out)
        self.assertEqual(dict.fromkeys(('llm','asr','diar'),GPU_A),new['GpuUuids'])

    def test_enter_retains_existing_models_modes_prompt_fields_and_connections(self):
        old=dict(Models=['gemma12-q8','27b-q4'],DefaultModel='27b-q4',
                 QualityModels={'gruendlich':'gemma12-q8','sehr_gruendlich':'27b-q4'},
                 ParallelModel='gemma12-q8',AsrOnDemand=False,DiarizationMode='resident',
                 EnabledFields=['befund','ekg','sonografie','notiz'],PromptText='synthetic saved prompt',
                 NativeBind='0.0.0.0',AuthEnabled=True,GpuIndex=0,AudioCache='disk',WslRamGiB=24,
                 RemoteDiarUrl='http://192.0.2.1:8185')
        cfg,_,_,output,secrets=self.ask_server(old,tokens='KIENZLEDOKU_COMMANDER_TOKEN=local_synthetic\nKIENZLEDOKU_REMOTE_DIAR_TOKEN=remote_synthetic\n')
        for key in old:self.assertEqual(old[key],cfg[key],key)
        self.assertEqual(('hf_synthetic','local_synthetic','','remote_synthetic'),secrets)
        self.assertNotIn('local_synthetic',output);self.assertNotIn('remote_synthetic',output)
        self.assertIn('Vorhandener Commander-Token erkannt',output)

    def test_changed_remote_target_never_inherits_previous_target_token(self):
        cfg,_,_,_,secrets=self.ask_server({'RemoteLlmUrl':'http://192.0.2.1:8185'},
            responses={'Anderer Commander':'http://192.0.2.2:8185'},
            tokens='KIENZLEDOKU_REMOTE_LLM_TOKEN=old_target_secret\n')
        self.assertEqual('http://192.0.2.2:8185',cfg['RemoteLlmUrl'])
        self.assertEqual('',secrets[-1])

    def test_saved_parallel_selection_survives_hardware_change(self):
        cfg,runtime,_,_,_=self.ask_server(dict(Models=['9b-q4','gemma12-q8'],ParallelModel='gemma12-q8'),vram=4096)
        self.assertEqual('gemma12-q8',cfg['ParallelModel'])
        self.assertEqual('@gemma12_q8',runtime.baseline_llm)

    def test_units_child_process_and_model_assets_use_the_chosen_devices(self):
        rows = f'0, {GPU_A}, RTX 2070, 8192\n1, {GPU_B}, RTX 3090, 24576'
        for choice, folder, wsl in [('large-v3','whisper',False),('turbo-int8','whisper-turbo',False),('large-v3','whisper',True)]:
            with self.subTest(whisper=choice,wsl=wsl), tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
                cfg, settings, _, _, _ = self.ask_server(inventory=rows,responses={
                    'GPU-Index für Whisper':'0','GPU-Index für pyannote':'1','GPU-Index für LLM':'1',
                    'Zu installierende Modelle':'gemma4-e4b-qat-q4','Whisper-Modell':choice})
                if wsl:
                    del cfg['NativeBind']
                    install_server.check_assignments(cfg)
                root=Path(directory)
                stack.enter_context(mock.patch.object(install_server,'ROOT',ROOT/'server-windows'))
                stack.enter_context(mock.patch.object(install_server,'STATE',root/'state'))
                stack.enter_context(mock.patch.object(install_server,'CONFIG',root/'config'))
                stack.enter_context(mock.patch.object(install_server,'run'))
                stack.enter_context(mock.patch('service_migration.migrate_legacy_commander',return_value=None))
                original_write=install_server.write
                units={}
                def write(path,value,mode=0o644):
                    if str(path).startswith('/etc/systemd/system/'):
                        units[Path(path).name]=value
                    else:
                        original_write(path,value,mode)
                stack.enter_context(mock.patch.object(install_server,'write',side_effect=write))
                install_server.configure(cfg,dict(vram_mib=24576))
                commander,asr,diar=[units[name] for name in install_server.UNITS]
                for unit,uid in [(commander,GPU_B),(asr,GPU_A),(diar,GPU_B)]:
                    self.assertEqual(['Environment=CUDA_VISIBLE_DEVICES='+uid],
                        [line for line in unit.splitlines() if 'CUDA_VISIBLE_DEVICES=' in line])
                if wsl:
                    self.assertNotIn('WantedBy=multi-user.target',asr)
                    self.assertEqual('127.0.0.1',json.loads((root/'config/installer.json').read_text())['host'])
                self.assertIn('runtime/turbo_asr.py',asr)
                self.assertIn('KIENZLEDOKU_WHISPER_MODEL=/opt/kienzledoku-server/models/'+folder+'\n',asr)
                self.assertIn(folder+'/model.bin',[entry['path'] for entry in install_server.audio_files(cfg)])
                self.assertNotIn('whisper/large-v3.pt',[entry['path'] for entry in install_server.audio_files(cfg)])
                check=SerialSettings(**json.loads((root/'config/installer.json').read_text())).validate()
                self.assertEqual(settings.gpu_uuids,check.gpu_uuids)
                spec=settings.model('basis')
                command=model_command(settings,spec,'basis')
                self.assertEqual('256',command[command.index('--batch-size')+1])
                # Observe the environment at the actual llama-server spawn boundary.
                runtime=SerialRuntime(settings)
                stack.enter_context(mock.patch('serial_server.Path.is_file',return_value=True))
                stack.enter_context(mock.patch('serial_server.socket.create_connection',side_effect=OSError()))
                spawn=stack.enter_context(mock.patch('serial_server.subprocess.Popen',side_effect=OSError()))
                with self.assertRaisesRegex(Exception,'LLM konnte nicht'):
                    runtime.load_llm('basis')
                self.assertEqual(GPU_B,spawn.call_args.kwargs['env']['CUDA_VISIBLE_DEVICES'])

    def test_large_and_turbo_initialize_the_requested_int8_backend(self):
        import importlib.util
        import types
        for dirname,model in [('whisper','whisper-large-v3'),('whisper-turbo','whisper-large-v3-turbo')]:
            model_path='/models/'+dirname
            with mock.patch.dict(os.environ,{'KIENZLEDOKU_WHISPER_MODEL':model_path}):
                spec=importlib.util.spec_from_file_location('test_asr_worker',ROOT/'server-windows/linux/runtime/turbo_asr.py')
                module=importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                loader=mock.Mock()
                with mock.patch.dict(sys.modules,{'faster_whisper':types.SimpleNamespace(WhisperModel=loader)}):
                    module.load({})
                loader.assert_called_once_with(model_path,device='cuda',device_index=0,compute_type='int8_float32',local_files_only=True)
                self.assertEqual(model,module.MODEL_NAME)

    def test_remote_roles_require_no_model_or_gpu_choice(self):
        cfg,_,prompts,_,_=self.ask_server(responses={'Serverdienste':'diar',
            'Anderer Commander für Sprechertrennung':'http://192.0.2.2:8185'})
        self.assertEqual({},cfg['GpuUuids'])
        self.assertFalse(any(p.startswith(('GPU-Index','Whisper-Modell','Zu installierende')) for p in prompts))

    def test_corrupt_existing_config_is_not_silently_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'state.json';path.write_text('invalid')
            with mock.patch.object(linux_cli,'SERVER_STATE',path),self.assertRaisesRegex(ValueError,'nicht durch Standardwerte'):
                linux_cli.previous_server_settings()


if __name__=='__main__':unittest.main()


class ComponentDefaultsTests(unittest.TestCase):
    def test_saved_selection_and_detected_components(self):
        import tempfile
        from pathlib import Path
        from installer import linux_cli
        from unittest import mock
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            with mock.patch.object(linux_cli.client_config,'config_dir',return_value=folder), mock.patch.object(linux_cli,'SERVER_STATE',folder/'server.json'), mock.patch.object(linux_cli.os,'geteuid',return_value=1000):
                self.assertEqual('client',linux_cli.previous_components())
                (folder/'server.json').write_text('{}')
                (folder/'config.toml').write_text('# synthetic')
                self.assertEqual('both',linux_cli.previous_components())
                (folder/'installer.json').write_text('{"components":"server"}')
                self.assertEqual('server',linux_cli.previous_components())
                (folder/'installer.json').write_text('invalid')
                with self.assertRaises(ValueError):linux_cli.previous_components()
