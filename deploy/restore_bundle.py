"""Extract a restic-dumped bundle into a NEW private directory, never a live DB."""
import json
import os
from pathlib import Path
import sys
import tarfile


def extract(bundle, destination):
    destination = Path(destination)
    destination.mkdir(mode=0o700, parents=False, exist_ok=False)
    allowed = {'database.dump', 'demo.env', 'manifest.json'}
    try:
        with tarfile.open(bundle, 'r:') as archive:
            members = archive.getmembers()
            if len(members) != 3 or {member.name for member in members} != allowed:
                raise ValueError('Unexpected backup members')
            if not all(member.isfile() for member in members): raise ValueError('Links and directories are forbidden')
            manifest_member = next(member for member in members if member.name == 'manifest.json')
            if manifest_member.size > 4096: raise ValueError('Invalid manifest size')
            manifest = json.load(archive.extractfile(manifest_member))
            if manifest != {'format':'us-demo-backup-v1','mode':'demo','lineage':'us_fresh_20261130_01'}:
                raise ValueError('Unexpected backup format')
            for member in members:
                fd = os.open(destination/member.name, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
                with os.fdopen(fd, 'wb') as target, archive.extractfile(member) as source:
                    while chunk := source.read(1024*1024): target.write(chunk)
    except BaseException:
        # Leave a failed extraction visible for inspection; never delete or
        # replace an existing destination or database.
        raise


if __name__ == '__main__':
    if len(sys.argv) != 3: raise SystemExit('Usage: restore_bundle.py bundle.tar NEW_DIRECTORY')
    extract(sys.argv[1], sys.argv[2])
