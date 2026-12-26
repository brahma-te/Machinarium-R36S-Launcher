"""Finalize a locally created Wine prefix, after its wineserver has exited."""
from pathlib import Path
import filecmp
import os
import shutil
import sys

base = Path('/home/ark/.local/share/machinarium-r36s-07')
runtime = Path(__file__).resolve().parent
tmp = Path(sys.argv[1])
if (os.geteuid() == 0 or tmp.parent != base or tmp.resolve() != tmp
        or not tmp.name.startswith('.wine-init-') or len(tmp.name) != len('.wine-init-') + 8
        or os.path.lexists(base/'wine')):
    raise RuntimeError("Invalid destination")
if sys.argv[2:] == ['--cancel']:
    if shutil.rmtree.avoids_symlink_attacks:
        shutil.rmtree(tmp)
    sys.exit(0)
devices = tmp/'dosdevices'
for path in devices.iterdir():
    if path.is_symlink() and path.name not in ('c:', 'z:'):
        path.unlink()
(devices/'d:').symlink_to(runtime/'gamedata')
for name in ('user.reg', 'userdef.reg', 'system.reg'):
    file = tmp/name
    data = file.read_bytes().replace(os.fsencode(tmp), os.fsencode(base/'wine'))
    if name == 'user.reg':
        data += br'''
[Software\\Wine\\X11 Driver]
"Decorated"="N"

[Software\\Wine\\Drivers]
"Audio"="alsa"

[Software\\Wine\\Direct3D]
"renderer"="gl"
'''
    file.write_bytes(data)
for path in tmp.rglob('*'):
    if path.is_symlink():
        link = os.readlink(path)
        if link.startswith(str(tmp)+'/'):
            path.unlink()
            path.symlink_to(str(base/'wine')+link[len(str(tmp)):])
# On the small system partition keep only a link for byte-identical,
# unmodified Wine DLLs already installed on the ROMS partition. This only
# touches the new, disposable initialization directory, before first play.
linked = saved = 0
for windows, arch in [('system32', 'x86_64-windows'), ('syswow64', 'i386-windows')]:
    folder = tmp/'drive_c/windows'/windows
    source = runtime/'winebin64/lib/wine'/arch
    if folder.resolve() != folder or source.resolve() != source:
        continue
    for local in folder.glob('*.dll'):
        original = source/local.name
        if (not local.is_symlink() and not original.is_symlink() and local.is_file()
                and original.is_file() and filecmp.cmp(local, original, shallow=False)):
            link = local.with_suffix('.dll.mg07-link')
            link.symlink_to(original)
            link.replace(local)
            linked += 1
            saved += original.stat().st_size
print(f"Shared {linked} identical Wine DLLs ({saved} bytes)")
(tmp/'.machinarium-07').write_text('0.7\n', encoding='ascii')
tmp.rename(base/'wine')
