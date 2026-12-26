"""Construct a portable Wine runtime from the unmodified upstream WoW64 binaries."""
import hashlib
import json
from pathlib import Path
import tarfile

HEADER = 'wine-10.0-amd64-wow64/'
BIN = {'bin/wine', 'bin/wine64', 'bin/wineserver', 'bin/wine64-preloader'}


def repack(source, target):
    spec = json.loads(Path(__file__).with_name('packages.json').read_text())['wine-wow64.tar.xz']
    with source.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != spec['sha256']:
            raise ValueError('Wine build mismatch')
    count = total = 0
    binaries = set()
    with tarfile.open(source, 'r|xz') as src, tarfile.open(target, 'w:xz', preset=8) as dst:
        for entry in src:
            if not entry.isreg():
                continue
            if not entry.name.startswith(HEADER) or '..' in entry.name:
                raise ValueError(entry.name)
            name = entry.name[len(HEADER):]
            if name in BIN:
                binaries.add(name)
            elif not name.startswith(('lib/wine/', 'share/wine/')) or name.endswith(('.a', '.la')):
                continue
            info = tarfile.TarInfo(name)
            info.size = entry.size
            info.mode = 0o755 if name in BIN else 0o644
            with src.extractfile(entry) as data:
                dst.addfile(info, data)
            count += 1
            total += entry.size
    if binaries != BIN or count < 1000:
        raise ValueError('Incomplete Wine')
    return count, total


if __name__ == '__main__':
    import sys
    d = Path(sys.argv[1])
    name = d / 'wine-runtime.tar.xz'
    count, total = repack(d/'wine-wow64.tar.xz', name)
    with name.open('rb') as f:
        meta = dict(files=count, size=total, sha256=hashlib.file_digest(f, 'sha256').hexdigest())
    (d/'runtime.json').write_text(json.dumps(meta), encoding='ascii')
    print(name.stat().st_size, meta)
