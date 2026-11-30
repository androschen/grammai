"""Daily notification policy, explicit settings and safe Practice activation."""
import os,tempfile,unittest,json
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch,Mock
from PySide6.QtCore import QObject,Signal,QTime
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from core.config import AppConfig
from core.events import EventBus,SubtitleUpdate
from core.phrasebook import Phrasebook
from core.preferences import data_dir,load_config,save_config,write_json
from core.reminders import PracticeReminders,read_state
APP=QApplication.instance() or QApplication([])

class Notifier(QObject):
 completed=Signal(bool,str)
 def __init__(self):super().__init__();self.process=None;self.sent=[]
 def send(self,count,test=False,remaining=None):self.sent.append((count,test));self.completed.emit(True,'Sent');return True
 def close(self):pass

class ReminderTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,GRAMMAI_DATA_DIR=self.temp.name);self.env.start()
  self.c=AppConfig(practice_reminder_enabled=True);self.events=EventBus();self.book=Phrasebook();self.now=datetime(2026,10,30,20,1,tzinfo=timezone(timedelta(hours=7)))
  self.notice=Notifier();self.service=PracticeReminders(self.c,self.events,self.book,self.notice,clock=lambda:self.now)
  self.card=self.book.save(SubtitleUpdate('','Meaning','Original',source_language='en',target_language='id'),reviewed=True)
 def tearDown(self):self.service.close();self.env.stop();self.temp.cleanup()
 def test_one_daily_reminder_survives_restart(self):
  raw=(data_dir()/'phrases.json').read_bytes();self.service.tick();self.service.tick();self.assertEqual(self.notice.sent,[(1,False)])
  restarted=PracticeReminders(self.c,self.events,self.book,self.notice,clock=lambda:self.now);restarted.tick();restarted.close();self.assertEqual(self.notice.sent,[(1,False)]);self.assertEqual(raw,(data_dir()/'phrases.json').read_bytes())
 def test_off_before_time_and_missed_days_do_not_notify(self):
  for enabled,now in ((False,self.now),(True,self.now.replace(hour=19)),(True,self.now.replace(hour=22))):
   self.c.practice_reminder_enabled=enabled;self.now=now;self.service.tick()
  self.assertEqual(self.notice.sent,[])
 def test_due_count_and_next_day_are_current(self):
  self.service.tick();self.now+=timedelta(days=1);self.service.tick();self.assertEqual(len(self.notice.sent),2)
 def test_no_due_cards_do_not_notify(self):
  self.book.grade(self.card['id'],True,now=self.now);self.service.tick();self.assertEqual(self.notice.sent,[])
 def test_one_review_does_not_suppress_reminder_with_unfinished_goal(self):
  self.book.save(SubtitleUpdate('','Other','Other'),reviewed=True);self.book.grade(self.card['id'],False,now=self.now-timedelta(hours=1))
  self.service.tick();self.assertEqual(self.notice.sent,[(2,False)])
 def test_practice_is_retained_even_after_card_is_deleted(self):
  self.events.practice_recorded.emit();self.book.delete(self.card['id']);self.book.save(SubtitleUpdate('','Other','Other'),reviewed=True)
  self.service.tick();self.assertEqual(self.notice.sent,[(1,False)]);self.assertEqual(read_state()['last_practice_date'],'2026-10-30')
 def test_local_date_handles_utc_practice_timestamp(self):
  self.book.grade(self.card['id'],False,now=datetime(2026,10,30,0,0,tzinfo=timezone.utc));self.service.tick();self.assertEqual(self.notice.sent,[(1,False)])
 def test_test_notification_does_not_consume_daily_reminder(self):
  messages=[];self.events.reminder_feedback.connect(lambda ok,message:messages.append(ok));self.events.reminder_test_requested.emit()
  self.assertEqual(read_state(),{});self.service.tick();self.assertEqual(self.notice.sent,[(5,True),(1,False)]);self.assertEqual(messages,[True,True])
 def test_corrupt_state_or_unreadable_deck_never_overwrites_data(self):
  path=data_dir()/'practice-reminder.json';path.write_text('{',encoding='utf8');self.service.tick();self.assertEqual(path.read_text(),'{');self.assertEqual(self.notice.sent,[])
  path.unlink();(data_dir()/'phrases.json').write_text('{',encoding='utf8');self.service.tick();self.assertEqual(self.notice.sent,[])
 def test_blocked_notification_does_not_retry_each_minute(self):
  self.notice.send=Mock(return_value=False);self.service.tick();self.service.tick();self.notice.send.assert_called_once()
 def test_no_notification_when_state_cannot_be_persisted(self):
  with patch('core.reminders.write_json',side_effect=OSError('full')):self.service.tick()
  self.assertEqual(self.notice.sent,[])
 def test_preferences_roundtrip_and_invalid_time(self):
  self.c.start_with_windows=True;self.c.practice_reminder_time='09:15';save_config(self.c);c=load_config();self.assertTrue(c.practice_reminder_enabled);self.assertTrue(c.start_with_windows);self.assertEqual(c.practice_reminder_time,'09:15')
  write_json('preferences.json',{'practice_reminder_time':'29:70','practice_reminder_enabled':'yes','start_with_windows':1});c=load_config();self.assertEqual(c.practice_reminder_time,'20:00');self.assertFalse(c.practice_reminder_enabled);self.assertFalse(c.start_with_windows)
 def test_startup_is_opt_in_and_registration_errors_are_reported(self):
  with patch('core.windows_notifications.set_startup') as startup:
   self.service.update();startup.assert_not_called();self.c.start_with_windows=True;self.service.update();startup.assert_called_once_with(True)
   self.c.start_with_windows=False;self.service.update();self.assertEqual(startup.call_args.args,(False,))
  messages=[];self.events.reminder_feedback.connect(lambda ok,message:messages.append(ok));self.c.start_with_windows=True
  with patch('core.windows_notifications.set_startup',side_effect=OSError('denied')):self.service.update()
  self.assertEqual(messages,[False])
 def test_toast_has_native_protocol_body_button_and_bounded_expiry(self):
  import xml.etree.ElementTree as E
  from core.windows_notifications import toast_xml,powershell_script
  xml=E.fromstring(toast_xml(43));self.assertEqual(xml.attrib['activationType'],'protocol');self.assertEqual(xml.attrib['launch'],'grammai://practice')
  action=xml.find('./actions/action');self.assertEqual(action.attrib['arguments'],'grammai://practice');self.assertEqual(action.attrib['content'],'Practice 5 cards')
  self.assertIn('CreateToastNotifier',powershell_script(43));self.assertIn('AddHours(2)',powershell_script(43));self.assertIn('BLOCKED:',powershell_script(43))
 def test_settings_learning_page_has_dirty_time_and_discard_flow(self):
  from ui.settings import SettingsPage
  with patch('ui.settings.list_audio_sources',return_value=[]):page=SettingsPage(AppConfig(),self.events)
  self.assertEqual(page.tabs.tabText(6),'Learning');self.assertFalse(page.save_changes.isEnabled());page.reminders.enabled.setChecked(True);self.assertTrue(page.save_changes.isEnabled())
  draft=page._draft(validate=False);self.assertTrue(draft.practice_reminder_enabled);self.assertFalse(page._config.practice_reminder_enabled)
  page.reminders.time.setTime(QTime(9,10));self.assertEqual(page._draft(validate=False).practice_reminder_time,'09:10');page.reminders.load(AppConfig());self.assertFalse(page.save_changes.isEnabled())
  page.dispose();page.close();page.deleteLater()
 def test_click_opens_five_card_practice_without_changing_live_capture(self):
  from ui.panel import ControlPanel
  for n in range(8):self.book.save(SubtitleUpdate('','Meaning '+str(n),'Original '+str(n)),reviewed=True)
  toggles=[];self.events.subtitles_toggled.connect(toggles.append)
  with patch('ui.panel.list_audio_sources',return_value=[]):panel=ControlPanel(self.c,self.events)
  panel.open_practice();deck=panel._deck_page;self.assertEqual(len(deck.queue),3);self.assertIs(deck.tabs.currentWidget(),deck.practice_page);self.assertEqual(toggles,[])
  deck.index=2;panel.open_practice();self.assertEqual(deck.index,2)
  panel.mark_quitting();panel.close();panel.deleteLater();QTest.qWait(5)
 def test_instance_routes_practice_to_existing_window(self):
  from core.desktop import SingleInstance
  from PySide6.QtNetwork import QLocalSocket
  instance=SingleInstance();self.assertTrue(instance.acquire());seen=[];instance.on_activate(lambda:seen.append('activate'),lambda:seen.append('practice'))
  socket=QLocalSocket();socket.connectToServer(instance.name);self.assertTrue(socket.waitForConnected(500));socket.write(b'practice');socket.flush();QTest.qWait(30)
  self.assertEqual(seen,['practice']);socket.close();instance.server.close();instance.server.deleteLater()

 def test_closed_secondary_instance_keeps_practice_action(self):
  from core.desktop import SingleInstance
  first=SingleInstance();second=SingleInstance();self.assertTrue(first.acquire());seen=[];first.on_activate(lambda:seen.append('activate'),lambda:seen.append('practice'))
  self.assertFalse(second.acquire('practice'));QTest.qWait(50);self.assertEqual(seen,['practice']);first.server.close();first.server.deleteLater();second.server.deleteLater()
