"""Restricted auto detection uses one decoder for ordinary trio speech."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from core.config import AppConfig, SOURCE_LANGUAGE_LABELS, TargetLanguage
from core.preferences import load_config, save_config
from ml.whisper_engine import WhisperEngine


class TrioLanguageTests(unittest.TestCase):
    def test_supported_languages_do_not_retry(self):
        engine = WhisperEngine(AppConfig(source_language="auto_trio"))
        engine._model = Mock()
        for code in ("en", "zh", "th"):
            with self.subTest(language=code):
                engine._model.reset_mock()
                engine._model.transcribe.return_value = (
                    iter([SimpleNamespace(text=" sentence ")]), SimpleNamespace(language=code))
                self.assertEqual(engine._transcribe(np.zeros(16000), "transcribe"), ("sentence", code))
                engine._model.transcribe.assert_called_once()
                self.assertIsNone(engine._model.transcribe.call_args.kwargs["language"])

    def test_outside_detection_chooses_best_allowed_before_decoding(self):
        engine = WhisperEngine(AppConfig(source_language="auto_trio"))
        engine._model = Mock()
        discarded = Mock()
        engine._model.transcribe.side_effect = [
            (discarded, SimpleNamespace(language="ja", all_language_probs=[("ja", .6), ("th", .3), ("en", .1)])),
            (iter([SimpleNamespace(text="Thai sentence")]), SimpleNamespace(language="th")),
        ]
        self.assertEqual(engine._transcribe(np.zeros(16000), "transcribe"), ("Thai sentence", "th"))
        self.assertEqual(engine._model.transcribe.call_args.kwargs["language"], "th")
        discarded.assert_not_called()

    def test_fixed_and_general_modes_are_preserved(self):
        for code, hint in (("auto", None), ("en", "en"), ("zh", "zh"), ("th", "th")):
            self.assertEqual(WhisperEngine(AppConfig(source_language=code))._source_hint(), hint)

    def test_fixed_language_is_authoritative_for_cpu_and_server_results(self):
        for backend in ('cpu','vulkan'):
            with self.subTest(backend=backend):
                translator = Mock()
                translator.translate.return_value = 'Hello'
                engine = WhisperEngine(AppConfig(source_language='zh'), translator)
                if backend == 'cpu':
                    engine._model = Mock()
                    engine._model.transcribe.return_value = (
                        iter([SimpleNamespace(text='你好')]),SimpleNamespace(language='en'))
                else:
                    engine._vulkan = Mock()
                    engine._vulkan.transcribe.return_value = ('你好','en')
                result = engine.process(np.zeros(16000),TargetLanguage.ENGLISH)
                self.assertEqual(result.source_language,'zh')
                self.assertEqual(result.translation_status,'translated')
                translator.translate.assert_called_once_with('你好','zh','en')
                if backend == 'cpu':
                    self.assertEqual(engine._model.transcribe.call_args.kwargs['language'],'zh')
                else:
                    self.assertEqual(engine._vulkan.transcribe.call_args.args[1],'zh')

    def test_preference_roundtrip(self):
        self.assertIn("auto_trio", SOURCE_LANGUAGE_LABELS)
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder, patch.dict(os.environ, GRAMMAI_DATA_DIR=folder):
            save_config(AppConfig(source_language="auto_trio"))
            self.assertEqual(load_config().source_language, "auto_trio")
