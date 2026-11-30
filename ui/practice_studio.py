"""Daily speaking practice built from the learner's saved expressions."""
from datetime import date
from uuid import uuid4

from PySide6.QtCore import Qt, Signal, QPropertyAnimation, QEasingCurve
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect, QBoxLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QProgressBar, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from ui.pronunciation import ListenWidget
from ui.icons import set_button_icon, compact_action
from core.speaking_path import daily_lesson
from ui.communication_path import CommunicationPathMixin, annotate_hanzi, review_date


class PracticeStudio(CommunicationPathMixin, QWidget):
    review_requested = Signal()
    mode_changed = Signal()
    daily_finished = Signal()
    extra_requested = Signal()

    def __init__(self, book, events, parent=None, *, config=None, service=None):
        super().__init__(parent)
        self.book = book
        self.config, self.service = config, service
        self.daily_start = None
        self.token = None
        self.job = None
        self.checked_reply = None
        self.stage = "home"
        self.revealed = False
        self.exercise = None
        self.prompt_cache = {}
        from core.preferences import read_json
        history = read_json("speaking-situations.json", {})
        self.recent = [x[:1200] for x in history.get("recent", []) if isinstance(x, str)][-10:] if isinstance(history, dict) else []
        self.variation = 0
        self.prompt_key = None
        if service:
            service.speaking_completed.connect(self.receive)
            if hasattr(service, "speaking_level"):
                service.speaking_level.connect(self.volume_changed)
        self.cards = []
        self.turn = 0
        self.target = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(14)
        self.progress = QProgressBar()
        self.progress.setObjectName('learningProgress')
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName('Practice session progress')
        layout.addWidget(self.progress)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        layout.addWidget(self.scroll, 1)
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        self.hero = QFrame()
        self.hero.setObjectName('practiceStudioHero')
        self.workspace = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self.workspace.setSpacing(20)
        body_layout.addLayout(self.workspace)
        self.workspace.addWidget(self.hero, 1, Qt.AlignmentFlag.AlignTop)
        hero_layout = QHBoxLayout(self.hero)
        hero_layout.setContentsMargins(22, 18, 22, 18)
        hero_layout.setSpacing(20)
        content = QVBoxLayout()
        content.setSpacing(7)
        content.setAlignment(Qt.AlignmentFlag.AlignTop)
        hero_layout.addLayout(content, 1)
        self.eyebrow = QLabel('TODAY’S SPEAKING PRACTICE')
        self.eyebrow.setObjectName('practiceStudioBadge')
        self.eyebrow.setWordWrap(True)
        self.title = QLabel('Put your saved words to work')
        self.title.setObjectName('learningPrompt')
        self.title.setWordWrap(True)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.reading = QLabel()
        self.reading.setObjectName('hint')
        self.reading.setWordWrap(True)
        self.reading.setTextFormat(Qt.TextFormat.PlainText)
        self.context = QLabel()
        self.context.setObjectName('practiceLessonContext')
        self.context.setWordWrap(True)
        self.context.setTextFormat(Qt.TextFormat.PlainText)
        self.description = QLabel('Say a reply aloud, then compare it with a saved expression.')
        self.description.setWordWrap(True)
        self.description.setObjectName('hint')
        self.description.setTextFormat(Qt.TextFormat.PlainText)
        self.answer = QLabel()
        self.answer.setTextFormat(Qt.TextFormat.PlainText)
        self.answer.setWordWrap(True)
        self.answer.setObjectName('learningAnswer')
        self.lesson_words = QLabel()
        self.lesson_words.setWordWrap(True)
        self.lesson_words.setTextFormat(Qt.TextFormat.PlainText)
        self.lesson_words.setObjectName('practiceLessonContext')
        self.reply_reading = QLabel()
        self.reply_reading.setWordWrap(True)
        self.reply_reading.setTextFormat(Qt.TextFormat.PlainText)
        self.reply_reading.setObjectName('hint')
        self.listen = ListenWidget(events, self)
        for widget in (self.eyebrow, self.title, self.reading, self.description, self.lesson_words, self.context, self.answer, self.listen):
            content.addWidget(widget)
        actions = QHBoxLayout()
        self.primary = QPushButton()
        self.primary.setObjectName('learningPrimary')
        self.primary.clicked.connect(self.advance)
        self.short = QPushButton('Just one reply')
        self.short.clicked.connect(lambda: self.start(1))
        self.hint = QPushButton('Give me a hint')
        self.hint.clicked.connect(self.show_hint)
        for button in (self.primary, self.short, self.hint):
            actions.addWidget(button)
        actions.addStretch()
        self.transcript = QLineEdit()
        self.transcript.setObjectName('practiceReply')
        self.transcript.setMaxLength(1000)
        self.transcript.setPlaceholderText('Type your reply or edit what the microphone heard')
        self.record = QPushButton('Record reply · 6 seconds')
        self.record.setObjectName('practiceRecord')
        self.record.clicked.connect(self.record_or_stop)
        self.check = QPushButton('Check')
        self.check.setToolTip('Check your reply locally')
        self.check.setAccessibleName('Check your reply locally')
        set_button_icon(self.check, 'check')
        self.check.setObjectName('practiceCheck')
        self.check.clicked.connect(lambda: self.request())
        self.transcript.textChanged.connect(self._reply_controls)
        self.transcript.textChanged.connect(self.update_reply_reading)
        self.transcript.textChanged.connect(self.clear_edited_feedback)
        self.feedback = QLabel()
        self.feedback.setObjectName('practiceCoach')
        self.feedback.setTextFormat(Qt.TextFormat.PlainText)
        self.feedback.setWordWrap(True)
        self.feedback.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        reply_actions = QHBoxLayout()
        reply_actions.addWidget(self.record)
        reply_actions.addWidget(self.check)
        reply_actions.addStretch()
        self.meter = QProgressBar()
        self.meter.setRange(0, 100)
        self.meter.setTextVisible(False)
        self.meter.setObjectName("learningProgress")
        self.meter.setAccessibleName("Microphone volume")
        content.addWidget(self.meter)
        self.reply_label = QLabel('Your reply')
        self.reply_label.setObjectName('learningCaption')
        self.reply_label.setBuddy(self.transcript)
        self.reply_label.hide()
        content.addWidget(self.reply_label)
        content.addWidget(self.transcript)
        content.addWidget(self.reply_reading)
        content.addLayout(reply_actions)
        content.addWidget(self.feedback)
        content.addLayout(actions)
        self.more = QPushButton('Another situation')
        self.more.clicked.connect(self.another)
        self.done = QPushButton('Done for today')
        self.done.clicked.connect(self.home)
        self.daily_extra = QPushButton('Keep practicing')
        self.daily_extra.clicked.connect(self.extra_requested.emit)
        compact_action(self.hint, 'lightbulb', 'Hint — reveal a small clue')
        compact_action(self.more, 'refresh', 'Another situation — practise a different context')
        compact_action(self.done, 'check', 'Done for today — return to Today')
        end_actions = QHBoxLayout()
        end_actions.addWidget(self.more)
        end_actions.addWidget(self.done)
        end_actions.addWidget(self.daily_extra)
        self.teach = QPushButton('Review expression')
        set_button_icon(self.teach, 'study')
        self.teach.setToolTip('Learn the expression again, with meaning and pronunciation')
        self.teach.clicked.connect(self.show_lesson)
        end_actions.addWidget(self.teach)
        end_actions.addStretch()
        content.addLayout(end_actions)
        self.choices = QWidget()
        self.study_layout = choices = QVBoxLayout(self.choices)
        choices.setContentsMargins(0, 0, 0, 0)
        self.speak_button = QPushButton('Saved-card speaking')
        self.speak_button.setObjectName('practiceStudioChoice')
        self.speak_button.setToolTip('Practise replies using your reviewed saved cards')
        set_button_icon(self.speak_button, 'mic')
        self.speak_button.clicked.connect(lambda: self.start(3))
        choices.addWidget(self.speak_button)
        self.setup_path(content, choices)
        layout.addWidget(self.conversation_footer)
        review = QPushButton('Browse review topics')
        review.setObjectName('practiceStudioChoice')
        review.clicked.connect(self.review_requested.emit)
        set_button_icon(review, 'bookmark')
        choices.addWidget(review)
        choices.addStretch()
        self.workspace.addWidget(self.choices, 0, Qt.AlignmentFlag.AlignTop)
        body_layout.addStretch()
        self.scroll.setWidget(body)
        self.home()

    def home(self):
        self.cancel()
        self.scroll.verticalScrollBar().setValue(0)
        self.path_home()
        self.daily_extra.hide()
        self.check.setText('Check')
        self.check.setToolTip('Check your reply locally')
        self.check.setAccessibleName('Check your reply locally')
        self.exercise = None
        self.stage = "home"
        for widget in (self.teach, self.lesson_words, self.reply_reading):
            widget.hide()
        for widget in (self.more, self.done, self.meter):
            widget.hide()
        for widget in (self.transcript, self.record, self.check, self.feedback):
            widget.hide()
        self.target = 0
        try:
            self.daily_cards = self.daily_selection()
        except (ValueError, OSError) as error:
            self.daily_cards = []
            self.speak_button.setToolTip(str(error))
        else:
            tip = 'Practise replies using your reviewed saved cards' if self.daily_cards else 'Save and review a card to practise speaking.'
            self.speak_button.setToolTip(tip)
        self.speak_button.setEnabled(bool(self.daily_cards))
        lesson, recall, upcoming = daily_lesson()
        self.eyebrow.setText('Mandarin · Indonesian guidance')
        self.title.setContentsMargins(0, 0, 0, 0)
        self.set_title_style('practiceTeachingExpression')
        self.description.setObjectName('practiceLessonMeaning')
        self.description.style().unpolish(self.description)
        self.description.style().polish(self.description)
        if recall:
            self.title.setText('Recall an expression')
            self.description.setText('Try a reply in a new situation before revealing the example.')
        elif lesson:
            self.title.setText(lesson['title'])
            self.description.setText('Learn one expression, then try it in a different situation.')
        else:
            self.title.setText('You’re caught up')
            self.description.setText(f'Next review · {review_date(upcoming)}')
        self.reading.hide()
        self.context.hide()
        self.choices.show()
        self.progress.hide()
        self.primary.setText('Start today’s practice')
        self.primary.setToolTip('Open today’s Mandarin exercise')
        set_button_icon(self.primary, 'chevron', 'primary')
        self.primary.setObjectName('learningPrimary')
        self.primary.style().unpolish(self.primary)
        self.primary.style().polish(self.primary)
        self.short.hide()
        self.primary.setVisible(lesson is not None)
        self.primary.setEnabled(lesson is not None)
        self.short.setEnabled(bool(self.daily_cards))
        self.hint.hide()
        self.answer.hide()
        self.listen.bind('', '')
        self.listen.hide()
        self.mode_changed.emit()

    def resizeEvent(self, event):
        wide = self.width() >= 690
        self.workspace.setDirection(QBoxLayout.Direction.LeftToRight if wide else QBoxLayout.Direction.TopToBottom)
        self.choices.setMaximumWidth(240 if wide else 16777215)
        super().resizeEvent(event)

    def set_title_style(self, name):
        self.title.setObjectName(name)
        self.title.style().unpolish(self.title)
        self.title.style().polish(self.title)

    def hideEvent(self, event):
        self.cancel()
        self.listen.stop()
        super().hideEvent(event)

    def cancel(self):
        if self.token:
            self.service.cancel(self.token)
            self.token = None
            self.feedback.clear()
        self.job = None
        self.primary.setEnabled(True)
        self.hint.setEnabled(True)
        self._reply_controls()

    def _reply_controls(self):
        ready = self.token is None
        ready = ready and self.stage in ("guided", "recall")
        self.record.setEnabled(ready or self.job == 'record')
        self.record.setText('Stop' if self.job == 'record' else 'Record')
        self.record.setToolTip('Stop recording and transcribe' if self.job == 'record' else 'Record a reply, up to six seconds')
        self.record.setAccessibleName(self.record.toolTip())
        set_button_icon(self.record, 'stop' if self.job == 'record' else 'mic', 'primary')
        self.check.setEnabled(ready and bool(self.transcript.text().strip()))
        if getattr(self, 'path_mode', False):
            attempted = ready and bool(self.transcript.text().strip())
            self.finish_conversation.setEnabled(attempted)
            self.path_help.setEnabled(attempted)
            self.path_independent.setEnabled(attempted and not self.path_helped)
            if not self.service:
                self.record.setEnabled(False)
                self.check.setEnabled(False)

    def request(self, record=False):
        if not self.service or self.token or not self.target:
            return
        card = self.cards[self.turn]
        reply = self.transcript.text().strip()
        if not record and not reply:
            self.feedback.setText('Enter or record a reply first.')
            return
        if self.path_mode and not record and sum(char.isalpha() for char in reply) < 2:
            self.checked_reply = reply
            self.feedback.setText(annotate_hanzi(
                f'“{reply}” belum menyampaikan maksudmu. Coba ucapkan atau ketik permintaan lengkap, atau buka contoh.'))
            return
        self.listen.stop()
        token = uuid4().hex
        payload = {'language': card.get('source_language', ''), 'reply': reply,
                   'meaning': card['target_text'][:1000], 'example': card['native_text'][:1000],
                   'exercise': self.exercise or {},
                   'explanation_language': getattr(self.config, 'analysis_explanation_language', 'id')}
        request_config = self.config
        if self.path_mode:
            from dataclasses import replace
            request_config = replace(self.config, analysis_explanation_language='id')
            payload['explanation_language'] = 'id'
        if not self.service.speaking(token, request_config, payload, record=record):
            self.feedback.setText('Recording is unavailable while the model or live listening is in use.' if record
                                  else 'Local AI is busy. You can finish without feedback.')
            return
        self.token = token
        self.job = 'record' if record else 'feedback'
        self.checked_reply = None if record else reply
        self.meter.setVisible(record)
        self.meter.setValue(0)
        self.feedback.setText('Recording for 6 seconds, then transcribing…' if record else 'Checking your reply locally…')
        for button in (self.record, self.check, self.primary):
            button.setEnabled(False)
        self._reply_controls()

    def clear_edited_feedback(self):
        if self.checked_reply is not None and self.transcript.text().strip() != self.checked_reply:
            self.checked_reply = None
            self.feedback.clear()

    def receive(self, token, result):
        if token != self.token:
            return
        job = self.job
        self.token = None
        self.job = None
        self.meter.hide()
        self.cancel()
        if job == 'prompt':
            if result.get('error'):
                self.use_saved_exercise()
            else:
                self.exercise = result
                self.prompt_cache[self.prompt_key] = result
                while len(self.prompt_cache) > 30:
                    del self.prompt_cache[next(iter(self.prompt_cache))]
                self.recent.append(result['situation'])
                self.recent = self.recent[-10:]
                from core.preferences import write_json
                try:
                    write_json('speaking-situations.json', {'recent': self.recent})
                except OSError:
                    pass
                self.apply_exercise()
                self.animate_feedback(self.title)
            self._reply_controls()
        elif 'transcript' in result:
            self.transcript.setText(result['transcript'])
            self.feedback.setText('Edit the transcript if it misheard you.')
        else:
            if job == 'feedback' and self.transcript.text().strip() != self.checked_reply:
                self.checked_reply = None
                self.feedback.clear()
                return
            feedback = result.get('error') or result.get('feedback') or 'No feedback was returned.'
            verdict = {'fits': 'Fits the situation', 'partly_fits': 'Partly fits',
                       'misses_intent': 'Misses the requested intent'}.get(result.get('verdict'))
            if verdict and not result.get('error'):
                feedback = f'Local AI · {verdict}\n{feedback}'
            self.feedback.setText(annotate_hanzi(feedback) if self.path_mode else feedback)
            if result.get('correction'):
                meaning = result.get('correction_meaning') or ''
                if self.path_mode:
                    meaning = annotate_hanzi(meaning)
                self.feedback.setText(self.feedback.text() + '\n\n' + '\n'.join(filter(None, (
                    result['correction'], result.get('correction_reading'), meaning))))
            if not result.get('error') and not self.path_mode:
                self.remember_attempt()
            if self.path_mode and not result.get('error'):
                self.path_support_used()
            self.more.setVisible(not self.path_mode)
            self.done.setVisible(not self.path_mode)
            self.animate_feedback(self.feedback)

    def animate_feedback(self, widget):
        from PySide6.QtCore import QSettings
        if QSettings('HKEY_CURRENT_USER\\Control Panel\\Desktop\\WindowMetrics', QSettings.Format.NativeFormat).value('MinAnimate', '1') == '0':
            return
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b'opacity', widget)
        animation.setDuration(180)
        animation.setStartValue(0.35)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation = animation
        animation.start()

    def volume_changed(self, value):
        if self.job == 'record':
            self.meter.setValue(value)

    def record_or_stop(self):
        if self.job == 'record' and self.service and self.service.worker:
            self.service.worker.record_stop.set()
            self.record.setEnabled(False)
            self.record.setText('Transcribing…')
        else:
            self.request(record=True)

    def another(self):
        self.variation += 1
        self.render_turn()

    def prepare_prompt(self):
        if not self.service:
            self.use_saved_exercise()
            return
        from ml.speaking_practice import TASKS
        card = self.cards[self.turn]
        task = TASKS[(date.today().toordinal() + self.turn + self.variation) % len(TASKS)]
        previous = getattr(self, 'previous_reply', '').strip()
        if task == 'Continue a conversation' and not previous:
            task = 'Reply naturally'
        self.eyebrow.setText(task.upper())
        self.prompt_key = (card['id'], card['native_text'], card['target_text'], date.today().isoformat(), task, self.variation, getattr(self.config, 'analysis_explanation_language', 'id'))
        if self.prompt_key in self.prompt_cache:
            self.exercise = self.prompt_cache[self.prompt_key]
            self.apply_exercise()
            return
        payload = {'task': task, 'language': card.get('source_language'),
                   'expression': card['native_text'][:1000], 'meaning': card['target_text'][:1000],
                   'context': (card.get('example_sentence') or card.get('usage') or '')[:1000],
                   'previous_reply': previous[:1000], 'recent_situations': self.recent}
        token = uuid4().hex
        if not self.service.speaking(token, self.config, payload, prompt=True):
            self.feedback.setText('Local AI is busy. Wait for current tasks, then retry the lesson.')
            self.primary.setText('Retry lesson')
            self.primary.setEnabled(True)
            return
        self.token, self.job = token, 'prompt'
        self.feedback.setText(self.message('Menyiapkan penjelasan dan latihan lokal…', 'Preparing your lesson and guided exercise locally…'))
        self.primary.setEnabled(False)
        self.hint.setEnabled(False)
        self._reply_controls()

    def use_saved_exercise(self):
        from ml.phonetics import phonetics_auto
        card = self.cards[self.turn]
        expression = card['native_text'].strip()
        meaning = card['target_text']
        starter = expression[:2] + '…' if len(expression) > 2 else ''
        self.exercise = {
            'situation': meaning,
            'instruction': self.message('Ucapkan kalimat ini dalam bahasa yang sedang kamu pelajari.',
                                        'Say this in the language you are learning.'),
            'example': expression,
            'example_reading': card.get('native_phonetics') or phonetics_auto(expression),
            'example_meaning': meaning,
            'starter': starter,
            'starter_reading': phonetics_auto(starter),
            'hint': starter or self.message('Dengarkan contoh ucapannya.', 'Listen to the example.'),
        }
        self.apply_exercise()
        self.feedback.setText(self.message('Latihan ini memakai kalimat tersimpanmu. Ucapkan, lalu bandingkan dengan contoh.',
                                            'This round uses your saved sentence. Say it aloud, then compare with the example.'))

    def daily_selection(self):
        cards = [card for card in self.book.items()
                 if card.get('reviewed_by_user') and card.get('native_text')
                 and card.get('target_text')]
        if not cards:
            return []
        offset = date.today().toordinal() % len(cards)
        ordered = cards[offset:] + cards[:offset]
        language = ordered[0].get('source_language')
        return [card for card in ordered if card.get('source_language') == language]

    def start(self, count):
        self.path_home()
        self.cards = self.daily_cards[:count]
        if not self.cards:
            self.home()
            return
        self.target = len(self.cards)
        self.primary.show()
        self.turn = 0
        self.render_turn()

    def render_turn(self):
        self.cancel()
        self.exercise = None
        self.more.show()
        self.done.show()
        self.meter.hide()
        card = self.cards[self.turn]
        self.choices.hide()
        self.reading.hide()
        self.context.hide()
        self.set_title_style('practiceSituation')
        self.description.setObjectName('practiceInstruction')
        self.description.style().unpolish(self.description)
        self.description.style().polish(self.description)
        self.progress.setRange(0, self.target)
        self.progress.setValue(self.turn + 1)
        self.progress.show()
        self.mode_changed.emit()
        self.eyebrow.setText(f'REPLY {self.turn + 1} OF {self.target}')
        self.title.setContentsMargins(14, 12, 14, 12)
        self.title.setText('How would you say this?')
        self.description.setTextFormat(Qt.TextFormat.PlainText)
        self.description.setText(card['target_text'])
        self.answer.hide()
        self.listen.bind('', '')
        self.listen.hide()
        self.primary.setText('Example')
        self.primary.setToolTip('Reveal a possible reply and pronunciation')
        set_button_icon(self.primary, 'conversation', 'normal' if self.service else 'primary')
        self.primary.setObjectName('practiceReveal' if self.service else 'learningPrimary')
        self.primary.style().unpolish(self.primary)
        self.primary.style().polish(self.primary)
        self.short.hide()
        self.hint.show()
        self.previous_reply = self.transcript.text()
        self.transcript.clear()
        self._reply_controls()
        self.feedback.clear()
        for widget in (self.transcript, self.record, self.check, self.feedback):
            widget.setVisible(bool(self.service))
        self.stage = 'lesson'
        self.show_lesson()
        self.prepare_prompt()

    def show_hint(self):
        if self.path_mode:
            self.path_support_used()
            self.answer.setText(annotate_hanzi(self.exercise['hint']))
            self.answer.show()
            self.animate_feedback(self.answer)
            return
        text = self.cards[self.turn]['native_text'].strip()
        self.answer.setText(self.exercise['hint'] if self.exercise else text[:2] + '…')
        self.answer.show()
        self.animate_feedback(self.answer)

    def message(self, indonesian, english):
        return indonesian if getattr(self.config, 'analysis_explanation_language', 'id') == 'id' else english

    def update_reply_reading(self):
        from ml.phonetics import phonetics_auto
        self.reply_reading.setText(phonetics_auto(self.transcript.text()))
        self.reply_reading.setVisible(bool(self.reply_reading.text()) and self.stage in ('guided', 'recall'))

    def apply_exercise(self):
        self.feedback.clear()
        from core.preferences import read_json
        attempts = read_json('speaking-learning.json', {})
        last = attempts.get(self.cards[self.turn]['id']) if isinstance(attempts, dict) else None
        # Recalling later is opt-in practice support, never a claim of mastery or a card grade.
        if isinstance(last, str) and last < date.today().isoformat():
            self.show_guided(recall=True)
        else:
            self.show_lesson()

    def remember_attempt(self):
        from core.preferences import read_json, write_json
        state = read_json('speaking-learning.json', {})
        if not isinstance(state, dict):
            return
        state[self.cards[self.turn]['id']] = date.today().isoformat()
        try:
            write_json('speaking-learning.json', dict(list(state.items())[-1000:]))
        except OSError:
            self.feedback.setText(self.feedback.text() + '\nPractice history could not be saved.')

    def show_lesson(self):
        if self.token and self.job != 'prompt':
            self.cancel()
        if not self.target:
            return
        self.listen.stop()
        self.scroll.verticalScrollBar().setValue(0)
        self.stage = 'lesson'
        card = self.cards[self.turn]
        lesson = self.exercise or {}
        self.eyebrow.setText('Learn the expression')
        self.title.setContentsMargins(0, 0, 0, 0)
        self.set_title_style('practiceTeachingExpression')
        self.title.setText(card['native_text'])
        from ml.phonetics import phonetics_auto
        self.reading.setText(card.get('native_phonetics') or phonetics_auto(card['native_text']))
        self.reading.setVisible(bool(self.reading.text()))
        self.description.setText(lesson.get('meaning') or card['target_text'])
        self.context.setText(lesson.get('usage') or card.get('usage') or '')
        self.context.setVisible(bool(self.context.text()))
        rows = [' · '.join(filter(None, (w['word'], w.get('reading'), w['meaning']))) for w in lesson.get('words', [])]
        self.lesson_words.setText('\n'.join(rows))
        self.lesson_words.setVisible(bool(rows))
        self.listen.bind(card['native_text'], card.get('source_language', ''))
        self.listen.show()
        for widget in (self.transcript, self.record, self.check, self.reply_reading, self.meter, self.answer, self.hint, self.teach, self.more):
            widget.hide()
        self.done.show()
        self.primary.setText('Try a reply')
        self.primary.setToolTip('Try with help after reading the lesson')
        self.primary.setObjectName('learningPrimary')
        set_button_icon(self.primary, 'chevron', 'primary')
        self.primary.style().unpolish(self.primary)
        self.primary.style().polish(self.primary)
        self.primary.setEnabled(bool(self.exercise))
        self.feedback.show()
        self._reply_controls()
        if self.path_mode:
            self.decorate_path_lesson()

    def show_guided(self, recall=False):
        if not self.exercise:
            return
        self.listen.stop()
        self.scroll.verticalScrollBar().setValue(0)
        self.stage = 'recall' if recall else 'guided'
        self.revealed = False
        self.eyebrow.setText('Recall the expression' if recall else 'Guided reply')
        self.set_title_style('practiceSituation')
        self.title.setContentsMargins(14, 12, 14, 12)
        self.title.setText(self.exercise['situation'])
        self.description.setText(self.exercise['instruction'])
        self.reading.hide()
        self.context.hide()
        if not recall and not self.path_mode:
            # Keep the expression anchored while the situation supplies reply context.
            card = self.cards[self.turn]
            self.set_title_style('practiceTeachingExpression')
            self.title.setContentsMargins(0, 0, 0, 0)
            self.title.setText(card['native_text'])
            from ml.phonetics import phonetics_auto
            self.reading.setText(card.get('native_phonetics') or phonetics_auto(card['native_text']))
            self.reading.setVisible(bool(self.reading.text()))
            self.description.setText(self.exercise.get('meaning') or card['target_text'])
            self.context.setText('Situation\n' +
                                 self.exercise['situation'] + '\n' + self.exercise['instruction'])
            self.context.show()
        self.lesson_words.setVisible(not recall and bool(self.lesson_words.text()))
        self.answer.setText('\n'.join(filter(None, (self.exercise['starter'], self.exercise.get('starter_reading')))))
        self.answer.setVisible(not recall and bool(self.answer.text()))
        self.listen.hide()
        self.primary.setText('Example')
        self.primary.setEnabled(not self.token)
        self.primary.setToolTip('Show a possible reply, pronunciation and meaning')
        self.primary.setObjectName('practiceReveal')
        set_button_icon(self.primary, 'conversation')
        self.primary.style().unpolish(self.primary)
        self.primary.style().polish(self.primary)
        for widget in (self.transcript, self.record, self.check, self.feedback, self.hint, self.teach, self.more):
            widget.show()
        if not self.service:
            for widget in (self.record, self.check, self.more):
                widget.hide()
        self.teach.setText('Review expression')
        self._reply_controls()
        self.update_reply_reading()
        if self.path_mode:
            self.decorate_path_guided(recall)

    def advance(self):
        if self.path_mode and self.stage == 'path_summary':
            self.home()
            return
        if self.path_mode and self.stage in ('guided', 'recall'):
            self.path_support_used()
            self.answer.setText('\n'.join((self.exercise['example'], self.exercise['example_reading'], self.exercise['example_meaning'])))
            self.answer.show()
            self.listen.bind(self.exercise['example'], 'zh')
            self.listen.show()
            return
        if not self.target:
            if self.daily_start:
                self.daily_start()
            else:
                self.start_daily_path()
        elif not self.exercise:
            self.prepare_prompt()
        elif self.stage == 'lesson':
            self.show_guided()
        elif not self.revealed:
            self.revealed = True
            example = self.exercise['example']
            self.answer.setText('\n'.join(filter(None, (example, self.exercise.get('example_reading'), self.exercise.get('example_meaning')))))
            self.answer.show()
            self.listen.bind(example, self.cards[self.turn].get('source_language', ''))
            self.listen.show()
            self.primary.setText('Next' if self.turn + 1 < self.target else 'Finish')
            set_button_icon(self.primary, 'chevron' if self.turn + 1 < self.target else 'check')
        elif self.turn + 1 < self.target:
            self.turn += 1
            self.render_turn()
        else:
            self.home()
