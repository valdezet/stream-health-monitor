import subprocess
import threading
import time

import cv2
import numpy as np

from alerts import AlertManager
from utils import now_ts, safe_popen, terminate_process


class VideoMonitor(threading.Thread):
    def __init__(
        self,
        stream_url: str,
        alerts: AlertManager,
        width: int = 320,
        height: int = 180,
        sample_fps: float = 2.0,
        freeze_seconds: float = 6.0,
        motion_threshold: float = 1.5,
    ):
        super().__init__(daemon=True)
        self.stream_url = stream_url
        self.alerts = alerts
        self.width = width
        self.height = height
        self.sample_fps = sample_fps
        self.freeze_seconds = freeze_seconds
        self.motion_threshold = motion_threshold

        self.stop_event = threading.Event()
        self.proc = None
        self.freeze_started = None

    def stop(self):
        self.stop_event.set()
        self._terminate_proc()

    def _terminate_proc(self):
        terminate_process(self.proc)

    def _start_ffmpeg(self):
        frame_bytes = self.width * self.height * 3
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            self.stream_url,
            "-an",
            "-vf",
            f"fps={self.sample_fps},scale={self.width}:{self.height}",
            "-pix_fmt",
            "bgr24",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
        self.proc = safe_popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=frame_bytes * 4,
        )
        return frame_bytes

    def run(self):
        while not self.stop_event.is_set():
            try:
                frame_bytes = self._start_ffmpeg()
                self.alerts.emit("video_connected", "info", "Video monitor connected", {})
                self._read_loop(frame_bytes)
            except Exception as error:
                self.alerts.emit("video_monitor_error", "error", f"Video monitor error: {error}", {})
                time.sleep(2)

    def _read_loop(self, frame_bytes: int):
        prev_gray = None

        while not self.stop_event.is_set():
            data = self.proc.stdout.read(frame_bytes)
            if not data or len(data) < frame_bytes:
                self.alerts.emit(
                    "video_disconnected",
                    "warning",
                    "Video stream read interrupted",
                    {},
                )
                self._terminate_proc()
                time.sleep(2)
                return

            frame = np.frombuffer(data, dtype=np.uint8).reshape((self.height, self.width, 3))
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            if prev_gray is not None:
                diff = cv2.absdiff(gray, prev_gray)
                motion_score = float(np.mean(diff))

                if motion_score < self.motion_threshold:
                    if self.freeze_started is None:
                        self.freeze_started = now_ts()
                    elif now_ts() - self.freeze_started >= self.freeze_seconds:
                        self.alerts.emit(
                            "video_freeze_detected",
                            "warning",
                            f"Video appears frozen / no significant movement for {self.freeze_seconds:.1f}s+",
                            {"motion_score": round(motion_score, 3)},
                        )
                else:
                    self.freeze_started = None

            prev_gray = gray