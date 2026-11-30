"""Compact language assignments using the existing native model picker."""
from PySide6.QtCore import Signal, QSignalBlocker
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel
from ui.controls import ToggleSwitch
from ui.speech_models import SpeechModelCombo
from core.speech_models import selected_id
from core.speech_profiles import LANGUAGES, clean_assignments


class SpeechProfilesWidget(QWidget):
    changed = Signal()

    def __init__(self, config, shared_choice, parent=None):
        super().__init__(parent)
        self.config, self.shared_choice = config, shared_choice
        box = QVBoxLayout(self); box.setContentsMargins(0, 8, 0, 0); box.setSpacing(10)
        self.enabled = ToggleSwitch('Different models by language')
        self.enabled.setAccessibleName('Different speech models by source language')
        self.enabled.setToolTip('Only installed models are listed. Auto / mixed uses one multilingual model.')
        box.addWidget(self.enabled)
        self.rows = QWidget(); form = QFormLayout(self.rows)
        form.setContentsMargins(0, 0, 0, 0); form.setVerticalSpacing(10)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.choices = {}
        for key, label in LANGUAGES:
            choice = SpeechModelCombo(config, installed_only=True)
            choice.setAccessibleName(label+' speech model')
            choice.setMinimumContentsLength(14)
            choice.setSizeAdjustPolicy(choice.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            choice.currentIndexChanged.connect(self._changed)
            self.choices[key] = choice; form.addRow(label, choice)
        box.addWidget(self.rows)
        self.hint = QLabel('Installed models only · Shared files · One speech model active')
        self.hint.setObjectName('hint'); self.hint.setWordWrap(True); box.addWidget(self.hint)
        self.enabled.toggled.connect(self._changed)
        self.load(config)

    def load(self, config):
        self.config = config
        with QSignalBlocker(self.enabled):
            self.enabled.setChecked(config.speech_profiles_enabled)
        assignments = clean_assignments(config.speech_language_models)
        self._seeded = bool(assignments) or config.speech_profiles_enabled
        for key, choice in self.choices.items():
            with QSignalBlocker(choice):
                choice.config = config; choice._signature = None; choice.refresh()
                choice.set_model(assignments.get(key, selected_id(config)))
        self._visibility()

    def _visibility(self):
        active = self.enabled.isChecked()
        self.rows.setVisible(active); self.hint.setVisible(active)
        self.shared_choice.setVisible(not active)

    def _changed(self, *args):
        if self.enabled.isChecked() and not self._seeded:
            for choice in self.choices.values():
                with QSignalBlocker(choice):
                    choice.set_model(self.shared_choice.currentData() or selected_id(self.config))
            self._seeded = True
        self._visibility(); self.changed.emit()

    def apply_to(self, draft):
        draft.speech_profiles_enabled = self.enabled.isChecked()
        values = {key: choice.currentData() for key, choice in self.choices.items()}
        # Preserve an empty mapping until profiles are actually used.
        draft.speech_language_models = values if draft.speech_profiles_enabled or self.config.speech_language_models else {}

    def refresh(self):
        for choice in self.choices.values():
            choice.refresh()
