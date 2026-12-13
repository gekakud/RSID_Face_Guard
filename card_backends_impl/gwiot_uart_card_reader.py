#!/usr/bin/env python3
"""Gwiot 7941W RFID reader (ITSU J12): protocol driver, bring-up CLI and face-guard card backend.

The 7941W (silkscreen "7941W V1.1") reads and writes 13.56 MHz ISO14443A / MIFARE cards and
125 kHz EM4100 / T5577 tags. It answers commands on a UART, 115200 8N1, and sends nothing on
its own:

    host -> reader   AB BA | addr | cmd    | len | data[len] | xor
    reader -> host   CD DC | addr | status | len | data[len] | xor

xor covers addr..data (not the 2-byte header). addr is 0x00. status 0x81 = done, 0x80 = failed
(no card in the field, wrong key). Sources and command details: README.md next to this file.

Three uses, one file, standard library only (runs on the unit's Python, in the app's venv, and on
a Mac with a USB-TTL adapter via --port /dev/cu.usbserial-...):

  CLI, installed on the unit as /usr/local/bin/itsu-rfid:
      itsu-rfid probe [--scan]       one read-UID exchange, raw bytes and a diagnosis
      itsu-rfid watch [secs]         print each card presented, both bands
      itsu-rfid uid | em             one 13.56 MHz UID / 125 kHz ID read
      itsu-rfid block S B [--key K]  read MIFARE sector S, block B (key A FFFFFFFFFFFF by default)
      itsu-rfid raw CMD [HEX]        send any command (writes too), print the reply
      itsu-rfid serve                poll for ever, log each card, beep the ITSU buzzer
                                     (bring-up service itsu-rfid-beep.service)
      itsu-rfid beep [ms]            one beep on the ITSU buzzer (GPIO18)
  Library: Reader7941W(port).read_uid() / read_em() / read_block() / write_block() / ...
  face-guard app backend, copied to card_backends_impl/gwiot_uart_card_reader.py
  (config.py: CARD_READER_BACKEND = "gwiot_uart"):
      initialize_card_reader(), get_card_id(timeout) -> badge number str, disconnect_card_reader()
"""

import argparse
import errno
import fcntl
import os
import queue
import select
import subprocess
import sys
import termios
import threading
import time

DEFAULT_PORT = "/dev/ttyAMA3"  # CM5 UART3: GPIO8 TX, GPIO9 RX (dtoverlay=uart3-pi5) -> U14 -> J12
DEFAULT_BAUD = 115200
BUZZER_GPIO = 18  # ITSU: Q1A -> LS1, a passive buzzer: it needs a square wave (loudest near 2.7 kHz)

TX_HEADER = b"\xab\xba"
RX_HEADER = b"\xcd\xdc"
OK, FAIL = 0x81, 0x80

CMD_READ_UID = 0x10     # 13.56 MHz card UID, no key needed
CMD_WRITE_UID = 0x11    # set the UID of a UID-changeable ("magic") MIFARE card: 4 bytes
CMD_READ_BLOCK = 0x12   # sector, block, key type 0x0A/0x0B, key[6] -> sector, block, data[16]
CMD_WRITE_BLOCK = 0x13  # sector, block, key type, key[6], data[16]
CMD_CHANGE_KEY = 0x14   # sector, key type, old key[6], new key[6]
CMD_READ_EM = 0x15      # 125 kHz EM4100 ID: 5 bytes, customer/version byte first
CMD_WRITE_T5577 = 0x16  # write a 5-byte EM4100 ID to a T5577 tag
CMD_READ_ALL = 0x17     # key type, key[6]: all sectors of a MIFARE 1K (reply layout undocumented)

DEFAULT_KEY = b"\xff" * 6
BANDS = {"mifare": "13.56 MHz", "em": "125 kHz"}
ID_FORMATS = ("dec10", "dec10_rev", "hex")

_BAUDS = {9600: termios.B9600, 19200: termios.B19200, 38400: termios.B38400,
          57600: termios.B57600, 115200: termios.B115200}


# ---- frames ----------------------------------------------------------------------------------

def xor(data: bytes) -> int:
    x = 0
    for b in data:
        x ^= b
    return x


def build_frame(cmd: int, data: bytes = b"", addr: int = 0) -> bytes:
    if len(data) > 255:
        raise ValueError("data is longer than 255 bytes")
    body = bytes([addr, cmd, len(data)]) + bytes(data)
    return TX_HEADER + body + bytes([xor(body)])


