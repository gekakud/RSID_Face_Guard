"""ITSU touch check: fullscreen canvas, strokes follow the finger; logs touch-down positions."""
import sys, time
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtCore import Qt, QTimer
COLS = [QColor(255, 80, 80), QColor(80, 255, 80), QColor(90, 150, 255), QColor(255, 230, 0), QColor(255, 255, 255)]
class Canvas(QWidget):
    def __init__(self, secs):
        super().__init__(); self.strokes = []; self.end = time.time() + secs
        t = QTimer(self); t.timeout.connect(self.tick); t.start(500)
    def tick(self):
        if time.time() > self.end: QApplication.quit()
        self.update()
    def mousePressEvent(self, e):
        p = e.position().toPoint(); self.strokes.append([p]); print(f"down {p.x()} {p.y()}", flush=True); self.update()
    def mouseMoveEvent(self, e):
        if self.strokes: self.strokes[-1].append(e.position().toPoint()); self.update()
    def paintEvent(self, e):
        q = QPainter(self); q.setRenderHint(QPainter.Antialiasing); q.fillRect(self.rect(), QColor(0, 0, 0))
        q.setPen(QColor(200, 200, 200)); q.setFont(QFont("Sans", 20))
        q.drawText(self.rect(), Qt.AlignCenter, f"draw with your finger\nthe line should follow it\n{max(0, int(self.end - time.time()))} s")
        for i, s in enumerate(self.strokes):
            q.setPen(QPen(COLS[i % len(COLS)], 14, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            if len(s) == 1: q.drawPoint(s[0])
            for a, b in zip(s, s[1:]): q.drawLine(a, b)
app = QApplication(sys.argv); w = Canvas(int(sys.argv[1]) if len(sys.argv) > 1 else 40)
w.setWindowTitle("itsu-touch"); w.resize(720, 720); w.show(); app.exec()
