"""Identity of the running door snapshot, captured once when this process starts."""
from pathlib import Path
import hashlib
VERSION='0.9.3-preview.3'
_root=Path(__file__).resolve().parent
BUILD=hashlib.sha256(b''.join(p.name.encode()+p.read_bytes() for p in sorted(_root/name for name in ('door.py','screen.py','navigation.py','terminal_menu.py','message_style.py','board_setup.py','client_version.py')))).hexdigest()[:12]
