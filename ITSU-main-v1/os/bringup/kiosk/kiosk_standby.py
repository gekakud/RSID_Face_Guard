"""ITSU kiosk standby screen.

Shows the face-guard web UI (RSID_Face_Guard/demo_ui) whenever the real app
(main_web.py) can't run, e.g. no RealSense attached, so the panel is never left
black. Started and restarted by itsu-kiosk.

Options:
  --state JS          deviceUI call to show (default: screensaverBasic)
  --exit-on-camera    quit when a RealSense serial port (/dev/ttyACM*) appears
  --min-secs N        but stay up at least N seconds (avoids flapping when the
                      app keeps failing with the camera present)
  --screenshot PATH   save a screenshot 8 s after load (for remote checks)
"""
import argparse
import glob
import os
import sys
import time

# Same rendering setup as main_web.py: Chromium's GPU process stalls under the
# Pi's X GL stack, so render in software.
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-gpu-compositing --in-process-gpu",
)
os.environ.setdefault("QT_OPENGL", "software")
os.environ.setdefault("LIBGL_ALWAYS_SOFTWARE", "1")

from PySide6.QtCore import QTimer, QUrl  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402

APP_DIR = os.path.expanduser(os.environ.get("FACE_GUARD_DIR", "~/RSID_Face_Guard"))
INDEX = os.path.join(APP_DIR, "demo_ui", "index.html")


def log(msg):
    print(f"{time.strftime('%T')} [standby] {msg}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="window.deviceUI.screensaverBasic()")
    ap.add_argument("--exit-on-camera", action="store_true")
    ap.add_argument("--min-secs", type=float, default=0)
    ap.add_argument("--screenshot")
    args = ap.parse_args()
    t0 = time.time()

    app = QApplication(sys.argv)
    view = QWebEngineView()
    view.setWindowTitle("ITSU kiosk")
    view.resize(720, 720)  # labwc's window rule makes it fullscreen

    def load():
        log(f"loading {INDEX}")
        view.load(QUrl.fromLocalFile(INDEX))

    def on_load(ok):
        log(f"page loaded ok={ok}")
        if not ok:  # never sit on a blank window: retry
            QTimer.singleShot(5000, load)
            return
        view.page().runJavaScript(args.state)
        if args.screenshot:
            QTimer.singleShot(8000, lambda: view.grab().save(args.screenshot))

    def on_crash(status, code):  # renderer died: reload instead of showing nothing
        log(f"renderer terminated ({status}, {code}); reloading")
        QTimer.singleShot(1000, load)

    view.loadFinished.connect(on_load)
    view.page().renderProcessTerminated.connect(on_crash)

    def watch():
        if args.exit_on_camera and time.time() - t0 >= args.min_secs and glob.glob("/dev/ttyACM*"):
            log("RealSense port present: handing over to the app")
            app.exit(0)

    timer = QTimer()
    timer.timeout.connect(watch)
    timer.start(5000)

    # A tap on the screensaver switches the page to its idle screen, which has
    # nothing to do without the app. Return to the standby state after ~30 s.
    off = {"n": 0}

    def check_state(state):
        off["n"] = off["n"] + 1 if state and not state.startswith("screensaver") else 0
        if off["n"] >= 2:
            view.page().runJavaScript(args.state)
            off["n"] = 0

    reassert = QTimer()
    reassert.timeout.connect(lambda: view.page().runJavaScript("document.body.dataset.state", check_state))
    reassert.start(15000)

    load()
    view.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
