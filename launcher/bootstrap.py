"""Embedded first-launch setup for dArkOSen. No network code or GOG extractor."""
import hashlib
import lzma
import os
import platform
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import sys
import tempfile
import tarfile
import xml.etree.ElementTree as ET
from xml.parsers import expat
import zipfile

FILES = []  # @FILES@
ADAPTERS = {}  # @COMPONENTS@
BUNDLE = "@SHA@"
# Original 0.7 has the same runtime, profiles and game manifest.
ORIGINAL_07 = "a0f040b91555f4402ec3272e5bade5df249e1da53dd4ded1f74d16d66e57d024"
PREVIEW_07 = "9960325319321b3c8aa8751a06cc121cda6a6c47206e67ed92ca443becd10d43"
OLD_BRIDGE = "7766826edbd644ff7a13ddec22fc6ce21895fbb31420cedc9c3ecb2f8ceddc73"
ART_SHA = "@ART@"
SIZE = 0  # @BYTES@
SCRIPT = Path(sys.argv[1]).resolve()
PORTS = SCRIPT.parent
ROOT = PORTS / "machinarium_07"
PROFILE = Path.home() / ".local/share/machinarium-r36s-07"
EXE = "Machinarium.exe"
MIB = 1024 * 1024


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(file):
    with file.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def source():
    folder = PORTS / "Machinarium"
    require(folder.is_dir() and not folder.is_symlink(),
            "Copy your installed GOG game to ports/Machinarium/ on the first card.")
    if (folder / EXE).is_file():
        return folder
    found = [p for p in folder.iterdir() if not p.is_symlink() and p.is_dir() and (p / EXE).is_file()]
    require(len(found) < 2, "Several installed games in Machinarium. Keep one copy.")
    require(found, "Machinarium.exe is missing. Copy the installed GOG 6070-b game to ports/Machinarium/.")
    return found[0]


def check_game(folder, full=True):
    require(not folder.is_symlink() and not (folder / "arch_win").is_symlink(), "Invalid game link")
    for item in FILES:
        path = folder / item["file"]
        require(not path.is_symlink() and path.is_file(), "Missing game file: " + item["file"])
        require(path.stat().st_size == item["size"] and (not full or digest(path) == item["sha256"]),
                "Wrong file: " + item["file"] + ". Requires GOG 6070-b (96036).")


def verify_bundle():
    print("Checking the offline package...")
    with SCRIPT.open("rb") as src:
        src.seek(-SIZE, os.SEEK_END)
        h = hashlib.sha256()
        for block in iter(lambda: src.read(MIB), b""):
            h.update(block)
    require(h.hexdigest() == BUNDLE, "The script is damaged. Copy the original .sh file again.")


def allowed(name):
    p = PurePosixPath(name)
    require(p.parts and not p.is_absolute() and ".." not in p.parts
            and ":" not in name and chr(92) not in name, "Invalid archive path")
    return p


def copy_file(data, dest, length):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as output:
        shutil.copyfileobj(data, output, 512 * 1024)
    require(dest.stat().st_size == length, "Truncated file: " + dest.name)
    if dest.name in ("box64", "Xvfb") or "bin" in dest.parts:
        if not os.access(dest, os.X_OK):
            dest.chmod(0o755)


def wine_files(stream, dest):
    done = last = 0
    total = 0  # @WINESIZE@
    with lzma.LZMAFile(stream, 'rb') as raw, tarfile.open(fileobj=raw, mode="r|", bufsize=128*1024) as tar:
        for item in tar:
            name = allowed(item.name)
            require(item.isreg() and name.parts[0] in ("bin", "lib", "share"),
                    "Invalid Wine archive entry")
            with tar.extractfile(item) as src:
                copy_file(src, dest/name, item.size)
            done += item.size
            if 10 * done // total > last:
                last = 10 * done // total
                print("Libraries: %d%%" % (last * 10))
    require(done == total, "Wine archive is incomplete.")


