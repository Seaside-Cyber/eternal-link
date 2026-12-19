"""Independent public chat and homepage banners shared by the gateway and Hub Master."""

import json
import os
from pathlib import Path
import tempfile
import unicodedata

MAX_ANNOUNCEMENT = 180
DEFAULT_PATH = Path("/var/lib/eternal-link-announcement/chat-announcement.txt")
FEATURED_CHANNELS = ("lobby", "retro", "ansi", "doors", "majormud", "help", "off-topic")


def normalize(text):
    text = text.strip()
    if len(text) > MAX_ANNOUNCEMENT or any(unicodedata.category(char).startswith("C") for char in text):
        raise ValueError("Use one line of up to 180 printable characters.")
    return text


def read(path):
    if path is None:
        return ""
    try:
        with Path(path).open(encoding="utf-8") as source:
            return normalize(source.read(MAX_ANNOUNCEMENT + 1))
    except (OSError, ValueError):
        return ""


def save(path, text):
    write_public(path, normalize(text))


def write_public(path, text):
    target = Path(path)
    fd, name = tempfile.mkstemp(dir=target.parent, prefix=".chat-announcement-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as temporary:
            temporary.write(text)
            os.fchmod(temporary.fileno(), 0o644)  # Announcement is public content.
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


def promotion_path(announcement_path):
    return Path(announcement_path).with_name("homepage-promotion.json") if announcement_path else None


def normalize_promotion(text, channel):
    if not isinstance(text, str) or not isinstance(channel, str):
        raise ValueError("Use a message and an optional public channel.")
    text = normalize(text)
    if channel and channel not in FEATURED_CHANNELS:
        raise ValueError("Choose a public channel from the list.")
    return {"text":text, "channel":channel}


def read_promotion(path):
    if path is not None:
        try:
            with Path(path).open(encoding="utf-8") as source:
                data = json.loads(source.read(4096))
            return normalize_promotion(data["text"], data["channel"])
        except (OSError, ValueError, TypeError, KeyError, UnicodeError):
            pass
    return {"text":"", "channel":""}


def save_promotion(path, text, channel):
    write_public(path, json.dumps(normalize_promotion(text, channel), ensure_ascii=True))
