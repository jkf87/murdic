import builtins
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from dictate import models, model
from dictate.backend import Pipeline


class ModelsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def test_registry_pins_and_legacy_path(self):
        self.assertEqual([m.id for m in models.MODELS], ['small', 'cohere2', 'cohere2_ko', 't1_03'])
        for m in models.MODELS[:3]:
            self.assertRegex(m.revision, r'^[a-f0-9]{40}$')
        self.assertEqual(model.model_dir(self.directory).name, 'mlx-community--whisper-small-mlx')
        self.assertEqual(models.MODELS[0].revision, model.REVISION)

    def test_public_cohere_available_without_folder(self):
        self.assertEqual([m.id for m in models.available(self.directory)],
                         ['small', 'cohere2', 'cohere2_ko'])

    def test_local_whisper_folder_only(self):
        (self.directory / 'models' / 'local--t1_03_small').mkdir(parents=True)
        ids = [m.id for m in models.available(self.directory)]
        self.assertIn('t1_03', ids)
        self.assertIn('cohere2_ko', ids)

    def test_model_folder_names(self):
        expected = {
            'small': 'mlx-community--whisper-small-mlx',
            'cohere2': 'mlx-community--cohere-transcribe-2.0-8bit',
            't1_03': 'local--t1_03_small',
            'cohere2_ko': 'JUNGU--murdic-cohere-transcribe-2.0-ko-terms-8bit',
        }
        for m in models.MODELS:
            with self.subTest(model_id=m.id):
                self.assertEqual(models.path_for(self.directory, m).name, expected[m.id])

    def test_save_public_cohere_without_folder(self):
        models.save(self.directory, 'cohere2_ko')
        chosen = models.selected(self.directory)
        self.assertEqual(chosen.id, 'cohere2_ko')
        self.assertEqual(chosen.engine, 'cohere')

    def test_default_unknown_and_bad_settings(self):
        self.assertEqual(models.selected(self.directory).id, 'small')
        for content in ['{}', '{"model_id":"bogus"}', '[]', 'null', '{broken']:
            (self.directory / 'settings.json').write_text(content)
            self.assertEqual(models.selected(self.directory).id, 'small')

    def test_save_preserves_other_settings(self):
        (self.directory / 'settings.json').write_text('{"other":42}')
        models.save(self.directory, 'cohere2')
        self.assertEqual(models.selected(self.directory).id, 'cohere2')
        self.assertEqual(json.loads((self.directory / 'settings.json').read_text())['other'], 42)
        with self.assertRaises(ValueError):
            models.save(self.directory, 'unknown')
        self.assertEqual(models.selected(self.directory).id, 'cohere2')

    def test_local_visibility_no_download_even_refetch(self):
        self.assertNotIn('t1_03', [m.id for m in models.available(self.directory)])
        local = models.path_for(self.directory, models.MODELS[3])
        local.mkdir(parents=True)
        sentinel = local / 'weights.npz'
        sentinel.write_text('private')
        self.assertIn('t1_03', [m.id for m in models.available(self.directory)])
        with patch.object(model, 'snapshot_download', side_effect=AssertionError('network')):
            self.assertEqual(model.resolve(self.directory, refetch=True, model=models.MODELS[3]), str(local))
        self.assertEqual(sentinel.read_text(), 'private')
        models.save(self.directory, 't1_03')
        sentinel.unlink()
        local.rmdir()
        self.assertEqual(models.selected(self.directory).id, 'small')

    def test_whisper_never_imports_mlx_audio(self):
        original = builtins.__import__
        def guarded(name, *args, **kwargs):
            if name.startswith('mlx_audio'):
                raise AssertionError('eager import')
            return original(name, *args, **kwargs)
        with patch('dictate.backend.resolve_model', return_value='/fake'), patch('dictate.backend.WhisperSTT') as whisper, patch('builtins.__import__', side_effect=guarded):
            p = Pipeline(self.directory)
        whisper.assert_called_once_with('/fake')
        self.assertEqual(p.model.id, 'small')

    def test_cohere_branch_korean_and_skipped_prompt(self):
        stt = Mock()
        stt.generate.return_value = SimpleNamespace(text='회의 자료')
        (self.directory / 'hints.txt').mkdir()  # reading this would fail; Cohere must skip it
        with patch.dict('sys.modules', {'mlx_audio': Mock(), 'mlx_audio.stt': SimpleNamespace(load=Mock(return_value=stt))}), patch('dictate.backend.resolve_model', return_value='/fake'), patch('dictate.backend.WhisperSTT', side_effect=AssertionError('wrong engine')):
            p = Pipeline(self.directory, model_id='cohere2')
        with patch('dictate.backend.read_wav', return_value=__import__('numpy').zeros(16000)), patch('dictate.backend.VoiceActivityDetector') as vad:
            vad.return_value.has_speech.return_value = True
            result = p.run(Path('fake.wav'))
        self.assertIn('회의', result['text'])
        self.assertEqual(stt.generate.call_args.kwargs, dict(language='ko', transcript_mode='clean', word_timestamps=False))
        stt.transcribe.assert_not_called()

    def test_failed_selection_keeps_settings(self):
        models.save(self.directory, 'small')
        with patch('dictate.backend.resolve_model', side_effect=model.ModelError('offline')):
            with self.assertRaises(model.ModelError):
                Pipeline(self.directory, model_id='cohere2')
        self.assertEqual(models.selected(self.directory).id, 'small')

    def test_cohere_download_is_pinned_and_progresses(self):
        for m in models.MODELS[1:3]:
            with self.subTest(model_id=m.id):
                self.check_cohere_download(m)

    def check_cohere_download(self, m):
        progress = []
        with patch.object(model, 'HfApi') as api, patch.object(model, 'snapshot_download') as download:
            api.return_value.model_info.return_value = SimpleNamespace(siblings=[SimpleNamespace(rfilename='model.safetensors', size=10)])
            model.download(models.path_for(self.directory, m), progress.append, m)
        self.assertEqual(download.call_args.kwargs['revision'], m.revision)
        self.assertIn('*.json', download.call_args.kwargs['allow_patterns'])
        self.assertEqual(progress[-1], 1)

    def test_whisper_transcription_keeps_prompt(self):
        (self.directory / 'hints.txt').write_text('Codex\nCohere\n')
        with patch('dictate.backend.resolve_model', return_value='/fake'), patch('dictate.backend.WhisperSTT') as whisper:
            whisper.return_value.transcribe.return_value = SimpleNamespace(text='회의 자료', language='ko', inference_ms=1)
            pipeline = Pipeline(self.directory)
        with patch('dictate.backend.read_wav', return_value=__import__('numpy').zeros(16000)), patch('dictate.backend.VoiceActivityDetector') as vad:
            vad.return_value.has_speech.return_value = True
            pipeline.run(Path('fake.wav'))
        self.assertEqual(whisper.return_value.transcribe.call_args.kwargs, dict(language='ko', domain_hints='Codex, Cohere'))

    def test_cohere_cache_uses_revision(self):
        for m in models.MODELS[1:3]:
            with self.subTest(model_id=m.id):
                self.check_cohere_cache(m)

    def check_cohere_cache(self, m):
        cached = self.directory / 'cached'
        cached.mkdir(exist_ok=True)
        for name in ['config.json', 'model.safetensors', 'tokenizer.json']:
            (cached / name).write_text('fake')
        with patch.object(model, 'snapshot_download', return_value=str(cached)) as download:
            self.assertEqual(model.resolve(self.directory, model=m), str(cached))
        download.assert_called_once_with(m.repo, local_files_only=True, revision=m.revision)
