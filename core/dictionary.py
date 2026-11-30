"""Personal expressions and real examples, projected without migrating old cards."""
from copy import deepcopy
from datetime import datetime, timezone
import unicodedata
from uuid import uuid4
from audio.library import audio_transaction

MAX_EXAMPLES = 24


def normalized(text):
    return ' '.join(unicodedata.normalize('NFKC', str(text)).casefold().split())


def primary_example(item):
    return dict(id='primary', sentence=item.get('example_sentence',''),
        translation=item.get('example_translation',''), saved_at=item.get('saved_at',''),
        notes='', context=item.get('conversation_context',[]),
        original_text=item.get('original_speech') or (item.get('example_sentence','') if item.get('example_role','original')=='original' else ''), original_language=item.get('original_language') or item.get('source_language',''),
        role=item.get('example_role','original'), **({'audio':item['audio']} if item.get('audio') else {}))


def examples(item):
    result=[primary_example(item)] if item.get('example_sentence') else []
    extra=item.get('dictionary_examples',[])
    if not isinstance(extra,list) or any(not isinstance(e,dict) for e in extra):
        raise ValueError('Cannot read conversation examples. Your saved file has been kept.')
    result.extend(deepcopy(extra))
    return result


def expression_key(item):
    return (normalized(item.get('native_text','')),item.get('source_language',''),
            item.get('target_language',''),normalized(item.get('target_text','')))


class Dictionary:
    def __init__(self, book):
        self.book=book

    def entries(self):
        items=self.book.items();groups={}
        def collect(item,view):
            key=expression_key(item)
            if key not in groups:
                groups[key]=dict(deepcopy(item),dictionary_members=[],dictionary_examples_view=[])
            entry=groups[key]
            if not item.get('_dictionary_derived'):entry['dictionary_members'].append(item['id'])
            for example in view:
                identity=(example.get('sentence'),example.get('role','original'),
                          example.get('original_text'),example.get('original_language'))
                found=next((e for e in entry['dictionary_examples_view'] if
                    (e.get('sentence'),e.get('role','original'),e.get('original_text'),e.get('original_language'))==identity),None)
                if found is None:entry['dictionary_examples_view'].append(dict(example,card_id=item.get('_source_card_id',item['id'])))
                elif not found.get('audio') and example.get('audio'):found['audio']=example['audio']
        # Explicit vocabulary cards own notes and practice schedules when both exist.
        for item in items:
            if item.get('card_type')=='vocabulary':collect(item,examples(item))
        for card in items:
            for word in breakdown_entries(card):collect(word,examples(word))
        return list(groups.values())

    @audio_transaction
    def keep(self, entry):
        """Explicitly retain one suggested word for independent practice; never edit its parent."""
        if not entry.get('_dictionary_derived'):return entry
        # Resolve against current saved data instead of trusting a stale UI snapshot.
        current=self.entries()
        existing=next((x for x in current if not x.get('_dictionary_derived') and expression_key(x)==expression_key(entry)),None)
        if existing:return existing
        fresh=next((x for x in current if x['id']==entry['id']),None)
        if fresh is None:raise ValueError('The saved breakdown changed. Reopen this word.')
        payload=dict(phrase=fresh['native_text'],sentence=fresh['example_sentence'],language=fresh['source_language'],
            original_text=fresh['original_speech'],original_language=fresh['source_language'],text_role='original',
            example_translation=fresh.get('example_translation',''),context=fresh.get('conversation_context',[]),generated_reply=bool(fresh.get('_dictionary_generated')),practice_deck=fresh.get('practice_deck'),practice_topic=fresh.get('practice_topic',''))
        return self.create(payload,dict(usage_note=fresh.get('usage_note','')),fresh['target_text'],
                           target_language=fresh['target_language'],reviewed=True,audio=fresh.get('audio'))

    def matches(self, phrase, language, target):
        return [x for x in self.entries() if not x.get('_dictionary_derived') and normalized(x.get('native_text'))==normalized(phrase)
                and x.get('source_language')==language and x.get('target_language')==target]

    @audio_transaction
    def add_example(self, identifier, payload, value, meaning, notes='', target_language='id',
                    reviewed=False, audio=None):
        from ml.phrase_explanation import explanation_input
        checked=explanation_input(payload)
        if not reviewed:
            raise ValueError('Check the expression and meaning before saving.')
        if not isinstance(meaning,str) or not meaning.strip() or len(meaning)>4000 or not isinstance(notes,str) or len(notes)>4000:
            raise ValueError('A checked meaning is required; keep meaning and notes within 4,000 characters.')
        items=deepcopy(self.book.items(force=True))
        item=next((x for x in items if x['id']==identifier),None)
        if item is None:
            raise ValueError('This expression was deleted. Choose another entry or save a new meaning.')
        if item.get('card_type')!='vocabulary' or normalized(item.get('native_text'))!=normalized(checked['phrase']) or item.get('source_language')!=checked['language'] or item.get('target_language')!=target_language:
            raise ValueError('The chosen dictionary entry does not match this expression and language.')
        sentence=payload.get('sentence','').strip()
        if len(sentence)>4000:
            raise ValueError('Keep the original example within 4,000 characters.')
        candidate=dict(id=uuid4().hex,sentence=sentence,
            translation=str(payload.get('example_translation','')).strip(),
            original_text=str(payload.get('original_text') or (sentence if checked['text_role']=='original' else '')).strip(),
            original_language=checked['original_language'],role='generated' if checked.get('generated_reply') else checked['text_role'],
            saved_at=datetime.now(timezone.utc).isoformat(),notes=notes.strip(),meaning=meaning.strip(),
            context=checked['context'],why=str(value.get('why') or value.get('usage_note') or '')[:4000])
        if any(len(x)>4000 for x in candidate.values() if isinstance(x,str)):
            raise ValueError('Each example field must be at most 4,000 characters.')
        identity=lambda e:(e.get('sentence'),e.get('role','original'),e.get('original_text'),e.get('original_language'))
        # Include every legacy card in this sense when checking duplicates.
        for sibling in items:
            if sibling.get('card_type')=='vocabulary' and expression_key(sibling)==expression_key(item):
                for example in examples(sibling):
                    if identity(example)==identity(candidate):
                        # A repeated save is an idempotent operation, not a new card.
                        return dict(item,dictionary_save_status='already_saved')
        if len(item.get('dictionary_examples',[]))>=MAX_EXAMPLES:
            raise ValueError('This meaning has 24 additional examples. Save a different meaning or keep the sentence card.')
        if checked.get('generated_reply'):candidate['original_text']=''
        self.book._attach_audio(candidate,None if checked.get('generated_reply') else audio)
        item.setdefault('dictionary_examples',[]).append(candidate)
        self.book._write(items)
        return dict(item,dictionary_save_status='example_added')

    @audio_transaction
    def create(self,payload,value,meaning,notes='',target_language='id',reviewed=False,audio=None):
        # New meanings use an explicit separate card identity, even in the same sentence.
        return self.book.save_vocabulary(payload,value,meaning,notes,target_language,
            reviewed=reviewed,audio=audio,new_sense=True)


