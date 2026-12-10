"""Tiny HTTP/HTTPS (CONNECT) forward proxy for giving the CM5 internet over the USB gadget link.
usage: miniproxy.py <bind_ip> <port>   (bind to the USB-link IP only, not 0.0.0.0)"""
import socket, select, sys, threading
from urllib.parse import urlsplit

BIND, PORT = sys.argv[1], int(sys.argv[2])

def relay(a, b):
    socks = [a, b]
    try:
        while True:
            r, _, x = select.select(socks, [], socks, 120)
            if x or not r:
                return
            for s in r:
                d = s.recv(65536)
                if not d:
                    return
                (b if s is a else a).sendall(d)
    except OSError:
        return
    finally:
        a.close(); b.close()

def handle(c):
    try:
        head = b""
        while b"\r\n\r\n" not in head:
            d = c.recv(65536)
            if not d:
                c.close(); return
            head += d
        line, rest = head.split(b"\r\n", 1)
        method, target, ver = line.decode("latin1").split(" ", 2)
        if method == "CONNECT":
            host, port = target.rsplit(":", 1)
            u = socket.create_connection((host, int(port)), timeout=20)
            c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            body = head.split(b"\r\n\r\n", 1)[1]
            if body:
                u.sendall(body)
        else:
            p = urlsplit(target)
            u = socket.create_connection((p.hostname, p.port or 80), timeout=20)
            path = (p.path or "/") + ("?" + p.query if p.query else "")
            hdrs = [h for h in rest.split(b"\r\n") if not h.lower().startswith((b"proxy-connection", b"connection"))]
            u.sendall(f"{method} {path} {ver}\r\n".encode() + b"\r\n".join(hdrs[:-2]) + b"\r\nConnection: close\r\n\r\n" + head.split(b"\r\n\r\n", 1)[1])
        relay(c, u)
    except Exception:
        try: c.close()
        except OSError: pass

srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((BIND, PORT)); srv.listen(64)
print(f"proxy on {BIND}:{PORT}", flush=True)
while True:
    conn, _ = srv.accept()
    threading.Thread(target=handle, args=(conn,), daemon=True).start()
