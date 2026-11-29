"""Run as the hub account; preserve 24h retention even while the hub is stopped."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'hub'))
from audit_archive import PublicArchive
c=json.loads(Path(sys.argv[1]).read_text())
a=PublicArchive(c['audit_db'],c['audit_key']);a.purge();a.db.close()
