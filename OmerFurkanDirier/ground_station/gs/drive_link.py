"""UDP link to pi_bridge.py on the Pi (same packets as wifi_drive/laptop_drive.py).

    D,<seq>,<left>,<right>   drive command, wheel power in percent      (sent 20 times per second = heartbeat)
    X,<seq>                  emergency stop
    O,<seq>                  reset the ESP32 position estimate (Test 9)
    P,<seq>,<t_ms>           ping (2 per second); the Pi answers PONG,<seq>,<t_ms>
Replies: PONG (round-trip time), T,<ESP32 line> (telemetry), W,<bridge status>.

Everything runs in one background thread, so the heartbeat does not depend on the window:
  * Manual (keyboard) command: the window must refresh it at least every MANUAL_STALE s. If the window
    freezes, the command falls back to 0 and the queue is cancelled.
  * Timed commands ("5 f30"): timed here, so they end on time even if the window is busy.
  * The queue is cancelled by: E-STOP, keyboard input, Stop, link loss (no reply for LINK_LOST s).
If this thread or the whole app dies, the Pi's watchdog stops the motors after 0.5 s.
"""
import socket
import threading
import time
from collections import deque

SEND_RATE = 20.0
PING_INTERVAL = 0.5
MANUAL_STALE = 0.4
GUI_STALE = 0.6
LINK_LOST = 1.0
THREAD_PAUSE = 0.4