class Reply:
    __slots__ = ("addr", "status", "data")

    def __init__(self, addr: int, status: int, data: bytes):
        self.addr, self.status, self.data = addr, status, data

    @property
    def ok(self) -> bool:
        return self.status == OK

    def __repr__(self):
        return "Reply(status=0x%02X, data=%s)" % (self.status, self.data.hex(" ").upper() or "-")


def parse_reply(buf: bytes):
    """Return (first complete reader frame in buf or None, unconsumed bytes).

    Skips noise before the header and resyncs past frames with a bad checksum."""
    while True:
        i = buf.find(RX_HEADER)
        if i < 0:
            return None, buf[-1:] if buf.endswith(RX_HEADER[:1]) else b""
        buf = buf[i:]
        if len(buf) < 6:
            return None, buf
        n = buf[4]
        if len(buf) < 6 + n:
            return None, buf
        if xor(buf[2:5 + n]) == buf[5 + n]:
            return Reply(buf[2], buf[3], bytes(buf[5:5 + n])), buf[6 + n:]
        buf = buf[1:]


def hexs(b: bytes) -> str:
    return b.hex(" ").upper() if b else "(nothing)"


# ---- serial port (termios, no pyserial) ------------------------------------------------------

class PortBusy(OSError):
    """Another process holds the port: two pollers would mix up each other's replies."""

    def __init__(self, path):
        super().__init__(errno.EBUSY, "in use by another program (the itsu-rfid-beep service? "
                         "sudo systemctl stop itsu-rfid-beep)", path)


class SerialPort:
    def __init__(self, path: str, baud: int = DEFAULT_BAUD):
        if baud not in _BAUDS:
            raise ValueError("unsupported baud %d (use one of %s)" % (baud, sorted(_BAUDS)))
        self.path, self.baud = path, baud
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            try:  # one user at a time: the CLI, the beep service and the app backend all use this class
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise PortBusy(path) from None
            a = termios.tcgetattr(self.fd)
            a[0] = 0                                                # iflag: raw
            a[1] = 0                                                # oflag: raw
            a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL     # 8N1, no flow control
            a[3] = 0                                                # lflag: no echo, no canon
            a[4] = a[5] = _BAUDS[baud]
            a[6][termios.VMIN] = 0
            a[6][termios.VTIME] = 0
            termios.tcsetattr(self.fd, termios.TCSANOW, a)
            termios.tcflush(self.fd, termios.TCIOFLUSH)
        except Exception:
            os.close(self.fd)
            raise

    def write(self, data: bytes):
        view = memoryview(data)
        while view:
            select.select([], [self.fd], [], 1.0)
            try:
                view = view[os.write(self.fd, view):]
            except BlockingIOError:
                pass
        termios.tcdrain(self.fd)

    def read(self, timeout: float) -> bytes:
        if not select.select([self.fd], [], [], max(0.0, timeout))[0]:
            return b""
        try:
            return os.read(self.fd, 512)
        except BlockingIOError:
            return b""

    def flush_input(self):
        termios.tcflush(self.fd, termios.TCIFLUSH)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


# ---- reader ----------------------------------------------------------------------------------

class NoReply(Exception):
    """No valid reader frame arrived in time. .raw holds the bytes that did; .echo is True when
    they include our own command, i.e. the TX line is looped back into RX."""

    def __init__(self, cmd: int, raw: bytes, echo: bool):
        super().__init__("no reply to command 0x%02X (received: %s)%s" % (
            cmd, hexs(raw), "; our own frame came back: TX is looped to RX" if echo else ""))
        self.raw, self.echo = raw, echo


