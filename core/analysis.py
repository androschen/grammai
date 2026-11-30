"""Serialized local-model lifecycle and analysis; bounded session cache."""
from collections import OrderedDict
from dataclasses import replace, asdict
import json
from time import monotonic
from PySide6.QtCore import QObject, QThread, Signal, QTimer
from ml.context_analysis import analyze, analysis_input
from ml.local_analysis import LocalAnalysisRuntime


class AnalysisWorker(QThread):
    audio_level = Signal(int)
    result = Signal(object)
    progress = Signal(str)
    download_progress = Signal(str, int)

    def __init__(self, config, payload, runtime, operation='analyze', parent=None):
        super().__init__(parent)
        from threading import Event
        self.record_stop = Event()
        self.config,self.payload,self.runtime,self.operation=replace(config),payload,runtime,operation

    def run(self):
        started=monotonic()
        try:
            if self.operation=='install':
                from core.local_assets import install
                self.runtime.close()
                value=install(self.download_progress.emit,self.isInterruptionRequested)
            elif self.operation=='load':
                self.runtime.ensure_loaded(self.config,self.progress.emit,self.isInterruptionRequested)
                value={'status':self.runtime.status}
            elif self.operation=='unload':
                self.runtime.close()
                value={'status':'Unloaded'}
            elif self.operation=='explain':
                from ml.phrase_explanation import explain
                value=explain(self.config,self.payload,self.runtime,self.progress.emit,self.isInterruptionRequested)
            elif self.operation=='practice_transcribe':
                from ml.speaking_practice import transcribe_reply
                value=transcribe_reply(self.config,self.payload['language'],self.isInterruptionRequested,self.progress.emit,self.record_stop,self.audio_level.emit)
            elif self.operation=='practice_feedback':
                from ml.speaking_practice import reply_feedback
                value=reply_feedback(self.config,self.payload,self.runtime,self.isInterruptionRequested,self.progress.emit)
            elif self.operation=='practice_prompt':
                from ml.speaking_practice import practice_prompt
                value=practice_prompt(self.config,self.payload,self.runtime,self.isInterruptionRequested,self.progress.emit)
            elif self.operation=='categorize':
                from ml.card_categories import categorize
                value=categorize(self.config,self.payload,self.runtime,self.progress.emit,self.isInterruptionRequested)
            elif self.operation=='sentences':
                from ml.sentence_generation import generate
                value=generate(self.config,self.payload,self.runtime,self.progress.emit,self.isInterruptionRequested)
            elif self.operation=='reply':
                from ml.reply_suggestions import suggest_replies
                value=suggest_replies(self.config,self.payload,self.runtime,self.progress.emit,self.isInterruptionRequested)
            elif self.operation=='refine':
                from ml.qwen_translator import QwenTranslator
                translator=QwenTranslator(self.config,self.runtime)
                translator.ensure_loaded(self.progress.emit,self.isInterruptionRequested)
                value={'translation':translator.translate(self.payload['text'],self.payload['source'],
                    self.payload['target'],cancelled=self.isInterruptionRequested,context=self.payload.get('context'))}
                from core.model_info import local_ai_name
                value.update(model=local_ai_name(self.config,self.runtime),backend=self.runtime.status)
            elif self.operation=='compare':
                from core.translation_compare import compare_translations
                value=compare_translations(self.config,self.payload,self.runtime,
                    self.progress.emit,self.isInterruptionRequested)
            else:
                value=analyze(self.config,self.payload,runtime=self.runtime,
                    progress=self.progress.emit,cancelled=self.isInterruptionRequested)
            value=dict(value,duration_ms=(monotonic()-started)*1000)
        except Exception as exc:
            value={'error':str(exc)}
        if self.isInterruptionRequested():
            if self.operation in ('load','compare','refine','explain','reply','sentences','categorize','practice_feedback','practice_prompt') or (self.config.analysis_provider=='local' and self.operation=='analyze'):
                self.runtime.close()
        else:
            self.result.emit(value)