class DriveLink:
    def __init__(self, on_event):
        """on_event(kind, data) is called from the link thread. Kinds:
        'pong' (rtt ms), 'telemetry' (line), 'bridge' (status text), 'link' (True/False),
        'step' (dict: index, step, remaining s), 'queue_done' (None), 'queue_cancelled' (reason)."""
        self._on_event = on_event
        self._lock = threading.Lock()
        self._sock = None
        self._thread = None
        self._running = False
        self._addr = None
        self._seq = 0
        self.max_power = 60
        # state shared with the window (under _lock)
        self._estop = False
        self._manual = (0, 0)
        self._manual_t = 0.0
        self._gui_t = 0.0
        self._queue = deque()
        self._step = None
        self._step_end = 0.0
        self._step_index = 0
        self._last_rx = None
        self._link_ok = False
        self.rtts = deque(maxlen=60)
        self.command = (0, 0)       # last command sent (for display)

    # ------------------------------------------------------------ lifecycle
    def start(self, host, port):
        self.stop()
        self._addr = (socket.gethostbyname(host), port)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setblocking(False)
        if hasattr(socket, "SIO_UDP_CONNRESET"):
            # Windows: without this, an ICMP "port unreachable" (bridge not running yet) breaks recvfrom.
            s.ioctl(socket.SIO_UDP_CONNRESET, False)
        self._sock = s
        self._last_rx = None
        self._link_ok = False
        self._gui_t = time.monotonic()
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="drive-link", daemon=True)
        self._thread.start()

    def stop(self):
        if not self._running:
            return
        self._running = False
        if self._thread:
            self._thread.join(timeout=1.0)
        for _ in range(3):              # make sure the stop arrives
            self._send("X,%d" % self._next_seq())
            time.sleep(0.02)
        self._sock.close()
        self._sock = None
        with self._lock:
            self._queue.clear()
            self._step = None

    @property
    def active(self):
        return self._running

    @property
    def link_ok(self):
        return self._link_ok

    # ------------------------------------------------------------ calls from the window
    def heartbeat_gui(self, manual):
        """Called by the window 20x/s with the keyboard command (left, right)."""
        now = time.monotonic()
        with self._lock:
            self._gui_t = now
            self._manual = manual
            self._manual_t = now

    def estop(self):
        with self._lock:
            self._estop = True
            had_queue = self._step is not None or bool(self._queue)
            self._queue.clear()
            self._step = None
        for _ in range(3):
            self._send("X,%d" % self._next_seq())
        if had_queue:
            self._on_event("queue_cancelled", "E-STOP")

    def release(self):
        with self._lock:
            self._estop = False

    def reset_odometry(self):
        """Ask the bridge to zero the ESP32's position estimate (Test 9 'O'). Sent twice: UDP can drop one."""
        for _ in range(2):
            self._send("O,%d" % self._next_seq())

    @property
    def estopped(self):
        return self._estop

    def enqueue(self, steps):
        with self._lock:
            self._queue.extend(steps)

    def cancel_queue(self, reason):
        with self._lock:
            had = self._step is not None or bool(self._queue)
            self._queue.clear()
            self._step = None
        if had:
            self._on_event("queue_cancelled", reason)

    def queue_snapshot(self):
        """(current step or None, seconds left, [waiting steps])"""
        with self._lock:
            left = max(0.0, self._step_end - time.monotonic()) if self._step else 0.0
            return self._step, left, list(self._queue)

    # ------------------------------------------------------------ thread
    def _next_seq(self):
        self._seq += 1
        return self._seq

    def _send(self, text):
        try:
            if self._sock:
                self._sock.sendto(text.encode(), self._addr)
        except OSError:
            pass    # network down for a moment: the Pi's watchdog handles it

    def _loop(self):
        next_send = next_ping = 0.0
        last_loop = time.monotonic()
        while self._running:
            now = time.monotonic()
            paused = now - last_loop
            last_loop = now
            if paused > THREAD_PAUSE:
                # this thread could not run (whole app froze): the Pi's watchdog has stopped the motors by now,
                # so do not carry on with queued commands as if nothing happened
                self.cancel_queue("the app paused for %.1f s" % paused)
            self._receive(now)

            link_ok = self._last_rx is not None and now - self._last_rx < LINK_LOST
            if link_ok != self._link_ok:
                self._link_ok = link_ok
                self._on_event("link", link_ok)

            events = []
            with self._lock:
                gui_alive = now - self._gui_t < GUI_STALE
                # timed steps
                if self._step is not None and now >= self._step_end:
                    self._step = None
                    if not self._queue:
                        events.append(("queue_done", None))
                if self._step is not None or self._queue:
                    reason = None
                    if self._estop:
                        reason = "E-STOP"
                    elif not gui_alive:
                        reason = "the app stopped responding"
                    elif not link_ok:
                        reason = "no link to the Pi"
                    if reason:
                        self._queue.clear()
                        self._step = None
                        events.append(("queue_cancelled", reason))
                if self._step is None and self._queue:
                    self._step = self._queue.popleft()
                    self._step_index += 1
                    self._step_end = now + self._step.seconds
                    events.append(("step", {"index": self._step_index, "step": self._step}))
                # what to send
                if self._estop:
                    cmd = (0, 0)
                elif self._step is not None:
                    cmd = self._step.wheels
                elif gui_alive and now - self._manual_t < MANUAL_STALE:
                    cmd = self._manual
                else:
                    cmd = (0, 0)
            m = self.max_power
            cmd = (max(-m, min(m, cmd[0])), max(-m, min(m, cmd[1])))
            for kind, data in events:
                self._on_event(kind, data)

            if now >= next_send or cmd != self.command:
                self.command = cmd
                self._send("D,%d,%d,%d" % (self._next_seq(), cmd[0], cmd[1]))
                next_send = now + 1.0 / SEND_RATE
            if now >= next_ping:
                self._send("P,%d,%d" % (self._next_seq(), int(time.perf_counter() * 1000)))
                next_ping = now + PING_INTERVAL
            time.sleep(0.005)

    def _receive(self, now):
        while True:
            try:
                data, _ = self._sock.recvfrom(1024)
            except (BlockingIOError, ConnectionResetError, OSError):
                return
            msg = data.decode(errors="replace").strip()
            self._last_rx = now
            if msg.startswith("PONG,"):
                try:
                    rtt = time.perf_counter() * 1000 - int(msg.split(",")[2])
                except (IndexError, ValueError):
                    continue
                self.rtts.append(rtt)
                self._on_event("pong", rtt)
            elif msg.startswith("T,"):
                self._on_event("telemetry", msg[2:])
            elif msg.startswith("W,"):
                self._on_event("bridge", msg[2:])
