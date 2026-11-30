"""Small painted controls; no animation timers or extra UI dependencies."""
from PySide6.QtCore import QRectF, QSize, Qt, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QPalette, QWheelEvent
from PySide6.QtWidgets import QCheckBox, QComboBox, QAbstractScrollArea, QApplication


class ToggleSwitch(QCheckBox):
    """Keyboard-accessible QCheckBox with a switch-shaped visual."""
    def __init__(self,text='',parent=None):
        super().__init__(text,parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(30)
        self.toggled.connect(self.update)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text())+60,32)

    def hitButton(self,pos):
        return self.rect().contains(pos)

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(1.0 if self.isEnabled() else .45)
        y=(self.height()-22)/2
        track=QRectF(1,y,38,22)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#b3f2ce' if self.isChecked() else '#43514c'))
        painter.drawRoundedRect(track,11,11)
        painter.setBrush(QColor('#183025' if self.isChecked() else '#e0e8e4'))
        painter.drawEllipse(QRectF(20 if self.isChecked() else 4,y+3,16,16))
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        painter.setFont(self.font())
        painter.drawText(self.rect().adjusted(50,0,0,0),Qt.AlignmentFlag.AlignVCenter,self.text())
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor('#9ce9c0'),1))
            painter.drawRoundedRect(track.adjusted(-1,-2,2,2),12,12)


class WheelSafeComboBox(QComboBox):
    """Require an opened popup or keyboard action to change a dropdown value."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event):
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            # Forward pixel/angle deltas intact: merely ignoring the event can
            # leave a dead scroll spot over a focused combo on Windows.
            parent = self.parentWidget()
            while parent is not None:
                if isinstance(parent, QAbstractScrollArea):
                    viewport = parent.viewport()
                    position = viewport.mapFromGlobal(event.globalPosition().toPoint())
                    forwarded = QWheelEvent(QPointF(position), event.globalPosition(),
                        event.pixelDelta(), event.angleDelta(), event.buttons(),
                        event.modifiers(), event.phase(), event.inverted())
                    QApplication.sendEvent(viewport, forwarded)
                    event.setAccepted(forwarded.isAccepted())
                    return
                parent = parent.parentWidget()
            event.ignore()
