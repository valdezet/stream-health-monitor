# Stream Health Monitor

A standalone Python CLI that monitors a live stream for:

- sudden audio volume spikes and drops
- near-silence
- left or right stereo channel loss
- video freezes or prolonged lack of motion

Alerts are printed to the console and appended to a JSONL log file.

## Requirements

- Python 3.10+
- [uv](https://github.com/astral-sh/uv)
- `ffmpeg` available on `PATH`

On Ubuntu:

```bash
sudo apt install ffmpeg
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## Setup

Create the virtual environment and install dependencies:

```bash
uv sync
```

Install development tooling as well:

```bash
uv sync --group dev
```

## Usage

Run the monitor against a stream URL:

```bash
uv run stream-health-monitor "YOUR_STREAM_URL"
```

The resolver layer can also handle many YouTube watch URLs and public Facebook video URLs by
using `yt-dlp` to extract the underlying media URL before FFmpeg starts.

You can also run the source module directly:

```bash
uv run python src/cli.py "YOUR_STREAM_URL"
```

## Development

Run Ruff through the project environment:

```bash
uv run ruff check .
```

### Common options

```bash
uv run stream-health-monitor "YOUR_STREAM_URL" \
  --audio-window 0.5 \
  --audio-baseline 10 \
  --sudden-change-db 12 \
  --silence-dbfs -55 \
  --silence-seconds 2 \
  --channel-loss-delta-db 18 \
  --channel-loss-seconds 2 \
  --sample-fps 2 \
  --freeze-seconds 6 \
  --motion-threshold 1.5 \
  --video-width 320 \
  --video-height 180 \
  --log-path alerts.jsonl
```

## Alerts

This MVP emits events such as:

- `audio_connected`
- `audio_disconnected`
- `audio_volume_spike`
- `audio_volume_drop`
- `audio_near_silence`
- `audio_left_channel_missing`
- `audio_right_channel_missing`
- `video_connected`
- `video_disconnected`
- `video_freeze_detected`

Each alert is written as one JSON object per line in the configured log file.

## Notes

- The monitor opens the stream twice: once for audio and once for video.
- Freeze detection is based on low frame-to-frame difference, so a very static shot can trigger false positives.
- `ffmpeg` support depends on the source stream format and access requirements.
- YouTube and Facebook page URLs are best-effort and depend on what `yt-dlp` can resolve at runtime.
- Zoom meeting links are not supported because they are not direct media stream URLs.
