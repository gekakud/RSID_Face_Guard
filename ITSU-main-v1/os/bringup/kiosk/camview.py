"""ITSU bring-up: full-screen live view of the RealSense F450 on the round panel.

Not part of the product. itsu-kiosk runs it when ~/.config/itsu-kiosk/camview exists
(the file holds the duration in seconds); `itsu-camview [secs]` sets that up and stops
the app so the camera is free. A tap or the timeout ends it, and the kiosk returns to
the app or standby screen.

Plain Qt widget, no QtWebEngine: the centre square of the 704x1280 portrait stream,
mirrored like the app's own preview, with an fps and countdown line.

  camview.py [--secs 120] [--rotate 0|90|180|270] [--screenshot PATH]
"""
import argparse
import sys
import threading
import time

import numpy as np
import rsid_py
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget


def log(msg):
    print(f"{time.strftime('%T')} [camview] {msg}", flush=True)


class View(QWidget):
    def __init__(self, secs, rotate):
        super().__init__()
        self.setWindowTitle("ITSU camera view")
        self.resize(720, 720)  # labwc's window rule makes it fullscreen
        self.deadline = time.time() + secs
        self.rotate = rotate
        self.lock = threading.Lock()
        self.frame, self.count, self.fps = None, 0, 0.0
        self.status = "starting camera..."

    def on_frame(self, image):  # rsid_py preview thread
        a = np.asarray(memoryview(image.get_buffer()), dtype=np.uint8)
        a = a.reshape((image.height, image.width, -1))[:, :, :3]
        h, w = a.shape[:2]
        s = min(h, w)
        sq = a[(h - s) // 2:(h - s) // 2 + s, (w - s) // 2:(w - s) // 2 + s, :][:, ::-1]
        if self.rotate:
            sq = np.rot90(sq, k=-self.rotate // 90)
        sq = np.ascontiguousarray(sq)
        with self.lock:
            self.frame = sq
            self.count += 1

    def paintEvent(self, _event):
        p = QPainter(self)
        p.fillRect(self.rect(), Qt.GlobalColor.black)
        with self.lock:
            sq = self.frame
        if sq is not None:
            img = QImage(sq.data, sq.shape[1], sq.shape[0], sq.strides[0], QImage.Format.Format_RGB888)
            p.drawImage(self.rect(), img)
        p.setPen(QColor(255, 255, 255))
        font = QFont()
        font.setPixelSize(22)
        p.setFont(font)
        left = max(0, int(self.deadline - time.time()))
        text = self.status if sq is None else f"camera view  {self.fps:.0f} fps  -  tap to exit ({left} s)"
        p.drawText(self.rect().adjusted(0, 0, 0, -110), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom, text)

    def mousePressEvent(self, _event):
        log("tap: exiting")
        QApplication.quit()


def open_preview(view, tries=15):
    """The app may still be releasing the camera: retry for a while."""
    last = None
    for _ in range(tries):
        try:
            devs = rsid_py.discover_devices()
            port = devs[0] if devs else "/dev/ttyACM0"
            cfg = rsid_py.PreviewConfig()
            cfg.device_type = rsid_py.discover_device_type(port)
            cfg.camera_number = -1
            cfg.preview_mode = rsid_py.PreviewMode.MJPEG_720P
            preview = rsid_py.Preview(cfg)
            preview.start(preview_callback=view.on_frame, snapshot_callback=None)
            log(f"preview started on {port}")
            return preview
        except Exception as e:  # noqa: BLE001 - rsid_py raises plain RuntimeError
            last = e
            time.sleep(1)
    raise RuntimeError(f"could not open the camera: {last}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=float, default=120)
    ap.add_argument("--rotate", type=int, default=0, choices=(0, 90, 180, 270))
    ap.add_argument("--screenshot", help="save the view to this PNG after 5 s (remote checks)")
    args = ap.parse_args()

    app = QApplication(sys.argv)
    view = View(args.secs, args.rotate)
    view.show()
    try:
        preview = open_preview(view)
    except RuntimeError as e:
        log(str(e))
        return 1

    last = {"t": time.time(), "n": 0}

    def tick():
        now = time.time()
        if now - last["t"] >= 1.0:
            with view.lock:
                n = view.count
            view.fps = (n - last["n"]) / (now - last["t"])
            last.update(t=now, n=n)
        if now >= view.deadline:
            log("timeout: exiting")
            app.quit()
        view.update()

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(40)
    if args.screenshot:
        QTimer.singleShot(5000, lambda: log(f"screenshot saved={view.grab().save(args.screenshot)}"))
    rc = app.exec()
    preview.stop()
    return rc


if __name__ == "__main__":
    sys.exit(main())
