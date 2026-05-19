import argparse
import shutil
import sys
import time

from alerts import AlertManager
from audio import AudioMonitor
from resolver import resolve_stream_url
from video import VideoMonitor


# -----------------------------
# Main
# -----------------------------

def parse_args():
    p = argparse.ArgumentParser(description="Simple stream audio/video health monitor MVP")
    p.add_argument("stream_url", help="Input stream URL")
    p.add_argument("--log-path", default="alerts.jsonl", help="Path to JSONL alert log")

    p.add_argument("--audio-window", type=float, default=0.5, help="Audio analysis window in seconds")
    p.add_argument("--audio-baseline", type=float, default=10.0, help="Rolling baseline duration in seconds")
    p.add_argument("--sudden-change-db", type=float, default=12.0, help="Threshold for sudden volume change")
    p.add_argument("--silence-dbfs", type=float, default=-55.0, help="Near-silence threshold in dBFS")
    p.add_argument("--silence-seconds", type=float, default=2.0, help="How long silence must persist")
    p.add_argument("--channel-loss-delta-db", type=float, default=18.0, help="L/R imbalance threshold in dB")
    p.add_argument("--channel-loss-seconds", type=float, default=2.0, help="How long imbalance must persist")

    p.add_argument("--sample-fps", type=float, default=2.0, help="Video sample FPS")
    p.add_argument("--freeze-seconds", type=float, default=6.0, help="Seconds of low movement before alert")
    p.add_argument("--motion-threshold", type=float, default=1.5, help="Mean frame diff threshold")

    p.add_argument("--video-width", type=int, default=320, help="Decoded analysis width")
    p.add_argument("--video-height", type=int, default=180, help="Decoded analysis height")

    return p.parse_args()


def main():
    args = parse_args()

    if not shutil.which("ffmpeg"):
        print("Error: ffmpeg not found in PATH.")
        sys.exit(1)

    try:
        stream_url = resolve_stream_url(args.stream_url)
    except ValueError as error:
        print(f"Error: {error}")
        sys.exit(1)

    alerts = AlertManager(log_path=args.log_path)

    audio_monitor = AudioMonitor(
        stream_url=stream_url,
        alerts=alerts,
        window_seconds=args.audio_window,
        baseline_seconds=args.audio_baseline,
        sudden_change_db=args.sudden_change_db,
        silence_dbfs=args.silence_dbfs,
        silence_hold_seconds=args.silence_seconds,
        channel_loss_delta_db=args.channel_loss_delta_db,
        channel_loss_hold_seconds=args.channel_loss_seconds,
    )

    video_monitor = VideoMonitor(
        stream_url=stream_url,
        alerts=alerts,
        width=args.video_width,
        height=args.video_height,
        sample_fps=args.sample_fps,
        freeze_seconds=args.freeze_seconds,
        motion_threshold=args.motion_threshold,
    )

    audio_monitor.start()
    video_monitor.start()

    print("Stream monitor started.")
    print(f"Logging alerts to: {args.log_path}")
    print("Press Ctrl+C to stop.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        audio_monitor.stop()
        video_monitor.stop()
        audio_monitor.join(timeout=3)
        video_monitor.join(timeout=3)