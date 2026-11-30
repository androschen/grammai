"""Real Qt wheel input must scroll pages without editing closed dropdowns."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from unittest.mock import patch
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QComboBox, QScrollArea, QWidget, QVBoxLayout
from PySide6.QtTest import QTest
from ui.controls import WheelSafeComboBox
APP=QApplication.instance() or QApplication([])


def wheel(widget, delta=-120):
    point=widget.rect().center()
    event=QWheelEvent(QPointF(point),QPointF(widget.mapToGlobal(point)),QPoint(),QPoint(0,delta),
        Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.NoScrollPhase,False)
    QApplication.sendEvent(widget,event)
    QApplication.processEvents()
    return event


class DropdownWheelTests(unittest.TestCase):
    def test_focused_and_unfocused_closed_dropdowns_ignore_wheel(self):
        window=QWidget();box=QVBoxLayout(window);combo=WheelSafeComboBox();combo.addItems(['First','Second','Third'])
        box.addWidget(combo);window.show();QTest.qWait(10)
        try:
            for focused in (False,True):
                combo.setCurrentIndex(1)
                combo.setFocus() if focused else combo.clearFocus()
                for delta in (-120,120):
                    wheel(combo,delta);self.assertEqual(combo.currentIndex(),1)
        finally:window.close()

    def test_closed_dropdown_passes_wheel_to_surrounding_scroll_area(self):
        scroll=QScrollArea();scroll.setWidgetResizable(True);body=QWidget();box=QVBoxLayout(body)
        combo=WheelSafeComboBox();combo.addItems(['First','Second']);box.addWidget(combo)
        filler=QWidget();filler.setMinimumHeight(1200);box.addWidget(filler)
        scroll.setWidget(body);scroll.resize(400,250);scroll.show();QTest.qWait(20)
        try:
            before=scroll.verticalScrollBar().value()
            wheel(combo)
            self.assertEqual(combo.currentIndex(),0)
            self.assertGreater(scroll.verticalScrollBar().value(),before)
        finally:scroll.close()

    def test_open_popup_still_scrolls_and_keyboard_commits_selection(self):
        combo=WheelSafeComboBox();combo.addItems([str(i) for i in range(60)])
        combo.setMaxVisibleItems(6);combo.show();combo.showPopup();QTest.qWait(300)
        try:
            view=combo.view();self.assertTrue(view.isVisible())
            before=view.verticalScrollBar().value()
            wheel(view.viewport(),-360)
            self.assertGreater(view.verticalScrollBar().value(),before)
            index=view.indexAt(view.viewport().rect().center())
            self.assertTrue(index.isValid())
            view.setCurrentIndex(index)
            QTest.keyClick(view,Qt.Key.Key_Return)
            self.assertEqual(combo.currentIndex(),index.row())
        finally:combo.hidePopup();combo.close()

    def test_keyboard_navigation_remains_available(self):
        combo=WheelSafeComboBox();combo.addItems(['First','Second','Third']);combo.show();combo.setFocus()
        try:
            QTest.keyClick(combo,Qt.Key.Key_Down)
            self.assertEqual(combo.currentIndex(),1)
        finally:combo.close()

    def test_every_ui_module_uses_shared_dropdown_type(self):
        from pathlib import Path
        import importlib
        for path in (Path(__file__).resolve().parents[1]/'ui').glob('*.py'):
            if path.name=='controls.py':continue
            module=importlib.import_module('ui.'+path.stem)
            combo=getattr(module,'QComboBox',None)
            if combo is not None:self.assertIs(combo,WheelSafeComboBox,path.name)
        from ui.speech_models import SpeechModelCombo
        self.assertTrue(issubclass(SpeechModelCombo,WheelSafeComboBox))
