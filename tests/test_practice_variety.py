"""Regression coverage for saved-card starvation, extra practice and categories."""
import os,tempfile,unittest
from datetime import datetime,timedelta
from unittest.mock import patch,Mock
from core.phrasebook import Phrasebook
from core.practice_topics import PracticeTopics,is_new
from core.events import SubtitleUpdate
from core.config import AppConfig

class VarietyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,GRAMMAI_DATA_DIR=self.temp.name);self.env.start();self.book=Phrasebook();self.topics=PracticeTopics(self.book)
    def tearDown(self):self.env.stop();self.temp.cleanup()
    def card(self,n):return self.book.save(SubtitleUpdate('','Meaning',f'Sentence {n}',source_language='en',target_language='id'),reviewed=True)
    def test_saved_conversation_has_new_slots_despite_overdue_backlog(self):
        old=self.card(0);self.book.grade(old['id'],True,now=datetime.now().astimezone()-timedelta(days=5))
        for n in range(1,8):self.card(n)
        fresh,reviews=self.topics.options();self.assertEqual(len(fresh),3);self.assertEqual([x['id'] for x in reviews],[old['id']])
    def test_extra_practice_can_introduce_more_than_daily_target(self):
        for n in range(14):self.card(n)
        first=self.topics.session(new_limit=3)
        for x in first:self.book.grade(x['id'],True)
        self.assertEqual(self.topics.session(),[])
        seen={x['id'] for x in first};more=self.topics.session(extra=True,new_limit=10,exclude=seen)
        self.assertEqual(len(more),10)
        for x in more:self.book.grade(x['id'],True,extra=True)
        self.assertEqual(sum(not is_new(x) for x in self.book.items()),13)
        self.assertTrue(seen.isdisjoint(x['id'] for x in more))
    def test_categories_do_not_change_schedules_or_manual_assignments(self):
        a=self.card(0);b=self.card(1);self.book.grade(a['id'],True);before=self.book.items()[0]
        self.topics.assign(b['id'],'work');self.topics.apply_categories({a['id']:'food',b['id']:'travel'})
        after=self.book.items()[0]
        for key in ('due_at','interval_days','last_practised_at','saved_at'):self.assertEqual(before[key],after[key])
        self.assertEqual(self.book.items()[1]['practice_deck'],'work')
    def test_ai_categories_are_bounded_and_invalid_response_rejected(self):
        from ml.card_categories import categorize
        runtime=Mock();runtime.complete_json.return_value={'0':'food'}
        result=categorize(AppConfig(),{'cards':[self.card(1)]},runtime);self.assertEqual(list(result['categories'].values()),['food'])
        runtime.complete_json.return_value={'0':'invalid'}
        with self.assertRaises(ValueError):categorize(AppConfig(),{'cards':[self.card(2)]},runtime)
    def test_keep_practicing_loads_unseen_cards_after_first_batch(self):
        from PySide6.QtWidgets import QApplication
        from ui.deck import LearningDeckPage
        app=QApplication.instance() or QApplication([])
        for n in range(12):self.card(n)
        page=LearningDeckPage(AppConfig(),self.book)
        try:
            page.start_review();first={x['id'] for x in page.queue}
            for _ in range(len(page.queue)):page.reveal_answer();page.grade(True)
            self.assertEqual(page.practice_start.text(),'Keep practicing')
            page.practice_start.click()
            self.assertTrue(page.queue);self.assertTrue(first.isdisjoint(x['id'] for x in page.queue))
            page.reveal_answer();page.grade(True)
            self.assertEqual(page.index,1)
        finally:page.dispose();page.deleteLater()
