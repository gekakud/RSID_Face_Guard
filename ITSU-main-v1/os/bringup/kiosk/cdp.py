#!/usr/bin/env python3
"""See and poke the kiosk page from ssh, via Chromium DevTools (stdlib only).

itsu-kiosk starts the UI with QTWEBENGINE_REMOTE_DEBUGGING=127.0.0.1:9222, so
the page (face-guard app or standby screen) is reachable from the unit itself.

  cdp.py eval 'document.body.dataset.state'     # run JS, print the result
  cdp.py shot /tmp/ui.png                       # screenshot of the page
  cdp.py anims                                  # running CSS animations
  cdp.py tap 360 360                            # synthetic touch at x,y (page px)

Port: $CDP_PORT (default 9222).
"""
import base64
import json
import os
import socket
import struct
import sys
import urllib.request

PORT = int(os.environ.get("CDP_PORT", "9222"))


class Page:
    def __init__(self):
        targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=5))
        pages = [t for t in targets if t.get("type") == "page"]
        if not pages:
            sys.exit("no page target")
        url = pages[0]["webSocketDebuggerUrl"]          # ws://127.0.0.1:9222/devtools/page/<id>
        host, path = url[len("ws://"):].split("/", 1)
        self.s = socket.create_connection((host.split(":")[0], int(host.split(":")[1])), timeout=20)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\n"
                        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                        "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            head += self.s.recv(1)
        if b" 101 " not in head.split(b"\r\n")[0]:
            sys.exit(f"websocket upgrade failed: {head[:80]!r}")
        self.n = 0

    def _read(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.s.recv(n - len(buf))
            if not chunk:
                raise EOFError("devtools closed the connection")
            buf += chunk
        return buf

    def _send(self, obj):
        data, mask = json.dumps(obj).encode(), os.urandom(4)
        n = len(data)
        hdr = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else
                               bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536 else
                               bytes([0x80 | 127]) + struct.pack(">Q", n))
        self.s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _recv(self):
        msg = b""
        while True:
            b0, b1 = self._read(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            msg += self._read(n)
            if b0 & 0x80:
                return json.loads(msg)

    def call(self, method, **params):
        self.n += 1
        self._send({"id": self.n, "method": method, "params": params})
        while True:
            r = self._recv()
            if r.get("id") == self.n:
                if "error" in r:
                    sys.exit(f"{method}: {r['error']}")
                return r.get("result", {})

    def eval(self, js):
        r = self.call("Runtime.evaluate", expression=js, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            sys.exit(f"JS error: {r['exceptionDetails'].get('text')}")
        return r["result"].get("value")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, args, p = sys.argv[1], sys.argv[2:], Page()
    if cmd == "eval":
        print(json.dumps(p.eval(args[0]), indent=1))
    elif cmd == "shot":
        out = args[0] if args else "/tmp/ui.png"
        open(out, "wb").write(base64.b64decode(p.call("Page.captureScreenshot", format="png")["data"]))
        print(out)
    elif cmd == "anims":
        print(json.dumps(p.eval(
            "document.getAnimations().filter(a => a.playState == 'running').map(a => "
            "(a.animationName || a.constructor.name) + ' on ' + "
            "(a.effect && a.effect.target ? (a.effect.target.id || a.effect.target.className) : '?'))"), indent=1))
    elif cmd == "tap":
        x, y = float(args[0]), float(args[1])
        pt = [{"x": x, "y": y}]
        p.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=pt)
        p.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
        p.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
        p.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
        print("tapped", x, y)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
