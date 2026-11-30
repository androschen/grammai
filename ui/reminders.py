"""Compact Learning settings using the shared settings palette and save flow."""
from PySide6.QtCore import QTime,Signal,Qt,QTimer
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QFrame,QTimeEdit,QPushButton,QSpinBox
from ui.controls import ToggleSwitch
from ui.icons import set_button_icon


class ReminderSettings(QWidget):
    def __init__(self,config,events,parent=None):
        super().__init__(parent);self.events=events
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(14)
        frame=QFrame();frame.setObjectName('modelRoleCard');goal_box=QVBoxLayout(frame);goal_box.setContentsMargins(18,18,18,18)
        row=QHBoxLayout();row.addWidget(QLabel('Daily card goal'));self.goal=QSpinBox();self.goal.setRange(1,50);self.goal.setSuffix(' cards');self.goal.setAccessibleName('Daily unique-card goal');row.addWidget(self.goal);goal_box.addLayout(row)
        self.goal.setToolTip('Today includes up to three cards within this goal.')
        self.today=QLabel();self.today.setObjectName('hint');self.today.setWordWrap(True);goal_box.addWidget(self.today);outer.addWidget(frame)
        frame=QFrame();frame.setObjectName('modelRoleCard');box=QVBoxLayout(frame);box.setContentsMargins(18,18,18,18);box.setSpacing(14)
        self.enabled=ToggleSwitch('Daily practice reminder');box.addWidget(self.enabled)
        hint=QLabel('A gentle nudge when your cards are due.');hint.setObjectName('hint');box.addWidget(hint)
        row=QHBoxLayout();row.addWidget(QLabel('Remind me at'));row.addStretch()
        self.time=QTimeEdit();self.time.setDisplayFormat('HH:mm');self.time.setAccessibleName('Daily practice reminder time');self.time.setToolTip('Your PC’s local time. Missed reminders expire after 15 minutes.');row.addWidget(self.time);box.addLayout(row)
        self.skip_completed=ToggleSwitch('Skip when my daily goal is complete');box.addWidget(self.skip_completed)
        self.next=QLabel();self.next.setObjectName('hint');self.next.setWordWrap(True);box.addWidget(self.next)
        self.test=QPushButton('Send test');set_button_icon(self.test,'bell');self.test.clicked.connect(events.reminder_test_requested.emit);box.addWidget(self.test,0,Qt.AlignmentFlag.AlignRight);outer.addWidget(frame)
        frame=QFrame();frame.setObjectName('modelRoleCard');box=QVBoxLayout(frame);box.setContentsMargins(18,18,18,18)
        self.startup=ToggleSwitch('Start GrammAI with Windows');box.addWidget(self.startup)
        hint=QLabel('Starts quietly in the tray so reminders stay available.');hint.setObjectName('hint');hint.setWordWrap(True);box.addWidget(hint);outer.addWidget(frame)
        frame=QFrame();frame.setObjectName('modelRoleCard');limits=QVBoxLayout(frame);limits.setContentsMargins(18,18,18,18)
        title=QLabel('Daily practice targets');title.setObjectName('field');limits.addWidget(title)
        row=QHBoxLayout();row.addWidget(QLabel('New cards / day'));self.new_limit=QSpinBox();self.new_limit.setRange(0,20);row.addWidget(self.new_limit);row.addWidget(QLabel('Reviews / session'));self.review_limit=QSpinBox();self.review_limit.setRange(1,50);row.addWidget(self.review_limit);limits.addLayout(row);outer.addWidget(frame)
        self.status=QLabel('Reminders work while GrammAI is running, including in the tray.');self.status.setObjectName('hint');self.status.setWordWrap(True);outer.addWidget(self.status)
        self.enabled.toggled.connect(self._enabled);events.reminder_feedback.connect(self.feedback);self.load(config)
        for signal in (self.goal.valueChanged,self.skip_completed.toggled,self.enabled.toggled,self.time.timeChanged):signal.connect(self.progress)
        self.timer=QTimer(self);self.timer.setInterval(60000);self.timer.timeout.connect(self.progress);self.timer.start()
    def load(self,c):
        self.config=c;self.goal.setValue(c.practice_daily_goal);self.skip_completed.setChecked(c.practice_reminder_skip_completed);self.enabled.setChecked(c.practice_reminder_enabled);self.time.setTime(QTime.fromString(c.practice_reminder_time,'HH:mm'));self.startup.setChecked(c.start_with_windows);self.new_limit.setValue(c.practice_new_per_day);self.review_limit.setValue(c.practice_reviews_per_session);self._enabled();self.progress()
    def progress(self,*args):
        from dataclasses import replace
        from core.phrasebook import Phrasebook
        from core.practice_progress import progress_snapshot
        from core.reminders import reminder_status
        try:
            c=replace(self.config,practice_daily_goal=self.goal.value(),practice_reminder_enabled=self.enabled.isChecked(),practice_reminder_skip_completed=self.skip_completed.isChecked(),practice_reminder_time=self.time.time().toString('HH:mm'))
            value=progress_snapshot(Phrasebook(),c.practice_daily_goal);self.today.setText('Today · '+str(value['count'])+' / '+str(value['goal'])+' unique cards · Again and Remembered count')
            self.next.setText(reminder_status(c,Phrasebook(),combined=True))
        except (OSError,ValueError,TypeError):self.today.setText('Daily progress unavailable');self.next.setText('Saved progress was retained.')
    def showEvent(self,event):super().showEvent(event);self.progress()
    def _enabled(self,*args):self.time.setEnabled(self.enabled.isChecked());self.test.setEnabled(self.enabled.isChecked())
    def apply_to(self,c):c.practice_daily_goal=self.goal.value();c.practice_reminder_skip_completed=self.skip_completed.isChecked();c.practice_reminder_enabled=self.enabled.isChecked();c.practice_reminder_time=self.time.time().toString('HH:mm');c.start_with_windows=self.startup.isChecked();c.practice_new_per_day=self.new_limit.value();c.practice_reviews_per_session=self.review_limit.value()
    def feedback(self,ok,message):self.status.setText(message);self.progress()
    def dispose(self):
        self.timer.stop()
        try:self.events.reminder_feedback.disconnect(self.feedback)
        except (TypeError,RuntimeError):pass
