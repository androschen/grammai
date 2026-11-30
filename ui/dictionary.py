"""Reading-first personal dictionary inside the existing learning workspace."""
from html import escape
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QTextDocument, QAbstractTextDocumentLayout
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QListWidget,
    QListWidgetItem,QStackedWidget,QScrollArea,QFrame,QPushButton,QPlainTextEdit,
    QStyledItemDelegate)
from ui.controls import WheelSafeComboBox
from ui.copyable_text import CopyableLabel
from ui.icons import icon_button
from core.dictionary import Dictionary
from core.card_time import saved_time


class DictionaryRow(QStyledItemDelegate):
    def doc(self,index,width):
        from ui.learning_style import learning_palette
        c=learning_palette(self.parent());item=index.data(Qt.ItemDataRole.UserRole) or {}
        count=len(item.get('dictionary_examples_view',[]))
        badge={'zh':'CN','th':'TH','en':'EN','id':'ID'}.get(item.get('source_language'),'?')
        doc=QTextDocument();doc.setDocumentMargin(0);doc.setDefaultFont(self.parent().font())
        doc.setDefaultStyleSheet('body {color:'+c['ink']+';}')
        pron=item.get('native_phonetics','')
        example=(item.get('dictionary_examples_view') or [{}])[0].get('sentence','')
        expression='<span style="font-size:19px;font-weight:600">'+escape(item.get('native_text',''))+'</span> &nbsp; <span style="font-size:10px;color:'+c['muted']+'">'+badge+'</span>'
        if pron:expression+='<br><span style="font-size:12px;color:'+c['muted']+'">'+escape(pron)+'</span>'
        meaning=escape(item.get('target_text',''))+'<br><span style="font-size:12px;color:'+c['muted']+'">'+escape(example[:160])+'</span>'
        meta='<span style="font-size:11px;color:'+c['muted']+'">'+str(count)+' examples<br>'+escape(saved_time(item.get('saved_at'))[0])+' &nbsp; ›</span>'
        if width>=620:
            html='<table width="100%" cellspacing="0" cellpadding="6"><tr><td width="31%">'+expression+'</td><td width="49%">'+meaning+'</td><td width="20%" align="right">'+meta+'</td></tr></table>'
        else:html=expression+'<br>'+meaning+'<br>'+meta
        doc.setHtml('<body>'+html+'</body>')
        doc.setTextWidth(max(100,width-26));return doc
    def sizeHint(self,option,index):
        width=self.parent().viewport().width();return QSize(width,int(self.doc(index,width).size().height())+24)
    def paint(self,painter,option,index):
        from ui.learning_style import learning_palette
        from PySide6.QtGui import QColor,QPen
        c=learning_palette(self.parent());painter.save()
        from PySide6.QtWidgets import QStyle
        if option.state & (QStyle.StateFlag.State_MouseOver|QStyle.StateFlag.State_Selected):painter.fillRect(option.rect,QColor(c['wash']))
        painter.setClipRect(option.rect)
        painter.setPen(QPen(QColor(c['line'])));painter.drawLine(option.rect.bottomLeft(),option.rect.bottomRight())
        painter.translate(option.rect.left()+10,option.rect.top()+10)
        doc=self.doc(index,option.rect.width());doc.documentLayout().draw(painter,QAbstractTextDocumentLayout.PaintContext())
        painter.restore()


