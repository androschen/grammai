"""Topic decks, bounded new introduction, generation validation and preserved reviews."""
import os,tempfile,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from copy import deepcopy
from datetime import datetime,timezone,timedelta
from unittest.mock import patch,Mock
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from core.events import EventBus,SubtitleUpdate
from core.config import AppConfig
from core.phrasebook import Phrasebook,DeckReadError
from core.practice_topics import PracticeTopics,deck_key
from ml.sentence_generation import generation_input,validate_batch,generate
APP=QApplication.instance() or QApplication([])


def draft(text='Can you help me',meaning='Bisa bantu saya'):
 return dict(text=text,meaning=meaning,checked=True,notes='',explanation=dict(source=text,sentence_meaning=meaning,why='Permintaan bantuan yang sopan.',words=[dict(text=w,pronunciation='',meaning='arti '+w,reason='Bagian dari permintaan.') for w in text.split()]))


def output():
 texts=['Can you help me','Could you explain this','Please show me how','I have a question','Can we check together']
 return dict(sentences=[dict(text=t,meaning='Bantu saya '+str(i),why='Permintaan bantuan.',words=draft(t)['explanation']['words']) for i,t in enumerate(texts)])


class TopicPracticeTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,GRAMMAI_DATA_DIR=self.temp.name);self.env.start();self.book=Phrasebook();self.topics=PracticeTopics(self.book);self.now=datetime.now().astimezone()
 def tearDown(self):QTest.qWait(5);self.env.stop();self.temp.cleanup()
 def add(self,text='Can you help me',deck='work'):
  return self.topics.add_generated(deck,'Asking for help','en','id',[draft(text)])['saved'][0]
 def old(self,text='Original'):
  return self.book.save(SubtitleUpdate('','Meaning',text,source_language='en',target_language='id'),notes='My note',reviewed=True)
 def test_existing_cards_are_personal_and_browsing_does_not_migrate(self):
  item=self.old();path=Path(self.temp.name,'phrases.json');raw=path.read_bytes();fresh,reviews=self.topics.options('personal');self.assertEqual(fresh[0]['id'],item['id']);self.assertEqual(reviews,[]);self.assertEqual(raw,path.read_bytes())
 def test_assignment_preserves_notes_audio_and_schedule(self):
  a=self.old();self.book.grade(a['id'],True,now=self.now);before=self.book.items()[0];updated=self.topics.assign(a['id'],'food','Ordering')
  for key in ('native_text','target_text','saved_at','due_at','notes','interval_days'):self.assertEqual(updated[key],before[key])
  self.assertEqual(deck_key(updated),'food');self.assertEqual(self.topics.options('personal')[1],[])
 def test_batch_saves_checked_ai_provenance_and_no_audio(self):
  a=self.add();self.assertEqual(a['card_type'],'practice_sentence');self.assertEqual(a['generated_by'],'local_ai');self.assertTrue(a['practice_new']);self.assertNotIn('audio',a);self.assertEqual(a['learning_explanation']['source'],a['native_text']);self.assertEqual(self.book.due(),[])
 def test_duplicates_skip_without_overwriting_existing_cards(self):
  a=self.old('Can you help me');before=self.book.items()[0];result=self.topics.add_generated('work','Help','en','id',[draft('Can you help me!')]);self.assertEqual(result['skipped'],1);self.assertEqual(result['saved'],[]);self.assertEqual(self.book.items()[0],before)
 def test_batch_is_atomic_on_invalid_selected_draft_or_quota(self):
  self.old();raw=Path(self.temp.name,'phrases.json').read_bytes();bad=draft('Please help');bad['checked']=False
  with self.assertRaises(ValueError):self.topics.add_generated('work','Help','en','id',[draft(),bad])
  self.assertEqual(raw,Path(self.temp.name,'phrases.json').read_bytes())
  with patch('core.phrasebook.MAX_BYTES',1):
   with self.assertRaises(ValueError):self.add()
  self.assertEqual(len(self.book.items()),1)
 def test_missing_or_invalid_explanation_is_not_silently_stored(self):
  d=draft();d['explanation']['words'][0]['text']='invented'
  with self.assertRaises(ValueError):self.topics.add_generated('work','Help','en','id',[d])
  self.assertEqual(self.book.items(),[])
 def test_new_budget_is_shared_across_decks_languages_and_restart(self):
  for i in range(5):self.add('Please help with task '+str(i),deck='work' if i<3 else 'food')
  queue=self.topics.session(new_limit=3);self.assertEqual(len(queue),3)
  for item in queue:self.book.grade(item['id'],True,now=self.now,new_limit=3)
  restarted=PracticeTopics(Phrasebook());self.assertEqual(restarted.options('food',new_limit=3,now=self.now)[0],[])
  self.assertEqual(len(restarted.options(new_limit=3,now=self.now+timedelta(days=1))[0]),2)
 def test_grading_stale_new_queue_cannot_exceed_daily_limit(self):
  a=self.add('Please help first');b=self.add('Please help second');self.book.grade(a['id'],False,now=self.now,new_limit=1)
  with self.assertRaises(ValueError):self.book.grade(b['id'],True,now=self.now,new_limit=1)
  self.assertTrue(self.book.items()[1]['practice_new'])
 def test_new_state_changes_only_on_successful_grade(self):
  a=self.add();self.topics.session();self.assertTrue(self.book.items()[0]['practice_new']);self.book.grade(a['id'],False,now=self.now)
  item=self.book.items()[0];self.assertFalse(item['practice_new']);self.assertIn('introduced_at',item);self.assertEqual(datetime.fromisoformat(item['due_at']),self.now+timedelta(minutes=10))
 def test_overdue_reviews_prioritized_and_queue_has_no_duplicates(self):
  recent=self.old('Recent');overdue=self.old('Overdue');self.book.grade(overdue['id'],True,now=self.now-timedelta(days=5));self.add()
  queue=self.topics.session(review_limit=1,now=self.now);self.assertEqual(queue[0]['practice_new'],True);self.assertEqual(queue[1]['id'],overdue['id']);self.assertEqual(len({x['id'] for x in queue}),len(queue))
 def test_limits_and_language_filter_apply(self):
  self.add();self.old();self.assertEqual(len(self.topics.session(new_limit=0,review_limit=1)),0);self.assertEqual(self.topics.session(language='zh'),[])
 def test_normal_conversation_save_does_not_overwrite_ai_sentence(self):
  a=self.add();self.old(a['native_text']);self.assertEqual(len(self.book.items()),2);self.assertEqual(self.book.items()[0]['card_type'],'practice_sentence')
 def test_ai_practice_context_not_presented_as_original_conversation(self):
  from ml.card_explanation import card_payload
  from core.dictionary import Dictionary
  a=self.add();self.assertTrue(card_payload(a)['generated_reply']);entries=Dictionary(self.book).entries();self.assertTrue(entries[0]['_dictionary_generated']);self.assertEqual(entries[0]['dictionary_examples_view'][0]['role'],'generated')
 def test_generated_batch_validation_and_exact_word_coverage(self):
  p=generation_input(dict(deck='work',topic='Help',language='en',target='id'))
  self.assertEqual(len(validate_batch(output(),p)['sentences']),5)
  value=output();value['sentences'][0]['words']=value['sentences'][0]['words'][1:]
  with self.assertRaises(ValueError):validate_batch(value,p)
 def test_generation_rejects_repeats_wrong_language_and_missing_sentences(self):
  p=generation_input(dict(deck='work',topic='Help',language='en',target='id',exclude=['Can you help me']))
  with self.assertRaises(ValueError):validate_batch(output(),p)
  p['exclude']=[]
  with self.assertRaises(ValueError):validate_batch(dict(sentences=output()['sentences'][:4]),p)
  p['language']='zh'
  with self.assertRaises(ValueError):validate_batch(output(),p)
 def test_generation_uses_one_local_request_and_never_persists_drafts(self):
  runtime=Mock();runtime.complete_json.return_value=output();p=dict(deck='work',topic='Help',language='en',target='id')
  result=generate(AppConfig(),p,runtime);self.assertEqual(len(result['sentences']),5);runtime.ensure_loaded.assert_called_once();runtime.complete_json.assert_called_once();self.assertEqual(self.book.items(),[])
 def test_service_respects_existing_model_lease(self):
  from core.analysis import AnalysisService
  events=EventBus();service=AnalysisService(events=events);events.setProperty('local_translation_owned',True)
  self.assertFalse(service.prepare_sentences('test',AppConfig(),dict(deck='work',topic='Help',language='en',target='id')));self.assertIsNone(service.worker);service.shutdown()
 def test_practice_ui_preserves_reveal_flow_and_skip_does_not_introduce(self):
  from ui.deck import LearningDeckPage
  a=self.add();self.old();page=LearningDeckPage(AppConfig(),self.book,events=EventBus());page._topic_start('work','en')
  self.assertIs(page.practice_stack.currentWidget(),page.practice_session);self.assertEqual(page.queue[0]['id'],a['id']);page.reveal_answer();page.skip_card();self.assertTrue(self.book.items()[0]['practice_new'])
  page._practice_decks();self.assertIs(page.practice_stack.currentWidget(),page.topic_decks);page.dispose();page.deleteLater()
 def test_today_owns_daily_progress_and_review_can_resume(self):
  from ui.deck import LearningDeckPage
  self.add();self.old()
  page=LearningDeckPage(AppConfig(),self.book,events=EventBus())
  try:
   page.tabs.setCurrentWidget(page.practice_page)
   page.practice_modes['Today'].click()
   self.assertFalse(page.daily_progress.isHidden())
   page.practice_modes['Speak'].click()
   self.assertTrue(page.daily_progress.isHidden())
   page.practice_modes['Review cards'].click()
   self.assertTrue(page.daily_progress.isHidden())
   self.assertFalse(page.topic_decks.start.isHidden())
   page.topic_decks.start.click()
   self.assertIs(page.practice_stack.currentWidget(),page.practice_session)
   page.skip_card()
   self.assertEqual(page.index,1)
   page.practice_modes['Review cards'].click()
   self.assertEqual(page.topic_decks.start.text(),'Continue review')
   page.topic_decks.select('work')
   self.assertEqual(page.topic_decks.start.text(),'Start practice')
   page.topic_decks.select('all')
   page.topic_decks.start.click()
   self.assertIs(page.practice_stack.currentWidget(),page.practice_session)
   self.assertEqual(page.index,1)
   self.assertTrue(page.daily_progress.isHidden())
   page.practice_modes['Today'].click()
   self.assertFalse(page.daily_progress.isHidden())
  finally:
   page.dispose();page.deleteLater()
 def test_batch_configuration_change_invalidates_old_drafts_without_inference(self):
  from ui.sentence_batch import SentenceBatch
  from core.analysis import AnalysisService
  events=EventBus();service=AnalysisService(events=events);service.prepare_sentences=Mock(return_value=True)
  page=SentenceBatch(AppConfig(),self.book,events,service);page.open_deck('work','en');service.prepare_sentences.assert_not_called();page.request();token=page.token;page.completed(token,validate_batch(output(),page.request_payload));page.rows[0]['check'].setChecked(True);self.assertTrue(page.add.isEnabled())
  page.topic.setText('Different context');page.rows[0]['check'].setChecked(True);self.assertFalse(page.add.isEnabled());page.commit();self.assertEqual(self.book.items(),[]);page.dispose();service.shutdown();page.deleteLater()
 def test_edited_draft_discards_obsolete_breakdown_and_save_is_atomic(self):
  from ui.sentence_batch import SentenceBatch
  from core.analysis import AnalysisService
  events=EventBus();service=AnalysisService(events=events);service.prepare_sentences=Mock(return_value=True);page=SentenceBatch(AppConfig(),self.book,events,service);page.open_deck('work','en');page.request();page.completed(page.token,validate_batch(output(),page.request_payload))
  row=page.rows[0];row['check'].setChecked(True);row['text'].setText('Please help me');self.assertFalse(row['check'].isChecked());row['check'].setChecked(True);page.commit();item=self.book.items()[0];self.assertNotIn('learning_explanation',item);self.assertEqual(item['native_text'],'Please help me');page.dispose();service.shutdown();page.deleteLater()

 def test_generated_words_kept_from_dictionary_preserve_ai_provenance(self):
  from core.dictionary import Dictionary
  from ml.card_explanation import card_payload
  self.add();dictionary=Dictionary(self.book);entry=dictionary.entries()[0];kept=dictionary.keep(entry)
  self.assertEqual(kept['practice_deck'],'work');self.assertEqual(kept['example_role'],'generated');self.assertEqual(kept['generated_by'],'local_ai');self.assertNotIn('audio',kept);self.assertTrue(card_payload(kept)['generated_reply'])
 def test_breakdown_repair_is_bounded_and_preserves_source(self):
  p=dict(deck='work',topic='Help',language='en',target='id');bad=output();bad['sentences'][0]['words']=bad['sentences'][0]['words'][1:]
  runtime=Mock()
  def complete(body,schema,cancelled,**kwargs):
   if 'sentences' in schema['properties']:return deepcopy(bad)
   return {key:{unit:dict(meaning='arti',reason='Sesuai konteks.') for unit in fields['properties']} for key,fields in schema['properties'].items()}
  runtime.complete_json.side_effect=complete;result=generate(AppConfig(),p,runtime)
  self.assertEqual(len(result['sentences']),5);self.assertEqual(runtime.complete_json.call_count,2);self.assertEqual(result['sentences'][0]['text'],bad['sentences'][0]['text'])

 def test_topic_rows_keep_labels_visible_in_native_sized_layout(self):
  from ui.practice_topics import PracticeDecks
  from PySide6.QtWidgets import QLabel
  page=PracticeDecks(AppConfig(),self.book);page.resize(600,760);page.show();QTest.qWait(20)
  for button in page.buttons.values():
   self.assertGreaterEqual(button.height(),76)
   for label in button.findChildren(QLabel):self.assertTrue(button.rect().contains(label.mapTo(button,label.rect().bottomRight())))
  self.assertEqual(page.findChildren(QLabel)[0].text(),'Your topic decks');page.close();page.deleteLater()
 def test_generated_pronunciation_comes_from_local_phonetics(self):
  p=dict(deck='food',topic='Ordering',language='zh',target='id',exclude=[])
  rows=[]
  for text in ('我要米饭','我要面条','可以打包','不要辣椒','多少钱'):
   rows.append(dict(text=text,meaning='Saya mau makanan',why='Permintaan.',words=[dict(text=text,pronunciation='invented pronunciation',meaning='arti',reason='Konteks.')]))
  with patch('ml.phonetics.phonetics_auto',return_value='local pronunciation'):
   value=validate_batch(dict(sentences=rows),p)
  self.assertTrue(all(x['explanation']['words'][0]['pronunciation']=='local pronunciation' for x in value['sentences']))

 def test_saved_cards_practice_includes_new_cards_with_current_limits(self):
  from ui.deck import LearningDeckPage
  self.add();page=LearningDeckPage(AppConfig(),self.book,events=EventBus())
  self.assertIsNone(page.start)
  page.practice_selected_language();self.assertEqual(len(page.queue),1);self.assertTrue(page.queue[0]['practice_new']);page.dispose();page.deleteLater()
