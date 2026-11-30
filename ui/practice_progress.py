"""Daily progress shown on the Practice Today page."""
from datetime import datetime
from PySide6.QtCore import QTimer,Qt
from PySide6.QtWidgets import QFrame,QVBoxLayout,QHBoxLayout,QLabel,QProgressBar
from core.practice_progress import progress_snapshot
from core.daily_session import daily_session
from core.reminders import reminder_status

class DailyPracticeProgress(QFrame):
    def __init__(self,config,book,parent=None,*,combined=False):
        super().__init__(parent);self.config,self.book=config,book;self.setObjectName('dictionarySection')
        self.combined=combined
        box=QVBoxLayout(self);box.setContentsMargins(16,12,16,12);box.setSpacing(8)
        row=QHBoxLayout();self.title=QLabel();self.title.setObjectName('field');row.addWidget(self.title,1);self.streak=QLabel();self.streak.setObjectName('hint');row.addWidget(self.streak);box.addLayout(row)
        self.bar=QProgressBar();self.bar.setObjectName('learningProgress');self.bar.setTextVisible(False);self.bar.setFixedHeight(6);self.bar.setAccessibleName('Unique cards practiced toward today’s goal');box.addWidget(self.bar)
        if combined:self.bar.setAccessibleName('Cards and conversation completed toward today’s goal')
        self.detail=QLabel();self.detail.setWordWrap(True);self.detail.setObjectName('hint');self.detail.setToolTip('A card counts once per local day after Again or Remembered. Reveal and Skip do not count.');box.addWidget(self.detail)
        row=QHBoxLayout();self.days=[]
        for name in ('M','T','W','T','F','S','S'):
            label=QLabel(name);label.setAlignment(Qt.AlignmentFlag.AlignCenter);label.setFixedSize(22,22);row.addWidget(label);self.days.append(label)
        row.addStretch();box.addLayout(row)
        self.reminder=QLabel();self.reminder.setWordWrap(True);self.reminder.setObjectName('hint');box.addWidget(self.reminder)
        self.timer=QTimer(self);self.timer.setInterval(60000);self.timer.timeout.connect(self.refresh);self.timer.start();self.refresh()
    def refresh(self):
        try:
            value=(daily_session(self.book,self.config) if self.combined else
                   progress_snapshot(self.book,self.config.practice_daily_goal))
            self.title.setText('Daily goal complete ✓' if value['complete'] else 'Today · '+str(value['count'])+' / '+str(value['goal'])+' cards')
            self.streak.setText(str(value['streak'])+'-day streak' if value['streak'] else 'Start your streak')
            if self.combined:
                attempt = int(bool(value['attempt']))
                self.title.setText('Daily goal complete ✓' if value['complete'] else 'Today’s goal')
                self.bar.setRange(0,value['goal']+1)
                self.bar.setValue(value['count']+attempt)
                self.detail.setText(f'Cards {value["count"]} / {value["goal"]} · Conversation {attempt} / 1\n'
                                    f'Best streak {value["best"]} · {value["total"]} practice days')
                milestone = next((days for days in (3,7,14,30) if days > value['streak']),None)
                if milestone and value['streak'] and milestone-value['streak'] == 1:
                    self.detail.setText(self.detail.text()+f'\nOne day to a {milestone}-day streak')
                self.reminder.setText(reminder_status(self.config,self.book,combined=True))
            else:
                self.bar.setRange(0,value['goal']);self.bar.setValue(min(value['count'],value['goal']))
                self.detail.setText(str(value['count'])+(' card today · ' if value['count']==1 else ' cards today · ')+str(value['new'])+' new · '+str(value['reviews'])+' reviews')
                self.reminder.setText(reminder_status(self.config,self.book))
            from ui.learning_style import learning_palette
            p=learning_palette(self)
            for label,day in zip(self.days,value['week']):
                label.setToolTip(day['day']+(' · Goal reached' if day['done'] else ' · Goal unfinished'))
                label.setStyleSheet('border-radius:11px;background:'+ (p['wash'] if day['done'] else p['bg'])+';color:'+p['ink']+';'+('border:1px solid '+p['accent']+';' if day['today'] else 'border:none;'))
        except (OSError,ValueError,TypeError):
            self.title.setText('Daily progress unavailable');self.detail.setText('Saved progress was retained. Try reopening Practice.');self.streak.clear();self.reminder.clear()
    def showEvent(self,event):super().showEvent(event);self.refresh()
