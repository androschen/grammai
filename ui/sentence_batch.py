"""Explicit local generation and checked, atomic sentence-card saving."""
from copy import deepcopy
from dataclasses import replace
from uuid import uuid4
from PySide6.QtCore import Qt,QTimer,Signal
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QLineEdit,QScrollArea,QFrame,QCheckBox
from ui.controls import WheelSafeComboBox
from ui.copyable_text import CopyableLabel
from ui.icons import icon_button
from core.practice_topics import TOPICS,PracticeTopics
from ml.sentence_generation import generation_input

LANGUAGES=[('Chinese','zh'),('Thai','th'),('English','en'),('Indonesian','id')]

class SentenceBatch(QWidget):
    back_requested=Signal()
    saved=Signal(object)
    def __init__(self,config,book,events,service,parent=None):
        super().__init__(parent);self.config,self.book,self.events,self.service=config,book,events,service
        self.token=None;self.pending=None;self.payload=None;self.rows=[];self.claimed=False;self.disposed=False
        box=QVBoxLayout(self);box.setContentsMargins(8,8,8,8);box.setSpacing(12)
        header=QHBoxLayout();back=icon_button('back','Back to topic decks',self);back.clicked.connect(self.back_requested.emit);header.addWidget(back)
        title=QLabel('Add new sentence cards');title.setObjectName('field');header.addWidget(title,1);box.addLayout(header)
        selectors=QHBoxLayout();self.deck=WheelSafeComboBox();self.deck.setMinimumContentsLength(9);self.deck.setSizeAdjustPolicy(WheelSafeComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.language=WheelSafeComboBox();self.target=WheelSafeComboBox()
        for key,(name,_) in TOPICS.items():
            if key!='personal':self.deck.addItem(name,key)
        for label,key in LANGUAGES:self.language.addItem(label,key);self.target.addItem(label,key)
        self.deck.setAccessibleName('New sentence deck');self.language.setAccessibleName('Learning language');self.target.setAccessibleName('Meaning language')
        selectors.addWidget(self.deck,2);selectors.addWidget(self.language,1);selectors.addWidget(QLabel('→'));selectors.addWidget(self.target,1);box.addLayout(selectors)
        self.topic=QLineEdit();self.topic.setMaxLength(80);self.topic.setPlaceholderText('Situation, e.g. asking a colleague to explain a task');self.topic.setAccessibleName('Sentence situation');box.addWidget(self.topic)
        caption=QLabel('Local Qwen drafts · Select only sentences and meanings you have checked.');caption.setObjectName('hint');caption.setWordWrap(True);box.addWidget(caption)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        body=QWidget();self.drafts=QVBoxLayout(body);self.drafts.setContentsMargins(0,0,0,0);self.drafts.setAlignment(Qt.AlignmentFlag.AlignTop);self.scroll.setWidget(body);box.addWidget(self.scroll,1)
        self.status=QLabel();self.status.setWordWrap(True);self.status.setObjectName('hint');self.status.setTextFormat(Qt.TextFormat.PlainText);box.addWidget(self.status)
        actions=QHBoxLayout();self.prepare=QPushButton('Prepare 5 sentences');self.prepare.clicked.connect(self.request);actions.addWidget(self.prepare)
        self.cancel=QPushButton('Cancel');self.cancel.clicked.connect(self.cancel_request);self.cancel.hide();actions.addWidget(self.cancel);actions.addStretch()
        self.add=QPushButton('Add to deck');self.add.setObjectName('learningPrimary');self.add.clicked.connect(self.commit);self.add.setEnabled(False);actions.addWidget(self.add);box.addLayout(actions)
        self.timer=QTimer(self);self.timer.setInterval(250);self.timer.timeout.connect(self.try_request)
        if service:service.sentences_completed.connect(self.completed)
        for control in (self.deck,self.language,self.target):control.currentIndexChanged.connect(self.invalidate)
        self.topic.textChanged.connect(self.invalidate)
    def open_deck(self,deck,language=''):
        if self.token or self.pending:return
        self.deck.setCurrentIndex(max(0,self.deck.findData(deck)));self.language.setCurrentIndex(max(0,self.language.findData(language or 'zh')))
        target=self.config.analysis_explanation_language
        if target==self.language.currentData():target='en' if target!='en' else 'id'
        self.target.setCurrentIndex(max(0,self.target.findData(target)))
        if not self.topic.text():self.topic.setText(dict(food='Ordering food',travel='Asking directions',work='Asking a colleague for help',everyday='Making plans with friends').get(deck,'Everyday conversation'))
    def _claim(self):
        if self.events and not self.claimed:
            self.events.setProperty('learning_explanation_pending',int(self.events.property('learning_explanation_pending') or 0)+1);self.claimed=True
    def _release(self):
        if self.claimed and self.events:self.events.setProperty('learning_explanation_pending',max(0,int(self.events.property('learning_explanation_pending') or 0)-1))
        self.claimed=False
    def invalidate(self,*args):
        if self.token or self.pending:self.cancel_request()
        self.payload=None
        for row in self.rows:row['check'].setChecked(False)
        self.add.setEnabled(False)
        if self.rows:self.status.setText('Configuration changed. Prepare new drafts for this topic and language.')
    def request(self):
        if self.token or self.pending or self.disposed:return
        if not self.service:self.status.setText('Set up the local learning assistant in Settings → Models first.');return
        try:
            payload=generation_input(dict(deck=self.deck.currentData(),topic=self.topic.text(),language=self.language.currentData(),target=self.target.currentData(),
                exclude=[x.get('native_text','') for x in self.book.items() if x.get('source_language')==self.language.currentData()]))
        except (ValueError,OSError) as exc:self.status.setText(str(exc));return
        if self.events and self.events.property('local_translation_owned'):
            self.status.setText('Pause context-aware live translation, then prepare with its local model.');return
        self.payload=None;self.pending=payload;self._claim();self.prepare.setEnabled(False);self.cancel.show();self.add.setEnabled(False)
        self.status.setText('Waiting for the current local AI task…');self.timer.start();self.try_request()
    def try_request(self):
        if not self.pending or self.disposed:return
        if self.service.closing:self.cancel_request();return
        token='sentences-'+uuid4().hex
        try:accepted=self.service.prepare_sentences(token,replace(self.config),self.pending)
        except (ValueError,OSError) as exc:self.cancel_request();self.status.setText(str(exc));return
        if accepted:
            self.token=token;self.request_payload=deepcopy(self.pending);self.pending=None;self.timer.stop();self.status.setText('Preparing five short sentence drafts locally…')
    def completed(self,token,value):
        if token!=self.token or self.disposed:return
        self.token=None;self._release();self.prepare.setEnabled(True);self.cancel.hide()
        if 'error' in value:self.status.setText('Could not prepare drafts: '+str(value['error']));return
        self.payload=deepcopy(self.request_payload)
        while self.drafts.count():
            widget=self.drafts.takeAt(0).widget()
            if widget:widget.deleteLater()
        self.rows=[]
        for value in value['sentences']:
            frame=QFrame();frame.setObjectName('dictionarySection');row_box=QVBoxLayout(frame)
            check=QCheckBox('I checked this sentence and meaning');row_box.addWidget(check)
            text=QLineEdit(value['text']);text.setMaxLength(180);text.setAccessibleName('Draft sentence');row_box.addWidget(text)
            meaning=QLineEdit(value['meaning']);meaning.setMaxLength(500);meaning.setAccessibleName('Draft meaning');row_box.addWidget(meaning)
            notes=QLineEdit();notes.setMaxLength(4000);notes.setPlaceholderText('Your notes (optional)');notes.setAccessibleName('Draft notes');row_box.addWidget(notes)
            why=CopyableLabel(value['explanation']['why']);why.setWordWrap(True);why.setObjectName('hint');row_box.addWidget(why)
            from ml.phonetics import phonetics_auto
            pronunciation=CopyableLabel(phonetics_auto(value['text']) if self.payload['language'] in ('zh','th') else '');pronunciation.setWordWrap(True);pronunciation.setObjectName('hint');row_box.insertWidget(2,pronunciation)
            detail_toggle=QPushButton('Word breakdown');detail_toggle.setCheckable(True);row_box.addWidget(detail_toggle)
            details=CopyableLabel('\n'.join(w['text']+(' · '+w['pronunciation'] if w.get('pronunciation') else '')+' — '+w['meaning']+' · '+w['reason'] for w in value['explanation']['words']));details.setWordWrap(True);row_box.addWidget(details);details.hide();detail_toggle.toggled.connect(details.setVisible)
            self.drafts.addWidget(frame);row=dict(check=check,text=text,meaning=meaning,notes=notes,value=deepcopy(value),details=details,toggle=detail_toggle,pronunciation=pronunciation,why=why);self.rows.append(row)
            check.toggled.connect(self.selection_changed)
            for editor in (text,meaning):editor.textChanged.connect(lambda *args,row=row:self.draft_changed(row))
        self.status.setText('AI drafts · Check meanings before saving. Edited cards can get a fresh explanation in card details.')
    def draft_changed(self,row):
        row['check'].setChecked(False)
        unchanged=(row['text'].text().strip(),row['meaning'].text().strip())==(row['value']['text'],row['value']['meaning'])
        row['toggle'].setEnabled(unchanged);row['pronunciation'].setVisible(unchanged and bool(row['pronunciation'].text()))
        if not unchanged:row['toggle'].setChecked(False)
        row['why'].setText(row['value']['explanation']['why'] if unchanged else 'Edited draft · Request a fresh explanation in card details after saving.')

    def selection_changed(self,*args):self.add.setEnabled(bool(self.payload and not (self.token or self.pending) and any(r['check'].isChecked() for r in self.rows)))
    def commit(self):
        if not self.payload or self.token or self.pending:return
        drafts=[]
        for row in self.rows:
            if not row['check'].isChecked():continue
            text=row['text'].text().strip();meaning=row['meaning'].text().strip();value=row['value']
            drafts.append(dict(text=text,meaning=meaning,notes=row['notes'].text(),checked=True,
                explanation=value['explanation'] if (text,meaning)==(value['text'],value['meaning']) else None))
        try:result=PracticeTopics(self.book).add_generated(self.payload['deck'],self.payload['topic'],self.payload['language'],self.payload['target'],drafts)
        except (ValueError,OSError) as exc:self.status.setText(str(exc));return
        for row in self.rows:row['check'].setChecked(False)
        self.status.setText(str(len(result['saved']))+' cards saved; '+str(result['skipped'])+' duplicates skipped. New cards follow your daily limit.')
        if self.events and result['saved']:self.events.card_saved.emit(result['saved'][0])
        self.saved.emit(result)
    def cancel_request(self):
        if self.token and self.service:self.service.cancel(self.token)
        self.timer.stop();self.token=None;self.pending=None;self._release();self.prepare.setEnabled(True);self.cancel.hide();self.selection_changed()
    def dispose(self):
        if self.disposed:return
        self.disposed=True;self.cancel_request()
        if self.service:
            try:self.service.sentences_completed.disconnect(self.completed)
            except (TypeError,RuntimeError):pass
