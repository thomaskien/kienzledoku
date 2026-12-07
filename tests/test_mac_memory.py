import json
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from installer import core, mac_memory


class MacMemoryTests(unittest.TestCase):
    def setUp(self):
        self.hw = dict(platform='darwin', arch='arm64', server_supported=True, ram_gib=32, free_gib=100)
        with tempfile.TemporaryDirectory() as tmp, patch.object(core, 'huggingface_token', return_value=''):
            self.cfg = core.defaults(self.hw, Path(tmp))
        self.models = {m['id']: m for m in core.CATALOG}

    def result(self, ram=32, **changes):
        return mac_memory.recommendation(dict(self.cfg, **changes), ram, core.CATALOG)

    def test_selectable_models_match_linux_files_and_have_observations(self):
        from installer.linux_cli import native_catalog
        linux_models = native_catalog(core.ROOT / 'server-windows')
        from kienzledoku_commander.config import MAC_LLAMA_PROFILES
        self.assertEqual(self.models.keys(), linux_models.keys())
        self.assertEqual(self.models.keys(), mac_memory.LLM_RSS.keys() | MAC_LLAMA_PROFILES.keys())
        for mid in linux_models:
            model = self.models[mid]
            with self.subTest(mid=mid):
                mac_files = model.get('files') or [model]
                self.assertEqual([f['sha256'] for f in mac_files], [f['sha256'] for f in linux_models[mid]['files']])
        self.assertEqual(self.models['gemma-e2b-qat-q4']['context'], 8192)

    def test_new_profiles_use_all_pinned_parts_in_order(self):
        identities = {
            'bonsai2-27b-ptq1': (8192, ['53107f530aa52eb00912263ab1ee29bd199261c87cd7b4ad4ca1318c1fe33ee3']),
            'qwen4-35b-iq3-xxs': (32768, ['5dd9d1b30830d9573649aa1d2d2e5a6533e2f6c8eba27bd6e042c6a2adb50ecb',
                                            '419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4']),
            'qwen4-35b-q4-k-m-mtp': (32768, ['e726deb276e49404c7f4c9f9b095755f658504fc7a2debd81c23f50be45f7d76',
                                               '419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4'])
        }
        from kienzledoku_commander.config import load_settings
        for mid, (context, hashes) in identities.items():
            with self.subTest(mid=mid), tempfile.TemporaryDirectory() as tmp:
                model = self.models[mid]
                files = core.model_files(model)
                self.assertEqual([f['sha256'] for f in files], hashes)
                self.assertEqual(model['bytes'], sum(f['bytes'] for f in files))
                self.assertEqual(model['filename'], files[0]['filename'])
                self.assertFalse(model['default'])
                self.assertEqual(model['quality'], 'sehr_gruendlich')
                cfg = dict(self.cfg, quality_models={'sehr_gruendlich': mid}, selected_models=[mid])
                root = Path(tmp)
                with patch.object(core, 'hardware', return_value=dict(self.hw, ram_gib=64)):
                    (root/'commander.toml').write_text(core.commander_toml(cfg, root/'version', root))
                settings = load_settings(root/'commander.toml')
                for quality in ('@'+mid, 'sehr_gruendlich'):
                    spec = settings.model(quality)
                    self.assertEqual((spec.model_id, spec.context, spec.slots), (mid, context, 1))
                    self.assertEqual(Path(spec.path), root/'models'/mid/files[0]['filename'])

    def test_upgrade_drops_retired_selection_and_preserves_other_grades(self):
        retired = 'gemma31-qat-q4'
        with tempfile.TemporaryDirectory() as tmp, patch.object(core, 'huggingface_token', return_value=''):
            support = Path(tmp)
            saved = support / 'installer.json'
            saved.write_text(json.dumps(dict(selected_models=['gemma26-qat-q4', retired],
                                             quality_models={'gruendlich':'gemma26-qat-q4', 'sehr_gruendlich':retired})))
            cfg = core.defaults(self.hw, support)
            self.assertEqual(cfg['selected_models'], ['gemma26-qat-q4'])
            self.assertEqual(cfg['quality_models'], {'gruendlich':'gemma26-qat-q4'})
            self.assertEqual(core.plan(cfg, self.hw)['download_bytes'], self.models['gemma26-qat-q4']['bytes'])
            saved.write_text(json.dumps(dict(selected_models=[retired], quality_models={'sehr_gruendlich':retired})))
            cfg = core.defaults(self.hw, support)
            self.assertEqual(cfg['selected_models'], [])
            self.assertEqual(cfg['quality_models'], {})
            with self.assertRaisesRegex(ValueError, 'Mindestens ein Modell'):
                core.validate(cfg, self.hw)

    def test_measured_gemma_profiles_are_optional_and_reach_the_commander(self):
        choices = {'basis':'gemma4-e4b-qat-q4', 'gruendlich':'gemma26-qat-q4'}
        self.assertTrue(set(choices.values()).isdisjoint(self.cfg['selected_models']))
        self.cfg.update(quality_models=choices, selected_models=list(choices.values()))
        from kienzledoku_commander.config import load_settings
        with tempfile.TemporaryDirectory() as tmp, patch.object(core, 'hardware', return_value=self.hw), patch.object(core, 'huggingface_token', return_value=''):
            root=Path(tmp)
            plan=core.plan(self.cfg,self.hw)
            self.assertEqual(plan['download_bytes'],sum(self.models[m]['bytes'] for m in choices.values()))
            path=root/'commander.toml'
            path.write_text(core.commander_toml(self.cfg,root/'version',root))
            policy=load_settings(path)
            for grade, mid in choices.items():
                with self.subTest(mid=mid):
                    spec=policy.model(grade)
                    self.assertEqual((spec.model_id,spec.context,spec.kv,spec.slots),(mid,32768,'q8_0',1))
                    self.assertEqual(Path(spec.path),root/'models'/mid/self.models[mid]['filename'])
                    self.assertIn(mid,policy.benchmark_models)
        mid = 'gemma26-qat-q4'
        self.assertIn('JSON-Format', self.models[mid]['test_note'])
        result = self.result(quality_models={'gruendlich':mid}, selected_models=[mid])
        self.assertIn('Serieller Betrieb', result['heading'])

    def test_parallel_changes_with_whisper_and_diarization(self):
        self.cfg.update(quality_models={'basis':'qwen4-q4'}, selected_models=['qwen4-q4'],
                        memory_mode='parallel', diarization_mode='resident')
        with patch.object(core, 'huggingface_token', return_value=''):
            self.assertIn('Serieller Betrieb empfohlen', self.result(20)['heading'])
            with self.assertRaisesRegex(ValueError, '20,97 GiB'):
                core.validate(self.cfg, dict(self.hw, ram_gib=20))
            self.cfg['asr_model'] = 'turbo-int8'
            self.assertIn('reicht voraussichtlich', self.result(20)['heading'])
            core.validate(self.cfg, dict(self.hw, ram_gib=20))
            with patch.object(core,'hardware',return_value=dict(self.hw,ram_gib=20)):
                config = tomllib.loads(core.commander_toml(self.cfg,Path('/tmp/version'),Path('/tmp/support')))
            self.assertTrue(config['benchmark_models']['qwen4-q4']['parallel_available'])
        self.assertEqual(mac_memory.requirements(self.cfg, self.models['qwen4-q4']), (17.44,19.93))
        self.cfg['diarization_mode'] = 'serial'
        self.assertEqual(mac_memory.requirements(self.cfg, self.models['qwen4-q4']), (16,16))

    def test_only_active_alternative_counts_and_joint_evidence_is_scoped(self):
        self.cfg.update(quality_models={'basis':'9b-q4'}, selected_models=['9b-q4','27b-q4'], diarization=False)
        result=self.result()
        self.assertIn('reicht voraussichtlich',result['heading'])
        self.assertIn('gemeinsam auf dem M4',result['lines'][-2])
        self.assertIn('nur zur Installation ausgewählt',result['lines'][-1])
        self.assertNotIn('gemeinsam auf dem M4',' '.join(self.result(asr_model='turbo-int8')['lines']))
        self.assertIn('Serieller Betrieb',self.result(quality_models={'sehr_gruendlich':'27b-q4'})['heading'])
        self.assertIn('geringer Reserve',self.result(quality_models={'gruendlich':'gemma12-q8'},selected_models=['gemma12-q8'])['heading'])

    def test_audio_phases_remote_and_client(self):
        self.cfg.update(server_role='asr', diarization_mode='with_asr', asr_model='turbo-int8')
        self.assertIn('16,49 GiB',self.result(16)['lines'][0])
        self.assertIn('seriell empfohlen',self.result(16)['lines'][-1])
        single=self.result(remote_diar_url='http://example.invalid:8185')
        self.assertNotIn('pyannote',' '.join(single['lines']))
        self.assertIn('ein lokaler Dienst',single['heading'])
        self.assertEqual(self.result(mode='client')['lines'],[])
        self.assertIn('Keine lokalen',self.result(server_role='diar',diarization=False)['heading'])
        self.assertIn('RAM des Mac unbekannt', self.result(0)['heading'])

    def test_serial_residency_changes_which_services_overlap(self):
        self.cfg.update(asr_model='large-v3')
        model=self.models['gemma12-q8']
        def sizes(mode):
            return tuple(round(v,2) for v in mac_memory.requirements(dict(self.cfg,diarization_mode=mode),model))
        self.assertEqual(sizes('resident'), (26.83,30.36))
        self.assertEqual(sizes('with_asr'), (24,30.36))
        self.assertEqual(sizes('serial'), (24,24.36))

    def test_invalid_preview_does_not_start_installation(self):
        with self.assertRaises(ValueError):
            self.result(quality_models=[])