def unpack(dest):
    print("Installing Box64, Wine and graphics...")
    with zipfile.ZipFile(SCRIPT) as archive:
        for item in archive.infolist():
            name = allowed(item.filename)
            require(not stat.S_ISLNK(item.external_attr >> 16), "Invalid archive link")
            if name.parts[0] == "sources":
                continue
            with archive.open(item) as src:
                if item.filename == "wine-runtime.tar.xz":
                    wine_files(src, dest/"winebin64")
                else:
                    copy_file(src, dest/name, item.file_size)


def copy_game(src, dest):
    print("Copying 36 game files...")
    for row in FILES:
        target = dest / row["file"]
        target.parent.mkdir(exist_ok=True, parents=True)
        with (src / row["file"]).open("rb") as f, target.open("xb") as out:
            shutil.copyfileobj(f, out, 512 * 1024)
    check_game(dest)


def check_runtime(dest):
    for name in ("box64", "winebin64/bin/wine", "winebin64/bin/wineserver", "native/xserver/Xvfb",
                 "native/xserver/usr/bin/xkbcomp", "native/libGL.so.1", "native/mg07.so",
                 "winebin64/share/wine/wine.inf", "winebin64/lib/libgcc_s.so.1",
                 "game.txt", "profile.py", "pad.py", "pointer.py", "controls.json", "display.txt"):
        file = dest / name
        require(not file.is_symlink() and file.is_file() and file.stat().st_size, "Missing runtime file: "+name)
    require(os.access(dest / "box64", os.X_OK), "Ports partition is not executable.")
    for name, ref in ADAPTERS.items():
        current = digest(dest/name)
        if (name == "native/mg07.so" and current != ref and current == OLD_BRIDGE
                and dest == ROOT and (dest/".installed").read_text().strip() in (ORIGINAL_07, PREVIEW_07)):
            replace_bridge(dest, name, ref)
            current = digest(dest/name)
        require(current == ref, "Damaged component: " + name)


def smoke_test(dest):
    env = dict(os.environ, BOX64_NOBANNER="1", BOX64_PATH=str(dest/"winebin64/bin"),
               LD_LIBRARY_PATH=str(dest/"native"),
               BOX64_LD_LIBRARY_PATH=":".join((str(dest/"winebin64/lib/wine/x86_64-unix"),
                                               str(dest/"winebin64/lib"), str(dest/"winebin64/lib64"),
                                               "/usr/lib/aarch64-linux-gnu", "/lib/aarch64-linux-gnu")))
    for cmd in ([dest/"box64"], [dest/"box64", dest/"winebin64/bin/wine"]):
        subprocess.run([*cmd, "--version"], env=env, timeout=30, check=True, stdout=sys.stderr)


def device():
    require(platform.machine() == "aarch64" and os.geteuid() != 0 and Path.home() == Path("/home/ark"),
            "Start as ark on R36S with dArkOSen.")
    require(PORTS == Path("/roms/ports") and os.path.ismount("/roms"), "Use /roms/ports on the first card.")
    require(Path("/opt/system/Tools/PortMaster/control.txt").is_file(), "Install PortMaster first.")
    for cmd in ("sudo", "setpriv", "unshare", "timeout", "flock"):
        require(shutil.which(cmd), "Missing command: " + cmd)
    require(not PROFILE.is_symlink() and not (PROFILE/"wine").is_symlink(), "Unexpected profile link")
    require(Path("/usr/share/X11/xkb/rules").is_dir(), "This build needs system XKB data.")
    require(os.access("/dev/mali0", os.R_OK), "R36S Mali driver unavailable.")
    if (PROFILE/"wine").exists():
        require((PROFILE/"wine/.machinarium-07").is_file() and (PROFILE/"wine/user.reg").is_file(),
                "Unknown profile. Left untouched.")


