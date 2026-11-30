"""Topic metadata, bounded new-card introduction, and due review selection."""
from copy import deepcopy
from datetime import datetime,timezone
from hashlib import sha256
from itertools import zip_longest
from uuid import uuid4
import unicodedata
from audio.library import audio_transaction

TOPICS={
 'food':('Food & shopping','Ordering, paying, shopping'),
 'travel':('Travel & getting around','Directions, stations, transport'),
 'work':('Work & study','Help, deadlines, learning'),
 'feelings':('Feelings & relationships','Emotions, friends, family'),
 'everyday':('Everyday conversation','Friends, plans, small talk'),
 'personal':('Other / uncategorized','Saved conversations without a topic')}


def is_new(item):
    """Legacy conversation saves omitted practice_new; history is authoritative."""
    return not item.get('last_practised_at') and not item.get('introduced_at')


def deck_key(item):return item.get('practice_deck') if item.get('practice_deck') in TOPICS else 'personal'


def sentence_key(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum())


def introduced_today(items,now):
    count=0
    for item in items:
        try:day=datetime.fromisoformat(item.get('introduced_at','')).astimezone(now.tzinfo).date()
        except (TypeError,ValueError):continue
        count+=day==now.date()
    return count


class PracticeTopics:
    def __init__(self,book):self.book=book
    def options(self,deck='all',language='',new_limit=3,review_limit=7,now=None,extra=False,exclude=()):
        now=now or datetime.now().astimezone();items=self.book.items()
        excluded=set(exclude)
        matches=lambda x:x['id'] not in excluded and (deck=='all' or deck_key(x)==deck) and (not language or x.get('source_language')==language)
        fresh=[x for x in items if is_new(x) and x.get('reviewed_by_user') is True and matches(x)]
        fresh.sort(key=lambda x:(x.get('saved_at',''),x['id']))
        # Rotate topics without losing oldest-first ordering within each topic.
        if deck=='all':
            groups={key:[] for key in TOPICS}
            for card in fresh:groups[deck_key(card)].append(card)
            fresh=[card for row in zip_longest(*groups.values()) for card in row if card]
        remaining=max(0,int(new_limit)-introduced_today(items,now)) if not extra else max(1,int(new_limit))
        fresh=fresh[:remaining]
        reviews=[x for x in self.book.due(language,now) if not is_new(x) and matches(x)]
        def priority(x):
            try:
                due=datetime.fromisoformat(x.get('due_at',''));date=(due if due.tzinfo else due.replace(tzinfo=timezone.utc)).astimezone(now.tzinfo).date()
            except (ValueError,TypeError):date=now.date()
            tie=sha256((now.date().isoformat()+x['id']).encode()).hexdigest()
            return date,tie
        reviews.sort(key=priority)
        return fresh,reviews[:max(0,int(review_limit))]
    def session(self,**kwargs):
        fresh,reviews=self.options(**kwargs);result=[]
        for new,review in zip_longest(fresh,reviews):
            if new:result.append(new)
            if review:result.append(review)
        return result
    @audio_transaction
    def apply_categories(self,categories):
        """Only fill uncategorized cards; preserve explicit user assignments."""
        items=self.book.items(force=True);count=0
        for item in items:
            key=categories.get(item['id'])
            if key in TOPICS and not item.get('practice_deck'):
                item['practice_deck']=key;count+=1
        if count:self.book._write(items)
        return count
    @audio_transaction
    def assign(self,identifier,deck,topic=''):
        if deck not in TOPICS or not isinstance(topic,str) or len(topic)>80:raise ValueError('Choose a deck and a topic of at most 80 characters.')
        items=self.book.items(force=True);item=next((x for x in items if x['id']==identifier),None)
        if item is None:raise ValueError('This card was deleted. Reopen the deck.')
        item.update(practice_deck=deck,practice_topic=topic.strip());self.book._write(items);return dict(item)
    @audio_transaction
    def add_generated(self,deck,topic,language,target,drafts):
        if deck not in TOPICS or deck=='personal' or not isinstance(topic,str) or not topic.strip() or len(topic)>80:raise ValueError('Choose a topic deck and a short situation.')
        if language not in ('zh','th','en','id') or target not in ('zh','th','en','id') or language==target:raise ValueError('Choose different learning and meaning languages.')
        if not isinstance(drafts,list) or not 1<=len(drafts)<=5:raise ValueError('Select one to five checked sentence drafts.')
        from ml.phonetics import phonetics_auto
        from ml.card_explanation import validate_learning
        items=deepcopy(self.book.items(force=True));known={(x.get('source_language'),sentence_key(x.get('native_text',''))) for x in items}
        saved=[];skipped=0;now=datetime.now(timezone.utc).isoformat()
        for draft in drafts:
            if draft.get('checked') is not True:raise ValueError('Check every selected sentence and meaning before saving.')
            text=draft.get('text');meaning=draft.get('meaning');notes=draft.get('notes','')
            if any(not isinstance(v,str) for v in (text,meaning,notes)) or not text.strip() or not meaning.strip() or len(text)>180 or len(meaning)>500 or len(notes)>4000:raise ValueError('Use short sentences and meanings; keep notes within 4,000 characters.')
            identity=language,sentence_key(text)
            if identity in known:skipped+=1;continue
            item=dict(id=uuid4().hex,card_type='practice_sentence',generated_by='local_ai',native_text=text.strip(),target_text=meaning.strip(),
                native_phonetics=phonetics_auto(text),phonetics=phonetics_auto(meaning),source_language=language,target_language=target,
                practice_deck=deck,practice_topic=topic.strip(),practice_new=True,saved_at=now,reviewed_by_user=True,reviewed_at=now,notes=notes.strip())
            value=draft.get('explanation')
            if value:
                payload=dict(sentence=text.strip(),language=language,text_role='original',original_text=text.strip(),original_language=language,generated_reply=True)
                item['learning_explanation']=dict(validate_learning(value,payload),language=target)
            items.append(item);saved.append(item);known.add(identity)
        if saved:self.book._write(items)
        return dict(saved=saved,skipped=skipped)