class AnalysisService(QObject):
    speaking_level=Signal(int)
    speaking_completed=Signal(str,object)
    completed=Signal(str,object)
    comparison_completed=Signal(str,object)
    translation_completed=Signal(str,object)
    phrase_completed=Signal(str,object)
    replies_completed=Signal(str,object)
    sentences_completed=Signal(str,object)
    categories_completed=Signal(str,object)
    idle=Signal()
    status_changed=Signal(str)
    progress_changed=Signal(str,int)
    management_finished=Signal(object)

    def __init__(self,parent=None,events=None,config=None):
        super().__init__(parent)
        self.worker=None
        self.cache=OrderedDict()
        self.token=None
        self.runtime=LocalAnalysisRuntime()
        self.events,self.config=events,config
        self.closing=False
        self.timer=QTimer(self)
        self.timer.setInterval(10000)
        self.timer.timeout.connect(self._idle_unload)
        self.timer.start()

    @property
    def busy(self):
        return self.worker is not None

    def _components_busy(self):
        from ui.model_setup import active_jobs
        return bool(active_jobs()) or bool(self.events and self.events.property('speech_switch_busy'))

    def _status(self,message):
        self.status_changed.emit(message)
        if self.events:
            self.events.setProperty('analysis_status',message)
            self.events.activity_changed.emit(message)

    def request(self,token,config,payload):
        if self.busy or self.closing or self._components_busy() or (self.events and (self.events.property('review_busy') or self.events.property('local_translation_owned'))):
            return False
        payload=analysis_input(payload)
        from pathlib import Path
        path=Path(config.analysis_gguf) if config.analysis_gguf else self.runtime.paths(config)[1]
        version=(str(path),path.stat().st_mtime_ns,path.stat().st_size) if path.is_file() else None
        settings={key:value for key,value in asdict(config).items() if key.startswith('analysis_')}
        key=json.dumps([3,settings,version,payload],sort_keys=True)
        self.token=token
        if key in self.cache:
            value=dict(self.cache[key],cached=True)
            QTimer.singleShot(0,lambda:self.completed.emit(token,value) if self.token==token else None)
            return True
        self._start(config,payload,'analyze',token,key)
        return True

    def manage(self,operation,config):
        if self.busy or self.closing or self._components_busy() or (self.events and (self.events.property('review_busy') or self.events.property('local_translation_owned'))) or operation not in ('install','load','unload'):
            return False
        self._start(config,{},operation)
        return True

    def explain(self,token,config,payload):
        if self.busy or self.closing or self._components_busy() or (self.events and any(self.events.property(p) for p in ('review_busy','local_translation_owned','benchmark_busy'))):
            return False
        from ml.phrase_explanation import explanation_input
        refresh=bool(payload.get('refresh'))
        payload=explanation_input(payload)
        from pathlib import Path
        path=Path(config.analysis_gguf) if config.analysis_gguf else self.runtime.paths(config)[1]
        version=(str(path),path.stat().st_mtime_ns,path.stat().st_size) if path.is_file() else None
        key=json.dumps(['phrase-v4',version,config.analysis_executable,config.analysis_context_tokens,
            config.analysis_explanation_language,config.analysis_reasoning,payload],sort_keys=True)
        self.token=token
        if key in self.cache and not refresh:
            value=dict(self.cache[key],cached=True)
            QTimer.singleShot(0,lambda:self.phrase_completed.emit(token,value) if self.token==token else None)
            return True
        self._start(replace(config,analysis_provider='local'),payload,'explain',token,key)
        return True

    def suggest_replies(self,token,config,payload):
        if self.busy or self.closing or self._components_busy() or (self.events and any(self.events.property(p) for p in ('review_busy','local_translation_owned','benchmark_busy'))):return False
        from ml.reply_suggestions import reply_input
        from pathlib import Path
        payload=reply_input(payload)
        path=Path(config.analysis_gguf) if config.analysis_gguf else self.runtime.paths(config)[1]
        version=(str(path),path.stat().st_mtime_ns,path.stat().st_size) if path.is_file() else None
        key=json.dumps(['replies-v5',version,config.analysis_executable,config.analysis_context_tokens,config.analysis_explanation_language,payload],sort_keys=True)
        self.token=token
        if key in self.cache:
            from copy import deepcopy
            value=dict(deepcopy(self.cache[key]),cached=True)
            QTimer.singleShot(0,lambda:self.replies_completed.emit(token,value) if self.token==token else None)
            return True
        self._start(replace(config,analysis_provider='local'),payload,'reply',token,key)
        return True

    def prepare_sentences(self,token,config,payload):
        if self.busy or self.closing or self._components_busy() or (self.events and any(self.events.property(p) for p in ('review_busy','local_translation_owned','benchmark_busy'))):return False
        from ml.sentence_generation import generation_input
        payload=generation_input(payload);self.token=token
        self._start(replace(config,analysis_provider='local'),payload,'sentences',token)
        return True

    def speaking(self, token, config, payload, *, record=False, prompt=False):
        if self.busy or self.closing or self._components_busy():
            return False
        if self.events and any(self.events.property(p) for p in ('review_busy','local_translation_owned','benchmark_busy')):
            return False
        if record and not getattr(self.events, 'comparison_allowed', lambda: True)():
            return False
        self.token = token
        self._start(config, payload, 'practice_transcribe' if record else ('practice_prompt' if prompt else 'practice_feedback'), token)
        return True

    def categorize_cards(self,token,config,payload):
        if self.busy or self.closing or self._components_busy() or (self.events and any(self.events.property(p) for p in ('review_busy','local_translation_owned','benchmark_busy'))):return False
        self.token=token
        self._start(replace(config,analysis_provider='local'),payload,'categorize',token)
        return True

    def refine(self,token,config,payload):
        if self.busy or self.closing or self._components_busy() or (self.events and (self.events.property('review_busy') or self.events.property('local_translation_owned') or self.events.property('benchmark_busy'))):
            return False
        self.token=token
        self._start(replace(config,analysis_provider='local'),payload,'refine',token)
        return True

    def compare(self,token,config,payload):
        if self.busy or self.closing or self._components_busy() or (self.events and (self.events.property('review_busy') or self.events.property('local_translation_owned'))):
            return False
        allowed=getattr(self.events,'comparison_allowed',lambda:True)
        if not allowed():
            raise ValueError('Stop live subtitles and wait for current model tasks to finish before comparing.')
        from ml.qwen_translator import translation_body
        translation_body(payload.get('text',''),payload.get('source'),payload.get('target'))
        self.token=token
        if self.events:
            self.events.setProperty('comparison_busy',True)
        self._start(config,dict(payload),'compare',token)
        return True

    def _start(self,config,payload,operation,token=None,key=None):
        self.worker=AnalysisWorker(config,payload,self.runtime,operation,self)
        self.worker.result.connect(lambda value:self._result(token,key,operation,value))
        self.worker.progress.connect(self._status)
        self.worker.audio_level.connect(self.speaking_level)
        self.worker.download_progress.connect(self.progress_changed)
        self.worker.finished.connect(self._finished)
        self._status({'install':'Downloading local AI assets','load':'Loading local AI model',
            'unload':'Unloading local model','compare':'Local translator comparison','refine':'Reviewing completed translation locally','explain':'Explaining selected phrase locally',
            'practice_prompt':'Preparing a speaking situation locally','practice_transcribe':'Opening microphone for practice','practice_feedback':'Checking your reply locally',
            'categorize':'Organizing saved cards locally','sentences':'Preparing practice sentence drafts locally','reply':'Suggesting short replies locally','analyze':'Local GPU analysis' if config.analysis_provider=='local' else 'Online analysis'}[operation])
        self.worker.start()

    def _result(self,token,key,operation,value):
        if operation in ('practice_transcribe', 'practice_feedback', 'practice_prompt'):
            if self.token==token:self.speaking_completed.emit(token,value)
        elif operation=='categorize':
            if self.token==token:self.categories_completed.emit(token,value)
        elif operation=='sentences':
            if self.token==token:self.sentences_completed.emit(token,value)
        elif operation=='reply':
            if self.token==token:
                if 'error' not in value:
                    from copy import deepcopy
                    self.cache[key]=deepcopy(value)
                    while len(self.cache)>80:self.cache.popitem(last=False)
                self.replies_completed.emit(token,value)
        elif operation=='explain':
            if self.token==token:
                if 'error' not in value:
                    self.cache[key]=dict(value)
                    while len(self.cache)>80:
                        self.cache.popitem(last=False)
                self.phrase_completed.emit(token,value)
        elif operation=='refine':
            if self.token==token:
                self.translation_completed.emit(token,value)
        elif operation=='compare':
            if self.token==token:
                self.comparison_completed.emit(token,value)
        elif operation!='analyze':
            self.management_finished.emit(dict(value,operation=operation))
        elif self.token==token:
            if 'error' not in value:
                self.cache[key]=dict(value)
                while len(self.cache)>80:
                    self.cache.popitem(last=False)
            self.completed.emit(token,value)
        if self.events and operation=='analyze' and 'error' not in value:
            self.events.setProperty('analysis_duration_ms',value.get('duration_ms'))
        self._status(value.get('error') or (self.runtime.status if self.runtime.loaded else 'Unloaded'))

    def cancel(self,token=None):
        if token is None or self.token==token:
            self.token=None
            if self.worker:
                self.worker.requestInterruption()
                if self.worker.operation in ('load','compare','refine','explain','reply','sentences','categorize','practice_feedback','practice_prompt') or (self.worker.config.analysis_provider=='local' and self.worker.operation=='analyze'):
                    self.runtime.interrupt()

    def shutdown(self):
        self.closing=True
        self.timer.stop()
        self.cancel()
        if not self.busy and not (self.events and self.events.property('local_translation_owned')):
            if self.runtime.loaded and self.config is not None:
                self._start(self.config,{},'unload')
            else:
                self.runtime.close()

    def _finished(self):
        worker,self.worker=self.worker,None
        if worker.operation=='compare' and self.events:
            self.events.setProperty('comparison_busy',False)
        worker.deleteLater()
        if self.closing and not (self.events and self.events.property('local_translation_owned')):
            self.runtime.close()
        if worker.isInterruptionRequested():
            self._status('Cancelled; ' + self.runtime.status)
        self.idle.emit()

    def _idle_unload(self):
        minutes=self.config.analysis_idle_minutes if self.config else 0
        if minutes and not self.busy and self.runtime.loaded and monotonic()-self.runtime.last_used>=minutes*60:
            self.manage('unload',self.config)
