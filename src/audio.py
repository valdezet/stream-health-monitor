import collections
import subprocess
import threading
import time

import numpy as np

from alerts import AlertManager
from utils import dbfs_from_rms, now_ts, safe_popen, terminate_process


class AudioMonitor(threading.Thread):
    def __init__(
        self,
        stream_url: str,
        alerts: AlertManager,
        sample_rate: int = 48000,
        channels: int = 2,
        window_seconds: float = 0.5,
        baseline_seconds: float = 10.0,
        sudden_change_db: float = 12.0,
        silence_dbfs: float = -55.0,
        silence_hold_seconds: float = 2.0,
        channel_loss_delta_db: float = 18.0,
        channel_loss_hold_seconds: float = 2.0,
    ):
        super().__init__(daemon=True)
        self.stream_url = stream_url
        self.alerts = alerts
        self.sample_rate = sample_rate
        self.channels = channels
        self.window_seconds = window_seconds
        self.baseline_seconds = baseline_seconds
        self.sudden_change_db = sudden_change_db
        self.silence_dbfs = silence_dbfs
        self.silence_hold_seconds = silence_hold_seconds
        self.channel_loss_delta_db = channel_loss_delta_db
        self.channel_loss_hold_seconds = channel_loss_hold_seconds

        self.stop_event = threading.Event()
        self.proc = None

        self.silence_started = None
        self.left_loss_started = None
        self.right_loss_started = None
        self.level_history = collections.deque(maxlen=max(1, int(baseline_seconds / window_seconds)))

    def stop(self):
        self.stop_event.set()
        self._terminate_proc()

    def _terminate_proc(self):
        terminate_process(self.proc)

    def _start_ffmpeg(self):
        bytes_per_sample = 2
        samples_per_window = int(self.sample_rate * self.window_seconds)
        chunk_bytes = samples_per_window * self.channels * bytes_per_sample

        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            self.stream_url,
            "-vn",
            "-ac",
            str(self.channels),
            "-ar",
            str(self.sample_rate),
            "-f",
            "s16le",
            "pipe:1",
        ]
        self.proc = safe_popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=chunk_bytes * 4,
        )
        return chunk_bytes

    def run(self):
        while not self.stop_event.is_set():
            try:
                chunk_bytes = self._start_ffmpeg()
                self.alerts.emit("audio_connected", "info", "Audio monitor connected", {})
                self._read_loop(chunk_bytes)
            except Exception as error:
                self.alerts.emit("audio_monitor_error", "error", f"Audio monitor error: {error}", {})
                time.sleep(2)

    def _read_loop(self, chunk_bytes: int):
        while not self.stop_event.is_set():
            data = self.proc.stdout.read(chunk_bytes)
            if not data or len(data) < chunk_bytes:
                self.alerts.emit(
                    "audio_disconnected",
                    "warning",
                    "Audio stream read interrupted",
                    {},
                )
                self._terminate_proc()
                time.sleep(2)
                return

            audio = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            if self.channels > 1:
                audio = audio.reshape(-1, self.channels)
                left = audio[:, 0]
                right = audio[:, 1]
                mono = audio.mean(axis=1)
            else:
                mono = audio
                left = mono
                right = mono

            mono_rms = float(np.sqrt(np.mean(np.square(mono)) + 1e-12))
            left_rms = float(np.sqrt(np.mean(np.square(left)) + 1e-12))
            right_rms = float(np.sqrt(np.mean(np.square(right)) + 1e-12))

            mono_db = dbfs_from_rms(mono_rms)
            left_db = dbfs_from_rms(left_rms)
            right_db = dbfs_from_rms(right_rms)

            self.level_history.append(mono_db)

            if len(self.level_history) >= 3:
                baseline_db = float(np.mean(self.level_history))
                delta = mono_db - baseline_db
                if abs(delta) >= self.sudden_change_db:
                    kind = "audio_volume_spike" if delta > 0 else "audio_volume_drop"
                    self.alerts.emit(
                        kind,
                        "warning",
                        f"Sudden audio level change detected ({delta:+.1f} dB vs baseline)",
                        {
                            "current_dbfs": round(mono_db, 2),
                            "baseline_dbfs": round(baseline_db, 2),
                            "delta_db": round(delta, 2),
                        },
                    )

            if mono_db <= self.silence_dbfs:
                if self.silence_started is None:
                    self.silence_started = now_ts()
                elif now_ts() - self.silence_started >= self.silence_hold_seconds:
                    self.alerts.emit(
                        "audio_near_silence",
                        "warning",
                        f"Audio near silence for {self.silence_hold_seconds:.1f}s+",
                        {"mono_dbfs": round(mono_db, 2)},
                    )
            else:
                self.silence_started = None

            if self.channels >= 2:
                left_active = left_db > self.silence_dbfs
                right_active = right_db > self.silence_dbfs

                if left_active and (left_db - right_db) >= self.channel_loss_delta_db:
                    if self.right_loss_started is None:
                        self.right_loss_started = now_ts()
                    elif now_ts() - self.right_loss_started >= self.channel_loss_hold_seconds:
                        self.alerts.emit(
                            "audio_right_channel_missing",
                            "warning",
                            "Right channel appears missing or severely attenuated",
                            {
                                "left_dbfs": round(left_db, 2),
                                "right_dbfs": round(right_db, 2),
                                "delta_db": round(left_db - right_db, 2),
                            },
                        )
                else:
                    self.right_loss_started = None

                if right_active and (right_db - left_db) >= self.channel_loss_delta_db:
                    if self.left_loss_started is None:
                        self.left_loss_started = now_ts()
                    elif now_ts() - self.left_loss_started >= self.channel_loss_hold_seconds:
                        self.alerts.emit(
                            "audio_left_channel_missing",
                            "warning",
                            "Left channel appears missing or severely attenuated",
                            {
                                "left_dbfs": round(left_db, 2),
                                "right_dbfs": round(right_db, 2),
                                "delta_db": round(right_db - left_db, 2),
                            },
                        )
                else:
                    self.left_loss_started = None