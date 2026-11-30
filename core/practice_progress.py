"""Durable daily unique-card progress, independent of cards and review schedules."""
from datetime import datetime,timedelta,date
import json,logging
from core.preferences import data_dir,write_json

FILE='practice-progress.json'

def read_progress():
    try:state=json.loads((data_dir()/FILE).read_text(encoding='utf8'))
    except FileNotFoundError:return {'version':1,'days':{}}
    if not isinstance(state,dict) or state.get('version')!=1 or not isinstance(state.get('days'),dict):raise ValueError('Practice progress is unreadable. Your saved file was retained.')
    for day,value in state['days'].items():
        date.fromisoformat(day)
        if not isinstance(value,dict) or not isinstance(value.get('cards'),dict) or any(not isinstance(k,str) or v not in ('new','review') for k,v in value['cards'].items()):raise ValueError('Invalid daily practice record.')
    return state

def merge_event(state,identifier,event):
    if not isinstance(event,dict) or event.get('kind') not in ('new','review'):raise ValueError('Invalid pending practice record.')
    day=event.get('day')
    if not isinstance(day,str):raise ValueError('Invalid practice date.')
    date.fromisoformat(day)
    goal=event.get('goal')
    if type(goal) is not int or not 1<=goal<=50:raise ValueError('Invalid practice goal.')
    daily=state['days'].setdefault(day,{'cards':{},'completed':False})
    daily['cards'].setdefault(identifier,event['kind'])
    daily['completed']=bool(daily.get('completed')) or len(daily['cards'])>=goal

def merged_progress(items):
    state=read_progress()
    for item in items:
        if item.get('practice_progress_pending'):merge_event(state,item['id'],item['practice_progress_pending'])
    return state

def flush_pending(items):
    # A card's pending receipt is committed with its review date. It recovers a
    # failed second-file write, and must be flushed before another grade/delete.
    state=merged_progress(items)
    if any(item.get('practice_progress_pending') for item in items):write_json(FILE,state)
    return state

def persist_grade(state,identifier,event):
    merge_event(state,identifier,event)
    try:write_json(FILE,state)
    except OSError:logging.exception('Daily progress will be recovered from the saved review receipt')

def progress_snapshot(book,goal=5,now=None):
    now=now or datetime.now().astimezone();today=now.date();goal=max(1,min(50,int(goal)))
    state=merged_progress(book.items());days=state['days'];current=days.get(today.isoformat(),{}).get('cards',{})
    count=len(current);complete=count>=goal
    def done(day):return complete if day==today else bool(days.get(day.isoformat(),{}).get('completed'))
    cursor=today if complete else today-timedelta(days=1);streak=0
    while done(cursor):streak+=1;cursor-=timedelta(days=1)
    monday=today-timedelta(days=today.weekday())
    week=[dict(day=(monday+timedelta(days=i)).isoformat(),done=done(monday+timedelta(days=i)),today=monday+timedelta(days=i)==today) for i in range(7)]
    return dict(count=count,new=sum(v=='new' for v in current.values()),reviews=sum(v=='review' for v in current.values()),goal=goal,complete=complete,remaining=max(0,goal-count),streak=streak,week=week)