class Reader7941W:
    def __init__(self, port: str = DEFAULT_PORT, baud: int = DEFAULT_BAUD, addr: int = 0,
                 timeout: float = 0.5):
        self.port = SerialPort(port, baud)
        self.addr, self.timeout = addr, timeout
        self.last_sent = self.last_raw = b""

    def close(self):
        self.port.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def exchange(self, cmd: int, data: bytes = b"", timeout: float = None) -> Reply:
        """Send one command and return the reader's reply (raises NoReply)."""
        frame = build_frame(cmd, data, self.addr)
        self.port.flush_input()
        self.port.write(frame)
        self.last_sent, raw, pending = frame, b"", b""
        end = time.monotonic() + (self.timeout if timeout is None else timeout)
        while True:
            left = end - time.monotonic()
            if left <= 0:
                break
            chunk = self.port.read(left)
            raw += chunk
            reply, pending = parse_reply(pending + chunk)
            if reply:
                self.last_raw = raw
                return reply
        self.last_raw = raw
        raise NoReply(cmd, raw, frame in raw)

    @staticmethod
    def _data(reply: Reply):
        if reply.status == OK:
            return reply.data
        if reply.status == FAIL:
            return None
        raise ValueError("unexpected reply status 0x%02X" % reply.status)

    def read_uid(self):
        """13.56 MHz card UID (4 or 7 bytes), or None with no card in the field."""
        return self._data(self.exchange(CMD_READ_UID))

    def read_em(self):
        """125 kHz EM4100 ID (5 bytes), or None with no tag in the field."""
        return self._data(self.exchange(CMD_READ_EM))

    def read_block(self, sector: int, block: int, key: bytes = DEFAULT_KEY, key_b: bool = False):
        """16 bytes of MIFARE sector/block (block 0-3 within the sector), or None on failure."""
        d = self._data(self.exchange(CMD_READ_BLOCK, _sector_args(sector, block, key, key_b)))
        return d[2:] if d is not None and len(d) == 18 else d

    def write_block(self, sector: int, block: int, data: bytes, key: bytes = DEFAULT_KEY,
                    key_b: bool = False) -> bool:
        if len(data) != 16:
            raise ValueError("a MIFARE block is 16 bytes")
        args = _sector_args(sector, block, key, key_b) + bytes(data)
        return self.exchange(CMD_WRITE_BLOCK, args, timeout=1.5).ok

    def change_key(self, sector: int, old_key: bytes, new_key: bytes, key_b: bool = False) -> bool:
        if len(old_key) != 6 or len(new_key) != 6:
            raise ValueError("MIFARE keys are 6 bytes")
        args = bytes([sector, 0x0B if key_b else 0x0A]) + bytes(old_key) + bytes(new_key)
        return self.exchange(CMD_CHANGE_KEY, args, timeout=1.5).ok

    def write_uid(self, uid: bytes) -> bool:
        if len(uid) != 4:
            raise ValueError("UID is 4 bytes")
        return self.exchange(CMD_WRITE_UID, bytes(uid), timeout=1.5).ok

    def write_t5577(self, em_id: bytes) -> bool:
        if len(em_id) != 5:
            raise ValueError("EM4100 ID is 5 bytes")
        return self.exchange(CMD_WRITE_T5577, bytes(em_id), timeout=1.5).ok


def _sector_args(sector, block, key, key_b):
    if len(key) != 6:
        raise ValueError("MIFARE keys are 6 bytes")
    return bytes([sector, block, 0x0B if key_b else 0x0A]) + bytes(key)


def card_number(raw: bytes, fmt: str = "dec10") -> str:
    """The badge number the app looks up. Its user DB keys are badge IDs like "2325780402".

    dec10      zero-padded 10-digit decimal of the card's 32-bit number, as USB keyboard-wedge
               readers type it and as EM4100 fobs print it. MIFARE: the 4-byte UID as the reader
               sends it, first byte most significant. EM4100: the last 4 of its 5 bytes (the
               first is the customer/version byte). A 7-byte UID has no 32-bit number, so all
               its bytes are used.
    dec10_rev  dec10 with the bytes reversed, for systems that enrolled cards LSB first.
    hex        every byte, uppercase hex.
    """
    if fmt == "hex":
        return raw.hex().upper()
    b = raw[-4:] if len(raw) in (4, 5) else raw
    if fmt == "dec10_rev":
        b = b[::-1]
    elif fmt != "dec10":
        raise ValueError("unknown card number format %r (one of %s)" % (fmt, ", ".join(ID_FORMATS)))
    return "%010d" % int.from_bytes(b, "big")


