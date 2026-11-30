"""Personal dictionary persistence, original-context safety and lightweight UI."""
import os,tempfile,unittest,json,zipfile
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from unittest.mock import patch,Mock
from datetime import datetime,timezone,timedelta
import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from core.config import AppConfig
from core.events import EventBus
from core.phrasebook import Phrasebook,DeckReadError
from core.dictionary import Dictionary,MAX_EXAMPLES
from audio.library import AudioLibrary
APP=QApplication.instance() or QApplication([])
P=dict(phrase='gua',sentence='gua beli nasi dulu',language='id',original_text='gua beli nasi dulu',original_language='id',text_role='original',example_translation='I will get rice first')
V=dict(meaning='saya',usage='informal',usage_note='Kata ganti untuk diri sendiri.',uncertainty='')

class DictionaryTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,GRAMMAI_DATA_DIR=self.temp.name);self.env.start()
  self.book=Phrasebook();self.store=Dictionary(self.book);self.path=Path(self.temp.name,'phrases.json')
 def tearDown(self):self.env.stop();self.temp.cleanup()
 def create(self,payload=None,meaning='saya',**kw):
  return self.store.create(payload or P,V,meaning,reviewed=True,**kw)
 def add(self,entry,payload=None,**kw):
  p=payload or dict(P,sentence='gua sudah makan',original_text='gua sudah makan')
  return self.store.add_example(entry['id'],p,V,'saya',reviewed=True,**kw)
 def test_browsing_legacy_groups_without_rewriting_file(self):
  a=self.book.save_vocabulary(P,V,'saya',reviewed=True)
  b=self.book.save_vocabulary(dict(P,sentence='gua pulang',original_text='gua pulang'),V,'saya',reviewed=True)
  raw=self.path.read_bytes();entries=self.store.entries()
  self.assertEqual(len(entries),1);self.assertEqual(set(entries[0]['dictionary_members']),{a['id'],b['id']})
  self.assertEqual(len(entries[0]['dictionary_examples_view']),2);self.assertEqual(raw,self.path.read_bytes())
 def test_different_sense_in_same_sentence_is_preserved(self):
  a=self.create();b=self.create(meaning='aku');self.assertNotEqual(a['id'],b['id'])
  self.assertEqual(len(self.store.matches('GUA','id','id')),2)
  self.assertEqual(self.book.items()[0]['target_text'],'saya')
 def test_add_example_preserves_definition_notes_schedule_and_saved_date(self):
  a=self.create(notes='My own note');self.book.grade(a['id'],True);before=self.book.items()[0]
  self.add(a,notes='A second conversation');after=Phrasebook().items(force=True)[0]
  for key in ('id','target_text','notes','saved_at','due_at','interval_days','last_practised_at'):self.assertEqual(before[key],after[key],key)
  self.assertEqual(after['dictionary_examples'][0]['notes'],'A second conversation')
  self.assertEqual(len(self.store.entries()[0]['dictionary_examples_view']),2)
 def test_duplicate_add_is_idempotent(self):
  a=self.create();self.add(a);raw=self.path.read_bytes();result=self.add(a)
  self.assertEqual(result['dictionary_save_status'],'already_saved');self.assertEqual(raw,self.path.read_bytes())
 def test_duplicate_original_is_not_added(self):
  a=self.create();raw=self.path.read_bytes();self.add(a,P);self.assertEqual(raw,self.path.read_bytes())
 def test_unreviewed_wrong_word_deleted_entry_are_rejected(self):
  a=self.create()
  with self.assertRaises(ValueError):self.store.add_example(a['id'],P,V,'saya')
  with self.assertRaises(ValueError):self.add(a,dict(P,phrase='nasi'))
  self.book.delete(a['id'])
  with self.assertRaises(ValueError):self.add(a)
 def test_example_quota_does_not_evict_old_examples(self):
  a=self.create()
  for n in range(MAX_EXAMPLES):self.add(a,dict(P,sentence=f'gua pergi {n}',original_text=f'gua pergi {n}'))
  raw=self.path.read_bytes()
  with self.assertRaises(ValueError):self.add(a)
  self.assertEqual(raw,self.path.read_bytes())
 def test_failed_write_preserves_nested_cached_data(self):
  a=self.create();self.add(a);raw=self.path.read_bytes()
  with patch('core.phrasebook.MAX_BYTES',1):
   with self.assertRaises(ValueError):self.add(a,dict(P,sentence='gua datang',original_text='gua datang'))
  self.assertEqual(len(self.book.items()[0]['dictionary_examples']),1);self.assertEqual(raw,self.path.read_bytes())
 def test_translation_example_keeps_original_speech(self):
  a=self.create();p=dict(P,sentence='gua mau pergi',original_text='I want to leave',original_language='en',text_role='translation')
  self.add(a,p);example=self.store.entries()[0]['dictionary_examples_view'][-1]
  self.assertEqual(example['role'],'translation');self.assertEqual(example['original_text'],'I want to leave');self.assertEqual(example['original_language'],'en')
 def test_nested_recording_is_reused_backed_up_and_not_cleaned(self):
  from core.storage_data import export_deck,audio_snapshot,cleanup_recordings
  audio=np.sin(np.arange(16000,dtype=np.float32)*.03)*.1;lib=AudioLibrary();clip=lib.save(audio)
  a=self.create();self.add(a,audio=clip);b=self.create(meaning='aku',audio=clip)
  self.assertEqual(lib.stats(self.book.items())['unused_bytes'],0)
  cleanup_recordings(audio_snapshot()['unused_files']);self.assertTrue(lib.available({'audio':clip}))
  result=export_deck(Path(self.temp.name,'backup.zip'));self.assertEqual(result['recordings'],1)
  with zipfile.ZipFile(result['path']) as z:self.assertIn('audio/'+clip['file'],z.namelist())
  self.book.delete(b['id']);self.assertTrue(lib.available({'audio':clip}))
  self.book.delete(a['id']);self.assertFalse(lib.available({'audio':clip}))
 def test_saved_audio_popup_reuses_metadata_without_encoding(self):
  from ui.card_audio import SaveAudioWidget
  lib=AudioLibrary();clip=lib.save(np.zeros(16000,dtype=np.float32));widget=SaveAudioWidget();widget.bind_saved(clip,AppConfig())
  values=[];errors=[]
  with patch.object(AudioLibrary,'save',side_effect=AssertionError('must not re-encode')):widget.commit(values.append,errors.append)
  self.assertEqual(values,[clip]);self.assertEqual(errors,[None]);widget.preview.dispose();widget.deleteLater()
 def test_malformed_examples_fail_closed_and_keep_file(self):
  a=self.create();items=self.book.items();items[0]['dictionary_examples']='invalid';self.book._write(items);raw=self.path.read_bytes()
  with self.assertRaises(ValueError):self.store.entries()
  from core.storage_data import audio_snapshot
  with self.assertRaises(ValueError):audio_snapshot()
  self.assertEqual(raw,self.path.read_bytes())
 def test_dictionary_navigation_search_notes_do_not_run_ai(self):
  from ui.dictionary import DictionaryPage
  self.create();service=Mock();page=DictionaryPage(AppConfig(),self.book,EventBus(),service);page.resize(700,740);page.show();QTest.qWait(10)
  self.assertEqual(page.list.count(),1);page.open_item(page.list.item(0));page.notes.setPlainText('remember this');page.back();page.open_item(page.list.item(0))
  self.assertEqual(page.notes.toPlainText(),'remember this');page.save_notes.click();self.assertEqual(self.book.items()[0]['notes'],'remember this')
  page.back();page.search.setText('unmatched');self.assertEqual(page.list.count(),0);page.search.clear();page.language.setCurrentIndex(page.language.findData('zh'));self.assertEqual(page.list.count(),0)
  service.explain.assert_not_called();page.dispose();page.close();page.deleteLater()
 def test_dictionary_practice_uses_due_member_not_future_member(self):
  from ui.deck import LearningDeckPage
  a=self.create();b=self.create(dict(P,sentence='gua pulang',original_text='gua pulang'));self.book.grade(a['id'],True)
  page=LearningDeckPage(AppConfig(),self.book,events=EventBus());self.assertIs(page.tabs.currentWidget(),page.dictionary)
  page._dictionary_practice(self.store.entries());self.assertEqual(page.queue[0]['id'],b['id']);self.assertIs(page.tabs.currentWidget(),page.practice_page)
  self.assertTrue(page.practice_examples.isHidden());page.reveal_answer();self.assertFalse(page.practice_examples.isHidden())
  page.grade(False);self.assertEqual(self.book.items()[0]['interval_days'],1);page.dispose();page.close();page.deleteLater()
 def test_popup_add_example_closes_and_keeps_same_card(self):
  from ui.phrase_explain import PhraseExplanationDialog
  from core.analysis import AnalysisService
  a=self.create();events=EventBus();service=AnalysisService(events=events);service.explain=Mock(return_value=False)
  dialog=PhraseExplanationDialog(AppConfig(),events,service,dict(P,sentence='gua pulang',original_text='gua pulang'),self.book)
  dialog.token='test';dialog.completed('test',V);self.assertEqual(dialog.destination.currentData(),a['id'])
  dialog.checked.setChecked(True);dialog._save();self.assertTrue(dialog.closed);self.assertEqual(len(self.book.items()),1);self.assertEqual(len(self.store.entries()[0]['dictionary_examples_view']),2)
  service.shutdown();service.timer.stop();dialog.deleteLater()
 def test_unreadable_deck_is_not_treated_as_empty_dictionary(self):
  self.path.write_text('{',encoding='utf8')
  with self.assertRaises(DeckReadError):self.store.entries()
  with self.assertRaises(DeckReadError):self.create()
  self.assertEqual(self.path.read_text(encoding='utf8'),'{')

 def sentence_breakdown(self,text='gua beli nasi dulu',meaning='saya',language='id',target='en'):
  from core.events import SubtitleUpdate
  item=self.book.save(SubtitleUpdate('','I buy rice',text,source_language=language,target_language=target),notes='Sentence note',reviewed=True)
  words=[dict(text=text.split()[0],meaning=meaning,pronunciation='',reason='An informal first-person pronoun.')]
  items=self.book.items();items[-1]['learning_explanation']=dict(source=text,sentence_meaning='I buy rice first.',why='Conversation context.',words=words,language='en');self.book._write(items)
  return item
 def test_saved_sentence_breakdown_populates_dictionary_without_writing(self):
  card=self.sentence_breakdown();raw=self.path.read_bytes();entries=self.store.entries()
  self.assertEqual(len(entries),1);e=entries[0];self.assertEqual(e['native_text'],'gua');self.assertEqual(e['target_text'],'saya')
  self.assertTrue(e['_dictionary_derived']);self.assertEqual(e['notes'],'');self.assertEqual(e['usage_note'],'An informal first-person pronoun.')
  self.assertEqual(e['dictionary_examples_view'][0]['sentence'],P['sentence']);self.assertEqual(e['dictionary_members'],[])
  self.assertEqual(raw,self.path.read_bytes());self.assertEqual(len(self.book.items()),1)
 def test_repeated_breakdown_word_collects_examples_and_different_senses_stay_separate(self):
  self.sentence_breakdown();self.sentence_breakdown('gua pulang');self.sentence_breakdown('gua tidur',meaning='me')
  entries=self.store.entries();self.assertEqual(len(entries),2);self.assertEqual(len(entries[0]['dictionary_examples_view']),2)
 def test_explicit_word_owns_notes_and_schedule_when_breakdown_also_exists(self):
  self.sentence_breakdown(target='id');a=self.create(notes='word note');self.book.grade(a['id'],True)
  # Match the breakdown explanation language to the saved vocabulary meaning language.
  items=self.book.items();items[0]['learning_explanation']['language']='id';self.book._write(items)
  e=self.store.entries()[0];self.assertEqual(len(self.store.entries()),1);self.assertEqual(e['id'],a['id']);self.assertEqual(e['notes'],'word note');self.assertFalse(e.get('_dictionary_derived',False))
  self.assertEqual(len(self.book.due()),1)
 def test_keep_breakdown_word_adds_one_card_without_changing_sentence(self):
  card=self.sentence_breakdown();before=self.book.items()[0];e=self.store.entries()[0];kept=self.store.keep(e)
  self.assertEqual(self.book.items()[0],before);self.assertEqual(len(self.book.items()),2);self.assertEqual(kept['example_sentence'],P['sentence'])
  self.assertEqual(kept['native_text'],'gua');self.assertEqual(self.store.keep(kept)['id'],kept['id']);self.assertEqual(self.store.keep(e)['id'],kept['id'])
  entries=self.store.entries();self.assertEqual(len(entries),1);self.assertEqual(entries[0]['id'],kept['id'])
 def test_translation_card_breakdown_uses_original_speech_and_language(self):
  items=[dict(id='translated',native_text='I eat rice',target_text='Saya makan nasi',source_language='en',target_language='id',example_sentence='I eat rice',example_role='translation',original_speech='我吃饭',original_language='zh',learning_explanation=dict(source='我吃饭',sentence_meaning='Saya makan nasi',language='id',words=[dict(text='吃',pronunciation='chī',meaning='makan',reason='Tindakan makan.')]))]
  self.book._write(items);e=self.store.entries()[0]
  self.assertEqual(e['source_language'],'zh');self.assertEqual(e['native_phonetics'],'chī');self.assertEqual(e['dictionary_examples_view'][0]['sentence'],'我吃饭');self.assertEqual(e['dictionary_examples_view'][0]['role'],'original')
 def test_stale_or_invalid_breakdown_words_are_not_used(self):
  self.sentence_breakdown();items=self.book.items();items[0]['learning_explanation']['source']='not in original';self.book._write(items);self.assertEqual(self.store.entries(),[])
  items[0]['learning_explanation']['source']=P['sentence'];items[0]['learning_explanation']['words']=[dict(text='invented',meaning='wrong'),dict(text='gua',meaning=''),None];self.book._write(items);self.assertEqual(self.store.entries(),[])
 def test_derived_word_details_do_not_edit_parent_and_keep_enables_own_notes(self):
  from ui.dictionary import DictionaryPage
  self.sentence_breakdown();service=Mock();page=DictionaryPage(AppConfig(),self.book,EventBus(),service)
  page.show_entry(page.store.entries()[0]);self.assertFalse(page.keep.isHidden());self.assertTrue(page.notes.isReadOnly());self.assertFalse(page.edit.isEnabled());self.assertFalse(page.practice.isEnabled())
  page._keep();self.assertTrue(page.keep.isHidden());self.assertFalse(page.notes.isReadOnly());page.notes.setPlainText('Word note');page._save_notes()
  self.assertEqual(self.book.items()[0]['notes'],'Sentence note');self.assertEqual(self.book.items()[1]['notes'],'Word note');service.explain.assert_not_called();page.dispose();page.deleteLater()

 def test_breakdown_audio_is_shared_and_survives_parent_deletion_after_keep(self):
  card=self.sentence_breakdown();lib=AudioLibrary();clip=lib.save(np.zeros(16000,dtype=np.float32))
  items=self.book.items();items[0]['audio']=clip;self.book._write(items)
  e=self.store.entries()[0];self.assertEqual(e['dictionary_examples_view'][0]['audio'],clip)
  kept=self.store.keep(e);self.book.delete(card['id']);self.assertTrue(lib.available(kept));self.assertEqual(lib.stats()['clips'],1)
  self.book.delete(kept['id']);self.assertEqual(lib.stats()['clips'],0)
