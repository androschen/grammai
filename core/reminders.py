"""Daily, local-time due-card reminders. No inference or persistent background process."""
from datetime import datetime,timedelta
import json,logging,re
from PySide6.QtCore import QObject,QTimer
from core.preferences import data_dir,write_json


def valid_time(value):return isinstance(value,str) and re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',value) is not None


def read_state():
    path=data_dir()/'practice-reminder.json'
    try:value=json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:return {}
    if not isinstance(value,dict):raise ValueError('Invalid reminder state')
    return value


class PracticeReminders(QObject):
    def __init__(self,config,events,book,notifier,parent=None,clock=None,*,combined=False):
        super().__init__(parent);self.config,self.events,self.book,self.notifier=config,events,book,notifier
        self.clock=clock or (lambda:datetime.now().astimezone());self.closed=False;self.testing=False;self.last_startup=False
        self.combined=combined
        self.timer=QTimer(self);self.timer.setInterval(60000);self.timer.timeout.connect(self.tick)
        notifier.completed.connect(self._delivered);events.practice_recorded.connect(self.record_practice)
        events.reminder_test_requested.connect(self.test);events.state_changed.connect(self.update)
    def start(self):self.update();self.timer.start();QTimer.singleShot(1500,self.tick)
    def update(self,*args):
        if self.config.start_with_windows!=self.last_startup:
            from core.windows_notifications import set_startup
            try:set_startup(self.config.start_with_windows);self.last_startup=self.config.start_with_windows
            except OSError:self.events.reminder_feedback.emit(False,'Could not change Start with Windows. Try saving that setting again.')
    def record_practice(self):
        try:
            state=read_state();state['last_practice_date']=self.clock().date().isoformat();write_json('practice-reminder.json',state)
        except (OSError,ValueError):logging.exception('Could not retain practice reminder progress')
    def tick(self):
        if self.closed or not self.config.practice_reminder_enabled or self.notifier.process:return
        now=self.clock();today=now.date().isoformat()
        if not valid_time(self.config.practice_reminder_time):return
        hour,minute=map(int,self.config.practice_reminder_time.split(':'));scheduled=now.replace(hour=hour,minute=minute,second=0,microsecond=0)
        # Never replay missed days, or interrupt hours after a missed reminder.
        if not timedelta(0)<=now-scheduled<=timedelta(minutes=15):return
        try:
            state=read_state()
            if state.get('last_notification_date')==today or state.get('last_attempt_date')==today:return
            complete,due,remaining=reminder_progress(self.config,self.book,now,self.combined)
            if self.config.practice_reminder_skip_completed and complete:return
            if not due:return
            # Persist before sending: restarts or a blocked Windows notifier cannot spam.
            state['last_attempt_date']=today;state['last_delivery_status']='sending';write_json('practice-reminder.json',state)
        except (OSError,ValueError):logging.exception('Practice reminder skipped: deck or reminder state unavailable');return
        self.testing=False;self.delivery_day=today
        options = {'combined': True} if self.combined else {}
        self.notifier.send(due,remaining=remaining if self.config.practice_reminder_skip_completed else None,**options)
    def test(self):
        if self.closed:return
        if self.notifier.process:self.events.reminder_feedback.emit(False,'A reminder is already being sent.');return
        self.testing=True;self.notifier.send(5,test=True)
    def _delivered(self,ok,message):
        if self.testing:self.events.reminder_feedback.emit(ok,message)
        else:
            try:
                state=read_state();state['last_delivery_status']='sent' if ok else 'failed';state['last_delivery_message']=message
                if ok:state['last_notification_date']=getattr(self,'delivery_day',self.clock().date().isoformat())
                write_json('practice-reminder.json',state)
            except (OSError,ValueError):logging.exception('Could not retain reminder delivery result')
            self.events.reminder_feedback.emit(ok,message)
            if not ok:logging.warning('Practice reminder: %s',message)
        self.testing=False
    def close(self):self.closed=True;self.timer.stop();self.notifier.close()


def reminder_progress(config,book,now,combined):
    if combined:
        from core.daily_session import daily_session
        session = daily_session(book,config,now)
        return session['complete'], max(1,len(session['remaining'])), None
    from core.practice_progress import progress_snapshot
    from core.practice_topics import PracticeTopics
    progress=progress_snapshot(book,config.practice_daily_goal,now)
    fresh,reviews=PracticeTopics(book).options(new_limit=config.practice_new_per_day,review_limit=1000,now=now)
    return progress['complete'],len(fresh)+len(reviews),progress['remaining']


def reminder_status(config,book,now=None,*,combined=False):
    """Explain the same eligibility rules as the scheduler without sending."""
    now=now or datetime.now().astimezone()
    if not config.practice_reminder_enabled:return 'Reminders off'
    complete,due,remaining=reminder_progress(config,book,now,combined)
    if config.practice_reminder_skip_completed and complete:return 'Today skipped · Daily goal reached'
    if not due:return 'Today skipped · No cards ready'
    state=read_state();today=now.date().isoformat()
    if state.get('last_attempt_date')==today and state.get('last_delivery_status')=='failed':return 'Delivery failed · Use Send test to check Windows notifications'
    if state.get('last_notification_date')==today:return 'Sent to Windows today · Check Notification Center'
    if state.get('last_attempt_date')==today:return 'Today’s reminder attempted · Check Notification Center'
    hour,minute=map(int,config.practice_reminder_time.split(':'));scheduled=now.replace(hour=hour,minute=minute,second=0,microsecond=0)
    when='Tomorrow' if now-scheduled>timedelta(minutes=15) else 'Today'
    suffix=(' · '+str(remaining)+' '+('card' if remaining==1 else 'cards')+' left') if remaining is not None and when=='Today' and config.practice_reminder_skip_completed else ''
    return when+' at '+config.practice_reminder_time+suffix