def poll_cards(reader: Reader7941W, stop: threading.Event, bands=("mifare", "em"),
               interval: float = 0.05, release: float = 1.5, on_link=None):
    """Yield (band, raw ID) once per card presentation, polling the bands in turn.

    A card held on the reader is reported once; it counts as presented again after it has been
    out of the field for `release` seconds. on_link(up, error) is called when the reader stops or
    starts answering."""
    readers = {"mifare": reader.read_uid, "em": reader.read_em}
    seen = {}       # (band, raw) -> last time read
    link = None
    while not stop.is_set():
        for band in bands:
            try:
                raw = readers[band]()
                err = None
            except (NoReply, ValueError) as e:
                raw, err = None, e
            if (err is None) != link:
                link = err is None
                if on_link:
                    on_link(link, err)
            now = time.monotonic()
            if raw:
                if (band, raw) not in seen:
                    yield band, raw
                seen[(band, raw)] = now
            seen = {k: t for k, t in seen.items() if now - t < release}
            if stop.wait(interval if link else 1.0):
                return


# ---- face-guard app backend ------------------------------------------------------------------
# Same module API as the app's card_backends_impl/gwiot_hid_card_reader.py. Settings come from the
# app's config.py when present: GWIOT_UART_PORT, GWIOT_UART_BAUD, GWIOT_UART_ID_FORMAT,
# GWIOT_UART_BANDS.

try:
    from observability.logging_setup import get_logger
    log = get_logger("card")
except ImportError:
    import logging
    log = logging.getLogger("card")
try:
    from observability import events
    from observability.events import EventType
except ImportError:
    events = None

_reader = None
_thread = None
_stop = threading.Event()
_cards: "queue.Queue[str]" = queue.Queue()


def _setting(name, default):
    try:
        import config  # the app's config.py
    except ImportError:
        return default
    return getattr(config, name, default)


def _hardware_error(msg: str):
    if events is not None:
        events.emit(EventType.HARDWARE_ERROR, where="gwiot_uart_reader", error=msg)


def _on_link(up, err):
    if up:
        log.info("RFID reader answering on %s", _reader.port.path)
    else:
        log.error("RFID reader not answering: %s", err)
        _hardware_error(str(err))


def _poll_loop(bands, fmt):
    while not _stop.is_set():
        try:
            for band, raw in poll_cards(_reader, _stop, bands, on_link=_on_link):
                number = card_number(raw, fmt)
                log.info("Card %s (%s, raw %s)", number, BANDS[band], raw.hex().upper())
                _cards.put(number)
        except OSError as e:  # the port itself failed; keep trying
            log.error("RFID reader port error: %s", e)
            _hardware_error(str(e))
            _stop.wait(1.0)


def initialize_card_reader(port: str = None, baud: int = None):
    """Open the reader's UART, check that it answers, and start polling for cards."""
    global _reader, _thread
    if _reader is not None:
        return
    port = port or _setting("GWIOT_UART_PORT", DEFAULT_PORT)
    baud = baud or _setting("GWIOT_UART_BAUD", DEFAULT_BAUD)
    fmt = _setting("GWIOT_UART_ID_FORMAT", "dec10")
    bands = tuple(_setting("GWIOT_UART_BANDS", ("mifare", "em")))
    card_number(b"\0\0\0\0", fmt)  # reject a bad format now, not at the first card
    reader = Reader7941W(port, baud)
    for attempt in range(4):  # the module takes a moment after power-up
        try:
            reader.read_uid()
            break
        except NoReply as e:
            if attempt == 3:
                reader.close()
                raise RuntimeError("RFID reader on %s (%d baud) not answering: %s" % (port, baud, e))
            time.sleep(0.5)
    _reader = reader
    while not _cards.empty():  # nothing stale from an earlier session
        _cards.get_nowait()
    log.info("RFID reader 7941W on %s, %d baud, bands %s, numbers %s", port, baud, bands, fmt)
    _stop.clear()
    _thread = threading.Thread(target=_poll_loop, args=(bands, fmt), daemon=True)
    _thread.start()


def get_card_id(timeout: float = None):
    """Next badge number (str, e.g. "2325780402"), or None on timeout."""
    if _reader is None:
        raise RuntimeError("Card reader not initialized. Call initialize_card_reader() first.")
    try:
        return _cards.get(timeout=timeout)
    except queue.Empty:
        return None


def disconnect_card_reader():
    global _reader, _thread
    _stop.set()
    if _thread is not None:
        _thread.join(timeout=2.0)
        _thread = None
    if _reader is not None:
        _reader.close()
        _reader = None


# ---- CLI -------------------------------------------------------------------------------------

