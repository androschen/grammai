"""Daily Mandarin plan and streak, backed by saved grades and path attempts."""
from datetime import datetime, timedelta, date

from core.practice_progress import FILE, merged_progress
from core.practice_topics import introduced_today, is_new
from core.preferences import write_json
from core.speaking_path import load_progress


def _plan_cards(items, days, plans, config, now):
    today = now.date().isoformat()
    last_in_today = {}
    for day, identifiers in plans.items():
        if day < today:
            graded = days.get(day, {}).get('cards', {})
            for identifier in identifiers:
                if identifier in graded:
                    last_in_today[identifier] = max(day, last_in_today.get(identifier, ''))

    new_limit = config.practice_new_per_day
    new_slots = max(0, new_limit - introduced_today(items, now))
    eligible = [item for item in items if item.get('source_language') == 'zh'
                and item.get('reviewed_by_user') is True and (new_limit or not is_new(item))]
    # Prefer recent saves among unseen cards and keep the same tie order on later rotations.
    eligible.sort(key=lambda item: (item.get('saved_at') or '', item['id']), reverse=True)
    eligible.sort(key=lambda item: last_in_today.get(item['id'], ''))

    plan = []
    for item in eligible[:min(3, config.practice_daily_goal)]:
        if is_new(item):
            if not new_slots:
                break
            new_slots -= 1
        plan.append(item['id'])
    return plan


def daily_session(book, config, now=None, *, start=False):
    now = now or datetime.now().astimezone()
    today = now.date()
    key = today.isoformat()
    items = book.items()
    state = merged_progress(items)
    days = state['days']
    record = days.get(key, {})
    plans = state.get('mandarin_sessions', {})
    if not isinstance(plans, dict) or any(
        not isinstance(ids,list) or any(not isinstance(identifier,str) for identifier in ids)
        for ids in plans.values()
    ):
        raise ValueError('Invalid saved daily session')
    plan = plans.get(key)
    graded = record.get('cards', {})
    cards = {item['id']: item for item in items}
    if plan is None:
        plan = _plan_cards(items, days, plans, config, now)
        if start:
            state.setdefault('mandarin_sessions', {})[key] = plan
            write_json(FILE, state)
            plans = state['mandarin_sessions']

    attempts = {}
    for entry in load_progress().values():
        receipts = entry.get('daily_attempts', {})
        if isinstance(receipts, dict):
            attempts.update(receipts)

    # Keep historical card-goal days and completed daily plans.
    cutoff = min(plans, default=key)
    completed = {date.fromisoformat(day) for day, value in days.items()
                 if day < cutoff and value.get('completed')}
    for day, identifiers in plans.items():
        if day in attempts and set(identifiers) <= days.get(day, {}).get('cards', {}).keys():
            completed.add(date.fromisoformat(day))

    # Removed cards are excused from the current plan. Save the adjustment so a
    # completed day can still be reconstructed after the date rolls over.
    available = [identifier for identifier in plan if identifier in graded or (
        identifier in cards and cards[identifier].get('reviewed_by_user'))]
    if start and available != plan:
        plans[key] = available
        write_json(FILE, state)
    plan = available
    remaining = [cards[identifier] for identifier in plan if identifier not in graded]
    complete = key in attempts and not remaining and key in plans
    if complete:
        completed.add(today)
    streak = 0
    day = today if complete else today - timedelta(days=1)
    while day in completed:
        streak += 1
        day -= timedelta(days=1)
    best = run = 0
    previous = date.min
    for day in sorted(completed):
        run = run + 1 if (day - previous).days == 1 else 1
        best = max(best, run)
        previous = day
    monday = today - timedelta(days=today.weekday())
    week = [dict(day=day.isoformat(), done=day in completed, today=day == today)
            for day in (monday + timedelta(days=index) for index in range(7))]
    return dict(day=key, count=len(plan) - len(remaining), goal=len(plan),
                remaining=remaining, attempt=attempts.get(key), complete=complete,
                started=key in plans, streak=streak, best=best, total=len(completed), week=week,
                expressions=[cards[identifier] for identifier in plan if identifier in graded and identifier in cards])