def breakdown_entries(card):
    """Read existing original-speech units; no model calls or writes on browsing."""
    if card.get('card_type')=='reply':return
    value=card.get('learning_explanation')
    if not isinstance(value,dict) or not isinstance(value.get('words'),list):return
    from ml.card_explanation import card_payload,learning_source
    payload=card_payload(card);full_source=learning_source(payload);generated=bool(payload.get('generated_reply'))
    source=value.get('source',full_source)
    language=payload['original_language'] if payload['text_role']=='translation' else payload['language']
    target=value.get('language') or card.get('target_language')
    if language not in ('zh','th','en','id') or target not in ('zh','th','en','id'):return
    if not isinstance(source,str) or not source or source not in full_source:return
    for index,word in enumerate(value['words'][:24]):
        if not isinstance(word,dict):continue
        text=word.get('text');meaning=word.get('meaning')
        if not isinstance(text,str) or not isinstance(meaning,str):continue
        text=text.strip();meaning=meaning.strip()
        if not text or len(text)>120 or not meaning or len(meaning)>4000 or text not in source or not any(unicodedata.category(c)[0] in ('L','N') for c in text):continue
        # Keep the original sentence as evidence, even when the saved card is a translation.
        translation=(value.get('sentence_meaning') or '') if target==card.get('target_language') else ''
        if not translation and payload['text_role']!='translation':translation=card.get('example_translation') or card.get('target_text','')
        reason=word.get('reason') if isinstance(word.get('reason'),str) else ''
        pronunciation=word.get('pronunciation') if isinstance(word.get('pronunciation'),str) else ''
        yield dict(id='breakdown:'+card['id']+':'+str(index),card_type='vocabulary',
            _dictionary_derived=True,_dictionary_generated=generated,_source_card_id=card['id'],native_text=text,target_text=meaning,
            source_language=language,target_language=target,native_phonetics=pronunciation,notes='',
            example_sentence=full_source,example_translation=translation,original_speech=full_source,
            original_language=language,example_role='generated' if generated else 'original',saved_at=card.get('saved_at',''),
            usage_note=reason,conversation_context=card.get('conversation_context',[]),practice_deck=card.get('practice_deck'),practice_topic=card.get('practice_topic',''),
            **({'audio':deepcopy(card['audio'])} if card.get('audio') and not generated else {}))