def _diagnose(err: Exception = None) -> str:
    if err is None:
        return "READER OK"
    if isinstance(err, NoReply) and err.echo:
        return ("ECHO: our own command came straight back. On ITSU V1 that is U14's crossed "
                "channels (io/PLAN.md finding 4): GPIO8 -> U14 B2 -> A2Y -> GPIO9.")
    if isinstance(err, NoReply) and err.raw:
        return "GARBAGE: bytes but no valid frame. Wrong baud? Try: probe --scan"
    return ("NO REPLY. On ITSU V1 check: 5V_USB_RFID on (itsu-io rail rfid on); V_BUF powered "
            "(finding 3: R147 not fitted); U14 crossed (finding 4); cable TX/RX; baud (--scan).")


def _cmd_probe(args) -> int:
    bauds = sorted(_BAUDS, reverse=True) if args.scan else [args.baud]
    for baud in bauds:
        with Reader7941W(args.port, baud) as r:
            try:
                reply, err = r.exchange(CMD_READ_UID), None
            except NoReply as e:
                reply, err = None, e
            print("%s %d 8N1" % (args.port, baud))
            print("  sent  %s" % hexs(r.last_sent))
            print("  got   %s" % hexs(r.last_raw))
            if reply:
                card = ("card UID %s" % reply.data.hex().upper()) if reply.ok else "no card in the field"
                print("  %s: %r, %s" % (_diagnose(), reply, card))
                return 0
            print("  " + _diagnose(err))
            if err.echo:  # a loopback echoes at any baud
                break
    return 1


def _cmd_watch(args) -> int:
    stop = threading.Event()
    if args.secs:
        timer = threading.Timer(args.secs, stop.set)
        timer.daemon = True
        timer.start()

    def on_link(up, err):
        print("%s  reader %s" % (time.strftime("%H:%M:%S"), "answering" if up else "NOT answering: %s" % err),
              flush=True)

    print("present cards (%s)..." % ("%g s" % args.secs if args.secs else "Ctrl-C to stop"), flush=True)
    with Reader7941W(args.port, args.baud) as r:
        try:
            for band, raw in poll_cards(r, stop, on_link=on_link):
                print("%s  %-9s  raw %-14s  badge %s" % (time.strftime("%H:%M:%S"), BANDS[band],
                      raw.hex().upper(), card_number(raw, args.format)), flush=True)
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
    return 0


def _cmd_read(args) -> int:
    with Reader7941W(args.port, args.baud) as r:
        raw = r.read_uid() if args.cmd == "uid" else r.read_em()
    if raw is None:
        print("no %s card in the field" % BANDS["mifare" if args.cmd == "uid" else "em"])
        return 1
    print("raw %s  badge %s" % (raw.hex().upper(), card_number(raw, args.format)))
    return 0


def _cmd_block(args) -> int:
    with Reader7941W(args.port, args.baud) as r:
        data = r.read_block(args.sector, args.block, bytes.fromhex(args.key), args.key_b)
    if data is None:
        print("read failed (no card, or wrong key)")
        return 1
    print(hexs(data))
    return 0


def _cmd_raw(args) -> int:
    with Reader7941W(args.port, args.baud) as r:
        reply = r.exchange(int(args.command, 16), bytes.fromhex(args.data), timeout=1.5)
        print("sent  %s\ngot   %s\n%r" % (hexs(r.last_sent), hexs(r.last_raw), reply))
    return 0 if reply.ok else 1


