"""Plain-text browser announcement shared by the web gateway and Hub Master."""

import os
from pathlib import Path
import tempfile
import unicodedata

MAX_ANNOUNCEMENT = 180
DEFAULT_PATH = Path("/var/lib/eternal-link-announcement/chat-announcement.txt")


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
    text = normalize(text)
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
