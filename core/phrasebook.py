"""Opt-in, phrasebook with a hard serialized-size quota."""
from datetime import datetime,timezone
import json
from uuid import uuid4
from core.preferences import write_json,data_dir
import logging
from audio.library import audio_transaction

MAX_PHRASES=1000
MAX_BYTES=2*1024*1024


class DeckReadError(ValueError):
    """Unreadable data is not an empty deck and must never be overwritten."""


class Phrasebook:
    def items(self,force=False):
        path=data_dir()/'phrases.json'
        try:
            stat=path.stat()
        except FileNotFoundError:
            self._cache_key=None;self._cache=[]
            return []
        except OSError as exc:
            raise DeckReadError(f'Cannot access saved cards ({type(exc).__name__}). File: {path}') from exc
        key=(str(path),stat.st_mtime_ns,stat.st_size)
        if force or key!=getattr(self,'_cache_key',None):
            try:
                # Read this exact path, and accept BOMs from Windows JSON editors.
                items=json.loads(path.read_text(encoding='utf-8-sig'))
                if not isinstance(items,list) or any(not isinstance(x,dict) or not isinstance(x.get('id'),str) or not x['id'] for x in items):
                    raise ValueError('Invalid deck format')
            except (OSError,ValueError) as exc:
                self._cache_key=None
                logging.warning('Cannot read saved deck %s (%s)',path,type(exc).__name__)
                raise DeckReadError(f'Cannot read saved cards ({type(exc).__name__}). File: {path}') from exc
            self._cache=items;self._cache_key=key
        return [dict(x) for x in self._cache]

    @audio_transaction
    def save(self,update,notes='',reviewed=False,audio=None,*,pasted_explanation=None,study_context=''):
        fields={'native_text':update.native_text,'target_text':update.target_text,
                'phonetics':update.phonetics,'native_phonetics':update.native_phonetics,
                'source_language':update.source_language,'target_language':update.target_language,
                'notes':notes.strip()}
        if pasted_explanation is not None:
            from ml.card_explanation import validate_learning
            from ml.phonetics import contains_cjk
            source=fields['native_text']
            meaning=fields['target_text']
            if not reviewed or fields['source_language']!='zh' or not contains_cjk(source) or not 0<len(source)<=120 or not meaning.strip():
                raise ValueError('Check the pasted Mandarin and its meaning before saving.')
            if audio is not None or not isinstance(study_context,str) or len(study_context)>160:
                raise ValueError('A pasted card supports text and up to 160 characters of context.')
            result=validate_learning(pasted_explanation,dict(sentence=source,language='zh'))
            if result['source'] != source:
                raise ValueError('Generate a complete breakdown of the pasted text before saving.')
            fields.update(source_kind='pasted', study_context=study_context.strip(),
                          learning_explanation=dict(result,language=fields['target_language']))
        if any(len(value)>4000 for value in fields.values()):
            raise ValueError('Each text field must be at most 4,000 characters.')
        items=self.items()
        existing=next((i for i,item in enumerate(items) if item.get('card_type') not in ('vocabulary','reply','practice_sentence') and all(item.get(k)==fields.get(k) for k in ('native_text','target_text','source_language','target_language','source_kind'))),None)
        if existing is not None:
            item=dict(items[existing],**dict(fields,notes=fields['notes'] or items[existing].get('notes','')))
            items[existing]=item
        else:
            if len(items)>=MAX_PHRASES:
                raise ValueError('Phrasebook is full (1,000 phrases). Delete an entry before saving another.')
            item=dict(fields,id=uuid4().hex,saved_at=datetime.now(timezone.utc).isoformat())
            items.append(item)
        if reviewed:
            item['reviewed_by_user']=True
            item['reviewed_at']=datetime.now(timezone.utc).isoformat()
        self._attach_audio(item,audio)
        self._write(items)
        return item

    @audio_transaction
    def save_vocabulary(self,payload,value,meaning,notes='',target_language='id',reviewed=False,audio=None,new_sense=False):
        """Persist a reviewed expression with its real dialogue, never a generated example."""
        from ml.phrase_explanation import explanation_input
        from ml.phonetics import phonetics_auto
        checked=explanation_input(payload)
        if not reviewed:
            raise ValueError('Check the expression and meaning before saving.')
        phrase=checked['phrase'];sentence=payload['sentence'].strip()
        meaning=meaning.strip();notes=notes.strip()
        if not meaning or target_language not in ('zh','th','en','id'):
            raise ValueError('A meaning and supported explanation language are required.')
        fields=dict(card_type='vocabulary',native_text=phrase,target_text=meaning,
            native_phonetics=phonetics_auto(phrase),phonetics=phonetics_auto(meaning),
            source_language=checked['language'],target_language=target_language,notes=notes,
            example_sentence=sentence,example_translation=str(payload.get('example_translation','')).strip(),
            original_speech=str(payload.get('original_text','')).strip(),
            original_language=checked['original_language'],example_role=checked['text_role'],
            usage=str(value.get('usage','')).strip(),usage_note=str(value.get('usage_note','')).strip(),
            uncertainty=str(value.get('uncertainty','')).strip(),conversation_context=checked['context'])
        from core.practice_topics import TOPICS
        if payload.get('practice_deck') in TOPICS:
            topic=payload.get('practice_topic','')
            if not isinstance(topic,str) or len(topic)>80:raise ValueError('Keep the card topic within 80 characters.')
            fields.update(practice_deck=payload['practice_deck'],practice_topic=topic.strip())
        if checked.get('generated_reply'):fields.update(generated_by='local_ai',example_role='generated',original_speech='')
        from ml.card_explanation import validate_learning, learning_source
        if 'words' in value:
            fields['learning_explanation']=dict(validate_learning(value,checked),language=target_language)
        if any(len(v)>4000 for v in fields.values() if isinstance(v,str)):
            raise ValueError('Each text field must be at most 4,000 characters.')
        items=self.items()
        identity=('native_text','source_language','target_language','example_sentence')
        item=next((x for x in items if x.get('card_type')=='vocabulary' and all(x.get(k)==fields[k] for k in identity) and (not new_sense or x.get('target_text')==meaning) and x.get('example_role','original')==fields['example_role']),None)
        if item is None:
            item=dict(id=uuid4().hex,saved_at=datetime.now(timezone.utc).isoformat());items.append(item)
        elif item.get('target_text')!=meaning:
            item.pop('due_at',None);item.pop('interval_days',None)
        if not notes:fields['notes']=item.get('notes','')
        item.update(fields,reviewed_by_user=True,reviewed_at=datetime.now(timezone.utc).isoformat())
        self._attach_audio(item,None if checked.get('generated_reply') else audio)
        self._write(items)
        return dict(item)

    @audio_transaction
    def save_reply(self,payload,reply,meaning,notes='',target_language='id',reviewed=False):
        from ml.reply_suggestions import reply_input
        from ml.phonetics import phonetics_auto
        checked=reply_input(payload)
        if not reviewed:raise ValueError('Check the reply and meaning before saving.')
        text=reply.get('text','');meaning=meaning.strip();notes=notes.strip()
        if not isinstance(text,str) or not 0<len(text.strip())<=180 or not meaning or target_language not in ('id','en','zh','th') or any(len(x)>4000 for x in (meaning,notes)):
            raise ValueError('A short reply and a checked meaning are required.')
        fields=dict(card_type='reply',generated_by='local_ai',native_text=text.strip(),target_text=meaning,
            native_phonetics=phonetics_auto(text),phonetics=phonetics_auto(meaning),source_language=checked['language'],
            target_language=target_language,notes=notes,reply_question=checked['text'],reply_label=str(reply.get('label',''))[:70],
            conversation_context=checked['context'])
        items=self.items();identity=('native_text','source_language','target_language','reply_question')
        item=next((x for x in items if x.get('card_type')=='reply' and all(x.get(k)==fields[k] for k in identity)),None)
        if item is None:
            item=dict(id=uuid4().hex,saved_at=datetime.now(timezone.utc).isoformat());items.append(item)
        elif item.get('target_text')!=meaning:
            item.pop('due_at',None);item.pop('interval_days',None);item.pop('learning_explanation',None)
        if not notes:fields['notes']=item.get('notes','')
        item.update(fields,reviewed_by_user=True,reviewed_at=datetime.now(timezone.utc).isoformat())
        # A generated reply has no original recording; the heard question is separate context.
        item.pop('audio',None)
        self._write(items)
        return dict(item)

    def _attach_audio(self,item,audio):
        if audio is None:return
        from audio.library import AudioLibrary
        if not isinstance(audio,dict) or not AudioLibrary().available({'audio':audio}):
            raise ValueError('Original audio could not be saved. Try again or save text only.')
        item['audio']=dict(audio)

    @audio_transaction
    def remove_audio(self,identifier):
        items=self.items();item=next((x for x in items if x['id']==identifier),None)
        if item is None:raise ValueError('This card was deleted.')
        previous=item.pop('audio',None)
        self._write(items)
        self._release_audio(previous,items)

    def _release_audio(self,metadata,items):
        if not metadata:return
        name=metadata.get('file')
        from audio.library import audio_metadata
        if any(metadata.get('file')==name for x in items for metadata in audio_metadata(x)):return
        from audio.library import AudioLibrary
        try:AudioLibrary().path(name).unlink(missing_ok=True)
        except (ValueError,OSError):logging.warning('Unused audio retained for explicit Storage cleanup.')

    def _write(self,items):
        if len(items)>MAX_PHRASES:
            raise ValueError('Learning deck reached its 1,000-card limit.')
        size=len(json.dumps(items,ensure_ascii=False,indent=2).encode('utf-8'))
        if size>MAX_BYTES:
            raise ValueError('Phrasebook reached its 2 MB limit. Delete entries before saving more.')
        write_json('phrases.json',items)

    @audio_transaction
    def update_notes(self,identifier,notes):
        if not isinstance(notes,str) or len(notes)>4000:raise ValueError('Keep notes within 4,000 characters.')
        items=self.items();item=next((x for x in items if x['id']==identifier),None)
        if item is None:raise ValueError('This card was deleted. Reopen the deck.')
        item['notes']=notes.strip();self._write(items)

    @audio_transaction
    def update_card(self,identifier,native_text,target_text,notes,reviewed):
        if not reviewed:
            raise ValueError('Confirm that you checked this sentence and its meaning before saving.')
        if not native_text.strip() or not target_text.strip() or any(len(x)>4000 for x in (native_text,target_text,notes)):
            raise ValueError('Original and meaning are required; keep each field within 4,000 characters.')
        from ml.phonetics import phonetics_auto
        items=self.items()
        item=next((x for x in items if x['id']==identifier),None)
        if item is None:
            raise ValueError('This card was deleted. Reopen the deck.')
        if item.get('card_type')=='vocabulary' and (len(native_text.strip())>120 or native_text.strip() not in item.get('example_sentence','')):
            raise ValueError('The expression must occur in its saved example (up to 120 characters).')
        changed=(item.get('native_text'),item.get('target_text'))!=(native_text.strip(),target_text.strip())
        item.update(native_text=native_text.strip(),target_text=target_text.strip(),notes=notes.strip(),
                    native_phonetics=phonetics_auto(native_text.strip()),phonetics=phonetics_auto(target_text.strip()),
                    reviewed_by_user=True,reviewed_at=datetime.now(timezone.utc).isoformat())
        if changed:
            item.pop('learning_explanation',None)
            item.pop('due_at',None);item.pop('interval_days',None)
        self._write(items)

    @audio_transaction
    def save_explanation(self,identifier,value,language):
        from ml.card_explanation import card_payload,validate_learning,learning_source
        items=self.items();item=next((x for x in items if x['id']==identifier),None)
        if item is None:raise ValueError('This card was deleted. Reopen the deck.')
        payload=card_payload(item)
        item['learning_explanation']=dict(validate_learning(value,payload),language=language)
        self._write(items)
        return dict(item)

    @audio_transaction
    def grade(self,identifier,remembered,now=None,new_limit=3,daily_goal=5,extra=False):
        from datetime import timedelta
        now=now or datetime.now().astimezone()
        items=self.items();item=next((x for x in items if x['id']==identifier),None)
        if item is None or item.get('reviewed_by_user') is not True:
            raise ValueError('Review and confirm this card before practising it.')
        from core.practice_progress import flush_pending,persist_grade
        progress=flush_pending(items)
        from core.practice_topics import is_new
        receipt=dict(day=now.date().isoformat(),kind='new' if is_new(item) else 'review',goal=max(1,min(50,int(daily_goal))))
        if is_new(item):
            from core.practice_topics import introduced_today
            if not extra and introduced_today(items,now)>=new_limit:raise ValueError('Today’s new-card target is reached. Choose Extra practice to continue.')
            item['practice_new']=False;item['introduced_at']=now.isoformat()
        interval=max(0,min(365,int(item.get('interval_days',0))))
        interval=min(365,max(1,interval*2)) if remembered else 0
        item.update(interval_days=interval,last_practised_at=now.isoformat(),
                    due_at=(now+timedelta(days=interval,minutes=0 if remembered else 10)).isoformat())
        item['practice_progress_pending']=receipt
        self._write(items)
        persist_grade(progress,identifier,receipt)

    def due(self,language='',now=None):
        now=now or datetime.now(timezone.utc)
        result=[]
        for item in self.items():
            if item.get('practice_new') is True or item.get('reviewed_by_user') is not True or (language and item.get('source_language')!=language):
                continue
            try:
                due=datetime.fromisoformat(item.get('due_at',''))
                if due.tzinfo is None:due=due.replace(tzinfo=timezone.utc)
            except (TypeError,ValueError):due=now
            if due<=now:result.append(item)
        return result

    @audio_transaction
    def delete(self,identifier):
        from core.practice_progress import flush_pending
        flush_pending(self.items())
        from audio.library import audio_metadata
        items=self.items();old=[audio for x in items if x['id']==identifier for audio in audio_metadata(x)]
        remaining=[x for x in items if x['id']!=identifier]
        self._write(remaining)
        for metadata in old:self._release_audio(metadata,remaining)

    @audio_transaction
    def clear(self,preserve_audio=False):
        from core.practice_progress import flush_pending
        flush_pending(self.items())
        items=self.items();self._write([])
        if preserve_audio:return
        from audio.library import audio_metadata
        for item in items:
            for metadata in audio_metadata(item):self._release_audio(metadata,[])

    def stats(self):
        path=data_dir()/'phrases.json'
        return {'count':len(self.items()),'bytes':path.stat().st_size if path.is_file() else 0,
                'limit_bytes':MAX_BYTES,'limit_count':MAX_PHRASES}
