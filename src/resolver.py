from urllib.parse import urlparse

from yt_dlp import DownloadError, YoutubeDL


DIRECT_STREAM_SUFFIXES = (
    ".m3u8",
    ".mpd",
    ".mp4",
    ".m4v",
    ".mov",
    ".mkv",
    ".webm",
    ".ts",
    ".mp3",
    ".aac",
)

RESOLVER_HOST_KEYWORDS = (
    "youtube.com",
    "youtu.be",
    "facebook.com",
    "fb.watch",
)

UNSUPPORTED_HOST_KEYWORDS = (
    "zoom.us",
    "zoom.com",
)


def should_resolve_url(input_url: str) -> bool:
    lowered_url = input_url.lower()
    if lowered_url.startswith(("rtmp://", "rtsp://", "udp://")):
        return False
    if lowered_url.endswith(DIRECT_STREAM_SUFFIXES):
        return False

    hostname = urlparse(input_url).netloc.lower()
    return any(keyword in hostname for keyword in RESOLVER_HOST_KEYWORDS)


def validate_supported_url(input_url: str) -> None:
    hostname = urlparse(input_url).netloc.lower()
    if any(keyword in hostname for keyword in UNSUPPORTED_HOST_KEYWORDS):
        raise ValueError(
            "Zoom meeting links are not direct media URLs and are not supported by this resolver."
        )


def resolve_stream_url(input_url: str) -> str:
    validate_supported_url(input_url)
    if not should_resolve_url(input_url):
        return input_url

    ydl_options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "format": "best",
    }

    try:
        with YoutubeDL(ydl_options) as ydl:
            info = ydl.extract_info(input_url, download=False)
    except DownloadError as error:
        raise ValueError(f"Failed to resolve media URL with yt-dlp: {error}") from error

    if not info:
        raise ValueError("yt-dlp did not return media information for the provided URL.")

    if "entries" in info:
        entries = [entry for entry in info["entries"] if entry]
        if not entries:
            raise ValueError("yt-dlp found no playable entries for the provided URL.")
        info = entries[0]

    resolved_url = info.get("url")
    if resolved_url:
        return resolved_url

    requested_downloads = info.get("requested_downloads") or []
    for download in requested_downloads:
        download_url = download.get("url")
        if download_url:
            return download_url

    raise ValueError("yt-dlp could not extract a playable media URL from the provided link.")