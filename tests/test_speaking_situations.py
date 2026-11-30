import os
import tempfile
import unittest
from unittest.mock import Mock, patch
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication
from core.config import AppConfig
from core.events import EventBus
from ui.practice_studio import PracticeStudio
from ml.speaking_practice import practice_prompt, reply_feedback

def sample_lesson():
    return dict(situation="Temanmu menjelaskan alasan keterlambatannya.", instruction="Tunjukkan bahwa kamu mengerti.",
                example="原来如此。", example_meaning="Oh, begitu.", hint="Pikirkan ungkapan memahami penjelasan.",
                meaning="Oh, begitu.", usage="Saat penjelasan membuat sesuatu jelas.", starter="原来…",
                words=[dict(word="原来", meaning="ternyata"), dict(word="如此", meaning="begitu")])


class Service(QObject):
    speaking_completed = Signal(str, object)
    speaking_level = Signal(int)

    def __init__(self):
        super().__init__()
        self.calls = []
        self.worker = Mock()

    def speaking(self, token, config, payload, **options):
        self.calls.append((token, payload, options))
        return True

    def cancel(self, token):
        pass


class SpeakingSituationsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_prompt_reply_stop_feedback_and_variation(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, GRAMMAI_DATA_DIR=folder):
            book = Mock()
            book.items.return_value = [dict(id='one', reviewed_by_user=True, native_text='原来如此',
                target_text='Now I understand.', source_language='zh')]
            service = Service()
            studio = PracticeStudio(book, EventBus(), config=AppConfig(), service=service)
            self.assertTrue(studio.short.isHidden())
            studio.start(3)
            self.assertTrue(service.calls[-1][2]['prompt'])
            token = studio.token
            exercise = sample_lesson()
            service.speaking_completed.emit(token, exercise)
            self.assertEqual(studio.stage, 'lesson')
            self.assertEqual(studio.title.text(), '原来如此')
            self.assertIn('ternyata', studio.lesson_words.text())
            self.assertTrue(studio.record.isHidden())
            studio.advance()
            self.assertEqual(studio.stage, 'guided')
            self.assertEqual(studio.title.text(), '原来如此')
            self.assertIn(exercise['situation'], studio.context.text())
            self.assertIn(exercise['instruction'], studio.context.text())
            self.assertFalse(studio.reading.isHidden())
            self.assertEqual(studio.answer.text(), exercise["starter"])
            studio.show_hint()
            self.assertEqual(studio.answer.text(), exercise['hint'])
            before = (studio.title.text(), studio.reading.text(), studio.context.text(), studio.turn)
            studio.record_or_stop()
            self.assertEqual(before, (studio.title.text(), studio.reading.text(), studio.context.text(), studio.turn))
            service.speaking_level.emit(45)
            self.assertEqual(studio.meter.value(), 45)
            studio.record_or_stop()
            service.worker.record_stop.set.assert_called_once()
            service.speaking_completed.emit(studio.token, {'transcript': '原来如此'})
            self.assertEqual(before, (studio.title.text(), studio.reading.text(), studio.context.text(), studio.turn))
            self.assertTrue(studio.check.isEnabled())
            studio.request()
            self.assertEqual(service.calls[-1][1]['exercise']['situation'], exercise['situation'])
            service.speaking_completed.emit(studio.token, {'feedback': 'That fits.'})
            self.assertEqual(studio.feedback.text(), 'That fits.')
            studio.show_guided(recall=True)
            self.assertEqual(studio.title.text(), exercise['situation'])
            self.assertTrue(studio.reading.isHidden())
            self.assertTrue(studio.context.isHidden())
            self.assertTrue(studio.lesson_words.isHidden())
            studio.another()
            self.assertEqual(studio.variation, 1)
            old = token
            service.speaking_completed.emit(old, {'feedback': 'Stale'})
            self.assertNotEqual(studio.feedback.text(), 'Stale')
            studio.cancel()
            studio.deleteLater()

    def test_chinese_path_checks_the_current_reply(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, GRAMMAI_DATA_DIR=folder):
            book = Mock()
            book.items.return_value = []
            service = Service()
            studio = PracticeStudio(book, EventBus(), config=AppConfig(), service=service)
            studio.start_path()
            studio.advance()
            studio.transcript.setText('天')
            studio.request()
            self.assertFalse(service.calls)
            self.assertIn('belum menyampaikan', studio.feedback.text())
            studio.transcript.setText('请再说一遍。')
            self.assertFalse(studio.feedback.text())
            studio.request()
            studio.transcript.setText('可以再说一遍吗？')
            studio.transcript.setText('请再说一遍。')
            service.speaking_completed.emit(studio.token, {'feedback': 'Old feedback'})
            self.assertFalse(studio.feedback.text())
            studio.request()
            service.speaking_completed.emit(studio.token, {'verdict': 'fits', 'feedback': 'New feedback'})
            self.assertEqual(studio.feedback.text(), 'Local AI · Fits the situation\nNew feedback')
            studio.transcript.setText('天')
            self.assertFalse(studio.feedback.text())
            studio.deleteLater()

    def test_feedback_rejects_echo_of_current_speaker(self):
        from core.speaking_path import LESSONS, exercise

        runtime = Mock()
        scene = exercise(LESSONS[0], 2)
        payload = dict(language='zh', exercise=scene, reply='我们在公园见')
        result = reply_feedback(AppConfig(), payload, runtime, lambda: False, lambda value: None)
        self.assertEqual(result['verdict'], 'misses_intent')
        runtime.ensure_loaded.assert_not_called()

    def test_feedback_sends_only_current_exchange_and_accepts_alternative(self):
        import json
        from core.speaking_path import LESSONS, exercise

        runtime = Mock()
        runtime.complete_json.return_value = dict(
            verdict='fits', feedback='Kamu meminta temanmu mengulangi ucapannya.',
            correction='', correction_meaning='')
        scene = exercise(LESSONS[0], 2)
        payload = dict(language='zh', exercise=scene, reply='请再说一次。',
                       previous_reply='昨天的答案', example='不对')
        result = reply_feedback(AppConfig(), payload, runtime, lambda: False, lambda value: None)
        self.assertEqual(result['verdict'], 'fits')
        request = json.loads(runtime.complete_json.call_args.args[0]['messages'][-1]['content'])
        self.assertEqual(request['learner_reply'], '请再说一次。')
        self.assertEqual(request['other_speaker'], scene['incoming'])
        self.assertEqual(request['learner_goal'], scene['instruction'])
        self.assertEqual(request['reference_reply'], scene['example'])
        self.assertNotIn('previous_reply', request)

    def test_generation_rejects_incomplete_output(self):
        runtime = Mock()
        runtime.complete_json.return_value = {'situation': 'Test'}
        with self.assertRaises(ValueError):
            practice_prompt(AppConfig(), {}, runtime, lambda: False, lambda value: None)

    def test_generation_is_bounded_and_grounded(self):
        runtime = Mock()
        runtime.complete_json.return_value = sample_lesson()
        result = practice_prompt(AppConfig(), {'expression': '原来如此'}, runtime, lambda: False, lambda value: None)
        self.assertEqual(result['example'], '原来如此。')
        self.assertLessEqual(runtime.complete_json.call_args.args[0]['max_tokens'], 1000)

    def test_feedback_rejects_target_language_explanation(self):
        runtime = Mock()
        runtime.complete_json.return_value = {'feedback': '你的回答与问题不符。', 'correction': '', 'correction_meaning': ''}
        with self.assertRaises(ValueError):
            reply_feedback(AppConfig(), {}, runtime, lambda: False, lambda value: None)

    def test_breakdown_omits_words_outside_saved_expression(self):
        runtime = Mock()
        lesson = sample_lesson()
        lesson['words'][0]['word'] = '下载'
        runtime.complete_json.return_value = lesson
        result = practice_prompt(AppConfig(), {'expression': '原来如此'}, runtime, lambda: False, lambda value: None)
        self.assertEqual([word['word'] for word in result['words']], ['如此'])

    def test_long_mixed_script_sentence_can_have_many_or_no_chunks(self):
        expression = '你是照着那个AI告诉你怎么说你就怎么说'
        lesson = sample_lesson()
        lesson.update(example=expression, starter='Start here…')
        runtime = Mock()
        for chunks in (None, expression.replace('AI', '')):
            with self.subTest(chunks=chunks):
                response = dict(lesson)
                if chunks is None:
                    del response['words']
                else:
                    response['words'] = [dict(word=word, meaning='Kata dalam kalimat') for word in chunks]
                runtime.complete_json.return_value = response
                result = practice_prompt(AppConfig(), {'language': 'zh', 'expression': expression}, runtime, lambda: False, lambda value: None)
                self.assertEqual(len(result['words']), 0 if chunks is None else 8)
                self.assertIn('___', result['starter'])
                self.assertTrue(result['starter_reading'])

    def test_failed_generation_still_offers_the_saved_sentence(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, GRAMMAI_DATA_DIR=folder):
            book = Mock()
            book.items.return_value = [dict(id='one', reviewed_by_user=True, native_text='原来如此',
                target_text='Now I understand.', source_language='zh')]
            service = Service()
            studio = PracticeStudio(book, EventBus(), config=AppConfig(), service=service)
            studio.start(1)
            service.speaking_completed.emit(studio.token, {'error': 'The lesson was incomplete.'})
            self.assertTrue(studio.primary.isEnabled())
            studio.advance()
            self.assertEqual(studio.stage, 'guided')
            self.assertEqual(studio.title.text(), '原来如此')
            self.assertIn('Now I understand.', studio.context.text())
            studio.advance()
            self.assertIn('原来如此', studio.answer.text())
            self.assertEqual(len(service.calls), 1)
            studio.advance()
            self.assertEqual(studio.stage, 'home')
            studio.deleteLater()

    def test_recall_is_later_and_teaching_remains_available(self):
        from core.preferences import write_json
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, GRAMMAI_DATA_DIR=folder):
            write_json('speaking-learning.json', {'one': '2020-01-01'})
            book = Mock()
            book.items.return_value = [dict(id='one', reviewed_by_user=True, native_text='原来如此',
                target_text='Now I understand.', source_language='zh')]
            service = Service()
            studio = PracticeStudio(book, EventBus(), config=AppConfig(), service=service)
            studio.start(1)
            service.speaking_completed.emit(studio.token, sample_lesson())
            self.assertEqual(studio.stage, 'recall')
            self.assertTrue(studio.answer.isHidden())
            studio.show_lesson()
            self.assertEqual(studio.stage, 'lesson')
            self.assertIn('ternyata', studio.lesson_words.text())
            studio.cancel()
            studio.deleteLater()

    def test_starter_in_indonesian_becomes_target_language_frame(self):
        runtime = Mock()
        lesson = sample_lesson()
        lesson['starter'] = 'Oh, begitu.'
        runtime.complete_json.return_value = lesson
        result = practice_prompt(AppConfig(), {'language': 'zh', 'expression': '原来如此'}, runtime, lambda: False, lambda value: None)
        self.assertIn('___', result['starter'])
        self.assertNotIn('Oh', result['starter'])
        self.assertTrue(result['starter_reading'])
