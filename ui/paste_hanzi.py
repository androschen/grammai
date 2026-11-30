"""Generate and review a card from text explicitly pasted by the learner."""
from dataclasses import replace
from uuid import uuid4

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QScrollArea, QVBoxLayout,
)

from core.events import SubtitleUpdate
from ml.card_explanation import validate_learning
from ml.phonetics import contains_cjk, phonetics_auto
from ui.card_explanation import CardExplanationWidget
from ui.theme import style_for


class PasteHanziDialog(QDialog):
    saved = Signal(object)

    def __init__(self, config, book, events, service, parent=None):
        super().__init__(parent)
        self.config = replace(config, analysis_explanation_language='id')
        self.book, self.events, self.service = book, events, service
        self.token = None
        self.preview = None
        self.setObjectName('learningDeck')
        self.setStyleSheet(style_for(config.theme))
        self.setWindowTitle('Add Card')
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        area = parent.window().size() if parent else self.screen().availableGeometry().size()
        self.preview_size = (min(790,max(420,area.width()-32)),min(660,max(370,area.height()-72)))
        self.resize(self.preview_size[0],270)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        label = QLabel('Copied text')
        layout.addWidget(label)
        row = QHBoxLayout()
        self.source = QPlainTextEdit()
        self.source.setPlaceholderText('Paste a Mandarin word or sentence')
        self.source.setFixedHeight(66)
        label.setBuddy(self.source)
        row.addWidget(self.source, 1)
        paste = QPushButton('Paste')
        paste.clicked.connect(self.paste)
        row.addWidget(paste, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(row)
        self.reading = QLabel()
        self.reading.setObjectName('learningPronunciation')
        self.reading.setWordWrap(True)
        self.reading.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.reading)
        context_label = QLabel('Context (optional)')
        layout.addWidget(context_label)
        self.context = QLineEdit()
        self.context.setMaxLength(160)
        self.context.setPlaceholderText('For example, obrolan game')
        context_label.setBuddy(self.context)
        layout.addWidget(self.context)
        self.meaning_label = QLabel('Indonesian meaning')
        layout.addWidget(self.meaning_label)
        self.meaning = QLineEdit()
        self.meaning.setMaxLength(1600)
        self.meaning_label.setBuddy(self.meaning)
        layout.addWidget(self.meaning)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.breakdown = CardExplanationWidget(show_sentence_meaning=False,compact=True)
        self.scroll.setWidget(self.breakdown)
        layout.addWidget(self.scroll, 1)

        self.status = QLabel()
        self.status.setObjectName('hint')
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        source_note = QLabel('Mandarin → Indonesian · Local AI')
        source_note.setObjectName('hint')
        source_note.setWordWrap(True)
        actions.addWidget(source_note, 1)
        self.generate = QPushButton('Generate preview')
        self.generate.clicked.connect(self.generate_preview)
        actions.addWidget(self.generate)
        self.save = QPushButton('Save card')
        self.save.setObjectName('learningPrimary')
        self.save.clicked.connect(self.save_card)
        actions.addWidget(self.save)
        layout.addLayout(actions)

        if service:
            service.phrase_completed.connect(self.receive)
        self.source.textChanged.connect(self.inputs_changed)
        self.context.textChanged.connect(self.inputs_changed)
        self.meaning.textChanged.connect(self.update_controls)
        clipboard = QApplication.clipboard().text().strip()
        if contains_cjk(clipboard) and len(clipboard)<=120:
            self.source.setPlainText(clipboard)
        self.inputs_changed()
        self.source.setFocus()

    def paste(self):
        self.source.setPlainText(QApplication.clipboard().text().strip())
        self.source.setFocus()

    def inputs_changed(self):
        self.cancel_request()
        self.preview = None
        text = self.source.toPlainText().strip()
        valid = 0<len(text)<=120 and contains_cjk(text)
        self.reading.setText(phonetics_auto(text) if valid else '')
        self.reading.setVisible(bool(self.reading.text()))
        if not self.service:
            self.status.setText('Local AI is unavailable.')
        elif len(text)>120:
            self.status.setText('Keep each card to 120 characters. Paste a shorter passage.')
        elif text and not valid:
            self.status.setText('Paste text that contains Hanzi.')
        else:
            self.status.setText('')
        self.update_controls()

    def update_controls(self):
        text = self.source.toPlainText().strip()
        shown = self.preview is not None
        self.meaning_label.setVisible(shown)
        self.meaning.setVisible(shown)
        self.scroll.setVisible(shown)
        self.save.setVisible(shown)
        self.save.setEnabled(shown and not self.token and bool(self.meaning.text().strip()))
        self.generate.setText('Regenerate' if shown else 'Generate preview')
        button_style = '' if shown else 'learningPrimary'
        if self.generate.objectName() != button_style:
            self.generate.setObjectName(button_style)
            self.generate.style().unpolish(self.generate)
            self.generate.style().polish(self.generate)
        self.generate.setEnabled(bool(self.service and not self.token and 0<len(text)<=120 and contains_cjk(text)))

    def generate_preview(self):
        if not self.generate.isEnabled():
            return
        text = self.source.toPlainText().strip()
        payload = dict(phrase=text, sentence=text, language='zh', original_language='zh',
                       pasted_text=True, study_context=self.context.text().strip())
        token = 'paste-hanzi-'+uuid4().hex
        try:
            accepted = self.service.explain(token,self.config,dict(payload,refresh=self.preview is not None))
        except (OSError,ValueError) as exc:
            self.status.setText(str(exc))
            return
        if not accepted:
            live = self.events and self.events.property('local_translation_owned')
            self.status.setText('Pause context-aware live translation, then try again.' if live else
                                'Local AI is busy. Try again when the current task finishes.')
            return
        self.token = token
        self.request_payload = payload
        self.status.setText('Generating a preview locally…')
        self.update_controls()

    def receive(self, token, result):
        if token != self.token:
            return
        self.token = None
        try:
            if 'error' in result:
                raise ValueError(result['error'])
            payload = self.request_payload
            value = validate_learning(result,payload)
            if value['source'] != payload['sentence']:
                raise ValueError('The preview covered only part of the pasted text. Try a shorter passage.')
        except ValueError as exc:
            self.status.setText(str(exc))
            self.update_controls()
            return
        self.preview = value
        self.resize(*self.preview_size)
        self.meaning.setText(value['sentence_meaning'])
        self.breakdown.set_data(value,payload)
        self.scroll.verticalScrollBar().setValue(0)
        self.status.setText('Local AI draft · Source: pasted text')
        self.update_controls()

    def save_card(self):
        if not self.save.isEnabled():
            return
        text = self.source.toPlainText().strip()
        meaning = self.meaning.text().strip()
        update = SubtitleUpdate(phonetics_auto(meaning),meaning,text,phonetics_auto(text),
                                source_language='zh',target_language='id')
        explanation = dict(self.preview,sentence_meaning=meaning)
        try:
            item = self.book.save(update,reviewed=True,pasted_explanation=explanation,
                                  study_context=self.context.text().strip())
        except (OSError,ValueError) as exc:
            self.status.setText(f'Could not save the card. {exc}')
            return
        self.saved.emit(item)
        self.accept()

    def cancel_request(self):
        if self.token:
            self.service.cancel(self.token)
            self.token = None

    def done(self, result):
        self.cancel_request()
        super().done(result)
