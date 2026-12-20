"""One RTSP owner per configured camera in Growstar's single Gunicorn worker."""

from contextlib import contextmanager
import os
import threading
import time


_start_lock = threading.Lock()
_last_start = 0.0


def _space_starts():
    """Stagger simultaneous starts on different cameras, e.g. after a reboot."""
    global _last_start
    with _start_lock:
        delay = _last_start + 0.35 - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        _last_start = time.monotonic()


class CameraHub:
    cooldown = 2.0
    freshness = 2.0

    def __init__(self):
        self.cv = threading.Condition()
        self.owner = self.source = None
        self.opened = False
        self.next_open = 0.0
        self.viewers = 0
        self.idle_at = 0.0
        self.video_pending = False
        self.producer = False
        self.sequence = self.failures = self.attempts = self.shared = 0
        self.frame = None
        self.frame_at = 0.0
        self.last_start = None

    def stats(self):
        with self.cv:
            return dict(live_clients=self.viewers, rtsp_active=int(self.opened),
                        rtsp_mode=self.owner if self.opened else None,
                        rtsp_attempts=self.attempts, rtsp_errors=self.failures,
                        shared_captures=self.shared, rtsp_last_start=self.last_start)

    def publish(self, frame):
        with self.cv:
            self.frame = frame
            self.frame_at = time.monotonic()
            self.sequence += 1
            self.cv.notify_all()

    def wanted(self):
        with self.cv:
            return not self.video_pending and (self.viewers or time.monotonic() < self.idle_at)

    def _reserve(self, mode, source):
        deadline = time.monotonic() + 35
        with self.cv:
            before = self.failures
            if mode == "test" and (self.owner or self.video_pending or self.viewers):
                raise RuntimeError("Bitte zuerst Livebild und laufende Aufnahmen beenden.")
            if mode == "video":
                self.video_pending = True
            try:
                while self.owner or (self.video_pending and mode != "video"):
                    if (mode == "snapshot" and self.source == source and self.frame
                            and time.monotonic() - self.frame_at < self.freshness):
                        self.shared += 1
                        return self.frame
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise RuntimeError("Kamera belegt. Kein aktuelles Bild verfügbar.")
                    self.cv.wait(left)
                    if before != self.failures:
                        raise RuntimeError("Kameraverbindung fehlgeschlagen.")
                self.owner, self.source = mode, source
            finally:
                if mode == "video":
                    self.video_pending = False
                    self.cv.notify_all()
        return None

    @contextmanager
    def connection(self, mode, source, validate):
        """Own one input, or borrow a fresh JPEG without opening a socket."""
        cached = self._reserve(mode, source)
        if cached is not None:
            validate()
            yield cached
            return
        try:
            delay = self.next_open - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            _space_starts()
            validate()  # settings and auth pause may have changed while waiting
            with self.cv:
                self.opened = True
                self.attempts += 1
                self.last_start = time.time()
            yield None
        except Exception:
            with self.cv:
                if self.opened:
                    self.failures += 1
            raise
        finally:
            with self.cv:
                if self.opened:
                    self.next_open = time.monotonic() + self.cooldown
                self.opened = False
                self.owner = self.source = self.frame = None
                self.cv.notify_all()

    def _produce(self, produce, on_error):
        try:
            produce()
        except Exception as exc:
            on_error(exc)
        finally:
            with self.cv:
                self.producer = False
                self.cv.notify_all()

    def frames(self, source, produce, on_error, valid):
        """Slow viewers skip intermediate frames. No frame queue per browser."""
        with self.cv:
            self.viewers += 1
            observed = self.failures
            seq = self.sequence - int(self.frame is not None)
        try:
            while valid():
                with self.cv:
                    if observed != self.failures:
                        return
                    if self.opened and self.source != source:
                        return
                    if (self.frame and self.sequence != seq
                            and time.monotonic() - self.frame_at < self.freshness):
                        frame, seq = self.frame, self.sequence
                    else:
                        if not self.producer and not self.owner and not self.video_pending:
                            self.producer = True
                            try:
                                threading.Thread(target=self._produce, args=(produce, on_error),
                                                 name="growcam-live", daemon=True).start()
                            except Exception:
                                self.producer = False
                                raise
                        self.cv.wait(0.5)
                        continue
                yield frame
        finally:
            with self.cv:
                self.viewers -= 1
                if not self.viewers:
                    self.idle_at = time.monotonic() + 1
                self.cv.notify_all()


def jpeg_frames(chunks):
    buffer = bytearray()
    for chunk in chunks:
        buffer.extend(chunk)
        while True:
            start = buffer.find(b"\xff\xd8")
            end = buffer.find(b"\xff\xd9", start + 2) if start >= 0 else -1
            if end < 0:
                if len(buffer) > 12_000_000:
                    del buffer[:-2]
                break
            yield bytes(buffer[start:end + 2])
            del buffer[:end + 2]


@contextmanager
def video_preview(hub):
    """Drain FFmpeg's second output during a lossless MP4 recording."""
    read_fd, write_fd = os.pipe()
    with os.fdopen(read_fd, "rb", buffering=0) as reader:
        def drain():
            for frame in jpeg_frames(iter(lambda: reader.read(65536), b"")):
                hub.publish(frame)

        with os.fdopen(write_fd, "wb", buffering=0) as writer:
            thread = threading.Thread(target=drain, daemon=True, name="growcam-preview")
            thread.start()
            try:
                yield writer
            finally:
                writer.close()
                thread.join()


_hubs = {}
_lock = threading.Lock()


def hub_for(camera_id):
    with _lock:
        if camera_id not in _hubs:
            _hubs[camera_id] = CameraHub()
        return _hubs[camera_id]