def beep(ms: float = 120, hz: float = 2700, gpio: int = BUZZER_GPIO, chip: str = "gpiochip0"):
    """One beep on the ITSU buzzer: a square wave from libgpiod's gpioset, as `itsu-io buzzer` makes.
    Then the pin is parked as an input with pull-down, so Q1A stays off. Needs root or the gpio group.
    Raises OSError when the tools are missing or the line is busy."""
    half = max(1, int(500000 / hz))
    try:
        p = subprocess.run(["gpioset", "-c", chip, "-t", "%dus" % half, "%d=1" % gpio],
                           timeout=ms / 1000, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        # gpioset toggles until killed, so returning on its own means it failed
        raise OSError("gpioset exited (%d): %s" % (p.returncode, p.stderr.decode(errors="replace").strip()))
    except subprocess.TimeoutExpired:
        pass
    finally:
        try:
            subprocess.run(["pinctrl", "set", str(gpio), "ip", "pd"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass  # no pinctrl: not a Pi; the gpioset error above is the one to report


def _cmd_serve(args) -> int:
    """Bring-up service: poll the reader for ever, log each card, and beep: two beeps when the reader
    (re)starts answering, one per card. The reader's LED blinks on every poll. Runs as
    itsu-rfid-beep.service; stop that before the app uses the reader (card modes)."""
    can_beep = not args.no_beep

    def chirp(n):
        nonlocal can_beep
        if not can_beep:
            return
        try:
            for i in range(n):
                if i:
                    time.sleep(0.08)
                beep(args.beep_ms)
        except OSError as e:
            can_beep = False
            print("buzzer unavailable, going on without it: %s" % e, flush=True)

    def on_link(up, err):
        print("reader answering" if up else "reader NOT answering: %s" % err, flush=True)
        if up:
            chirp(2)

    print("itsu-rfid serve: %s %d 8N1, polling every %g s; beeps: %s" % (
        args.port, args.baud, args.interval,
        "off" if args.no_beep else "2 when the reader answers, 1 per card"), flush=True)
    import signal  # systemd stops us with SIGTERM: unwind, so a beep in progress is cut and the pin parked
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    stop = threading.Event()
    with Reader7941W(args.port, args.baud) as r:
        try:
            for band, raw in poll_cards(r, stop, interval=args.interval, on_link=on_link):
                print("card  %-9s  raw %-14s  badge %s" % (BANDS[band], raw.hex().upper(),
                      card_number(raw, args.format)), flush=True)
                chirp(1)
        except KeyboardInterrupt:
            pass
    return 0


def _cmd_beep(args) -> int:
    try:
        beep(args.ms, args.hz)
    except OSError as e:
        print("beep failed: %s" % e, file=sys.stderr)
        return 1
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="itsu-rfid", description="Gwiot 7941W RFID reader on ITSU J12")
    p.add_argument("--port", default=DEFAULT_PORT, help="serial device (default %(default)s)")
    p.add_argument("--baud", type=int, default=DEFAULT_BAUD, help="default %(default)s")
    p.add_argument("--format", default="dec10", choices=ID_FORMATS, help="badge number format")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("probe", help="one read-UID exchange with raw bytes and a diagnosis")
    s.add_argument("--scan", action="store_true", help="try every baud rate")
    s = sub.add_parser("watch", help="print each card presented")
    s.add_argument("secs", nargs="?", type=float, default=0, help="stop after this long (default: never)")
    sub.add_parser("uid", help="read a 13.56 MHz card UID")
    sub.add_parser("em", help="read a 125 kHz EM4100 ID")
    s = sub.add_parser("block", help="read one MIFARE block")
    s.add_argument("sector", type=int)
    s.add_argument("block", type=int, help="0-3 within the sector")
    s.add_argument("--key", default="FFFFFFFFFFFF", help="6-byte key, hex")
    s.add_argument("--key-b", action="store_true", help="authenticate with key B")
    s = sub.add_parser("serve", help="poll for ever, log each card, beep (itsu-rfid-beep.service)")
    s.add_argument("--interval", type=float, default=0.1, help="pause between polls, s (default %(default)s)")
    s.add_argument("--beep-ms", type=float, default=120, help="default %(default)s")
    s.add_argument("--no-beep", action="store_true", help="log only")
    s = sub.add_parser("beep", help="one beep on the ITSU buzzer (GPIO18)")
    s.add_argument("ms", nargs="?", type=float, default=120, help="default %(default)s")
    s.add_argument("--hz", type=float, default=2700, help="default %(default)s")
    s = sub.add_parser("raw", help="send any command, e.g.: raw 16 2E00B6A302 (write T5577)")
    s.add_argument("command", help="command byte, hex")
    s.add_argument("data", nargs="?", default="", help="data bytes, hex")
    args = p.parse_args(argv)
    run = {"probe": _cmd_probe, "watch": _cmd_watch, "uid": _cmd_read, "em": _cmd_read,
           "block": _cmd_block, "raw": _cmd_raw, "serve": _cmd_serve, "beep": _cmd_beep}[args.cmd]
    try:
        return run(args)
    except NoReply as e:
        print("%s\n%s" % (e, _diagnose(e)), file=sys.stderr)
        return 1
    except OSError as e:
        hint = " (missing: add dtoverlay=uart3-pi5 to config.txt and reboot)" if args.port == DEFAULT_PORT \
            and not os.path.exists(args.port) else ""
        print("%s: %s%s" % (args.port, e.strerror or e, hint), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
