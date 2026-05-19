import json
from dataclasses import asdict, dataclass

from utils import iso_now, now_ts


@dataclass
class AlertEvent:
    ts_unix: float
    ts_iso: str
    event_type: str
    severity: str
    message: str
    details: dict


class AlertManager:
    def __init__(self, log_path="alerts.jsonl", cooldown_seconds=5.0):
        self.log_path = log_path
        self.cooldown_seconds = cooldown_seconds
        self.last_sent = {}

    def emit(self, event_type: str, severity: str, message: str, details: dict | None = None):
        details = details or {}
        current_time = now_ts()
        last_sent = self.last_sent.get(event_type, 0)
        if current_time - last_sent < self.cooldown_seconds:
            return
        self.last_sent[event_type] = current_time

        event = AlertEvent(
            ts_unix=current_time,
            ts_iso=iso_now(),
            event_type=event_type,
            severity=severity,
            message=message,
            details=details,
        )

        print(f"[{event.ts_iso}] [{severity.upper()}] {event_type}: {message}")
        if details:
            print(f"  details={details}")

        with open(self.log_path, "a", encoding="utf-8") as file_handle:
            file_handle.write(json.dumps(asdict(event), ensure_ascii=False) + "\n")