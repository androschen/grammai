"""No-capture, offline diagnostics for a freshly frozen application."""
import json
from pathlib import Path


def smoke_check(report,verify_models=False):
    results={}
    try:
        import numpy as np
        import ctranslate2,soundcard,sentencepiece,tokenizers,av,psutil
        from transformers import AutoTokenizer
        from faster_whisper import WhisperModel
        from audio.segmentation import StreamingSpeechDetector
        from ml.phonetics import phonetics_auto
        from core.events import EventBus,SubtitleUpdate
        from core.config import AppConfig
        from audio.replay import ReplayStore
        from ui.learning import StudyDialog
        from ui.overlay import SubtitleOverlay
        from core.local_assets import managed_paths
        from core.speech_assets import installed_paths
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import Qt
        results['imports']='ok'
        from core.downloads import ATTEMPTS,TIMEOUT
        assert ATTEMPTS==5 and TIMEOUT==30
        results['download_recovery']='ok'
        results['chinese_pronunciation']=bool(phonetics_auto('\u4f60\u597d'))
        results['thai_pronunciation']=bool(phonetics_auto('\u0e2a\u0e27\u0e31\u0e2a\u0e14\u0e35'))
        results['vad_silence']=StreamingSpeechDetector()(np.zeros(640,dtype=np.float32))<.5
        from audio.pronunciation import PronunciationService
        from ui.pronunciation import ListenWidget
        from PySide6.QtTextToSpeech import QTextToSpeech
        events=EventBus()
        speech=PronunciationService(events);events.pronunciation_service=speech
        results['windows_speech']={'engines':QTextToSpeech.availableEngines(),'voices':speech.inventory()}
        import sys
        if sys.platform=='win32':
            assert any(x in results['windows_speech']['engines'] for x in ('winrt','sapi')), 'Native Windows speech plugins missing'
        listen=ListenWidget(events);listen.bind('Hello','en')
        assert listen.play.isEnabled()==bool(speech.voice('en'))
        listen.bind('你好','zh',locked=True);assert not listen.play.isEnabled()
        listen.dispose();listen.deleteLater();results['listen_ui']='ok'

        dialog=StudyDialog(SubtitleUpdate('','Hello','Hello',source_language='en'),AppConfig(),events,ReplayStore(),None)
        dialog.show();QApplication.processEvents()
        assert dialog.model_info.toolTip() and dialog.review_status_label.isHidden()
        results['sentence_model_info']='ok'
        results['details']='ok';dialog.reject();dialog.deleteLater()
        overlay=SubtitleOverlay(events,AppConfig());overlay.close();results['overlay']='ok'
        from ui.translation_compare import TranslationComparisonDialog
        comparison=TranslationComparisonDialog(AppConfig(),events)
        comparison.reject();comparison.deleteLater();results['comparison_ui']='ok'
        from core.components import catalog
        from ui.settings import SettingsDialog
        settings=SettingsDialog(AppConfig(),events)
        assert settings._translation_mode.count()==2
        assert settings._refinement_destination.count()==2
        results['separate_refinement_settings']='ok'
        settings.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen,True)
        settings.tabs.setCurrentIndex(3);settings.resize(1000,850);settings.show();QApplication.processEvents()
        for control in (settings._processing,settings._speech_choice,settings._translation_mode,settings._refinement,settings._refinement_destination,settings._learning_choice,settings.manage_components,settings.test_setup,settings.setup_assistant):
            assert settings._models_normal.isAncestorOf(control), 'Models control has the wrong parent'
            assert control.isVisible(), 'Models control is hidden'
            settings.tabs.widget(3).ensureWidgetVisible(control);QApplication.processEvents()
            point=control.mapTo(settings,control.rect().center())
            assert settings.childAt(point) is control, 'Another widget blocks Models input'
        assert settings._speech_choice.findData('speech-qwen')>=0 and settings._speech_choice.findData('speech-large')>=0
        assert not settings._speech_choice.itemIcon(settings._speech_choice.findData('speech-qwen')).isNull()
        results['speech_model_switcher']='ok'
        settings._show_components(True);QApplication.processEvents()
        assert not settings._processing.isVisible() and settings.component_manager.isVisible()
        assert len(settings.component_manager.cards)==len(catalog())
        manager=settings.component_manager
        assert settings.manage_components.text()=='Manage models'
        assert len(manager.delete_buttons)==len(catalog())
        assert set(manager.group_totals)=={'Transcription','Translation','Translation & learning','Supporting runtimes'}
        assert all('Available' not in row[2].text() for row in manager.cards.values())
        assert hasattr(settings,'translation_download')
        results['role_model_management']='ok'
        settings._show_components(False);QApplication.processEvents()
        assert settings._processing.isVisible()
        results['models_input_routing']='ok'
        settings.reject();settings.deleteLater();results['translation_settings']='ok'
        from ui.settings import SettingsPage
        from PySide6.QtWidgets import QWidget,QVBoxLayout
        from PySide6.QtTest import QTest
        host=QWidget();host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen,True)
        settings_page=SettingsPage(AppConfig(),events,host,page=2)
        QVBoxLayout(host).addWidget(settings_page);host.resize(1100,850);host.show();QApplication.processEvents()
        assert not settings_page.save_changes.isEnabled(), 'Save starts enabled without edits'
        original=settings_page._source.currentIndex()
        settings_page._source.setCurrentIndex((original+1)%settings_page._source.count())
        assert settings_page.save_changes.isEnabled(), 'Save did not enable after a setting changed'
        settings_page._source.setCurrentIndex(original)
        assert not settings_page.save_changes.isEnabled(), 'Reverted settings still enable Save'
        results['settings_dirty_state']='ok'
        profiles=settings_page._speech_profiles
        assert not profiles.enabled.isChecked()
        profiles.enabled.setChecked(True)
        assert settings_page.save_changes.isEnabled()
        assert set(profiles.choices)=={'zh','th','en','id','auto'}
        for choice in profiles.choices.values():
            assert choice.installed_only
            assert all('Available to download' not in choice.itemText(i) for i in range(choice.count()))
        profiles.enabled.setChecked(False)
        assert not settings_page.save_changes.isEnabled()
        from core.speech_profiles import assigned_id
        from dataclasses import replace
        routing=replace(AppConfig(),speech_profiles_enabled=True,
            speech_language_models={'zh':'speech-qwen','auto':'speech-turbo'})
        assert assigned_id(replace(routing,source_language='zh'))=='speech-qwen'
        assert all(assigned_id(replace(routing,source_language=language))=='speech-turbo'
                   for language in ('auto','auto_trio','auto_four'))
        results['speech_language_profiles']='ok'
        from ui.controls import WheelSafeComboBox
        from PySide6.QtGui import QWheelEvent
        from PySide6.QtCore import QPoint,QPointF
        combo=settings_page._processing
        assert isinstance(combo,WheelSafeComboBox)
        original_index=combo.currentIndex()
        point=combo.rect().center()
        wheel=QWheelEvent(QPointF(point),QPointF(combo.mapToGlobal(point)),QPoint(),QPoint(0,-120),
            Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.NoScrollPhase,False)
        QApplication.sendEvent(combo,wheel)
        assert combo.currentIndex()==original_index
        assert not settings_page.save_changes.isEnabled()
        assert all(isinstance(choice,WheelSafeComboBox) for choice in profiles.choices.values())
        results['dropdown_wheel_guard']='ok'
        assert hasattr(settings_page.storage,'gauge') and hasattr(settings_page.storage,'backup')
        assert hasattr(settings_page.storage,'manage_models') and settings_page.storage.advanced.isHidden()
        results['storage_redesign']='ok'
        bar=settings_page.tabs.tabBar()
        for index in (0,1,2,3,4,5,2):
            point=bar.mapTo(host,bar.tabRect(index).center())
            assert host.childAt(point) is bar, 'A widget covers Settings navigation'
            QTest.mouseClick(host.windowHandle(),Qt.MouseButton.LeftButton,pos=point);QApplication.processEvents()
            assert settings_page.tabs.currentIndex()==index, 'Settings navigation ignored pointer input'
        settings_page.dispose();host.close();host.deleteLater();results['settings_navigation']='ok'

        from core.components import catalog
        assert {'speech-cpu','speech-turbo','speech-large','speech-qwen','qwen-asr-runtime','qwen','ai-cpu','ai-vulkan','translation-fast'}<=set(catalog())
        results['component_catalog']='ok'
        from ui.model_setup import SetupDialog,active_jobs
        from PySide6.QtTest import QTest
        setup=SetupDialog(AppConfig());setup.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen,True)
        for _ in range(1500):
            if not active_jobs() and setup._detect_done:break
            QTest.qWait(10)
        assert not active_jobs(),'Setup hardware check did not finish'
        assert setup._detect_done,'Setup hardware result was not delivered'
        assert not setup.finish.isEnabled() and setup.pages.count()==3
        assert setup.continue_button.text()=='Download & test' and not setup._advanced.isVisible()
        assert len(setup.download_rows)==3 and len(setup.ready_rows)==3
        results['friendly_setup']='ok'
        setup.reject();setup.deleteLater();results['setup_wizard']='ok'
        # A clean, frozen app must not inherit a developer's model paths or
        # consider a copied setup flag proof that this PC is ready.
        import tempfile,os
        original_env={key:os.environ.get(key) for key in ('GRAMMAI_DATA_DIR','GRAMMAI_MODELS_DIR')}
        try:
            with tempfile.TemporaryDirectory(prefix='grammai-fresh-pc-') as fresh:
                os.environ['GRAMMAI_DATA_DIR']=fresh;os.environ['GRAMMAI_MODELS_DIR']=str(Path(fresh)/'models')
                from core.readiness import setup_required
                from core.preferences import load_config
                assert setup_required(load_config()), 'Empty PC bypassed first-run setup'
                assert setup_required(AppConfig(setup_completed=True,speech_model_id='speech-qwen')), 'Missing models bypassed setup recovery'
                fresh_page=SettingsPage(AppConfig(),EventBus())
                assert not fresh_page.learning_download.isHidden(), 'Fresh PC has no learning AI download action'
                assert fresh_page._processing.findData('gpu')>=0
                fresh_page.dispose();fresh_page.close();fresh_page.deleteLater()
                results['fresh_pc_setup']='ok';results['learning_model_download']='ok'
                # Backups and cleanup touch only synthetic files in this isolated profile.
                from core.storage_data import export_deck,audio_snapshot,cleanup_recordings
                from core.preferences import write_json
                import hashlib,zipfile
                audio_folder=Path(fresh)/'audio';audio_folder.mkdir(exist_ok=True)
                linked=hashlib.sha256(b'linked smoke recording').hexdigest()+'.ogg'
                orphan=hashlib.sha256(b'orphan smoke recording').hexdigest()+'.ogg'
                (audio_folder/linked).write_bytes(b'linked smoke recording');(audio_folder/orphan).write_bytes(b'orphan smoke recording')
                write_json('phrases.json',[{'id':'storage-smoke','native_text':'你好','target_text':'Hello','notes':'Synthetic backup fixture','audio':{'file':linked}}])
                backup_path=Path(fresh)/'learning.zip';backup_result=export_deck(backup_path)
                assert backup_result['cards']==1 and backup_result['recordings']==1
                with zipfile.ZipFile(backup_path) as archive:
                    assert set(archive.namelist())=={'phrases.json','manifest.json','audio/'+linked}
                cleanup_result=cleanup_recordings(audio_snapshot()['unused_files'])
                assert cleanup_result['removed_files']==1 and (audio_folder/linked).is_file() and not (audio_folder/orphan).exists()
                results['storage_backup_cleanup']='ok'
        finally:
            for key,value in original_env.items():
                if value is None:os.environ.pop(key,None)
                else:os.environ[key]=value


        from ui.deck import LearningDeckDialog
        from core.phrasebook import Phrasebook
        from core.preferences import data_dir
        deck_path=data_dir()/'phrases.json'
        results['deck_storage']={'path':str(deck_path),'exists':deck_path.is_file()}
        try:
            raw=json.loads(deck_path.read_text(encoding='utf-8-sig')) if deck_path.is_file() else []
            results['deck_storage']['raw_count']=len(raw) if isinstance(raw,list) else -1
            results['deck_storage']['reader_count']=len(Phrasebook().items())
        except Exception as exc:
            results['deck_storage']['error']=type(exc).__name__
        deck=LearningDeckDialog(AppConfig(),Phrasebook())
        if 'error' not in results['deck_storage']:
            results['deck_storage']['displayed_count']=deck.list.count()
            assert deck.list.count()==results['deck_storage']['reader_count']==results['deck_storage']['raw_count']
        assert deck.mode.count()==2
        assert deck.editor.edit_fields.isHidden() and deck.editor.checked.isHidden()
        assert deck.editor.save.text()=='Save notes'
        results['reading_card_ui']='ok'
        from core.card_time import saved_time
        assert saved_time('2026-10-24T07:32:00+00:00')[0]!='Date unavailable'
        if deck.items:
            assert deck.editor.saved_at.text().startswith('Saved ')
            doc=deck.list.itemDelegate().document(deck.list.model().index(0,0),300,deck.palette())
            assert saved_time(deck.items[0].get('saved_at'))[0] in doc.toPlainText()
        results['card_saved_time_ui']='ok'
        from PySide6.QtCore import Qt
        assert deck.editor.windowModality()==Qt.WindowModality.WindowModal
        from core.learning_cards import practice_prompt
        assert practice_prompt({'card_type':'vocabulary','native_text':'gua','example_sentence':'gua beli nasi dulu'},'recall')[0]=='____ beli nasi dulu'
        from ui.card_explanation import CardExplanationWidget
        explanation=CardExplanationWidget()
        explanation.set_data({'sentence_meaning':'Saya makan dulu.','why':'Urutan tindakan.',
            'words':[{'text':'gua','pronunciation':'','meaning':'saya','reason':'Kata ganti.'}]},None)
        assert explanation.reading_layout.count()==3
        explanation.dispose();explanation.deleteLater()
        assert deck.practice_explanation.value is None
        results['saved_explanation_ui']='ok'
        results['contextual_vocabulary_ui']='ok'
        assert deck.tabs.currentWidget() is deck.dictionary
        from core.dictionary import Dictionary
        dictionary_entries=Dictionary(Phrasebook()).entries()
        assert deck.dictionary.list.count()==len(dictionary_entries)
        if dictionary_entries:
            deck.dictionary.show_entry(dictionary_entries[0])
            assert deck.dictionary.word.text()==dictionary_entries[0]['native_text']
            assert len(deck.dictionary.audio)==len(dictionary_entries[0]['dictionary_examples_view'])
            deck.dictionary.back()
        results['dictionary_entries']=len(dictionary_entries)
        results['personal_dictionary']='ok'
        results['dictionary_breakdown_words']='ok'
        from core.windows_notifications import toast_xml
        import xml.etree.ElementTree as ET
        assert ET.fromstring(toast_xml(5)).attrib['launch']=='grammai://practice'
        from ui.reminders import ReminderSettings
        reminder=ReminderSettings(AppConfig(),events)
        assert not reminder.enabled.isChecked() and not reminder.startup.isChecked()
        reminder.enabled.setChecked(True);assert reminder.time.isEnabled() and reminder.test.isEnabled()
        reminder.dispose();reminder.deleteLater()
        results['daily_practice_reminders']='ok'
        from core.practice_topics import PracticeTopics,TOPICS
        from ml.sentence_generation import generation_input,schema
        assert AppConfig().practice_new_per_day==3 and AppConfig().practice_reviews_per_session==7
        assert set(deck.topic_decks.buttons)=={'all',*TOPICS} and deck.practice_stack.indexOf(deck.sentence_batch)>=0
        assert generation_input(dict(deck='food',topic='Ordering',language='zh',target='id'))['language']=='zh'
        assert schema('zh')['properties']['sentences']['minItems']==5
        with tempfile.TemporaryDirectory(prefix='grammai-practice-check-') as practice_dir:
            from unittest.mock import patch
            with patch.dict(os.environ,GRAMMAI_DATA_DIR=practice_dir):
                practice_book=Phrasebook();topics=PracticeTopics(practice_book)
                draft=dict(text='Can you help me?',meaning='Bisa bantu saya?',checked=True)
                card=topics.add_generated('work','Help','en','id',[draft])['saved'][0]
                assert card['practice_new'] and not practice_book.due() and 'audio' not in card
                assert len(topics.session())==1
                practice_book.grade(card['id'],True,new_limit=3)
                assert not practice_book.items()[0]['practice_new'] and not topics.session()
                assert topics.add_generated('work','Help','en','id',[draft])['skipped']==1
                from core.practice_progress import progress_snapshot
                value=progress_snapshot(practice_book,1);assert value['count']==1 and value['new']==1 and value['complete']
                practice_book.grade(card['id'],False,daily_goal=1);assert progress_snapshot(practice_book,1)['count']==1
                from ui.practice_progress import DailyPracticeProgress
                daily=DailyPracticeProgress(AppConfig(practice_daily_goal=1),practice_book);assert 'Daily goal complete' in daily.title.text();daily.timer.stop();daily.deleteLater()
                assert not AppConfig().practice_reminder_skip_completed is False
                from ml.card_categories import categorize
                saved=practice_book.save(SubtitleUpdate('','Food','Rice please',source_language='en',target_language='id'),reviewed=True)
                assert topics.options(new_limit=0)[0]==[]
                assert saved['id'] in {x['id'] for x in topics.session(extra=True)}
                practice_book.grade(saved['id'],True,new_limit=0,extra=True)
                topics.apply_categories({saved['id']:'food'})
                assert practice_book.items()[-1]['practice_deck']=='food'
                results['extended_topic_practice']='ok'
                results['daily_practice_progress']='ok';results['goal_reminders']='ok'
                from ui.practice_studio import PracticeStudio
                from core.speaking_path import load_progress
                studio=PracticeStudio(practice_book,events,config=AppConfig())
                studio.start_path();assert studio.stage=='lesson'
                studio.advance();studio.transcript.setText('可以再说一遍吗？');studio.rate_path(True)
                assert studio.stage=='recall' and studio.answer.isHidden()
                studio.transcript.setText('请再说一遍。');studio.rate_path(False)
                assert studio.stage=='path_summary' and load_progress()['repeat']['status']=='independent'
                studio.deleteLater();results['communication_path']='ok'
                from core.daily_session import daily_session
                from ui.deck import LearningDeckPage
                config = AppConfig()
                for number in ('一','二','三'):
                    item = practice_book.save(SubtitleUpdate('', 'Nomor', f'号码是{number}。',source_language='zh',target_language='id'), reviewed=True)
                    practice_book.grade(item['id'], True, extra=True)
                daily_session(practice_book,config,start=True)
                page = LearningDeckPage(config,practice_book,events=events)
                try:
                    page._open_studio()
                    studio = page.practice_studio
                    assert studio.primary.text()=='Continue conversation'
                    studio.primary.click()
                    if studio.stage=='lesson':
                        studio.primary.click()
                    studio.transcript.setText('请再说一遍。')
                    studio.finish_conversation.click()
                    assert studio.title.text()=='Daily goal complete'
                    assert 'Conversation 1/1 · Saved' in page.daily_status.text()
                    assert daily_session(Phrasebook(),config)['complete']
                finally:
                    page.dispose()
                    page.deleteLater()
                results['daily_conversation_saved']='ok'
        results['topic_deck_practice']='ok';results['local_sentence_batches']='ok'

        results['dictionary_suggested_words']=sum(bool(e.get('_dictionary_derived')) for e in dictionary_entries)

        deck.reject();deck.deleteLater();results['learning_deck_ui']='ok'
        from ui.deck import LearningDeckPage
        from PySide6.QtWidgets import QWidget,QVBoxLayout
        host=QWidget();host.resize(940,700);host_box=QVBoxLayout(host)
        page=LearningDeckPage(AppConfig(),Phrasebook(),host);host_box.addWidget(page)
        assert not page.isWindow() and not page.editor.isWindow()
        assert page.editor.window() is host
        assert page.list.count()==results['deck_storage'].get('reader_count',page.list.count())
        results['single_window_deck']='ok';page.dispose()
        from ui.settings import SettingsPage
        from ui.performance import ResourcesPage
        preferences=SettingsPage(AppConfig(),events,host);assert not preferences.isWindow();preferences.activate();preferences.suspend();preferences.dispose();preferences.deleteLater()
        resources=ResourcesPage(events,host);assert not resources.isWindow();resources.deleteLater()
        results['unified_workspace']='ok';host.deleteLater()
        from ui.phrase_explain import PhraseExplanationDialog
        from core.analysis import AnalysisService
        phrase_service=AnalysisService(events=events,config=AppConfig())
        phrase=PhraseExplanationDialog(AppConfig(),events,phrase_service,
            {'phrase':'gua','sentence':'gua beli nasi dulu','language':'id','original_text':'gua beli nasi dulu','original_language':'id'},Phrasebook())
        # Do not process the queued automatic explanation during a UI-only smoke.
        phrase.reject();phrase.deleteLater();phrase_service.shutdown()
        from ui.save_card import SaveCardFields
        assert isinstance(phrase.form,SaveCardFields)
        results['compact_save_ui']='ok'
        results['phrase_explanation_ui']='ok'
        import tempfile,os
        from audio.library import AudioLibrary
        original_data_dir=os.environ.get('GRAMMAI_DATA_DIR')
        with tempfile.TemporaryDirectory() as audio_test_dir:
            try:
                os.environ['GRAMMAI_DATA_DIR']=audio_test_dir
                library=AudioLibrary();audio=np.sin(np.arange(16000,dtype=np.float32)*.03)*.1
                recording=library.save(audio)
                decoded=library.load(recording['file'])
                assert len(decoded)==len(audio) and np.mean((decoded-audio)**2)<.01
                book=Phrasebook();item=book.save(SubtitleUpdate('','Hello','Hello'),audio=recording)
                assert Phrasebook().items()[0]['audio']['file']==recording['file']
                from ui.card_audio import AudioTransport
                transport=AudioTransport(events);transport.bind(item,locked=True);assert not transport.play.isEnabled()
                transport.bind(item);assert transport.play.isEnabled();transport.dispose();transport.deleteLater()
                results['saved_audio_roundtrip']='ok'
                from ui.learning import StudyDialog
                reply_study=StudyDialog(SubtitleUpdate('','Sudah makan?','你吃饭了吗？',source_language='zh',target_language='id'),AppConfig(),events,ReplayStore(),book)
                widget=reply_study.reply_suggestions;widget.token='packaged-reply'
                widget.completed('packaged-reply',dict(status='ready',reason='',replies=[dict(text='还没，你呢？',meaning='Belum, kamu?',label='Kalau belum makan'),dict(text='吃了，谢谢。',meaning='Sudah makan, terima kasih.',label='Kalau sudah makan')]))
                assert widget.rows.count()==2
                widget.save_reply(widget.value['replies'][0]);popup=widget.popup
                assert popup.form.audio.isHidden() and not popup.save.isEnabled()
                popup.checked.setChecked(True);popup.commit()
                generated=next(x for x in book.items() if x.get('card_type')=='reply')
                assert generated['reply_question']=='你吃饭了吗？' and 'audio' not in generated
                assert not popup.isVisible();reply_study.reject();reply_study.deleteLater()
                results['reply_suggestions_ui']='ok'
            finally:
                if original_data_dir is None:os.environ.pop('GRAMMAI_DATA_DIR',None)
                else:os.environ['GRAMMAI_DATA_DIR']=original_data_dir
        results['existing_speech_model']=installed_paths()[1].is_file()
        results['existing_context_model']=managed_paths()[1].is_file()
        if verify_models:
            import os
            os.environ['HF_HUB_OFFLINE']='1'
            from ml.whisper_engine import WhisperEngine
            from ml.translator import NllbTranslator,_looks_like_ct2
            from ml.local_analysis import LocalAnalysisRuntime
            from core.config import TargetLanguage
            from dataclasses import replace
            exe,model=installed_paths()
            config=replace(AppConfig(),backend='vulkan',vulkan_executable=str(exe),vulkan_model=str(model))
            engine=WhisperEngine(config)
            translator=NllbTranslator(config)
            runtime=LocalAnalysisRuntime()
            try:
                engine.ensure_loaded()
                engine._transcribe(np.zeros(16000,dtype=np.float32),'transcribe')
                results['gpu_speech']=engine.active_backend
                if not _looks_like_ct2(Path.home()/'.grammai/models/nllb-200-distilled-600M-int8'):
                    raise RuntimeError('Offline verification requires existing NLLB weights')
                results['translation']=translator.translate('Hello','en','id')
                runtime.ensure_loaded(config,lambda message:None,lambda:False)
                results['gpu_context']=runtime.status
                from core.translation_compare import compare_translations
                results['translation_comparison']=compare_translations(config,
                    {'text':'gua beli nasi dulu','source':'id','target':'en'},runtime)['results']
                if any('error' in record for record in results['translation_comparison']):
                    raise RuntimeError('Packaged translator comparison failed')
                from ml.live_translator import LiveTranslator
                from core.analysis import AnalysisWorker
                live=LiveTranslator(replace(config,translation_mode='context'),translator,runtime,events)
                live.ensure_loaded()
                results['context_translation']=live.translate('gua beli nasi dulu','id','en')
                live.remember('We are buying lunch.','en')
                results['context_translation_with_dialogue']=live.translate('gua beli nasi dulu','id','en')
                reviewed=[]
                worker=AnalysisWorker(config,{'text':'gua beli nasi dulu','source':'id','target':'en',
                    'context':[]},runtime,'refine')
                worker.result.connect(reviewed.append);worker.run()
                if not reviewed or 'error' in reviewed[0]:
                    raise RuntimeError('Packaged automatic review failed')
                results['review_translation']=reviewed[0]['translation']
                from ml.phrase_explanation import explain
                results['phrase_explanation']=explain(config,
                    {'phrase':'gua','sentence':'gua beli nasi dulu','language':'id',
                     'original_text':'gua beli nasi dulu','original_language':'id'},runtime)
                if results['phrase_explanation']['meaning'].strip().casefold()=='gua':
                    raise RuntimeError('Packaged explanation repeated the phrase without defining it')
                live.close()
            finally:
                engine.close();translator.close();runtime.close()
        results['ok']=all(results[key] for key in ('chinese_pronunciation','thai_pronunciation','vad_silence'))
    except Exception:
        import traceback
        results['ok']=False;results['error']=traceback.format_exc()
    if report:
        Path(report).write_text(json.dumps(results,indent=2),encoding='utf8')
    return 0 if results.get('ok') else 1
