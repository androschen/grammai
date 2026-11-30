"""Unique daily progress, recoverable receipts, streaks and reminder visibility."""
import os,tempfile,unittest,json
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from core.config import AppConfig
from core.events import SubtitleUpdate,EventBus
from core.phrasebook import Phrasebook
from core.practice_progress import progress_snapshot,read_progress
from core.preferences import data_dir,save_config,load_config
from core.practice_topics import PracticeTopics
from core.reminders import PracticeReminders,reminder_status
from test_reminders import Notifier
APP=QApplication.instance() or QApplication([])

class DailyProgressTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,GRAMMAI_DATA_DIR=self.temp.name);self.env.start();self.book=Phrasebook();self.now=datetime(2026,10,30,20,1,tzinfo=timezone(timedelta(hours=7)));self.events=EventBus()
 def tearDown(self):self.env.stop();self.temp.cleanup()
 def card(self,text='Hello'):return self.book.save(SubtitleUpdate('','Meaning',text,source_language='en',target_language='id'),reviewed=True)
 def grade(self,item,now=None,goal=5):self.book.grade(item['id'],False,now=now or self.now,daily_goal=goal)
 def snapshot(self,goal=5,now=None):return progress_snapshot(self.book,goal,now or self.now)
 def test_browsing_does_not_infer_legacy_history_or_write(self):
  card=self.card();card['last_practised_at']=self.now.isoformat();self.book._write([card]);raw=(data_dir()/'phrases.json').read_bytes()
  self.assertEqual(self.snapshot()['count'],0);self.assertFalse((data_dir()/'practice-progress.json').exists());self.assertEqual((data_dir()/'phrases.json').read_bytes(),raw)
 def test_again_remembered_and_repeated_grades_count_unique_cards(self):
  a=self.card();b=self.card('Other');self.grade(a);self.book.grade(a['id'],True,now=self.now);self.grade(b)
  value=self.snapshot();self.assertEqual((value['count'],value['reviews'],value['new']),(2,0,2));self.assertEqual(progress_snapshot(Phrasebook(),5,self.now)['count'],2)
 def test_new_card_keeps_first_type_when_repeated(self):
  a=PracticeTopics(self.book).add_generated('food','Ordering','en','id',[dict(text='Rice please',meaning='Nasi',checked=True)])['saved'][0];self.grade(a);self.grade(a)
  self.assertEqual((self.snapshot()['new'],self.snapshot()['reviews']),(1,0))
 def test_midnight_counts_same_card_again_and_keeps_previous_day(self):
  a=self.card();self.grade(a,now=self.now.replace(hour=23,minute=59),goal=1);tomorrow=self.now+timedelta(days=1);self.grade(a,now=tomorrow.replace(hour=0,minute=0),goal=1)
  self.assertEqual(self.snapshot(1,tomorrow)['count'],1);self.assertEqual(self.snapshot(1,tomorrow)['streak'],2)
 def test_streak_waits_for_goal_and_survives_unfinished_today(self):
  a=self.card();self.grade(a,self.now-timedelta(days=2),1);self.grade(a,self.now-timedelta(days=1),1)
  self.assertEqual(self.snapshot(1)['streak'],2);self.grade(a,goal=1);self.assertEqual(self.snapshot(1)['streak'],3)
  self.assertEqual(self.snapshot(1,self.now+timedelta(days=2))['streak'],0)
 def test_deleted_cards_leave_daily_totals_and_streak(self):
  a=self.card();self.grade(a,goal=1);self.book.delete(a['id']);self.assertEqual(self.snapshot(1)['count'],1);self.assertEqual(self.snapshot(1)['streak'],1)
 def test_pending_receipt_recovers_failed_ledger_write(self):
  a=self.card()
  with patch('core.practice_progress.write_json',side_effect=OSError('full')):self.grade(a)
  self.assertEqual(self.snapshot()['count'],1)
  self.grade(a,now=self.now+timedelta(days=1));state=read_progress();self.assertEqual(len(state['days']),2)
 def test_card_write_failure_never_counts_a_review(self):
  a=self.card()
  with patch.object(self.book,'_write',side_effect=OSError('full')):
   with self.assertRaises(OSError):self.grade(a)
  self.assertEqual(progress_snapshot(Phrasebook(),5,self.now)['count'],0)
 def test_corrupt_progress_is_retained_and_does_not_grade_card(self):
  a=self.card();path=data_dir()/'practice-progress.json';path.write_text('{',encoding='utf8');before=(data_dir()/'phrases.json').read_bytes()
  with self.assertRaises(ValueError):self.grade(a)
  self.assertEqual(path.read_text(),'{');self.assertEqual((data_dir()/'phrases.json').read_bytes(),before)
 def test_daily_goal_config_roundtrip_and_validation(self):
  c=AppConfig(practice_daily_goal=10,practice_reminder_skip_completed=False);save_config(c);loaded=load_config();self.assertEqual(loaded.practice_daily_goal,10);self.assertFalse(loaded.practice_reminder_skip_completed)
 def test_goal_complete_skips_reminder_but_override_sends(self):
  a=self.card();self.grade(a,goal=1);c=AppConfig(practice_daily_goal=1,practice_reminder_enabled=True);notifier=Notifier();reminders=PracticeReminders(c,self.events,self.book,notifier,clock=lambda:self.now)
  reminders.tick();self.assertEqual(notifier.sent,[]);self.assertIn('Daily goal reached',reminder_status(c,self.book,self.now))
  self.card('Another due card');c.practice_reminder_skip_completed=False;reminders.tick();self.assertEqual(len(notifier.sent),1);reminders.close()
 def test_failed_delivery_is_visible_without_minutely_spam(self):
  self.card();c=AppConfig(practice_reminder_enabled=True);notifier=Notifier()
  def fail(count,**kwargs):notifier.sent.append(count);notifier.completed.emit(False,'Blocked');return False
  notifier.send=fail;service=PracticeReminders(c,self.events,self.book,notifier,clock=lambda:self.now);service.tick();service.tick();self.assertEqual(len(notifier.sent),1);self.assertNotIn('last_notification_date',__import__('core.reminders',fromlist=['read_state']).read_state());self.assertIn('Delivery failed',reminder_status(c,self.book,self.now));service.close()
 def test_progress_widget_and_settings_expose_goal_and_dirty_state(self):
  from ui.practice_progress import DailyPracticeProgress
  from ui.settings import SettingsPage
  a=self.card();self.grade(a,now=datetime.now().astimezone(),goal=1)
  c=AppConfig(practice_daily_goal=1);widget=DailyPracticeProgress(c,self.book);self.assertIn('Daily goal complete',widget.title.text());self.assertIn('1 card today',widget.detail.text())
  with patch('ui.settings.list_audio_sources',return_value=[]):page=SettingsPage(c,self.events)
  self.assertFalse(page.save_changes.isEnabled());page.reminders.goal.setValue(5);self.assertTrue(page.save_changes.isEnabled());self.assertEqual(page._draft(validate=False).practice_daily_goal,5);page.dispose();page.close();widget.timer.stop();widget.deleteLater()
 def test_unfinished_goal_is_not_silenced_by_legacy_practice_flag(self):
  from core.preferences import write_json
  self.card();write_json('practice-reminder.json',dict(last_practice_date=self.now.date().isoformat()))
  c=AppConfig(practice_reminder_enabled=True);notice=Notifier();service=PracticeReminders(c,self.events,self.book,notice,clock=lambda:self.now);service.tick();self.assertEqual(len(notice.sent),1);service.close()
