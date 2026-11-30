"""Topic deck overview and explicit card categorization inside Learning deck."""
from PySide6.QtCore import Qt,Signal,QSignalBlocker
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QScrollArea,QFrame,QLineEdit
from ui.controls import WheelSafeComboBox
from ui.icons import icon_button
from core.practice_topics import TOPICS,PracticeTopics,deck_key


class PracticeDecks(QWidget):
    start_requested=Signal(str,str)
    add_requested=Signal(str,str)
    extra_requested=Signal()
    categorize_requested=Signal()
    def __init__(self,config,book,parent=None):
        super().__init__(parent);self.config,self.book=config,book;self.selected='all';self.buttons={};self.labels={}
        self.resume_scope = None
        layout=QVBoxLayout(self);layout.setContentsMargins(8,8,8,8);layout.setSpacing(14)
        row=QHBoxLayout();title=QLabel('Your topic decks');title.setObjectName('field');row.addWidget(title,1)
        self.language=WheelSafeComboBox()
        for name,key in [('All languages',''),('Chinese','zh'),('Thai','th'),('English','en'),('Indonesian','id')]:self.language.addItem(name,key)
        self.language.currentIndexChanged.connect(self.refresh);row.addWidget(self.language);layout.addLayout(row)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.Shape.NoFrame)
        body=QWidget();rows=QVBoxLayout(body);rows.setContentsMargins(0,0,0,0);rows.setSpacing(4)
        for key,(name,description) in {'all':('All decks','Mix topics and saved conversations'),**TOPICS}.items():
            button=QPushButton();button.setObjectName('practiceDeckRow');button.setCheckable(True);button.setAccessibleName(name);button.setMinimumHeight(76)
            button.clicked.connect(lambda checked=False,key=key:self.select(key))
            content=QHBoxLayout(button);content.setContentsMargins(12,10,12,10);left=QVBoxLayout();left.setSpacing(3)
            title=QLabel(name);title.setObjectName('field');description_label=QLabel(description);description_label.setObjectName('hint');count=QLabel();count.setObjectName('hint')
            for label in (title,description_label,count):label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True);label.setTextFormat(Qt.TextFormat.PlainText)
            left.addWidget(title);left.addWidget(description_label);content.addLayout(left,1);content.addWidget(count);rows.addWidget(button);self.buttons[key]=button;self.labels[key]=count
        rows.addStretch();scroll.setWidget(body);layout.addWidget(scroll,1)
        self.summary=QLabel();self.summary.setWordWrap(True);self.summary.setObjectName('field');layout.addWidget(self.summary)
        row=QHBoxLayout();self.add=QPushButton('Add sentences');self.add.clicked.connect(lambda:self.add_requested.emit(self.selected if self.selected not in ('all','personal') else 'food',self.language.currentData()));row.addWidget(self.add);row.addStretch()
        self.start=QPushButton('Start practice');self.start.setObjectName('learningPrimary');self.start.clicked.connect(lambda:self.start_requested.emit(self.selected,self.language.currentData()));row.addWidget(self.start);layout.addLayout(row)
        row=QHBoxLayout();self.organize=QPushButton('Organize cards');self.organize.setToolTip('Use local AI to categorize uncategorized cards. You can change each category in card details.');self.organize.clicked.connect(self.categorize_requested.emit);row.addWidget(self.organize)
        self.extra=QPushButton('Extra practice');self.extra.setToolTip('Another batch of new cards and due reviews, beyond your daily new-card target.');self.extra.clicked.connect(self.extra_requested.emit);row.addWidget(self.extra);layout.addLayout(row)
        self.status=QLabel();self.status.setObjectName('hint');self.status.setWordWrap(True);layout.addWidget(self.status)
        self.refresh()
    def select(self,key):self.selected=key;self.refresh()
    def refresh(self,*args):
        store=PracticeTopics(self.book);language=self.language.currentData()
        resume = self.resume_scope == (self.selected, language)
        self.start.setText('Continue review' if resume else 'Start practice')
        try:
            for key,button in self.buttons.items():
                fresh,reviews=store.options(key,language,self.config.practice_new_per_day,self.config.practice_reviews_per_session)
                name,description=('All decks','Mix topics and saved conversations') if key=='all' else TOPICS[key]
                self.labels[key].setText(str(len(fresh))+' new · '+str(len(reviews))+' reviews');button.setChecked(key==self.selected)
                if key==self.selected:chosen=fresh,reviews
            fresh,reviews=chosen;name='All decks' if self.selected=='all' else TOPICS[self.selected][0]
            self.summary.setText(name+' · '+str(len(fresh))+' new + '+str(len(reviews))+' due reviews')
            self.start.setEnabled(resume or bool(fresh or reviews));self.add.setVisible(self.selected!='personal')
            available=store.session(deck=self.selected,language=language,new_limit=max(3,self.config.practice_new_per_day),review_limit=self.config.practice_reviews_per_session,extra=True)
            self.extra.setEnabled(bool(available));self.organize.setEnabled(any(not x.get('practice_deck') for x in self.book.items()))
            self.status.setText('Daily targets are a starting point. Extra practice lets you keep learning.')
        except (ValueError,OSError) as exc:self.summary.setText('Practice unavailable');self.status.setText(str(exc));self.start.setEnabled(False)


class CardCategory(QWidget):
    move_requested=Signal(str,str)
    def __init__(self,parent=None):
        super().__init__(parent);self.baseline=None
        row=QHBoxLayout(self);row.setContentsMargins(0,0,0,0)
        self.deck=WheelSafeComboBox();self.deck.setMinimumContentsLength(8);self.deck.setSizeAdjustPolicy(WheelSafeComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.deck.setAccessibleName('Card topic deck')
        for key,(name,_) in TOPICS.items():self.deck.addItem(name,key)
        self.topic=QLineEdit();self.topic.setMaxLength(80);self.topic.setPlaceholderText('Topic (optional)');self.topic.setAccessibleName('Card topic')
        self.save=icon_button('bookmark','Save card category',self);row.addWidget(self.deck);row.addWidget(self.topic,1);row.addWidget(self.save)
        self.deck.currentIndexChanged.connect(self.changed);self.topic.textChanged.connect(self.changed);self.save.clicked.connect(lambda:self.move_requested.emit(self.deck.currentData(),self.topic.text()))
    def load(self,item):
        self.setVisible(bool(item));self.baseline=(deck_key(item),item.get('practice_topic',''))
        with QSignalBlocker(self.deck):self.deck.setCurrentIndex(self.deck.findData(self.baseline[0]))
        with QSignalBlocker(self.topic):self.topic.setText(self.baseline[1])
        self.changed()
    def changed(self,*args):self.save.setEnabled(self.baseline is not None and self.baseline!=(self.deck.currentData(),self.topic.text().strip()))
