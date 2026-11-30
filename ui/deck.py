"""Compact vocabulary and sentence deck with optional original audio."""
from html import escape
import logging
LOGGER=logging.getLogger(__name__)
LOGGER.setLevel(logging.INFO)
from PySide6.QtCore import Qt,QSize,QTimer
from PySide6.QtGui import QTextDocument,QAbstractTextDocumentLayout,QPalette,QColor,QPen,QPainter
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QLineEdit,QListWidget,QListWidgetItem,QTabWidget,QStyledItemDelegate,QStyle,QStyleOptionViewItem,
    QFrame,QScrollArea,QSizePolicy,QSplitter,QProgressBar,QStackedWidget)
from ui.controls import WheelSafeComboBox as QComboBox
from core.card_time import saved_time
from core.daily_session import daily_session
from core.practice_topics import is_new
from core.phrasebook import DeckReadError
from core.preferences import data_dir
from core.learning_cards import vocabulary_card,practice_prompt,answer_text,card_search_text
from ui.copyable_text import CopyableLabel
from ui.icons import set_button_icon
from ui.theme import style_for
from ui.communication_path import annotate_hanzi, review_date

LANGUAGES=[('All languages',''),('Chinese','zh'),('Thai','th'),('English','en'),('Indonesian','id')]
BADGES={'zh':'CN','th':'TH','en':'EN','id':'ID'}


def language_combo():
    combo=QComboBox()
    for label,code in LANGUAGES:combo.addItem(label,code)
    return combo


class CardRowDelegate(QStyledItemDelegate):
    """Paint visible rows, rather than allocating hundreds of nested widgets."""
    def document(self,index,width,palette):
        item=index.data(Qt.ItemDataRole.UserRole) or {}
        from ui.learning_style import learning_palette
        colors=learning_palette(self.parent())
        badge=BADGES.get(item.get('source_language'),'?')
        status='Due today' if item.get('_due') else 'Scheduled'
        if item.get('reviewed_by_user') is not True:status='Needs review'
        if item.get('practice_new') is True:status='New'
        if item.get('generated_by')=='local_ai':status+=' · AI'
        if item.get('audio'):status+=' · ♪'
        status+=' · '+saved_time(item.get('saved_at'))[0]
        first=escape(item.get('native_text','')[:100]);pronunciation=escape(item.get('native_phonetics','')[:100])
        language_color=colors.get(item.get('source_language'),colors['muted'])
        lines=[f'<span style="color:{language_color};font-size:11px">{badge}</span> &nbsp; <span style="color:{colors['green'] if item.get('_due') else colors['muted']};font-size:11px">{status}</span>',f'<span style="font-size:18px;font-weight:600">{first}</span>']
        if pronunciation:lines.append(f'<span style="color:{colors["muted"]};font-size:12px">{pronunciation}</span>')
        lines.append(escape(item.get('target_text','')[:150]))
        doc=QTextDocument();doc.setDocumentMargin(0);doc.setDefaultFont(self.parent().font())
        doc.setDefaultStyleSheet('body { color: '+colors['ink']+'; }')
        doc.setHtml('<body>'+'<br>'.join(lines)+'</body>');doc.setTextWidth(max(60,width-32))
        return doc

    def paint(self,painter,option,index):
        opt=QStyleOptionViewItem(option);self.initStyleOption(opt,index);opt.text=''
        from ui.learning_style import learning_palette
        colors=learning_palette(self.parent());selected=bool(opt.state & QStyle.StateFlag.State_Selected)
        painter.save();painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(colors['wash' if selected else 'surface']))
        painter.setPen(QPen(QColor(colors['accent' if selected else 'line']),1))
        painter.drawRoundedRect(opt.rect.adjusted(1,2,-2,-5),10,10);painter.restore()
        doc=self.document(index,opt.rect.width(),opt.palette)
        painter.save();painter.setClipRect(opt.rect);painter.translate(opt.rect.left()+14,opt.rect.top()+12)
        context=QAbstractTextDocumentLayout.PaintContext();context.palette=opt.palette
        doc.documentLayout().draw(painter,context);painter.restore()

    def sizeHint(self,option,index):
        width=self.parent().viewport().width()
        doc=self.document(index,width,option.palette)
        return QSize(max(100,width),int(doc.size().height())+28)