class DictionaryPage(QWidget):
    practice_requested=Signal(object)
    cards_requested=Signal()
    def __init__(self,config,book,events=None,service=None,parent=None):
        super().__init__(parent)
        self.config,self.book,self.events,self.service=config,book,events,service
        self.store=Dictionary(book);self.entries=[];self.selected=None;self.audio=[];self.note_drafts={};self.popup=None
        outer=QVBoxLayout(self);outer.setContentsMargins(0,8,0,0);outer.setSpacing(10)
        self.pages=QStackedWidget();outer.addWidget(self.pages)
        browser=QWidget();browse=QVBoxLayout(browser);browse.setContentsMargins(0,0,0,0)
        row=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText('Search words, meanings or notes');self.search.setClearButtonEnabled(True)
        self.language=WheelSafeComboBox()
        for label,key in (('All languages',''),('Chinese','zh'),('Thai','th'),('English','en'),('Indonesian','id')):self.language.addItem(label,key)
        self.language.setMinimumContentsLength(7)
        row.addWidget(self.search,1);row.addWidget(self.language);browse.addLayout(row)
        row=QHBoxLayout();title=QLabel('Your words & expressions');title.setObjectName('field');row.addWidget(title);row.addStretch()
        self.count=QLabel();self.count.setObjectName('hint');row.addWidget(self.count)
        self.practice=QPushButton('Practice words');self.practice.setObjectName('learningPrimary');self.practice.clicked.connect(self._practice);row.addWidget(self.practice);browse.addLayout(row)
        self.list=QListWidget();self.list.setMouseTracking(True);self.list.setObjectName('learningCards');self.list.setItemDelegate(DictionaryRow(self.list))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.list.setResizeMode(QListWidget.ResizeMode.Adjust);browse.addWidget(self.list,1)
        self.empty=QLabel();self.empty.setWordWrap(True);self.empty.setObjectName('hint');browse.addWidget(self.empty)
        self.browse_cards=QPushButton('Browse saved cards');self.browse_cards.clicked.connect(self.cards_requested.emit);browse.addWidget(self.browse_cards,0,Qt.AlignmentFlag.AlignLeft)
        self.pages.addWidget(browser)
        self.detail=QWidget();detail=QVBoxLayout(self.detail);detail.setContentsMargins(0,0,0,0)
        row=QHBoxLayout();back=icon_button('back','Back to dictionary',self);back.clicked.connect(self.back);row.addWidget(back)
        self.route=QLabel();self.route.setObjectName('hint');row.addWidget(self.route,1)
        self.keep=QPushButton('Add to practice');self.keep.setObjectName('learningPrimary');self.keep.setToolTip('Check this suggested meaning, then save this word as its own practice card.');self.keep.clicked.connect(self._keep);row.addWidget(self.keep)
        self.edit=icon_button('edit','Edit saved meaning',self);self.edit.setCheckable(True);row.addWidget(self.edit);detail.addLayout(row)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        body=QWidget();self.body=QVBoxLayout(body);self.body.setContentsMargins(8,8,8,8);self.body.setSpacing(14)
        self.word=CopyableLabel();self.word.setObjectName('learningExpression');self.word.setWordWrap(True);self.body.addWidget(self.word)
        self.pronunciation=CopyableLabel();self.pronunciation.setObjectName('learningPronunciation');self.body.addWidget(self.pronunciation)
        self.meaning=CopyableLabel();self.meaning.setObjectName('learningMeaning');self.meaning.setWordWrap(True);self.body.addWidget(self.meaning)
        self.edit_box=QWidget();form=QVBoxLayout(self.edit_box);form.setContentsMargins(0,0,0,0)
        self.meaning_edit=QPlainTextEdit();self.meaning_edit.setMaximumHeight(80);self.meaning_edit.setAccessibleName('Edit dictionary meaning');form.addWidget(self.meaning_edit)
        self.save_meaning=QPushButton('Save meaning');self.save_meaning.clicked.connect(self._save_meaning);form.addWidget(self.save_meaning);self.body.addWidget(self.edit_box);self.edit_box.hide()
        self.edit.toggled.connect(self.edit_box.setVisible)
        self.why_frame=QFrame();self.why_frame.setObjectName('dictionarySection');why_box=QVBoxLayout(self.why_frame)
        heading=QLabel('Why this meaning?');heading.setObjectName('learningCaption');why_box.addWidget(heading)
        self.why=CopyableLabel();self.why.setWordWrap(True);why_box.addWidget(self.why);self.body.addWidget(self.why_frame)
        self.examples_frame=QFrame();self.examples_frame.setObjectName('dictionarySection');self.examples_box=QVBoxLayout(self.examples_frame);self.body.addWidget(self.examples_frame)
        heading=QLabel('Your notes');heading.setObjectName('learningCaption');self.body.addWidget(heading)
        self.notes=QPlainTextEdit();self.notes.setFixedHeight(76);self.notes.setAccessibleName('Dictionary notes');self.body.addWidget(self.notes)
        row=QHBoxLayout();self.saved_at=QLabel();self.saved_at.setObjectName('hint');row.addWidget(self.saved_at,1)
        self.save_notes=QPushButton('Save notes');self.save_notes.clicked.connect(self._save_notes);row.addWidget(self.save_notes);self.body.addLayout(row)
        self.notes.textChanged.connect(self._notes_changed)
        self.feedback=QLabel();self.feedback.setWordWrap(True);self.feedback.setObjectName('hint');self.body.addWidget(self.feedback);self.body.addStretch()
        self.scroll.setWidget(body);detail.addWidget(self.scroll);self.pages.addWidget(self.detail)
        self.search.textChanged.connect(self.reload);self.language.currentIndexChanged.connect(self.reload)
        self.list.itemActivated.connect(self.open_item);self.list.itemClicked.connect(self.open_item)
        self.reload()

    def reload(self,*args):
        from core.phrasebook import DeckReadError
        try:
            all_entries=self.store.entries()
        except (DeckReadError,ValueError,OSError) as exc:
            self.empty.setText('Dictionary unavailable: '+str(exc));self.empty.show();self.list.clear();self.practice.setEnabled(False);return
        query=self.search.text().strip().casefold();language=self.language.currentData()
        self.entries=[x for x in all_entries if (not language or x.get('source_language')==language)
            and (not query or query in ' '.join(str(x.get(k,'')) for k in ('native_text','target_text','native_phonetics','notes')).casefold()
                 or any(query in str(e.get('sentence','')).casefold() or query in str(e.get('notes','')).casefold() for e in x['dictionary_examples_view']))]
        self.list.clear()
        for entry in self.entries:
            row=QListWidgetItem(entry.get('native_text',''));row.setData(Qt.ItemDataRole.UserRole,entry)
            row.setToolTip('Saved '+saved_time(entry.get('saved_at'))[0]);self.list.addItem(row)
        self.count.setText(str(len(self.entries))+' entries');self.empty.setVisible(not self.entries)
        self.empty.setText('No matching expressions.' if all_entries else 'No saved word breakdowns yet. Open a saved card and use Explain sentence to build your dictionary.')
        self.browse_cards.setVisible(not all_entries);self.practice.setEnabled(any(not e.get('_dictionary_derived') for e in self.entries));self.practice.setToolTip('Add a word to practice from its details first.' if not self.practice.isEnabled() else 'Practice saved words that are due.')
        if self.selected and self.pages.currentIndex()==1:
            updated=next((x for x in all_entries if x['id']==self.selected['id']),None)
            if updated:self.show_entry(updated)
            else:self.back()

    def _stash(self):
        if self.selected and hasattr(self,'notes'):
            text=self.notes.toPlainText()
            if text!=self.selected.get('notes',''):self.note_drafts[self.selected['id']]=text

    def open_item(self,row):
        self.show_entry(row.data(Qt.ItemDataRole.UserRole))

    def show_entry(self,entry):
        self._stash();self.stop()
        self.selected=entry;derived=bool(entry.get('_dictionary_derived'));self.keep.setVisible(derived);self.edit.setEnabled(not derived);self.notes.setReadOnly(derived)
        self.notes.setPlaceholderText('Add this word to practice to keep your own notes.' if derived else 'Your reminder or association')
        self.word.setText(entry.get('native_text',''))
        self.pronunciation.setText(entry.get('native_phonetics',''));self.pronunciation.setVisible(bool(self.pronunciation.text()))
        self.meaning.setText(entry.get('target_text',''));self.meaning_edit.setPlainText(entry.get('target_text',''));self.edit.setChecked(False)
        self.route.setText({'zh':'Chinese','th':'Thai','en':'English','id':'Indonesian'}.get(entry.get('source_language'),'Expression')+(' · From saved breakdown' if derived else ' · Saved expression'))
        explanation=entry.get('learning_explanation') or {}
        why=explanation.get('why') or entry.get('usage_note','')
        self.why.setText(why);self.why_frame.setVisible(bool(why))
        self.why_frame.setToolTip('Saved AI suggestion about this example; not a verified dictionary definition.')
        while self.examples_box.count():
            widget=self.examples_box.takeAt(0).widget()
            if widget:widget.deleteLater()
        title=QLabel('From your conversations · '+str(len(entry['dictionary_examples_view']))+' examples');title.setObjectName('learningCaption');self.examples_box.addWidget(title)
        from ui.deck_card import ConversationExample
        from ui.card_audio import AudioTransport
        for example in entry['dictionary_examples_view']:
            frame=QFrame();frame.setObjectName('dictionaryExample');box=QVBoxLayout(frame);box.setContentsMargins(8,8,8,8);box.setSpacing(6)
            if example.get('role')=='generated':
                heading=QLabel('AI practice example');heading.setObjectName('hint');box.addWidget(heading)
            if example.get('role')=='translation':
                heading=QLabel('Selected translation');heading.setObjectName('hint');box.addWidget(heading)
                if example.get('original_text'):
                    original=CopyableLabel('Original speech · '+example['original_text']);original.setWordWrap(True);box.addWidget(original)
            text=example.get('sentence','');label=ConversationExample(text,entry.get('native_text',''),self);label.setWordWrap(True);label.setObjectName('learningExample');box.addWidget(label)
            label.explain_handler=lambda phrase,example=example:self.open_phrase(phrase,example)
            for text in (example.get('translation',''),example.get('why',''),('Your note · '+example['notes']) if example.get('notes') else ''):
                if text:
                    value=CopyableLabel(text);value.setWordWrap(True);box.addWidget(value)
            audio=AudioTransport(self.events,self);audio.bind({'audio':example.get('audio')});audio.caption.hide();audio.setToolTip('Original sentence recording');box.addWidget(audio);self.audio.append(audio)
            date=QLabel('Conversation · '+saved_time(example.get('saved_at'))[0]);date.setObjectName('hint');date.setToolTip(saved_time(example.get('saved_at'))[1]);box.addWidget(date)
            self.examples_box.addWidget(frame)
        self.notes.blockSignals(True);self.notes.setPlainText(self.note_drafts.get(entry['id'],entry.get('notes','')));self.notes.blockSignals(False)
        self._notes_changed();self.saved_at.setText('Saved '+saved_time(entry.get('saved_at'))[0]);self.feedback.clear()
        self.pages.setCurrentIndex(1)

    def _notes_changed(self):
        self.save_notes.setEnabled(bool(self.selected and not self.selected.get('_dictionary_derived') and self.notes.toPlainText().strip()!=self.selected.get('notes','')))

    def _keep(self):
        if not self.selected:return
        try:
            saved=self.store.keep(self.selected);self.selected=None;self.reload()
            entry=next(e for e in self.store.entries() if e['id']==saved['id']);self.show_entry(entry)
            self.feedback.setText('Word added to practice. The original sentence card is unchanged.')
            if self.events:self.events.card_saved.emit(saved)
        except (ValueError,OSError,StopIteration) as exc:self.feedback.setText(str(exc))

    def _save_notes(self):
        if not self.selected:return
        try:
            self.book.update_notes(self.selected['id'],self.notes.toPlainText())
            self.selected['notes']=self.notes.toPlainText().strip();self.note_drafts.pop(self.selected['id'],None);self._notes_changed();self.feedback.setText('Notes saved.')
        except (ValueError,OSError) as exc:self.feedback.setText(str(exc))

    def _save_meaning(self):
        if not self.selected:return
        try:
            item=self.selected
            self.book.update_card(item['id'],item['native_text'],self.meaning_edit.toPlainText(),self.notes.toPlainText(),True)
            self.note_drafts.pop(item['id'],None);self.selected=None;self.reload()
            entry=next(x for x in self.store.entries() if x['id']==item['id']);self.show_entry(entry);self.feedback.setText('Meaning saved.'+(' Review schedule reset for the changed meaning.' if item['target_text']!=entry['target_text'] else ''))
        except (ValueError,OSError,StopIteration) as exc:self.feedback.setText(str(exc))

    def open_phrase(self,phrase,example):
        if not self.service or not self.events:
            self.feedback.setText('The local learning assistant is not available.');return
        if self.popup:self.popup.close()
        from ui.phrase_explain import PhraseExplanationDialog
        item=self.selected
        payload=dict(phrase=phrase,sentence=example['sentence'],language=item['source_language'],
            original_text=example.get('original_text') or example['sentence'],
            original_language=example.get('original_language') or item['source_language'],
            text_role=example.get('role','original'),context=example.get('context',[]),
            example_translation=example.get('translation',''),saved_audio=example.get('audio'),generated_reply=example.get('role')=='generated',practice_deck=item.get('practice_deck'),practice_topic=item.get('practice_topic',''))
        self.popup=PhraseExplanationDialog(self.config,self.events,self.service,payload,self.book,self)
        self.popup.open()

    def _practice(self):
        self._stash();self.practice_requested.emit(self.entries)

    def back(self):
        self._stash();self.stop();self.pages.setCurrentIndex(0)

    def stop(self):
        for player in self.audio:player.dispose()
        self.audio=[]

    def suspend(self):
        self._stash()
        for player in self.audio:player.stop()

    def dispose(self):
        self.stop()
        if self.popup:self.popup.close()
