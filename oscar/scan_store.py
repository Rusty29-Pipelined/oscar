"""Atomic scan snapshots for review/download; no credentials."""
import json,os,uuid
from datetime import datetime,timezone
from pathlib import Path


def save_scan(result,root=None):
    root=Path(root or os.environ.get('OSCAR_SCAN_DIR','.oscar-data/scans'))
    root.mkdir(parents=True,exist_ok=True)
    name=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:8]+'.json'
    dest=root/name;temp=root/(name+'.tmp')
    temp.write_text(json.dumps(result,indent=2));temp.replace(dest)
    return str(dest)
