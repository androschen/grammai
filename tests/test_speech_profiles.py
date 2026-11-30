"""Language routing, installed-only editing, persistence and one-model boundaries."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from queue import Empty
from unittest.mock import Mock, patch
import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from core.config import AppConfig
from core.events import EventBus, SubtitleUpdate
from core.preferences import save_config, load_config, write_json
from core.speech_profiles import assigned_id, effective_config, validate_profiles, runtime_key
from core.pipeline import InferenceWorker
APP = QApplication.instance() or QApplication([])


class SpeechProfilesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, GRAMMAI_DATA_DIR=self.temp.name,
                              GRAMMAI_MODELS_DIR=str(Path(self.temp.name)/'models'),
                              HF_HUB_CACHE=str(Path(self.temp.name)/'cache'))
        self.env.start()
    def tearDown(self):
        self.env.stop(); self.temp.cleanup()
    def config(self, **changes):
        return replace(AppConfig(speech_model_id='speech-turbo', source_language='zh',
                       speech_profiles_enabled=True,
                       speech_language_models={'zh':'speech-qwen','th':'speech-large',
                                               'en':'speech-cpu','id':'speech-turbo',
                                               'auto':'speech-turbo'}), **changes)
    def test_source_routes_and_all_auto_modes_stay_on_one_model(self):
        c=self.config()
        for language,model in [('zh','speech-qwen'),('th','speech-large'),('en','speech-cpu'),
                               ('id','speech-turbo'),('auto','speech-turbo'),
                               ('auto_trio','speech-turbo'),('auto_four','speech-turbo')]:
            self.assertEqual(assigned_id(replace(c,source_language=language)),model)
    def test_disabled_and_unset_profiles_preserve_shared_choice(self):
        self.assertEqual(assigned_id(self.config(speech_profiles_enabled=False)),'speech-turbo')
        self.assertEqual(assigned_id(self.config(speech_language_models={})),'speech-turbo')
    def test_runtime_resolution_does_not_mutate_saved_config_or_share_mapping(self):
        c=self.config()
        with patch('core.speech_profiles.configure',side_effect=lambda c,i:replace(c,speech_model_id=i,backend='qwen-asr')):
            runtime,note=effective_config(c,strict=True)
        self.assertEqual(runtime.speech_model_id,'speech-qwen');self.assertFalse(runtime.speech_profiles_enabled)
        self.assertEqual(c.speech_model_id,'speech-turbo');self.assertTrue(c.speech_profiles_enabled)
        runtime.speech_language_models['zh']='speech-cpu'
        self.assertEqual(c.speech_language_models['zh'],'speech-qwen')
        self.assertEqual(runtime.analysis_gguf,c.analysis_gguf);self.assertEqual(note,'')
    def test_missing_profile_uses_shared_model_with_visible_reason_and_no_download(self):
        c=self.config()
        def configure(c,i):
            if i=='speech-qwen':raise ValueError('missing')
            return replace(c,speech_model_id=i)
        with patch('core.speech_profiles.configure',side_effect=configure):
            runtime,note=effective_config(c)
            self.assertEqual(runtime.speech_model_id,'speech-turbo');self.assertIn('unavailable',note)
            with self.assertRaises(ValueError):effective_config(c,strict=True)
    def test_missing_fallback_fails_instead_of_selecting_random_model(self):
        with patch('core.speech_profiles.configure',side_effect=ValueError('missing')):
            with self.assertRaises(ValueError):effective_config(self.config())
    def test_validation_checks_inactive_languages_and_runtime(self):
        with patch('core.speech_profiles.installed',side_effect=lambda i,c:i!='speech-large'):
            with self.assertRaisesRegex(ValueError,'Thai'):validate_profiles(self.config())
    def test_validation_rejects_invalid_ids_and_external_from_managed_shared(self):
        with patch('core.speech_profiles.installed',return_value=True):
            for values in ({'zz':'speech-turbo'}, {'zh':'download-me'}, {'zh':123}, {'zh':'external'}):
                with self.assertRaises(ValueError):validate_profiles(self.config(speech_language_models=values))
    def test_old_preferences_default_off_and_profiles_persist(self):
        write_json('preferences.json',{'speech_model_id':'speech-turbo'})
        c=load_config();self.assertFalse(c.speech_profiles_enabled);self.assertEqual(c.speech_language_models,{})
        save_config(self.config());loaded=load_config()
        self.assertTrue(loaded.speech_profiles_enabled);self.assertEqual(loaded.speech_language_models,self.config().speech_language_models)
    def test_load_sanitizes_malformed_mapping(self):
        write_json('preferences.json',{'speech_language_models':{'zh':'speech-qwen','bad':'x','th':7}})
        self.assertEqual(load_config().speech_language_models,{'zh':'speech-qwen'})
    def test_snapshot_is_immutable_and_runtime_key_changes_only_active_assignment(self):
        c=self.config();state=c.snapshot();key=runtime_key(c)
        c.speech_language_models['th']='speech-cpu'
        self.assertEqual(runtime_key(c),key);self.assertEqual(state,c.snapshot())
        c.speech_language_models['zh']='speech-large';self.assertNotEqual(runtime_key(c),key)
    def test_manager_protects_profile_model_without_loading_it(self):
        from core.model_management import usage
        manager=Mock();manager.path.return_value=None
        self.assertIn('Chinese speech profile',usage('speech-qwen',self.config(),manager))
    def page(self,c=None):
        from ui.settings import SettingsPage
        with patch('ui.settings.list_audio_sources',return_value=[]):
            return SettingsPage(c or AppConfig(),EventBus(),page=3)
    def close_page(self,page):
        page.dispose();page.close();page.deleteLater();QTest.qWait(5)
    def test_installed_only_picker_excludes_missing_runtime_and_keeps_missing_saved_choice(self):
        from ui.speech_models import SpeechModelCombo
        c=self.config()
        with patch('ui.speech_models.installed',side_effect=lambda i,c:i=='speech-turbo'):
            picker=SpeechModelCombo(c,installed_only=True)
            self.assertEqual(picker.findData('speech-qwen'),-1)
            picker.set_model('speech-qwen')
            self.assertIn('Unavailable',picker.currentText())
            self.assertFalse(picker.model().item(picker.currentIndex()).isEnabled())
            picker.close()
    def test_empty_inventory_never_selects_a_downloadable_model(self):
        from ui.speech_models import SpeechModelCombo
        with patch('ui.speech_models.installed',return_value=False):
            picker=SpeechModelCombo(self.config(),installed_only=True)
            self.assertEqual(picker.currentData(),'speech-turbo')
            self.assertIn('Unavailable',picker.currentText())
            self.assertEqual(picker.findData('speech-qwen'),-1);picker.close()
    def test_profile_toggle_edit_revert_and_save_keep_dirty_state_correct(self):
        with patch('ui.speech_models.installed',return_value=True),patch('core.speech_profiles.installed',return_value=True):
            page=self.page()
            try:
                self.assertFalse(page.save_changes.isEnabled())
                page._speech_profiles.enabled.setChecked(True)
                self.assertTrue(page.save_changes.isEnabled())
                page._speech_profiles.enabled.setChecked(False)
                self.assertFalse(page.save_changes.isEnabled())
                page._speech_profiles.enabled.setChecked(True)
                choice=page._speech_profiles.choices['zh']
                choice.setCurrentIndex(choice.findData('speech-qwen'))
                self.assertTrue(page.apply())
                self.assertFalse(page.save_changes.isEnabled())
                self.assertEqual(page._config.speech_language_models['zh'],'speech-qwen')
                self.assertFalse(page._config is page._baseline)
            finally:self.close_page(page)
    def test_component_refresh_and_running_metrics_do_not_dirty_settings(self):
        with patch('ui.speech_models.installed',return_value=True):
            page=self.page()
            try:
                page._models_inventory_changed()
                page._speech_profiles.refresh=Mock()
                page._model_metrics({'kind':'live','backend':'GPU / Vulkan','model':'Whisper large-v3-turbo'})
                self.assertFalse(page.save_changes.isEnabled())
                page._speech_profiles.refresh.assert_not_called()
            finally:self.close_page(page)
    def test_missing_inactive_assignment_cannot_be_saved(self):
        with patch('ui.speech_models.installed',return_value=True):
            page=self.page()
            try:
                page._speech_profiles.enabled.setChecked(True)
                page._speech_profiles.choices['th'].set_model('speech-large')
                with patch('core.speech_profiles.installed',side_effect=lambda i,c:i!='speech-large'):
                    self.assertFalse(page.apply())
                self.assertIn('Thai',page._feedback.text());self.assertFalse(page._config.speech_profiles_enabled)
            finally:self.close_page(page)
    def test_switch_worker_tests_active_language_candidate_but_keeps_saved_global_selection(self):
        from core.speech_switch import SpeechSwitchWorker
        c=self.config();engine=Mock();engine.active_backend='GPU';engine.processing_note=''
        engine._transcribe.return_value=('hello','en')
        with patch('core.speech_profiles.configure',side_effect=lambda c,i:replace(c,speech_model_id=i)):
            worker=SpeechSwitchWorker(engine,c);worker.run()
        self.assertIsNone(worker.error)
        self.assertEqual(engine.configure.call_args.args[0].speech_model_id,'speech-qwen')
        self.assertEqual(worker.config.speech_model_id,'speech-turbo')
    def test_boundary_stop_finishes_current_inference_and_emits_it(self):
        c=AppConfig(speech_detection=False,translation_enabled=False,source_language='en')
        engine=Mock();engine._translator=None;engine.active_backend='CPU';engine.last_timings={}
        class AudioQueue:
            def __init__(self):self.parts=[np.ones(640,dtype=np.float32)*.1]*8+[np.zeros(640,dtype=np.float32)]*15
            def get_nowait(self):raise Empty()
            def get(self,timeout):
                if self.parts:return self.parts.pop(0)
                raise AssertionError('Worker failed to stop at boundary')
        worker=InferenceWorker(c,EventBus(),engine,AudioQueue())
        emitted=[];worker.subtitle.connect(lambda *args:emitted.append(args))
        update=SubtitleUpdate('','hello','hello')
        def process(*args):worker.stop_at_boundary();return update
        engine.process.side_effect=process
        worker.run()
        self.assertTrue(worker.stop_requested);self.assertFalse(worker.isInterruptionRequested())
        self.assertEqual(len(emitted),1);engine.close.assert_called_once()
    def test_no_speech_boundary_stops_without_loading_second_model(self):
        c=AppConfig(speech_detection=False,translation_enabled=False)
        engine=Mock();engine._translator=None
        queue=Mock();queue.get_nowait.side_effect=Empty()
        worker=InferenceWorker(c,EventBus(),engine,queue);worker.stop_at_boundary();worker.run()
        engine.process.assert_not_called();queue.get.assert_not_called()

    def test_language_dropdowns_receive_window_pointer_clicks(self):
        from PySide6.QtCore import Qt
        with patch('ui.speech_models.installed',return_value=True):
            page=self.page()
            try:
                page.resize(850,620);page.show();page._speech_profiles.enabled.setChecked(True);QTest.qWait(20)
                for choice in page._speech_profiles.choices.values():
                    page.tabs.widget(3).ensureWidgetVisible(choice);QTest.qWait(10)
                    point=choice.mapTo(page,choice.rect().center())
                    self.assertIs(page.childAt(point),choice)
                    QTest.mouseClick(page.windowHandle(),Qt.MouseButton.LeftButton,pos=point);QTest.qWait(10)
                    self.assertIsNotNone(APP.activePopupWidget());APP.activePopupWidget().hide()
            finally:self.close_page(page)

    def test_enabling_profiles_seeds_current_shared_draft_once(self):
        with patch('ui.speech_models.installed',return_value=True):
            page=self.page()
            try:
                page._speech_choice.setCurrentIndex(page._speech_choice.findData('speech-qwen'))
                page._speech_profiles.enabled.setChecked(True)
                self.assertTrue(all(choice.currentData()=='speech-qwen' for choice in page._speech_profiles.choices.values()))
                page._speech_profiles.choices['zh'].set_model('speech-large')
                page._speech_profiles.enabled.setChecked(False);page._speech_profiles.enabled.setChecked(True)
                self.assertEqual(page._speech_profiles.choices['zh'].currentData(),'speech-large')
            finally:self.close_page(page)
