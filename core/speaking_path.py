"""A small authored Chinese communication path, independent of saved cards and AI.

Progress is a learner report of support used, never an automatic mastery score.
"""
from datetime import date, timedelta
from core.preferences import read_json, write_json

FILE = 'communication-practice.json'
LESSONS = (
    dict(id='repeat', goal='Meminta orang mengulangi', title='Ask someone to repeat', text='可以再说一遍吗？',
         reading='Kěyǐ zài shuō yí biàn ma?', meaning='Bisa ulangi sekali lagi?',
         usage='Gunakan ketika kamu tidak mendengar atau belum menangkap ucapan seseorang.',
         words=[('可以', 'bisa / boleh'), ('再', 'lagi'), ('说', 'mengatakan'), ('一遍', 'satu kali'), ('吗', 'penanda pertanyaan')],
         starter='可以再 ___ 吗？',
         scenes=[('Teman menyebut waktu bertemu, tetapi kamu tidak menangkapnya.', '我们三点见。', 'Kita bertemu jam tiga.'),
                 ('Petugas menyebut nomor kamar. Kamu tidak mendengarnya dengan jelas.', '你的房间是二零五。', 'Kamarmu nomor 205.'),
                 ('Teman menyebut nama tempat, tetapi kamu melewatkannya.', '我们在公园见。', 'Kita bertemu di taman.')]),
    dict(id='slower', goal='Meminta orang berbicara lebih pelan', title='Ask someone to speak more slowly', text='可以说慢一点吗？',
         reading='Kěyǐ shuō màn yì diǎn ma?', meaning='Bisa bicara sedikit lebih pelan?',
         usage='Gunakan ketika ucapan terlalu cepat. 慢一点 berarti sedikit lebih pelan.',
         words=[('可以', 'bisa / boleh'), ('说', 'berbicara'), ('慢', 'pelan'), ('一点', 'sedikit'), ('吗', 'penanda pertanyaan')],
         starter='可以说 ___ 一点吗？',
         scenes=[('Teman menjelaskan rencana terlalu cepat. Minta dia memperlambat ucapannya.', '我们先吃饭，然后去看电影。', 'Kita makan dulu, lalu menonton film.'),
                 ('Petugas menjelaskan arah terlalu cepat. Minta dia berbicara lebih pelan.', '先往前走，再向右转。', 'Jalan lurus dulu, lalu belok kanan.'),
                 ('Rekanmu menjelaskan tugas terlalu cepat. Minta dia memperlambat ucapannya.', '你先看一下这个，然后告诉我。', 'Lihat ini dulu, lalu beri tahu aku.')]),
    dict(id='meaning', goal='Menanyakan arti kata', title='Ask what a word means', text='这个词是什么意思？',
         reading='Zhè ge cí shì shén me yì si?', meaning='Apa arti kata ini?',
         usage='Tunjuk atau sebut kata yang belum kamu pahami, lalu tanyakan artinya.',
         words=[('这个', 'ini'), ('词', 'kata'), ('是', 'adalah'), ('什么', 'apa'), ('意思', 'arti')],
         starter='这个词是什么 ___？',
         scenes=[('Teman memakai kata 方便. Tanyakan arti kata itu.', '明天方便吗？', 'Besok waktunya cocok / memungkinkan?'),
                 ('Kamu menunjuk kata 推荐 pada menu. Tanyakan artinya kepada teman.', '这是今天的推荐。', 'Ini rekomendasi hari ini.'),
                 ('Kamu menunjuk kata 附近 pada pesan. Tanyakan artinya.', '附近有一家咖啡店。', 'Ada kedai kopi di dekat sini.')]),
)


def load_progress():
    state = read_json(FILE, {})
    if not isinstance(state, dict):
        return {}
    return {k: v for k, v in state.items() if k in {x['id'] for x in LESSONS} and isinstance(v, dict)}


def daily_lesson(today=None):
    today = today or date.today()
    state = load_progress()
    scheduled = []
    for lesson in LESSONS:
        try:
            scheduled.append((date.fromisoformat(state[lesson['id']]['due']), lesson))
        except (KeyError, TypeError, ValueError):
            continue
    due = [entry for entry in scheduled if entry[0] <= today]
    if due:
        return min(due, key=lambda entry: entry[0])[1], True, None
    scheduled_ids = {lesson['id'] for _, lesson in scheduled}
    fresh = next((lesson for lesson in LESSONS if lesson['id'] not in scheduled_ids), None)
    return fresh, False, min((day for day, _ in scheduled), default=None) if fresh is None else None


def today_conversation(today=None):
    """Choose the least recently completed goal in Today practice."""
    day = (today or date.today()).isoformat()
    state = load_progress()
    last_completed = {}
    for lesson_id, entry in state.items():
        receipts = entry.get('daily_attempts', {})
        if isinstance(receipts, dict):
            last_completed[lesson_id] = max((key for key in receipts if key < day), default='')

    lesson = min(LESSONS, key=lambda item: last_completed.get(item['id'], ''))
    entry = state.get(lesson['id'], {})
    recall = bool(last_completed.get(lesson['id']) or entry.get('attempts'))
    return lesson, recall


def recommended(today=None):
    lesson, _, _ = daily_lesson(today)
    return lesson or LESSONS[0]


def record_attempt(lesson_id, scene, helped, today=None, *, daily_session=False):
    if lesson_id not in {x['id'] for x in LESSONS} or scene not in range(3):
        raise ValueError('Unknown lesson or situation')
    today = today or date.today()
    state = load_progress()
    entry = state.get(lesson_id, {})
    attempts = entry.get('attempts', [])
    if not isinstance(attempts, list):
        attempts = []
    attempts = [x for x in attempts if isinstance(x, dict)][-29:]
    transfer = not helped and any(x.get('day', '') < today.isoformat() and x.get('scene') != scene for x in attempts)
    attempts.append(dict(day=today.isoformat(), scene=scene, helped=bool(helped)))
    daily_attempts = entry.get('daily_attempts', {})
    if not isinstance(daily_attempts, dict):
        daily_attempts = {}
    entry = dict(attempts=attempts, status='used_again' if transfer else 'helped' if helped else 'independent',
                 due=(today + timedelta(days=1 if helped else 3)).isoformat())
    if daily_session:
        daily_attempts[today.isoformat()] = dict(lesson_id=lesson_id, helped=bool(helped), due=entry['due'])
    if daily_attempts:
        entry['daily_attempts'] = daily_attempts
    state[lesson_id] = entry
    write_json(FILE, state)
    return entry


def next_scene(lesson):
    attempts = load_progress().get(lesson['id'], {}).get('attempts', [])
    last = attempts[-1].get('scene', -1) if isinstance(attempts, list) and attempts and isinstance(attempts[-1], dict) else -1
    return (last + 1) % 3 if type(last) is int else 0


def exercise(lesson, scene):
    situation, incoming, incoming_meaning = lesson['scenes'][scene]
    return dict(situation=situation, instruction=lesson['goal'], example=lesson['text'],
                example_reading=lesson['reading'], example_meaning=lesson['meaning'],
                meaning=lesson['meaning'], usage=lesson['usage'], starter=lesson['starter'],
                hint=lesson['starter'], incoming=incoming, incoming_meaning=incoming_meaning,
                words=[dict(word=w, meaning=m) for w, m in lesson['words']])