class LearningDeckContent:
    def __init__(self,config,phrasebook,parent=None,events=None,service=None,embedded=False):
        super().__init__(parent)
        self.config,self.events,self.service=config,events,service
        self.setObjectName('learningDeck');self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        self.embedded=embedded;self.disposed=False;self._compact=None;self._detail_open=False
        self._loaded_card_id=None;self._loaded_item={};self._drafts={};self._loaded_stamp=None
        self.book=phrasebook;self.items=[];self.loading=False;self.queue=[];self.index=0;self.revealed=False;self.started=False;self.session_results=[]
        self.setWindowTitle('Learning deck')
        if not embedded:self.setStyleSheet(style_for(config.theme));self.resize(700,650)
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0) if embedded else outer.setContentsMargins(16,14,16,14);outer.setSpacing(8)
        header=QHBoxLayout();title=QLabel('Your learning deck');title.setObjectName('learningTitle');header.addWidget(title);header.addStretch()
        self.summary=QLabel();self.summary.setObjectName('hint');header.addWidget(self.summary)
        from ui.icons import icon_button
        close=icon_button('close','Close learning deck',self);close.clicked.connect(lambda:self.accept() if not embedded else None);header.addWidget(close)
        if not embedded:outer.addLayout(header)
        else:close.hide();title.hide()
        self.tabs=QTabWidget();outer.addWidget(self.tabs,1)
        self.paste_hanzi=QPushButton('Add Card')
        self.paste_hanzi.setObjectName('learningPrimary')
        set_button_icon(self.paste_hanzi,'plus','primary')
        self.paste_hanzi.clicked.connect(self._open_paste_hanzi)
        self.paste_hanzi.hide()
        self.paste_popup=None
        if embedded:
            corner=QWidget()
            corner_layout=QHBoxLayout(corner)
            corner_layout.setContentsMargins(0,0,0,0)
            corner_layout.addWidget(self.paste_hanzi)
            corner_layout.addWidget(self.summary)
            self.tabs.setCornerWidget(corner)
        else:
            header.insertWidget(2,self.paste_hanzi)
        self.cards_page=QWidget();cards_layout=QVBoxLayout(self.cards_page);cards_layout.setContentsMargins(0,8,0,0)
        self.browser=QWidget();browse=QVBoxLayout(self.browser);browse.setContentsMargins(0,0,0,0)
        self.cards_split=QSplitter(Qt.Orientation.Horizontal);self.cards_split.setChildrenCollapsible(False);self.cards_split.setHandleWidth(18);self.cards_split.addWidget(self.browser)
        cards_layout.addWidget(self.cards_split);self.tabs.addTab(self.cards_page,'Cards')
        filters=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText('Search expressions or notes');self.search.setClearButtonEnabled(True)
        self.language=language_combo();self.language.setMinimumContentsLength(7);self.language.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        browse.addWidget(self.search);filters.addWidget(self.language,1);browse.addLayout(filters)
        actions=QHBoxLayout()
        self.start = None
        if not embedded:
            self.start=QPushButton('Practice');self.start.setObjectName('learningPrimary');self.start.clicked.connect(self.practice_selected_language);actions.addWidget(self.start)
        actions.addStretch()
        self.open_card=icon_button('edit','Open selected learning card',self);actions.addWidget(self.open_card);browse.addLayout(actions)
        self.list=QListWidget();self.list.setObjectName('learningCards');self.list.setWordWrap(True);self.list.setSpacing(2)
        self.list.setItemDelegate(CardRowDelegate(self.list));self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust);browse.addWidget(self.list,1)
        self.empty=QLabel('No matching cards. Select an expression in a conversation to create one.');self.empty.setWordWrap(True);self.empty.setObjectName('hint');browse.addWidget(self.empty)
        self.retry=QPushButton('Retry reading cards');self.retry.clicked.connect(self.reload);self.retry.hide();browse.addWidget(self.retry)
        self.feedback=QLabel();self.feedback.setWordWrap(True);self.feedback.setObjectName('hint');browse.addWidget(self.feedback)
        from ui.deck_card import DeckCardDialog,DeckCardView
        self.editor=(DeckCardView if embedded else DeckCardDialog)(self,config,events,service)
        if embedded:
            self.cards_split.addWidget(self.editor);self.cards_split.setStretchFactor(0,1);self.cards_split.setStretchFactor(1,2)
            self.editor.back_requested.connect(self.back_to_cards)
            self.open_card.hide()
        for name in ('original','meaning','notes','route','checked','save','delete'):
            setattr(self,name,getattr(self.editor,name))
        self.original.textChanged.connect(self.changed);self.meaning.textChanged.connect(self.changed)
        self.notes.textChanged.connect(self._save_enabled);self.checked.toggled.connect(self._save_enabled)
        self.editor.edit_mode_changed.connect(self._save_enabled)
        self.editor.audio.remove_requested.connect(self.remove_audio)
        from ui.practice_topics import CardCategory
        self.card_category=CardCategory(self.editor);self.editor.layout().insertWidget(1,self.card_category)
        self.card_category.move_requested.connect(self._move_card)
        self.save.clicked.connect(self.save_card);self.delete.clicked.connect(self.delete_card)
        self.open_card.clicked.connect(self.edit_selected);self.list.itemClicked.connect(lambda item:self.edit_selected())
        self.list.itemActivated.connect(lambda item:self.edit_selected());self.list.currentRowChanged.connect(self.select)
        self.search.textChanged.connect(self.reload);self.language.currentIndexChanged.connect(self.reload)
        practice=QWidget();practice_outer=QVBoxLayout(practice);practice_outer.setContentsMargins(0,4,0,0)
        from ui.practice_studio import PracticeStudio
        practice_modes = QHBoxLayout()
        self.practice_modes = {}
        for label, action in (
            ('Today', lambda: self._open_studio()),
            ('Speak', lambda: self._open_studio(start=True)),
            ('Review cards', lambda: self._practice_decks()),
        ):
            button = QPushButton(label)
            button.setObjectName('practiceStudioMode')
            button.setCheckable(True)
            button.clicked.connect(action)
            self.practice_modes[label] = button
            practice_modes.addWidget(button)
        practice_modes.addStretch()
        practice_outer.addLayout(practice_modes)
        self.daily_status = QLabel()
        self.daily_status.setObjectName('dailySessionStatus')
        self.daily_status.setWordWrap(True)
        self.daily_status.hide()
        practice_outer.addWidget(self.daily_status)
        from ui.practice_topics import PracticeDecks
        from ui.sentence_batch import SentenceBatch
        from ui.practice_progress import DailyPracticeProgress
        self.daily_progress=DailyPracticeProgress(config,phrasebook,self,combined=True)
        self.practice_stack=QStackedWidget();practice_outer.addWidget(self.practice_stack)
        self.practice_studio = PracticeStudio(phrasebook, events, self, config=config, service=service)
        self._previous_review = None
        self._today_review_day = None
        self.practice_studio.daily_start = self._start_today
        self.practice_studio.daily_finished.connect(self._finish_today)
        self.practice_studio.extra_requested.connect(self._practice_decks)
        self.practice_studio.review_requested.connect(self._practice_decks)
        self.practice_studio.mode_changed.connect(self._daily_layout)
        self.practice_stack.addWidget(self.practice_studio)
        self.practice_studio.study_layout.insertWidget(0, self.daily_progress)
        self.daily_progress.hide()
        self.topic_decks=PracticeDecks(config,phrasebook,self);self.practice_stack.addWidget(self.topic_decks)
        self._review_scope = None
        self._extra_practice=False;self._extra_seen=set();self._category_token=None
        self.topic_decks.extra_requested.connect(self._start_extra)
        self.topic_decks.categorize_requested.connect(self._categorize_cards)
        if service:service.categories_completed.connect(self._categories_completed)
        self.sentence_batch=SentenceBatch(config,phrasebook,events,service,self);self.practice_stack.addWidget(self.sentence_batch)
        self.topic_decks.start_requested.connect(self._topic_start);self.topic_decks.add_requested.connect(self._add_sentences)
        self.sentence_batch.back_requested.connect(self._practice_decks);self.sentence_batch.saved.connect(self._batch_saved)
        practice_center=QWidget();self.practice_center=practice_center;practice_center.setMaximumWidth(680);practice_center.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding);self.practice_session=QWidget();session_box=QHBoxLayout(self.practice_session);session_box.setContentsMargins(0,0,0,0);session_box.addStretch();session_box.addWidget(practice_center);session_box.addStretch();self.practice_stack.addWidget(self.practice_session);self.practice_stack.setCurrentWidget(self.topic_decks)
        self.practice_stack.currentChanged.connect(self._daily_layout)
        review=QVBoxLayout(practice_center);review.setSpacing(10);review.setContentsMargins(8,0,8,0);self.tabs.addTab(practice,'Practice')
        controls=QHBoxLayout();decks_back=icon_button('back','Back to topic decks',self);decks_back.clicked.connect(self._practice_decks);controls.addWidget(decks_back);self.practice_language=language_combo();self.mode=QComboBox()
        self.mode.addItem('Understand meaning','understand');self.mode.addItem('Recall expression','recall');self.mode.setAccessibleName('Practice mode')
        self.mode.setToolTip('Recall hides the expression in its example. Sentence cards use meaning → original.')
        self.practice_start=QPushButton('Practice due cards');self.practice_start.clicked.connect(lambda:self.start_review(extra=self.started))
        self.review_controls = QWidget()
        controls.setContentsMargins(0,0,0,0)
        self.review_controls.setLayout(controls)
        controls.addWidget(self.practice_language,1);controls.addWidget(self.mode,1);controls.addWidget(self.practice_start)
        review.addWidget(self.review_controls)
        self.practice_instruction=QLabel();self.practice_instruction.setWordWrap(True);review.addWidget(self.practice_instruction)
        progress_row=QHBoxLayout();self.progress=QLabel();self.progress.setWordWrap(True);self.progress.setObjectName('hint');progress_row.addWidget(self.progress,1)
        self.skip=QPushButton('Skip');self.skip.setToolTip('Leave this card due; do not change its schedule.');self.skip.clicked.connect(self.skip_card);progress_row.addWidget(self.skip);review.addLayout(progress_row)
        self.progress_bar=QProgressBar();self.progress_bar.setObjectName('learningProgress');self.progress_bar.setTextVisible(False);self.progress_bar.setFixedHeight(5);self.progress_bar.setAccessibleName('Cards completed in this practice session');review.addWidget(self.progress_bar)
        reading_scroll=QScrollArea();reading_scroll.setWidgetResizable(True);reading_scroll.setFrameShape(QFrame.Shape.NoFrame)
        reading_body=QWidget();reading_body_layout=QVBoxLayout(reading_body);reading_body_layout.setContentsMargins(0,0,0,0)
        self.practice_frame=QFrame();self.practice_frame.setObjectName('learningPractice')
        self.practice_frame.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)
        reading=QVBoxLayout(self.practice_frame);reading.setContentsMargins(18,16,18,16);reading.setSpacing(10)
        reading_body_layout.addWidget(self.practice_frame);reading_body_layout.addStretch()
        reading_scroll.setWidget(reading_body);review.addWidget(reading_scroll,1)
        self.focus_expression=CopyableLabel();self.focus_expression.setObjectName('learningPronunciation');self.focus_expression.setWordWrap(True);reading.addWidget(self.focus_expression)
        self.front=CopyableLabel();self.front.setObjectName('learningPrompt');self.front.setWordWrap(True);reading.addWidget(self.front)
        self.hint=CopyableLabel();self.hint.setWordWrap(True);reading.addWidget(self.hint)
        from ui.card_audio import AudioTransport
        self.practice_audio=AudioTransport(events,self);reading.addWidget(self.practice_audio)
        from ui.pronunciation import ListenWidget
        self.practice_listen=ListenWidget(events,self);reading.addWidget(self.practice_listen)
        self.reveal=QPushButton('Reveal meaning');self.reveal.setObjectName('learningPrimary');self.reveal.clicked.connect(self.reveal_answer);reading.addWidget(self.reveal)
        self.answer=QWidget();answer=QVBoxLayout(self.answer);answer.setContentsMargins(0,12,0,6)
        self.pronunciation=CopyableLabel();self.back=CopyableLabel();self.practice_usage=CopyableLabel();self.practice_notes=CopyableLabel();self.practice_context=CopyableLabel()
        self.pronunciation.setObjectName('learningPronunciation');self.back.setObjectName('learningAnswer');self.practice_notes.setObjectName('learningNotes')
        for label in (self.pronunciation,self.back,self.practice_usage,self.practice_notes,self.practice_context):label.setWordWrap(True);answer.addWidget(label)
        from ui.card_explanation import CardExplanationWidget
        self.practice_explanation=CardExplanationWidget(config,events,service,self)
        answer.addWidget(self.practice_explanation)
        self.practice_examples=QWidget();self.practice_examples_box=QVBoxLayout(self.practice_examples);self.practice_examples_box.setContentsMargins(0,8,0,0);answer.addWidget(self.practice_examples)
        reading.addWidget(self.answer);self.answer.hide()
        grade=QHBoxLayout();self.again=QPushButton('Again · 10 min');self.remembered=QPushButton('Remembered');self.remembered.setObjectName('learningPrimary')
        self.again.clicked.connect(lambda:self.grade(False));self.remembered.clicked.connect(lambda:self.grade(True))
        grade.addWidget(self.again);grade.addWidget(self.remembered);review.addLayout(grade)
        self.practice_feedback=QLabel();self.practice_feedback.setObjectName('hint');self.practice_feedback.setWordWrap(True);self.practice_feedback.setAccessibleName('Last practice result');review.addWidget(self.practice_feedback);self.practice_feedback.hide()
        self.mode.currentIndexChanged.connect(self.show_card);self.practice_language.currentIndexChanged.connect(self._reset_practice)
        self.tabs.currentChanged.connect(self._tab_changed)
        if events is not None:events.card_saved.connect(self._card_saved)
        from ui.dictionary import DictionaryPage
        self.dictionary=DictionaryPage(config,phrasebook,events,service,self)
        self.tabs.insertTab(0,self.dictionary,'Dictionary')
        self.tabs.setTabText(self.tabs.indexOf(self.cards_page),'Saved cards')
        self.practice_page=practice
        self.dictionary.cards_requested.connect(lambda:self.tabs.setCurrentWidget(self.cards_page))
        self.dictionary.practice_requested.connect(self._dictionary_practice)
        self.reload();self.show_card();self.practice_stack.setCurrentWidget(self.topic_decks)
        self.tabs.setCurrentWidget(self.dictionary)

    def _card_saved(self,item):
        if not self.disposed and self.isVisible():self.refresh_if_changed();self.dictionary.reload();self.topic_decks.refresh()

    def _open_paste_hanzi(self):
        from ui.paste_hanzi import PasteHanziDialog

        if self.paste_popup is None:
            popup = PasteHanziDialog(self.config,self.book,self.events,self.service,self)
            self.paste_popup = popup
            popup.saved.connect(self._pasted_card_saved)
            popup.finished.connect(self._paste_hanzi_closed)
            popup.open()

    def _paste_hanzi_closed(self):
        self.paste_popup = None

    def _pasted_card_saved(self,item):
        self.reload()
        if self.events:
            self.events.card_saved.emit(item)
        index=next((i for i,card in enumerate(self.items) if card['id']==item['id']),-1)
        if index >= 0:
            self.list.setCurrentRow(index)
        else:
            self.summary.setText('Card saved · Hidden by filters')

    def _save_enabled(self,*args):
        index=self.list.currentRow()
        item=self.items[index] if 0<=index<len(self.items) else None
        changed=bool(item and self.notes.toPlainText().strip()!=item.get('notes',''))
        allowed=self.checked.isChecked() if self.editor.editing else changed
        self.save.setEnabled(bool(allowed and item and not self.loading))

    def reload(self,*args):
        self._stash_draft()
        selected=self.items[self.list.currentRow()]['id'] if 0<=self.list.currentRow()<len(self.items) else None
        query=self.search.text().strip().casefold();language=self.language.currentData()
        try:
            all_items=self.book.items(force=True);due=self.book.due();stats=self.book.stats()
        except (DeckReadError,OSError) as exc:
            self.loading=True;self.list.clear();self.items=[];self.loading=False;self.select(-1)
            self.summary.setText('Deck unavailable');self.empty.setText(str(exc));self.empty.show();self.retry.show()
            self.feedback.setText('Your saved file has not been changed.');self.practice_start.setEnabled(False)
            if self.start is not None:
                self.start.setEnabled(False)
            return
        self._loaded_stamp=self._disk_stamp()
        self.retry.hide();self.practice_start.setEnabled(True);self.feedback.clear()
        self.summary.setToolTip('Saved file: '+str(data_dir()/'phrases.json'))
        self.empty.setText(('No matching cards. Clear the search or change the language.' if all_items else 'No saved cards at: '+str(data_dir()/'phrases.json')))
        LOGGER.info('Deck opened: %s; saved=%s',data_dir()/'phrases.json',len(all_items))
        self.items=[x for x in all_items if (not language or x.get('source_language')==language) and (not query or query in card_search_text(x).casefold())]
        due_ids={x['id'] for x in due}
        self.loading=True;self.list.clear()
        for item in self.items:
            row=QListWidgetItem(item.get('native_text',''))
            row.setData(Qt.ItemDataRole.UserRole,dict(item,_due=item['id'] in due_ids));row.setToolTip('Open card · inspect context, edit meaning and notes\nSaved: '+saved_time(item.get('saved_at'))[1]);row.setData(Qt.ItemDataRole.AccessibleDescriptionRole,'Saved '+saved_time(item.get('saved_at'))[0])
            self.list.addItem(row)
        self.loading=False
        self.summary.setText(f'{len(all_items)} saved · {len(due)} due')
        self.summary.setToolTip(f"Saved file: {data_dir()/'phrases.json'}\nCard text · {stats['bytes']/1024:.1f} KB / 2 MB · 1,000-card limit")
        if self.start is not None:
            from core.practice_topics import PracticeTopics
            ready=PracticeTopics(self.book).session(language=language,new_limit=self.config.practice_new_per_day,review_limit=self.config.practice_reviews_per_session)
            self.start.setText(f"Practice {len(ready)} "+('card' if len(ready)==1 else 'cards'));self.start.setEnabled(bool(ready))
        self.empty.setVisible(not self.items)
        index=next((i for i,x in enumerate(self.items) if x['id']==selected),0 if self.items else -1)
        self.list.setCurrentRow(index)
        if index<0:self.select(-1)

    def select(self,index):
        if self.loading:return
        self._stash_draft();self.loading=True
        item=self.items[index] if 0<=index<len(self.items) else {}
        self.original.setPlainText(item.get('native_text',''));self.meaning.setPlainText(item.get('target_text',''));self.notes.setPlainText(item.get('notes',''))
        self.checked.setChecked(False);self.save.setEnabled(False);self.delete.setEnabled(bool(item));self.open_card.setEnabled(bool(item))
        self.route.setText((BADGES.get(item.get('source_language'),'?')+' → '+BADGES.get(item.get('target_language'),'?')+('' if item.get('reviewed_by_user') is True else ' · Needs review')) if item else 'No selected card')
        self.editor.pronunciation.setText(item.get('native_phonetics',''));self.editor.pronunciation.setVisible(bool(item.get('native_phonetics')))
        self.editor.show_context(item)
        self.card_category.load(item)
        if item and item.get('card_type')!='reply':
            self.editor.expression_text.explain_handler=lambda phrase:self._open_saved_phrase(phrase,item,item.get('example_sentence') or item.get('native_text',''),item.get('source_language'))
            for label in self.editor.provenance.findChildren(CopyableLabel):
                if hasattr(label,'original_text'):
                    language=item.get('original_language') if item.get('example_role')=='translation' else item.get('source_language')
                    label.explain_handler=lambda phrase,label=label,language=language:self._open_saved_phrase(phrase,item,label.original_text,language)
        else:self.editor.expression_text.explain_handler=None
        self._explanation_data(self.editor.explanation,item)
        self._loaded_card_id=item.get('id');self._loaded_item=dict(item)
        self.editor.feedback.setText('Saved' if item else '')
        draft=self._drafts.get(self._loaded_card_id)
        if draft:
            self.original.setPlainText(draft['original']);self.meaning.setPlainText(draft['meaning']);self.notes.setPlainText(draft['notes'])
            self.editor.edit.setChecked(draft['editing'])
            same_text=draft['baseline']==(item.get('native_text',''),item.get('target_text',''))
            self.checked.setChecked(draft['checked'] and same_text)
            self.editor.feedback.setText('Unsaved changes' if same_text else 'Card changed. Check your draft before saving.')
        self.loading=False;self._save_enabled()
        if self.embedded:self._adapt_layout()

    def _open_saved_phrase(self,phrase,item,sentence,language):
        if not self.service or not self.events:
            self.editor.feedback.setText('Local learning assistant unavailable.');return
        from ui.phrase_explain import PhraseExplanationDialog
        from audio.library import AudioLibrary
        try:
            payload=dict(phrase=phrase,sentence=sentence,language=language,generated_reply=item.get('card_type')=='practice_sentence' or item.get('example_role')=='generated',
                original_text=item.get('original_speech') or item.get('example_sentence') or item.get('native_text',''),
                original_language=item.get('original_language') or item.get('source_language'),
                practice_deck=item.get('practice_deck'),practice_topic=item.get('practice_topic',''),
                text_role='original' if language==item.get('original_language',item.get('source_language')) else item.get('example_role','original'),
                context=item.get('conversation_context',[]),example_translation=item.get('example_translation') or item.get('target_text',''),
                saved_audio=item.get('audio') if AudioLibrary().available(item) else None)
            if getattr(self,'phrase_popup',None):self.phrase_popup.close()
            self.phrase_popup=PhraseExplanationDialog(self.config,self.events,self.service,payload,self.book,self)
            self.phrase_popup.open()
        except (ValueError,OSError) as exc:self.editor.feedback.setText(str(exc))

    def _explanation_data(self,widget,item):
        from ml.card_explanation import card_payload
        payload=card_payload(item) if item else None
        identifier=item.get('id')
        def persist(value):
            updated=self.book.save_explanation(identifier,value,self.config.analysis_explanation_language)
            for card in self.items+self.queue:
                if card.get('id')==identifier:card.update(updated)
            if widget is self.editor.explanation and self.editor.example_meaning:
                self.editor.example_meaning.setText(value['sentence_meaning'])
        widget.word_handler=(lambda phrase:self._open_saved_phrase(phrase,item,item.get('original_speech') or item.get('example_sentence') or item.get('native_text',''),item.get('original_language') or item.get('source_language'))) if item.get('card_type')!='reply' else None
        widget.set_data(item.get('learning_explanation'),payload,persist)

    def edit_selected(self):
        if self.list.currentRow()<0:return
        if self.embedded:
            self._detail_open=True;self._adapt_layout()
        else:
            self.editor.show();self.editor.raise_();self.editor.activateWindow()

    def changed(self):
        if not self.loading:self.checked.setChecked(False);self.save.setEnabled(False)

    def save_card(self):
        index=self.list.currentRow()
        if not (0<=index<len(self.items)):return
        if self.editor.editing and not self.checked.isChecked():return
        try:
            if self.editor.editing:
                self.book.update_card(self.items[index]['id'],self.original.toPlainText(),self.meaning.toPlainText(),self.notes.toPlainText(),True)
            else:
                self.book.update_notes(self.items[index]['id'],self.notes.toPlainText())
            identifier=self.items[index]['id']
            text_changed=(self.original.toPlainText().strip(),self.meaning.toPlainText().strip())!=(self.items[index].get('native_text'),self.items[index].get('target_text')) and self.editor.editing
            if text_changed:self._reset_practice()
            else:
                for card in self.queue:
                    if card.get('id')==identifier:card['notes']=self.notes.toPlainText().strip()
                if self.revealed:self.reveal_answer()
            self._drafts.pop(identifier,None);self._loaded_card_id=None
            self.reload();self.editor.feedback.setText('Saved')
        except (ValueError,OSError) as exc:self.editor.feedback.setText(str(exc))

    def _tab_changed(self,index):
        self.paste_hanzi.setVisible(self.tabs.currentWidget() is self.cards_page)
        self.editor.audio.stop();self.practice_audio.stop();self.editor.listen.stop();self.practice_listen.stop()
        if hasattr(self,'dictionary'):
            self.dictionary.suspend()
            if self.tabs.currentWidget() is self.dictionary:self.dictionary.reload()
        if self.tabs.currentWidget() is self.cards_page:self.refresh_if_changed()
        if hasattr(self,'topic_decks') and self.tabs.currentWidget() is getattr(self,'practice_page',None):self.topic_decks.refresh()

    def suspend(self):
        if self.paste_popup is not None:
            self.paste_popup.reject()
        if hasattr(self,'dictionary'):self.dictionary.suspend()
        self.editor.audio.stop();self.practice_audio.stop();self.editor.listen.stop();self.practice_listen.stop()

    def hideEvent(self,event):
        self.suspend();super().hideEvent(event)

    def remove_audio(self):
        index=self.list.currentRow()
        if not 0<=index<len(self.items):return
        from PySide6.QtWidgets import QMessageBox
        if QMessageBox.question(self,'Remove recording?','Remove audio from this card? Text, notes and its review schedule stay. Other cards sharing the recording keep their audio.')!=QMessageBox.StandardButton.Yes:return
        try:
            identifier=self.items[index]['id'];self.editor.audio.stop();self.practice_audio.stop();self.editor.listen.stop();self.practice_listen.stop()
            self.book.remove_audio(identifier)
            for card in self.queue:
                if card.get('id')==identifier:card.pop('audio',None)
            self.reload();self.editor.feedback.setText('Recording removed; text and notes kept.')
            if self.index<len(self.queue):self.practice_audio.bind(self.queue[self.index],locked=self.mode.currentData()=='recall' and not self.revealed)
        except (ValueError,OSError) as exc:self.editor.feedback.setText(str(exc))

    def delete_card(self):
        index=self.list.currentRow()
        if 0<=index<len(self.items):
            try:
                identifier=self.items[index]['id'];self.book.delete(identifier);self._drafts.pop(identifier,None);self._loaded_card_id=None
                if not self.embedded:self.editor.hide()
                self._reset_practice();self.reload()
            except OSError as exc:self.editor.feedback.setText(str(exc))

    def practice_selected_language(self):
        self.practice_language.setCurrentIndex(max(0,self.practice_language.findData(self.language.currentData())))
        self.start_review(topic_key='all');self.tabs.setCurrentWidget(self.practice_page)

    def _dictionary_practice(self,entries):
        self._restore_review()
        try:due={x['id']:x for x in self.book.due()}
        except DeckReadError as exc:self.progress.setText(str(exc));return
        self._review_scope = (self.topic_decks.selected, self.topic_decks.language.currentData())
        self.queue=[]
        for entry in entries:
            card=next((due[key] for key in entry.get('dictionary_members',[entry['id']]) if key in due),None)
            if card:self.queue.append(dict(card,dictionary_examples_view=entry['dictionary_examples_view']))
            if len(self.queue)==10:break
        self.started=True;self.index=0;self.session_results=[];self.practice_stack.setCurrentWidget(self.practice_session);self.show_card();self.tabs.setCurrentWidget(self.practice_page)

    def _reset_practice(self,*args):
        self._review_scope = None
        self.queue=[];self.index=0;self.started=False;self.session_results=[];self.show_card()

    def _open_studio(self, start=False):
        self._restore_review()
        self.practice_audio.stop()
        self.practice_listen.stop()
        self.sentence_batch.cancel_request()
        self.practice_stack.setCurrentWidget(self.practice_studio)
        if start and (not self.practice_studio.target or self.practice_studio.path_mode):
            self.practice_studio.start(3)
        elif not start:
            self.practice_studio.home()

    def _daily_layout(self,*args):
        studio=self.practice_stack.currentWidget() is self.practice_studio
        mode = ('Speak' if self.practice_studio.target and not self.practice_studio.path_mode else 'Today') if studio else 'Review cards'
        if self._previous_review is not None:
            mode = 'Today'
        for label, button in self.practice_modes.items():
            button.setChecked(label == mode)
        if mode != 'Today' or (studio and self.practice_studio.target and not self.practice_studio.combined_session):
            self.daily_status.hide()
        self.daily_progress.setVisible(studio and not self.practice_studio.target)
        if studio and self.practice_studio.stage == 'home':
            try:
                session = daily_session(self.book,self.config)
            except (OSError,ValueError,TypeError):
                self.practice_studio.description.setText('Daily practice is unavailable. Check your saved deck and progress.')
                self.practice_studio.primary.hide()
                self.daily_status.hide()
            else:
                self._show_today_home(session)

    def _show_today_home(self, session):
        studio = self.practice_studio
        self._show_daily_status(session)
        studio.title.setText('Daily goal complete' if session['complete'] else 'Today’s Mandarin practice')
        goal = session['goal']
        card_step = f'{goal} saved card' + ('s' if goal != 1 else '') + ' · ' if goal else ''
        studio.description.setText('Your practice day is saved.' if session['complete'] else
                                   card_step + '1 conversation attempt')
        studio.primary.setEnabled(True)
        studio.primary.show()
        if session['complete']:
            studio.primary.setText('View today’s summary')
        elif session['started'] and not session['remaining']:
            studio.title.setText('One step left today')
            studio.description.setText('Finish your conversation to complete today’s goal.')
            studio.primary.setText('Continue conversation')
        elif session['started']:
            studio.primary.setText('Continue today’s practice')

    def _show_daily_status(self, session):
        cards = f'Cards {session["count"]}/{session["goal"]}'
        if not session['remaining']:
            cards += ' · Complete' if session['goal'] else ' · None scheduled'
        conversation = 'Conversation 1/1 · Saved' if session['attempt'] else 'Conversation 0/1'
        self.daily_status.setText(f'{cards}     |     {conversation}')
        self.daily_status.show()

    def _restore_review(self):
        if self._previous_review is None:
            return
        self.queue, self.index, self.started, self.session_results, self._extra_practice = self._previous_review
        self._previous_review = None
        self._today_review_day = None
        self.review_controls.show()
        self.show_card()

    def _start_today(self):
        self._restore_review()
        try:
            session = daily_session(self.book,self.config,start=True)
        except (OSError,ValueError,TypeError):
            self.practice_studio.description.setText('Could not open daily practice. Try again.')
            return
        if session['remaining']:
            self._previous_review = (self.queue,self.index,self.started,self.session_results,self._extra_practice)
            self._today_review_day = session['day']
            self.queue,self.index,self.started,self.session_results = session['remaining'],0,True,[]
            self.review_controls.hide()
            self.practice_stack.setCurrentWidget(self.practice_session)
            self.show_card()
            return
        self.practice_stack.setCurrentWidget(self.practice_studio)
        if session['attempt']:
            self._finish_today()
            return
        from datetime import date
        from core.speaking_path import today_conversation
        lesson, recall = today_conversation(date.fromisoformat(session['day']))
        self.practice_studio.start_path(lesson=lesson,daily=True,recall=recall,session=True)
        self.practice_studio.progress.hide()
        self._show_daily_status(session)

    def _finish_today(self):
        from datetime import date
        from core.speaking_path import LESSONS
        try:
            session = daily_session(self.book,self.config)
        except (OSError,ValueError,TypeError):
            self.practice_studio.feedback.setText('Your attempt was saved. Reopen Today to see your progress.')
            return
        if not session['complete']:
            self._open_studio()
            return
        studio = self.practice_studio
        studio.stage = 'path_summary'
        studio.path_mode = True
        studio.combined_session = True
        studio.target = 1
        studio.scroll.verticalScrollBar().setValue(0)
        studio.set_title_style('practiceTeachingExpression')
        studio.title.setContentsMargins(0,0,0,0)
        studio.progress.hide()
        studio.choices.hide()
        studio.title.setText('Daily goal complete')
        streak = session['streak']
        milestone = streak in (3,7,14,30)
        studio.eyebrow.setText(f'{streak}-day streak milestone' if milestone else f'{streak}-day streak')
        expressions = [annotate_hanzi(card['native_text']) for card in session['expressions']]
        attempt = session['attempt']
        lesson = next(item for item in LESSONS if item['id'] == attempt['lesson_id'])
        expressions.append(f"{lesson['text']}  ·  {lesson['reading']}")
        studio.description.setText('\n'.join(expressions))
        help_used = 'With help' if attempt['helped'] else 'Without help'
        day = review_date(date.fromisoformat(attempt['due']))
        count = session['count']
        cards = 'card' if count == 1 else 'cards'
        studio.feedback.setText(f'{count} {cards} practiced · 1 conversation saved\n'
                                f'Your report · {help_used}\nNext review · {day}')
        studio.feedback.show()
        studio.primary.setText('Done for today')
        studio.primary.setToolTip('Return to Today')
        set_button_icon(studio.primary, 'check', 'primary')
        studio.primary.show()
        studio.daily_extra.show()
        studio.mode_changed.emit()
        self._show_daily_status(session)
        if milestone:
            studio.animate_feedback(studio.eyebrow)

    def _practice_decks(self):
        self._restore_review()
        self.practice_audio.stop();self.practice_listen.stop();self.sentence_batch.cancel_request()
        self.topic_decks.resume_scope = self._review_scope if self.started and self.index < len(self.queue) else None
        self.topic_decks.refresh();self.practice_stack.setCurrentWidget(self.topic_decks)

    def _topic_start(self,deck,language):
        if self.started and self.index < len(self.queue) and self._review_scope == (deck, language):
            self.practice_stack.setCurrentWidget(self.practice_session)
            return
        self.practice_language.setCurrentIndex(max(0,self.practice_language.findData(language)))
        self.start_review(topic_key=deck)

    def _add_sentences(self,deck,language):
        self.sentence_batch.open_deck(deck,language);self.practice_stack.setCurrentWidget(self.sentence_batch)

    def _batch_saved(self,result):
        self._practice_decks();self.topic_decks.select(self.sentence_batch.payload['deck'])
        self.topic_decks.status.setText(str(len(result['saved']))+' new cards saved; '+str(result['skipped'])+' duplicates skipped. Your daily new-card limit stays '+str(self.config.practice_new_per_day)+'.')

    def _move_card(self,deck,topic):
        if not self._loaded_card_id:return
        from core.practice_topics import PracticeTopics
        try:
            updated=PracticeTopics(self.book).assign(self._loaded_card_id,deck,topic)
            for card in self.queue:
                if card['id']==updated['id']:card.update(updated)
            self.reload();self.topic_decks.refresh();self.editor.feedback.setText('Category saved. Review schedule unchanged.')
        except (ValueError,OSError) as exc:self.editor.feedback.setText(str(exc))

    def _categorize_cards(self):
        from uuid import uuid4
        if not self.service:self.topic_decks.status.setText('Set up the local learning assistant in Settings → Models.');return
        cards=[x for x in self.book.items() if not x.get('practice_deck')]
        if not cards:return
        token=uuid4().hex
        if self.service.categorize_cards(token,self.config,{'cards':cards}):
            self._category_token=token;self.topic_decks.organize.setEnabled(False)
            self.topic_decks.status.setText('Organizing cards locally… Categories can be edited in card details.')
        else:self.topic_decks.status.setText('Local AI is busy. Try again when it is available.')

    def _categories_completed(self,token,value):
        if token!=self._category_token:return
        self._category_token=None
        try:
            if 'error' in value:raise ValueError(value['error'])
            from core.practice_topics import PracticeTopics
            count=PracticeTopics(self.book).apply_categories(value['categories'])
            self.reload();self.topic_decks.refresh()
            self.topic_decks.status.setText(f'{count} cards categorized. Change any category in card details.')
        except (ValueError,OSError) as exc:self.topic_decks.refresh();self.topic_decks.status.setText(str(exc))

    def _start_extra(self):
        self.practice_language.setCurrentIndex(max(0,self.practice_language.findData(self.topic_decks.language.currentData())))
        self.start_review(topic_key=self.topic_decks.selected,extra=True)

    def start_review(self,checked=False,*,limit=None,topic_key=None,extra=False):
        self._restore_review()
        from core.practice_topics import PracticeTopics
        topic_key=topic_key or self.topic_decks.selected
        try:
            cards=PracticeTopics(self.book).session(deck=topic_key,language=self.practice_language.currentData(),new_limit=max(3,self.config.practice_new_per_day) if extra else self.config.practice_new_per_day,review_limit=self.config.practice_reviews_per_session,extra=extra,exclude=self._extra_seen if extra else ())
            if limit is not None:cards=cards[:limit]
        except (ValueError,OSError) as exc:self.progress.setText(str(exc));return
        self._extra_practice=extra
        self._review_scope = (topic_key, self.practice_language.currentData())
        self._extra_seen.update(x['id'] for x in cards)
        self.started=True;self.queue=cards;self.index=0;self.session_results=[];self.practice_stack.setCurrentWidget(self.practice_session);self.show_card()

    def show_card(self,*args):
        while self.practice_examples_box.count():
            widget=self.practice_examples_box.takeAt(0).widget()
            if widget:widget.deleteLater()
        self.practice_examples.hide()
        self.practice_explanation.set_data(None,None)
        self.practice_feedback.clear();self.practice_feedback.hide()
        self.revealed=False;self.answer.hide();self.again.setEnabled(False);self.remembered.setEnabled(False)
        self.again.hide();self.remembered.hide()
        active=self.index<len(self.queue);self.practice_frame.setVisible(active);self.reveal.setEnabled(active);self.reveal.setVisible(active)
        item=self.queue[self.index] if active else {}
        daily = self._previous_review is not None
        new = daily and active and is_new(item)
        mode = 'recall' if daily else self.mode.currentData()
        recall=mode=='recall'
        self.practice_audio.bind(item,locked=recall and not new)
        self.practice_listen.bind(item.get('native_text',''),item.get('source_language',''),locked=recall and not new)
        self.practice_instruction.setText('Recall the missing expression before revealing. Pronunciation appears with the answer.' if recall else 'Recall the expression’s meaning in this sentence before revealing.')
        self.focus_expression.setText('Expression: '+item.get('native_text',''))
        self.focus_expression.setVisible(active and vocabulary_card(item) and not recall)
        self.practice_start.setVisible(not active)
        self.practice_start.setText('Keep practicing' if self.started else 'Start practice')
        self.skip.setVisible(active and not daily)
        prompt,hint=practice_prompt(item,mode)
        self.front.setText(annotate_hanzi(prompt) if daily else prompt)
        self.hint.setText(annotate_hanzi(hint) if daily else hint);self.hint.setVisible(bool(hint))
        message='Choose a language, then start practice.' if not self.started else ('Session complete.' if self.queue else 'No due cards. Save and review a card first.')
        if self.started and self.queue and not active:
            remembered=self.session_results.count('remembered')
            again=self.session_results.count('again')
            skipped=self.session_results.count('skipped')
            message=f'Session complete · {remembered} remembered · {again} to revisit · {skipped} skipped'
            self.practice_instruction.setText('Your review schedule is saved. Skipped cards stay due.')
        badge=BADGES.get(item.get('source_language'),'?')
        label=('New' if is_new(item) else 'Review')+(' · AI example' if item.get('card_type')=='practice_sentence' else '')
        self.progress.setText(f'Card {self.index+1} of {len(self.queue)} · {badge} · {label}' if active else message)
        self.progress_bar.setRange(0,max(1,len(self.queue)));self.progress_bar.setValue(min(self.index,len(self.queue)));self.progress_bar.setVisible(bool(self.queue))
        self.reveal.setText('Reveal expression' if recall else 'Reveal meaning')
        interval=min(365,max(1,int(item.get('interval_days',0))*2))
        self.remembered.setText(f'Remembered · {interval} '+('day' if interval==1 else 'days'))
        if daily and active:
            snapshot = daily_session(self.book,self.config)
            self._show_daily_status(snapshot)
            self.progress.setText(f'Cards · {snapshot["count"]} / {snapshot["goal"]} complete   •   Conversation next')
            self.progress_bar.setRange(0,snapshot['goal']+1)
            self.progress_bar.setValue(snapshot['count'])
            if new:
                self.practice_instruction.setText('Study the expression, then try saying it from memory.')
                self.front.setText('New expression')
                self.reveal_answer()

    def reveal_answer(self):
        if self.index>=len(self.queue):return
        item=self.queue[self.index];self.revealed=True
        self.practice_audio.bind(item)
        self.practice_listen.bind(item.get('native_text',''),item.get('source_language',''))
        self._explanation_data(self.practice_explanation,item)
        daily = self._previous_review is not None
        mode = 'recall' if daily else self.mode.currentData()
        values=((self.pronunciation,'' if daily else item.get('native_phonetics','')),
            (self.back,annotate_hanzi(answer_text(item,mode)) if daily else item.get('target_text','') if mode=='understand' else answer_text(item,mode)),
            (self.practice_usage,' · '.join(x for x in (item.get('usage',''),item.get('usage_note',''),item.get('uncertainty','')) if x)),
            (self.practice_notes,'Your notes · '+item['notes'] if item.get('notes') else ''),
            (self.practice_context,'Earlier dialogue · '+' / '.join(x.get('text','') for x in item.get('conversation_context',[]) if isinstance(x,dict)) if item.get('conversation_context') else ''))
        for label,text in values:
            label.setText(annotate_hanzi(text) if daily and label in (self.practice_usage,self.practice_notes,self.practice_context) else text)
            label.setVisible(bool(text))
        while self.practice_examples_box.count():
            widget=self.practice_examples_box.takeAt(0).widget()
            if widget:widget.deleteLater()
        from core.dictionary import examples
        other=[e for e in item.get('dictionary_examples_view',examples(item)) if e.get('sentence')!=item.get('example_sentence')]
        if other:
            title=QLabel('More examples from your conversations');title.setObjectName('learningCaption');self.practice_examples_box.addWidget(title)
            for example in other:
                text=example.get('sentence','')
                if example.get('translation'):text+='\n'+example['translation']
                if daily:text=annotate_hanzi(text)
                label=CopyableLabel(text);label.setWordWrap(True);self.practice_examples_box.addWidget(label)
        self.practice_examples.setVisible(bool(other))
        self.answer.show();self.reveal.hide();self.again.show();self.remembered.show();self.again.setEnabled(True);self.remembered.setEnabled(True)

    def grade(self,remembered):
        if not self.revealed or self.index>=len(self.queue):return
        from datetime import datetime
        now = datetime.now().astimezone()
        if self._today_review_day and self._today_review_day != now.date().isoformat():
            self._open_studio()
            return
        try:self.book.grade(self.queue[self.index]['id'],remembered,now=now,new_limit=self.config.practice_new_per_day,daily_goal=self.config.practice_daily_goal,extra=self._extra_practice or self._previous_review is not None)
        except (ValueError,OSError) as exc:self.progress.setText(str(exc));return
        if self.events:self.events.practice_recorded.emit()
        self.daily_progress.refresh()
        self.session_results.append('remembered' if remembered else 'again')
        self.index+=1
        if self._previous_review is not None and self.index>=len(self.queue):
            self._start_today()
            return
        self.show_card()
        self.practice_feedback.setText('Review saved.' if remembered else 'Review saved · revisit in 10 minutes.');self.practice_feedback.show()

    def skip_card(self):
        if self.index>=len(self.queue):return
        self.session_results.append('skipped');self.index+=1;self.show_card()
        self.practice_feedback.setText('Skipped · review date unchanged.');self.practice_feedback.show()

    def _stash_draft(self):
        if self.loading or not self._loaded_card_id:return
        changed=(self.original.toPlainText(),self.meaning.toPlainText(),self.notes.toPlainText())!=(self._loaded_item.get('native_text',''),self._loaded_item.get('target_text',''),self._loaded_item.get('notes',''))
        if changed:
            self._drafts[self._loaded_card_id]=dict(original=self.original.toPlainText(),meaning=self.meaning.toPlainText(),notes=self.notes.toPlainText(),editing=self.editor.editing,checked=self.checked.isChecked(),baseline=(self._loaded_item.get('native_text',''),self._loaded_item.get('target_text','')))
        else:self._drafts.pop(self._loaded_card_id,None)

    def _disk_stamp(self):
        try:
            stat=(data_dir()/'phrases.json').stat();return (stat.st_mtime_ns,stat.st_size)
        except FileNotFoundError:return None
        except OSError:return object()

    def refresh_if_changed(self):
        if self._disk_stamp()!=self._loaded_stamp:self.reload()

    def activate(self):
        self.refresh_if_changed()
        self.list.viewport().update();self.editor.update_saved_time(self._loaded_item)
        if self.tabs.currentWidget() is self.dictionary:self.dictionary.reload()
        self.topic_decks.refresh();self.daily_progress.refresh()
        if self.embedded:self._adapt_layout()

    def back_to_cards(self):
        self._detail_open=False;self._adapt_layout()

    def _adapt_layout(self):
        self.practice_center.setFixedWidth(max(200,min(680,self.width()-24)))
        if not self.embedded:return
        compact=self.width()<780;has_item=bool(self._loaded_card_id)
        self.editor.back.setVisible(compact)
        self.browser.setVisible(not compact or not (self._detail_open and has_item))
        self.editor.setVisible(has_item and (not compact or self._detail_open))
        if self._compact!=compact and not compact:self.cards_split.setSizes([300,max(400,self.width()-320)])
        self._compact=compact

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'practice_center'):self._adapt_layout()

    def dispose(self):
        if self.disposed:return
        if self.service:
            if self._category_token:self.service.cancel(self._category_token)
            try:self.service.categories_completed.disconnect(self._categories_completed)
            except (RuntimeError,TypeError):pass
        self.daily_progress.timer.stop();self.sentence_batch.dispose()
        if self.events is not None:
            try:self.events.card_saved.disconnect(self._card_saved)
            except (TypeError,RuntimeError):pass
        if getattr(self,'phrase_popup',None):self.phrase_popup.close()
        if self.paste_popup is not None:self.paste_popup.reject()
        if hasattr(self,'dictionary'):self.dictionary.dispose()
        self.editor.audio.dispose();self.practice_audio.dispose();self.editor.listen.dispose();self.practice_listen.dispose()
        self.disposed=True;self.editor.deactivate();self.editor.explanation.dispose();self.practice_explanation.dispose()


class LearningDeckPage(LearningDeckContent,QWidget):
    def __init__(self,config,phrasebook,parent=None,events=None,service=None):
        super().__init__(config,phrasebook,parent,events,service,embedded=True)


class LearningDeckDialog(LearningDeckContent,QDialog):
    """Compatibility host for standalone diagnostics; production uses LearningDeckPage."""
    def done(self,result):
        self.editor.reject();self.dispose();super().done(result)
