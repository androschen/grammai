import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import Mock, patch
from PySide6.QtWidgets import QApplication
from core.config import AppConfig
from core.events import EventBus
from core.preferences import read_json, write_json
from core import speaking_path as path
from ml.phonetics import phonetics_auto
from ui.practice_studio import PracticeStudio


class CommunicationPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, GRAMMAI_DATA_DIR=self.folder.name)
        self.env.start()
        self.addCleanup(self.folder.cleanup)
        self.addCleanup(self.env.stop)

    def studio(self):
        book = Mock()
        book.items.return_value = []
        widget = PracticeStudio(book, EventBus(), config=AppConfig())
        self.addCleanup(widget.deleteLater)
        return widget

    def test_offline_path_without_cards_and_separate_progress(self):
        widget = self.studio()
        widget.start_path()
        self.assertEqual(widget.stage, 'lesson')
        self.assertIn('可以', widget.title.text())
        self.assertFalse(path.load_progress())
        widget.advance()
        self.assertEqual(widget.stage, 'guided')
        self.assertFalse(widget.path_help.isEnabled())
        widget.transcript.setText('可以再说一遍吗？')
        self.assertTrue(widget.path_help.isEnabled())
        self.assertFalse(widget.path_independent.isEnabled())
        widget.rate_path(True)
        self.assertEqual(widget.stage, 'recall')
        self.assertTrue(widget.answer.isHidden())
        incoming = '你的房间是二零五。'
        self.assertEqual(widget.description.text(), f'{incoming}\n{phonetics_auto(incoming)}')
        widget.transcript.setText('请再说一遍。')
        self.assertTrue(widget.path_independent.isEnabled())
        widget.rate_path(False)
        self.assertEqual(widget.stage, 'path_summary')
        self.assertEqual(path.load_progress()['repeat']['status'], 'independent')
        self.assertEqual(read_json('speaking-learning.json', {}), {})
        self.assertEqual(read_json('practice-progress.json', {}), {})
        widget.advance()
        self.assertEqual(widget.stage, 'home')
        self.assertFalse(widget.path_mode)

    def test_today_starts_authored_practice_despite_busy_local_ai(self):
        from core.analysis import AnalysisService
        from core.phrasebook import Phrasebook
        from ui.deck import LearningDeckPage

        events = EventBus()
        events.setProperty('local_translation_owned', True)
        service = AnalysisService(events=events)
        page = LearningDeckPage(AppConfig(), Phrasebook(), events=events, service=service)
        self.addCleanup(service.timer.stop)
        self.addCleanup(page.dispose)
        widget = page.practice_studio
        page.tabs.setCurrentWidget(page.practice_page)
        page.practice_modes['Today'].click()
        with patch.object(service, 'speaking', wraps=service.speaking) as speaking:
            self.assertEqual(widget.primary.text(), 'Start today’s practice')
            widget.primary.click()
            self.assertTrue(page.practice_modes['Today'].isChecked())
            self.assertTrue(page.daily_progress.isHidden())
            self.assertEqual(widget.stage, 'lesson')
            self.assertIn('我们三点见。', widget.context.text())
            self.assertIn(phonetics_auto('我们三点见。'), widget.context.text())
            self.assertIn('可以 (kě yǐ)', widget.lesson_words.text())
            widget.primary.click()
            self.assertEqual(widget.stage, 'guided')
            self.assertIn(phonetics_auto('你的房间是二零五。'), widget.description.text())
            self.assertTrue(widget.answer.isHidden())
            widget.transcript.setText('请再说一遍。')
            self.assertTrue(widget.finish_conversation.isEnabled())
            widget.finish_conversation.click()
            self.assertEqual(widget.stage, 'path_summary')
            self.assertIn('Next review', widget.feedback.text())
            self.assertIn(path.LESSONS[0]['reading'], widget.description.text())
            speaking.assert_not_called()
        self.assertEqual(path.load_progress()['repeat']['status'], 'helped')
        self.assertEqual(read_json('speaking-learning.json', {}), {})
        from core.daily_session import daily_session
        self.assertTrue(daily_session(page.book,page.config)['complete'])
        self.assertEqual(page.book.items(), [])

    def test_today_recall_hides_answer_until_requested(self):
        path.record_attempt('repeat', 1, True, date.today() - timedelta(days=1))
        widget = self.studio()
        widget.primary.click()
        self.assertEqual(widget.stage, 'recall')
        self.assertEqual(widget.path_scene, 2)
        self.assertTrue(widget.answer.isHidden())
        self.assertTrue(widget.reading.isHidden())
        self.assertIn(phonetics_auto('我们在公园见。'), widget.description.text())
        self.assertNotIn(path.LESSONS[0]['reading'], widget.description.text())
        widget.transcript.setText('请再说一遍。')
        self.assertTrue(widget.path_independent.isEnabled())
        widget.path_independent.click()
        self.assertEqual(widget.stage, 'path_summary')
        self.assertEqual(path.load_progress()['repeat']['status'], 'used_again')

    def test_combined_today_opens_a_new_goal_even_when_repeat_is_due(self):
        from core.phrasebook import Phrasebook
        from ui.deck import LearningDeckPage

        path.record_attempt('repeat', 1, True, date.today() - timedelta(days=1), daily_session=True)
        page = LearningDeckPage(AppConfig(), Phrasebook(), events=EventBus())
        self.addCleanup(page.dispose)
        page.tabs.setCurrentWidget(page.practice_page)
        page.practice_modes['Today'].click()
        studio = page.practice_studio
        studio.primary.click()
        self.assertEqual(studio.path_lesson['id'], 'slower')
        self.assertEqual(studio.stage, 'lesson')
        studio.primary.click()
        self.assertIn('先往前走，再向右转。', studio.description.text())
        studio.transcript.setText('可以说慢一点吗？')
        studio.finish_conversation.click()
        self.assertEqual(path.load_progress()['slower']['daily_attempts'][date.today().isoformat()]['lesson_id'], 'slower')
        self.assertEqual(studio.title.text(), 'Daily goal complete')

    def test_combined_today_resumes_saved_cards_and_counts_one_day(self):
        from core.daily_session import daily_session
        from core.events import SubtitleUpdate
        from core.phrasebook import Phrasebook
        from ui.deck import LearningDeckPage

        config = AppConfig(practice_daily_goal=1)
        book = Phrasebook()
        for text, meaning in [('你好', 'Halo'), ('再见', 'Sampai jumpa'), ('谢谢', 'Terima kasih')]:
            book.save(SubtitleUpdate('',meaning,text,source_language='zh',target_language='id'),reviewed=True)

        def open_today():
            page = LearningDeckPage(config,Phrasebook(),events=EventBus())
            self.addCleanup(page.dispose)
            page.practice_modes['Today'].click()
            page.practice_studio.primary.click()
            return page

        page = open_today()
        self.assertEqual(len(page.queue), 1)
        self.assertTrue(page.practice_modes['Today'].isChecked())
        self.assertIn('(', page.back.text())
        page.grade(False)
        self.assertEqual(page.practice_studio.stage, 'lesson')
        resumed = LearningDeckPage(config,Phrasebook(),events=EventBus())
        self.addCleanup(resumed.dispose)
        resumed.practice_modes['Today'].click()
        studio = resumed.practice_studio
        self.assertEqual(studio.primary.text(), 'Continue conversation')
        self.assertIn('Conversation 0/1', resumed.daily_status.text())
        studio.primary.click()
        self.assertEqual(studio.stage, 'lesson')
        studio.primary.click()
        studio.transcript.setText('请再说一遍。')
        self.assertTrue(studio.finish_conversation.isEnabled())
        with patch('core.speaking_path.write_json',side_effect=OSError('full')):
            studio.finish_conversation.click()
        self.assertEqual(studio.finish_conversation.text(), 'Retry save')
        self.assertEqual(studio.transcript.text(), '请再说一遍。')
        self.assertIn('Conversation 0/1', resumed.daily_status.text())
        studio.finish_conversation.click()
        self.assertEqual(studio.title.text(), 'Daily goal complete')
        self.assertIn('Conversation 1/1 · Saved', resumed.daily_status.text())
        self.assertFalse(studio.daily_extra.isHidden())
        today = daily_session(book,config)
        self.assertEqual((today['count'],today['streak'],today['total']), (1,1,1))
        self.assertTrue(today['attempt']['helped'])
        repeat = open_today()
        self.assertEqual(repeat.practice_studio.title.text(), 'Daily goal complete')
        self.assertEqual(daily_session(book,config)['total'], 1)

    def test_today_rotates_through_saved_cards_before_repeating(self):
        from core.daily_session import daily_session
        from core.practice_progress import FILE, persist_grade, read_progress

        now = datetime(2026, 11, 24, tzinfo=timezone.utc)
        config = AppConfig(practice_daily_goal=3, practice_new_per_day=2)
        book = Mock()
        cards = [dict(id=f'card-{index}', source_language='zh', reviewed_by_user=True,
                      saved_at=f'2026-11-{index:02d}T00:00:00+00:00') for index in range(1, 6)]
        cards[0].update(last_practised_at='2026-11-23', due_at='2026-12-31')
        book.items.return_value = cards

        def plan(day):
            return [card['id'] for card in daily_session(book, config, day, start=True)['remaining']]

        def grade(day, identifiers):
            for identifier in identifiers:
                card = next(card for card in cards if card['id'] == identifier)
                kind = 'review' if card.get('last_practised_at') else 'new'
                if kind == 'new':
                    card['introduced_at'] = day.isoformat()
                card['last_practised_at'] = day.isoformat()
                persist_grade(read_progress(), identifier,
                              dict(day=day.date().isoformat(), kind=kind, goal=3))

        self.assertEqual(plan(now), ['card-5', 'card-4'])
        cards.append(dict(id='newest', source_language='zh', reviewed_by_user=True, saved_at=now.isoformat()))
        self.assertEqual(plan(now), ['card-5', 'card-4'])
        grade(now, ['card-5', 'card-4'])

        tomorrow = now + timedelta(days=1)
        self.assertEqual(plan(tomorrow), ['newest', 'card-3'])
        grade(tomorrow, ['newest', 'card-3'])
        self.assertEqual(plan(tomorrow + timedelta(days=1)), ['card-2', 'card-1', 'card-5'])
        self.assertEqual(len(read_json(FILE, {})['mandarin_sessions']), 3)

    def test_today_shows_next_review_when_all_lessons_are_current(self):
        for lesson in path.LESSONS:
            path.record_attempt(lesson['id'], 1, True)
        widget = self.studio()
        self.assertEqual(widget.title.text(), 'You’re caught up')
        self.assertTrue(widget.primary.isHidden())
        self.assertIn('Next review', widget.description.text())
        widget.path_button.click()
        self.assertTrue(widget.path_mode)
        self.assertFalse(widget.daily_path)

    def test_delayed_transfer_requires_different_scene_and_no_help(self):
        path.record_attempt('repeat', 0, False, date(2026, 1, 1))
        entry = path.record_attempt('repeat', 0, False, date(2026, 1, 2))
        self.assertEqual(entry['status'], 'independent')
        entry = path.record_attempt('repeat', 1, True, date(2026, 1, 3))
        self.assertEqual(entry['status'], 'helped')
        self.assertEqual(entry['due'], '2026-01-04')
        entry = path.record_attempt('repeat', 2, False, date(2026, 1, 4))
        self.assertEqual(entry['status'], 'used_again')
        self.assertEqual(entry['due'], '2026-01-07')

    def test_due_then_new_goal_and_rotated_scene(self):
        self.assertEqual(path.recommended(date(2026, 1, 1))['id'], 'repeat')
        path.record_attempt('repeat', 0, False, date(2026, 1, 1))
        self.assertEqual(path.recommended(date(2026, 1, 2))['id'], 'slower')
        self.assertEqual(path.recommended(date(2026, 1, 4))['id'], 'repeat')
        self.assertEqual(path.next_scene(path.LESSONS[0]), 1)

    def test_today_conversation_rotates_after_helped_attempts_and_skipped_days(self):
        first = date(2026, 1, 1)
        for offset, expected in enumerate(('repeat', 'slower', 'meaning', 'repeat', 'slower', 'meaning')):
            with self.subTest(offset=offset):
                day = first + timedelta(days=offset * 3)
                lesson, recall = path.today_conversation(day)
                self.assertEqual(lesson['id'], expected)
                self.assertEqual(recall, offset >= 3)
                scene = path.next_scene(lesson) if recall else 1
                self.assertEqual(scene, 2 if recall else 1)
                path.record_attempt(expected, scene, True, day, daily_session=True)

    def test_hint_or_example_prevents_independent_report(self):
        widget = self.studio()
        widget.start_path()
        widget.show_guided(recall=True)
        widget.transcript.setText('请再说一遍。')
        self.assertTrue(widget.path_independent.isEnabled())
        widget.show_hint()
        self.assertIn('可以再 (kě yǐ zài)', widget.answer.text())
        self.assertFalse(widget.path_independent.isEnabled())
        widget.rate_path(False)
        self.assertEqual(path.load_progress()['repeat']['status'], 'helped')
        widget.advance()
        self.assertFalse(widget.path_independent.isEnabled())

    def test_save_failure_keeps_reply_and_step(self):
        widget = self.studio()
        widget.start_path()
        widget.advance()
        widget.transcript.setText('可以再说一遍吗？')
        with patch('core.speaking_path.write_json', side_effect=OSError('full')):
            widget.rate_path(True)
        self.assertEqual(widget.path_step, 0)
        self.assertTrue(widget.transcript.text())
        self.assertIn('belum tersimpan', widget.feedback.text())

    def test_later_attempt_opens_new_scene_without_answer(self):
        path.record_attempt('repeat', 0, True, date(2020, 1, 1))
        widget = self.studio()
        widget.start_path()
        self.assertEqual(widget.stage, 'recall')
        self.assertEqual(widget.path_scene, 1)
        self.assertTrue(widget.answer.isHidden())
        widget.teach.click()
        self.assertEqual(widget.stage, 'lesson')
        self.assertFalse(widget.path_ratings.isVisible())

    def test_invalid_data_and_attempts_are_bounded(self):
        write_json(path.FILE, [])
        self.assertEqual(path.load_progress(), {})
        for _ in range(35):
            path.record_attempt('repeat', 0, True)
        self.assertEqual(len(path.load_progress()['repeat']['attempts']), 30)
        with self.assertRaises(ValueError):
            path.record_attempt('missing', 0, False)