def menu_xml(data, art):
    """Replace only our game block. Keep unrelated bytes and custom artwork."""
    raw = data if data is not None else b'<?xml version="1.0"?>\n<gameList>\n</gameList>\n'
    require(len(raw) <= 16*MIB and b"<!DOCTYPE" not in raw and b"\0" not in raw,
            "Unsupported Ports game list")
    tree = ET.fromstring(raw, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    require(tree.tag == "gameList", "Unknown game list format")
    matches = [g for g in tree.findall("game")
               if (g.findtext("path") or "").strip() in (SCRIPT.name, "./"+SCRIPT.name, str(SCRIPT))]
    require(len(matches) <= 1, "Multiple entries for this launcher")
    game = matches[0] if matches else ET.Element("game")
    if not matches:
        ET.SubElement(game, "path").text = "./"+SCRIPT.name
        ET.SubElement(game, "name").text = "Machinarium"
    current = (game.findtext("image") or "").strip()
    if current and current != art:
        return raw
    changed = False
    for field in ("image", "thumbnail"):
        item = game.find(field)
        if item is None:
            item = ET.SubElement(game, field)
        if not (item.text or "").strip():
            item.text = art
            changed = True
    if not changed:
        return raw

    # Expat reports byte offsets, including when descriptions contain Unicode.
    parser = expat.ParserCreate()
    bounds = []
    depth = 0
    def start(tag, attrs):
        nonlocal depth
        if depth == 1 and tag == "game":
            bounds.append([parser.CurrentByteIndex])
        depth += 1
    def end(tag):
        nonlocal depth
        depth -= 1
        if depth == 1 and tag == "game":
            bounds[-1].append(parser.CurrentByteIndex)
        elif depth == 0:
            bounds.append([parser.CurrentByteIndex])
    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.Parse(raw, True)
    game.tail = None
    ET.indent(game, space="\t", level=1)
    block = ET.tostring(game, encoding="utf-8")
    if matches:
        a, b = bounds[tree.findall("game").index(game)]
        require(raw[b:b+7] == b"</game>", "Unexpected game block")
        result = raw[:a]+block+raw[b+7:]
    elif raw[bounds[-1][0]:].startswith(b"</gameList>"):
        pos = bounds[-1][0]
        result = raw[:pos]+b"\t"+block+b"\n"+raw[pos:]
    else:
        require(not len(tree) and not tree.attrib, "Unsupported empty game list")
        result = menu_xml(None, art)
    ET.fromstring(result)
    return result


def write_pending(path, data, before=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            require(pending.read_bytes() == data, "Preview write failed")
            if before is None:
                require(not os.path.lexists(path), "Destination already exists")
            else:
                require(not path.is_symlink() and path.read_bytes() == before, "Game list changed")
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)


def replace_bridge(dest, name, expected):
    """Update only a known 0.7 display adapter. Keep the base install marker."""
    target = dest/name
    require(not target.parent.is_symlink() and not target.is_symlink(), "Linked graphics adapter")
    before = target.read_bytes()
    require(hashlib.sha256(before).hexdigest() == OLD_BRIDGE, "Unknown graphics adapter")
    verify_bundle()
    with zipfile.ZipFile(SCRIPT) as archive:
        info = archive.getinfo(name)
        require(0 < info.file_size < MIB, "Unexpected graphics adapter size")
        after = archive.read(info)
    require(hashlib.sha256(after).hexdigest() == expected, "Damaged graphics adapter")
    backup = PROFILE/"mg07-before-cursor.so.bak"
    if not os.path.lexists(backup):
        write_pending(backup, before)
    require(not backup.is_symlink() and backup.read_bytes() == before, "Adapter backup failed")
    write_pending(target, after, before)
    print("Updated the menu cursor.")


def install_preview():
    folder = PORTS/"images"
    require(not folder.is_symlink(), "Linked images directory")
    folder.mkdir(exist_ok=True)
    image = folder/(SCRIPT.stem+"-image.png")
    listing = PORTS/"gamelist.xml"
    require(not image.is_symlink() and not listing.is_symlink(), "Linked game list or image")
    if not image.exists():
        with zipfile.ZipFile(SCRIPT) as archive:
            info = archive.getinfo("sources/launcher/menu.png")
            require(info.file_size < MIB, "Invalid preview size")
            data = archive.read(info)
        require(hashlib.sha256(data).hexdigest() == ART_SHA, "Invalid preview image")
        write_pending(image, data)
    require(image.is_file(), "Preview path is not a file")
    original = listing.read_bytes() if listing.exists() else None
    updated = menu_xml(original, "./images/"+image.name)
    if updated == original:
        return
    if original is not None:
        backup = PROFILE/("ports-before-preview-"+hashlib.sha256(original).hexdigest()+".xml")
        if not os.path.lexists(backup):
            write_pending(backup, original)
        require(not backup.is_symlink() and backup.read_bytes() == original, "Game list backup failed")
    write_pending(listing, updated, original)
    print("Ports preview installed. Refresh the game list to see it.")


def install():
    device()
    if not (PROFILE/"wine").exists():
        require(shutil.disk_usage(PROFILE).free >= 640*MIB, "Need 640 MiB free on the system partition for Wine.")
    if os.path.lexists(ROOT):
        marker = ROOT / ".installed"
        require(not ROOT.is_symlink() and not marker.is_symlink() and marker.is_file()
                and marker.read_text().strip() in (BUNDLE, ORIGINAL_07, PREVIEW_07),
                "Unknown or older machinarium_07. Rename it first. Files left untouched.")
        check_game(ROOT/"gamedata", full=False)
        check_runtime(ROOT)
    else:
        print("Checking your GOG game...")
        src = source()
        check_game(src)
        print("Game verified (36/36).")
        require(shutil.disk_usage(PORTS).free >= 1280*MIB, "Need 1280 MiB free on ROMS after copying.")
        verify_bundle()
        with tempfile.TemporaryDirectory(prefix=".machinarium-install-", dir=PORTS) as temp:
            dest = Path(temp)/"new"
            dest.mkdir()
            unpack(dest)
            check_runtime(dest)
            smoke_test(dest)
            copy_game(src, dest/"gamedata")
            stamp = PROFILE/"wine/.update-timestamp"
            if stamp.is_file() and not stamp.is_symlink():
                value = stamp.read_text(encoding="ascii").strip()
                if value.isdecimal() and 315532800 <= int(value) <= 4102444800:
                    os.utime(dest/"winebin64/share/wine/wine.inf", (int(value), int(value)))
            (dest/".installed").write_text(BUNDLE+"\n", encoding="ascii")
            require(not os.path.lexists(ROOT), "Destination changed. Left untouched.")
            dest.rename(ROOT)
    print("Runtime verified.")
    try:
        install_preview()
    except Exception as error:
        print("Optional Ports preview skipped: " + str(error), flush=True)


def export_sources():
    verify_bundle()
    output = PORTS / "Machinarium-0.7-sources"
    require(not os.path.lexists(output), "Source folder already exists.")
    with tempfile.TemporaryDirectory(prefix=".export-", dir=PORTS) as base:
        with zipfile.ZipFile(SCRIPT) as z:
            for item in z.infolist():
                name = allowed(item.filename)
                if name.parts[0] in ("sources", "licenses") or name.name in ("README.md", "packages.json", "NOTICES.md"):
                    with z.open(item) as data:
                        copy_file(data, Path(base)/"source"/name, item.file_size)
        (Path(base)/"source").rename(output)
    print("Exported sources to", output)


try:
    if sys.argv[2:] == ["--check"]:
        check_game(source())
        print("Game verified (36/36).")
        verify_bundle()
        print("Offline package verified.")
    elif sys.argv[2:] == ["--sources"]:
        export_sources()
    else:
        install()
except Exception as error:
    print("ERROR: " + str(error), flush=True)
    sys.exit(1)
