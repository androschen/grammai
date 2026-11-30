"""Connected speaking lessons using the existing compact Practice controls."""
from datetime import date
import re
from PySide6.QtCore import QDate, QLocale
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from core import speaking_path as path
from ml.phonetics import phonetics_auto
from ui.icons import set_button_icon


def annotate_hanzi(text):
    """Keep Mandarin terms readable inside Indonesian guidance."""
    def annotate(match):
        term = match[0]
        reading = phonetics_auto(term)
        return f'{term} ({reading})' if reading else term

    return re.sub(r'[\u4e00-\u9fff]+', annotate, text)


def review_date(day):
    return QLocale(QLocale.Language.English).toString(
        QDate(day.year, day.month, day.day), 'ddd, d MMM yyyy')


class CommunicationPathMixin:
    def setup_path(self, content, choices):
        self.path_mode = False
        self.daily_path = False
        self.combined_session = False
        self.path_helped = False
        self.path_step = 0
        self.path_button = QPushButton('Chinese communication path')
        self.path_button.setObjectName('practiceStudioChoice')
        self.path_button.setToolTip('Three connected goals, with Indonesian guidance. No model download needed.')
        set_button_icon(self.path_button, 'study')
        self.path_button.clicked.connect(lambda: self.start_path())
        choices.addWidget(self.path_button)
        self.path_ratings = QWidget()
        row = QHBoxLayout(self.path_ratings)
        row.setContentsMargins(0, 0, 0, 0)
        self.path_help = QPushButton('With help')
        self.path_independent = QPushButton('Without help')
        for button, helped in ((self.path_help, True), (self.path_independent, False)):
            button.setToolTip('Record the help you used in this attempt.')
            button.clicked.connect(lambda checked=False, value=helped: self.rate_path(value))
            row.addWidget(button)
        row.addStretch()
        set_button_icon(self.path_help, 'lightbulb')
        set_button_icon(self.path_independent, 'check')
        content.addWidget(self.path_ratings)
        self.path_ratings.hide()

        self.conversation_footer = QWidget()
        footer = QVBoxLayout(self.conversation_footer)
        footer.setContentsMargins(0, 0, 0, 0)
        finish_row = QHBoxLayout()
        footer.addLayout(finish_row)
        self.finish_conversation = QPushButton('Finish conversation')
        self.finish_conversation.setObjectName('learningPrimary')
        self.finish_conversation.setToolTip('Save this attempt and count it toward today’s goal.')
        set_button_icon(self.finish_conversation, 'check', 'primary')
        self.finish_conversation.clicked.connect(lambda: self.rate_path(self.used_help.isChecked()))
        finish_row.addWidget(self.finish_conversation)
        self.used_help = QCheckBox('I used help')
        finish_row.addWidget(self.used_help)
        finish_row.addStretch()
        self.path_save_error = QLabel()
        self.path_save_error.setObjectName('practiceSaveError')
        self.path_save_error.setWordWrap(True)
        footer.addWidget(self.path_save_error)
        self.path_save_error.hide()
        self.conversation_footer.hide()

    def reset_path_save_error(self):
        self.path_save_error.hide()
        self.finish_conversation.setText('Finish conversation')

    def path_home(self):
        self.path_mode = False
        self.daily_path = False
        self.combined_session = False
        self.listen.setMinimumHeight(0)
        self.path_ratings.hide()
        self.conversation_footer.hide()
        self.reply_label.hide()
        self.reset_path_save_error()

    def start_daily_path(self):
        lesson, recall, _ = path.daily_lesson()
        if lesson is None:
            self.home()
            return
        self.start_path(lesson=lesson, daily=True, recall=recall)

    def start_path(self, *, lesson=None, daily=False, recall=False, session=False):
        self.cancel()
        self.path_mode = True
        self.daily_path = daily
        self.combined_session = session
        self.path_day = date.today()
        self.primary.show()
        self.path_step = 0
        lesson = self.path_lesson = lesson or path.recommended()
        # Introduce scenario 0 in the lesson and use scenario 1 for the first reply.
        self.path_scene = 1 if daily and not recall else path.next_scene(lesson)
        self.cards = [dict(id='path-' + lesson['id'], source_language='zh', native_text=lesson['text'],
                           native_phonetics=lesson['reading'], target_text=lesson['meaning'])]
        self.turn, self.target = 0, 1
        self.choices.hide()
        self.progress.setRange(0, 1 if daily else 2)
        self.progress.setValue(0)
        self.progress.show()
        self.transcript.clear()
        self.feedback.clear()
        self.exercise = path.exercise(lesson, self.path_scene)
        if not daily:
            attempts = path.load_progress().get(lesson['id'], {}).get('attempts', [])
            recall = isinstance(attempts, list) and any(
                isinstance(attempt, dict) and attempt.get('day', '') < date.today().isoformat()
                for attempt in attempts)
        if recall:
            self.show_guided(recall=True)
        else:
            self.show_lesson()
        self.mode_changed.emit()

    def decorate_path_lesson(self):
        self.path_helped = True
        self.path_ratings.hide()
        self.conversation_footer.hide()
        self.reply_label.hide()
        self.reset_path_save_error()
        self.eyebrow.setText('Learn the expression')
        self.primary.setText('Try a conversation')
        self.primary.setToolTip('Practise replying in another situation')
        self.feedback.clear()
        usage = annotate_hanzi(self.path_lesson['usage'])
        self.context.setText(usage)
        if self.daily_path:
            situation, incoming, meaning = self.path_lesson['scenes'][0]
            self.context.setText(f'{usage}\n\n{annotate_hanzi(situation)}\n'
                                 f'{incoming}\n{phonetics_auto(incoming)}  ·  {meaning}')
        self.lesson_words.setText('   ·   '.join(
            f'{annotate_hanzi(word)} {meaning}' for word, meaning in self.path_lesson['words']))
        self.listen.setMinimumHeight(self.listen.sizeHint().height())

    def decorate_path_guided(self, recall):
        self.path_helped = not recall
        self.reply_label.setVisible(self.combined_session)
        self.reset_path_save_error()
        self.conversation_footer.setVisible(self.combined_session)
        self.path_ratings.setVisible(not self.combined_session)
        self.used_help.setChecked(self.path_helped)
        self.used_help.setEnabled(not self.path_helped)
        self.path_independent.setEnabled(not self.path_helped)
        self.path_help.setEnabled(False)
        heading = 'Recall in a new situation' if recall else 'Try a reply in a new situation'
        if self.combined_session:
            heading = 'Conversation · Last step'
        self.eyebrow.setText(heading if self.daily_path else f'{heading} · {self.path_step + 1}/2')
        self.title.setText(annotate_hanzi(self.exercise['situation']))
        incoming = self.exercise['incoming']
        self.description.setText(f'{incoming}\n{phonetics_auto(incoming)}')
        self.context.setText(self.exercise['incoming_meaning'])
        self.context.setVisible(not recall)
        if not recall and not self.daily_path:
            self.answer.setText(annotate_hanzi(self.exercise['starter']))
            self.answer.show()
        else:
            self.answer.hide()
        self.listen.bind(incoming, 'zh')
        self.listen.show()
        self.listen.setMinimumHeight(self.listen.sizeHint().height())
        self.listen.setToolTip('Listen to the other speaker')
        self.lesson_words.hide()
        self.more.hide()
        self.primary.setText('Show example')
        self.primary.setToolTip('Show a possible reply with pinyin and meaning')
        self.check.setText('Ask local AI')
        self.check.setToolTip('Get optional feedback before you finish the conversation')
        self.check.setAccessibleName('Ask local AI for feedback')
        self.teach.setText('Review expression')
        self.feedback.setText('' if self.combined_session else 'Reply in Mandarin, then record the help you used.')
        if self.daily_path:
            self.done.hide()
        self._reply_controls()

    def path_support_used(self):
        self.path_helped = True
        self.used_help.setChecked(True)
        self.used_help.setEnabled(False)
        self.path_independent.setEnabled(False)

    def rate_path(self, helped):
        if not self.path_mode or self.token or not self.transcript.text().strip() or self.stage not in ('guided', 'recall'):
            return
        if self.combined_session and self.path_day != date.today():
            self.path_save_error.setText('A new practice day has started. Return to Today to open the new session.')
            self.path_save_error.show()
            return
        try:
            entry = path.record_attempt(self.path_lesson['id'], self.path_scene, helped or self.path_helped,
                                        daily_session=self.combined_session)
        except OSError:
            if self.combined_session:
                self.finish_conversation.setText('Retry save')
                self.path_save_error.setText('Couldn’t save your attempt. Your reply is still here.')
                self.path_save_error.show()
            else:
                self.feedback.setText('Kemajuan belum tersimpan. Coba lagi; jawabanmu tetap tersedia.')
            return
        self.reset_path_save_error()
        self.cancel()
        self.listen.stop()
        self.path_step += 1
        self.progress.setValue(self.path_step)
        if not self.daily_path and self.path_step < 2:
            self.path_scene = (self.path_scene + 1) % 3
            self.exercise = path.exercise(self.path_lesson, self.path_scene)
            self.transcript.clear()
            self.show_guided(recall=True)
            return
        self.stage = 'path_summary'
        self.path_ratings.hide()
        self.conversation_footer.hide()
        self.reply_label.hide()
        for widget in (self.transcript, self.reply_reading, self.record, self.check, self.answer, self.hint,
                       self.teach, self.more, self.lesson_words, self.reading, self.context, self.listen, self.meter):
            widget.hide()
        self.eyebrow.setText('Practice complete')
        self.set_title_style('practiceTeachingExpression')
        self.title.setContentsMargins(0, 0, 0, 0)
        self.title.setText(self.path_lesson['title'])
        status = {'helped': 'With help', 'independent': 'Without help',
                  'used_again': 'Tried again without help in a different situation on a later day'}[entry['status']]
        self.description.setText(f"{self.path_lesson['text']}\n{self.path_lesson['reading']}")
        self.feedback.setText(f'Your report · {status}\nNext review · {review_date(date.fromisoformat(entry["due"]))}')
        self.primary.setText('Back to Today')
        self.primary.setToolTip('Return to Today')
        self.primary.setObjectName('learningPrimary')
        set_button_icon(self.primary, 'check', 'primary')
        self.primary.style().unpolish(self.primary)
        self.primary.style().polish(self.primary)
        self.done.hide()
        if self.combined_session:
            self.daily_finished.emit()
