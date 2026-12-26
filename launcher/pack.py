"""Build the local R36S release candidate. Python 3.11+. Never reads game data."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import tarfile
import zipfile

from debian import DEBIAN, digest, emit, include_deb, require

HERE = Path(__file__).resolve().parent
NAME = 'Machinarium - R36S.sh'
ART_SHA = '8496e4aac1ef507da1b394b28080e922aa17d13b5a6da848e9a3a032017af02d'
ASSETS = {
    'box64': 'box64',
    'libGL.so.1': 'native/libGL.so.1',
    'mg07.so': 'native/mg07.so',
}
RUNTIME = ['game.txt', 'profile.py', 'display.txt', 'pad.py', 'pointer.py', 'controls.json']
CODE = RUNTIME + ['pack.py', 'debian.py', 'winepack.py', 'game-files.json', 'launcher.sh', 'bootstrap.py',
                  'progress.py', 'adapters/bridge.c', 'BUILD.md', 'test_port.py', 'build-arm.sh',
                  'packages.json', 'README.md', 'NOTICES.md']
MIB = 1024 * 1024
GCC_FILES = ('gcc-12_12.2.0.orig.tar.gz', 'gcc-12_12.2.0-14+deb12u1.debian.tar.xz',
             'gcc-12_12.2.0-14+deb12u1.dsc')


def include_gcc(out, folder):
    data = (folder/'libgcc-s1_12.2.0-14+deb12u1_amd64.deb').read_bytes()
    with tarfile.open(fileobj=io.BytesIO(data[data.index(b'data.tar.xz')+60:]), mode='r:xz') as deb:
        so = deb.extractfile('./lib/x86_64-linux-gnu/libgcc_s.so.1').read()
        require(so[:6] == b'\x7fELF\x02\x01' and so[18:20] == b'\x3e\x00', 'Wrong libgcc target')
        emit(out, 'winebin64/lib/libgcc_s.so.1', so)
    with tarfile.open(folder/GCC_FILES[1], 'r:xz') as deb:
        emit(out, 'licenses/libgcc/Debian.txt', deb.extractfile('debian/copyright').read())
    wanted = {'gcc-12.2.0/COPYING.RUNTIME', 'gcc-12.2.0/COPYING3'}
    with tarfile.open(folder/GCC_FILES[0], 'r:gz') as orig:
        with orig.extractfile('gcc-12-12.2.0/gcc-12.2.0-dfsg.tar.xz') as f:
            with tarfile.open(fileobj=f, mode='r|xz') as src:
                for entry in src:
                    if entry.name in wanted:
                        emit(out, 'licenses/libgcc/'+entry.name.split('/')[-1]+'.txt',
                             src.extractfile(entry).read())
                        wanted.remove(entry.name)
                        if not wanted:
                            break
    require(not wanted, 'Missing GCC notices')
    for name in GCC_FILES:
        with (folder/name).open('rb') as src, out.open(zipfile.ZipInfo('sources/gcc-12/'+name), 'w') as dst:
            shutil.copyfileobj(src, dst, MIB)


def tar_sources(out, origin, owner, members):
    found = set()
    with tarfile.open(origin, mode='r|*') as archive:
        for member in archive:
            relative = member.name.partition('/')[2]
            if relative in members and member.isreg():
                data = archive.extractfile(member).read()
                # Retain upstream notices as supplied. Only comment text is
                # needed for permissive third-party headers.
                if relative.endswith(('.h', '.c')):
                    blocks = re.findall(rb'/\*.*?\*/', data, flags=re.S)
                    data = b'\n'.join(b for b in blocks if re.search(
                        rb'(?i)copyright|permission is hereby|redistribution and use|public domain|warranty', b))
                    if not data:
                        continue
                emit(out, 'licenses/'+owner+'/'+relative.replace('/', '_')+'.txt', data)
                found.add(relative)
    require(all(name in found for name in members if not name.endswith(('.h', '.c'))), str(found))


def check_inputs(folder):
    specs = json.loads((HERE/'packages.json').read_text(encoding='utf8'))
    for name, record in specs.items():
        file = folder / name
        require(file.stat().st_size == record['size'] and digest(file)==record['sha256'], name)
    for name in ASSETS:
        data = (folder/name).read_bytes()
        require(data[:6] == b'\x7fELF\x02\x01' and data[18:20] == b'\xb7\x00', 'Expected ARM64 '+name)
        require(not any(s in data for s in [b'/home/', b'/mnt/', b'/.cache/', b'/.private/']),
                'Build directory in '+name)
    require(digest(folder/'wine-runtime.tar.xz') == json.loads((folder/'runtime.json').read_text())['sha256'],
            'Wine repack checksum failed')


def payload(folder, base):
    check_inputs(folder)
    with zipfile.ZipFile(base, 'w') as out:
        for name, target in ASSETS.items():
            emit(out, target, (folder / name).read_bytes())
        for deb in DEBIAN:
            include_deb(out, folder/(deb+'.deb'))
        tar_sources(out, folder/'box64.tar.gz', 'Box64', [
            'LICENSE','src/include/khash.h','src/wrapped/wrappedd3dadapter9_vtable.h',
            'src/wrapped/wrappedd3dadapter9_gen.h'])
        tar_sources(out, folder/'gl4es-pinned.tar.gz', 'GL4ES', [
            'LICENSE','src/gl/decompress.c','src/gl/math/matheval.c','src/gl/math/eval.h','include/khash.h',
            'include/GLES/gl3.h','include/EGL/eglext.h','include/EGL/eglplatform.h','include/EGL/egl.h',
            'include/KHR/khrplatform.h','include/GL/glxext.h','include/GL/glx.h','include/GL/glext.h',
            'include/GL/gl.h','include/GL/glu.h','include/GL/internal/dri_interface.h',
            'include/GL/glu_mangle.h','include/GL/glx_mangle.h'])
        tar_sources(out, folder/'wine-10.0.tar.xz', 'Wine', ['COPYING.LIB','LICENSE','LICENSE.OLD','AUTHORS'])
        tar_sources(out, folder/'recipe.tar.gz', 'Kron4ek', ['LICENSE'])
        for source, name in [('wine-10.0.tar.xz','sources/wine-10.0.tar.xz'),
                             ('recipe.tar.gz','sources/Wine-Builds-10.0.tar.gz'),
                             ('wine-runtime.tar.xz','wine-runtime.tar.xz')]:
            with (folder/source).open('rb') as src, out.open(zipfile.ZipInfo(name),'w') as dst:
                shutil.copyfileobj(src, dst, MIB)
        include_gcc(out, folder)
    return digest(base)


def source_text(path):
    return (HERE/path).read_text(encoding='utf8').encode('utf8')


def assemble(folder, base, target, outdir):
    require(digest(HERE/'menu.png') == ART_SHA, 'Unexpected Ports preview')
    checks = json.loads(source_text('game-files.json'))
    require(len(checks)==len({row['file'] for row in checks})==36 and all(
        set(row)=={'file','size','sha256'} for row in checks), 'Manifest error')
    checksums = {dst:digest(folder/src) for src,dst in ASSETS.items()}
    wine = json.loads((folder/'runtime.json').read_text())
    shutil.copyfile(base, target)
    with zipfile.ZipFile(target,'a') as z:
        for name in RUNTIME + ['README.md','NOTICES.md','packages.json']:
            emit(z,name,source_text(name))
        for name in CODE:
            emit(z,'sources/launcher/'+name,source_text(name))
        emit(z, 'sources/launcher/menu.png', (HERE/'menu.png').read_bytes())
        emit(z,'sources/build-hashes.json',json.dumps(
            {'components':checksums,'runtime':wine},indent=2).encode('ascii'))
    header = source_text('launcher.sh').decode('ascii')
    header = header.replace('@BOOTSTRAP@',source_text('bootstrap.py').decode('ascii').rstrip())
    header = header.replace('@ART@', ART_SHA)
    header = header.replace('@PROGRESS@',source_text('progress.py').decode('ascii').rstrip())
    header = header.replace('[]  # @FILES@',repr(checks)).replace('{}  # @COMPONENTS@',repr(checksums))
    header = header.replace('0  # @WINESIZE@', str(wine['size'])).replace('@SHA@',digest(target))
    header = header.replace('0  # @BYTES@',str(target.stat().st_size))
    require(not re.search(r'@[A-Z]+@',header),'Unexpanded template')
    outdir.mkdir(exist_ok=True,parents=True)
    file = outdir / NAME
    pending = file.with_suffix('.part')
    with pending.open('wb') as dest, target.open('rb') as src:
        dest.write(header.rstrip().encode('ascii')+b'\n')
        shutil.copyfileobj(src,dest,MIB)
    with zipfile.ZipFile(pending) as z:
        require(z.testzip() is None and len(set(z.namelist()))==len(z.namelist()),'Corrupt bundle')
        for name, expected in checksums.items():
            require(hashlib.sha256(z.read(name)).hexdigest() == expected,
                    'Stale binary in support archive: '+name)
        require(all(not name.lower().startswith(('arch_win/','gamedata/','setup_'))
                    and (not name.lower().startswith('winebin64/') or name=='winebin64/lib/libgcc_s.so.1')
                    and not name.lower().endswith(('.exe','.dll','.squashfs','.reg','.sav','.sol'))
                    for name in z.namelist()),'Unexpected file')
        for name in ['licenses/Box64/LICENSE.txt','licenses/GL4ES/LICENSE.txt','licenses/Wine/COPYING.LIB.txt',
                     'sources/wine-10.0.tar.xz','sources/Wine-Builds-10.0.tar.gz','wine-runtime.tar.xz']:
            require(name in z.namelist(),name)
    pending.replace(file)
    sha = digest(file)
    (outdir/(NAME+'.sha256')).write_text(sha+'  '+NAME+'\n', encoding='ascii',newline='\n')
    for name in ['README.md','NOTICES.md','packages.json']:
        (outdir/name).write_bytes(source_text(name))
    print('Offline installer',file,file.stat().st_size,sha,flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('folder', type=Path)
    cli.add_argument('output', type=Path)
    args=cli.parse_args()
    base=args.folder/'support.zip'
    payload(args.folder,base)
    assemble(args.folder,base,args.folder/'payload.zip',args.output)
