"""Copy selected X11 runtime files and matching notices from pinned Debian packages."""
import hashlib
import io
import tarfile
import zipfile

LIB = "lib/aarch64-linux-gnu/"
DEBIAN = {
    "xkb": ("libxkbregistry0", LIB+"libxkbregistry.so.0.0.0", "native/libxkbregistry.so.0"),
    "libxfont2": ("libxfont2", LIB+"libXfont2.so.2.0.0", "native/xserver/usr/"+LIB+"libXfont2.so.2"),
    "libfontenc1": ("libfontenc1", LIB+"libfontenc.so.1.0.0", "native/xserver/usr/"+LIB+"libfontenc.so.1"),
    "libunwind8": ("libunwind8", LIB+"libunwind.so.8.1.0", "native/xserver/usr/"+LIB+"libunwind.so.8"),
    "x11-xkb-utils": ("x11-xkb-utils", "bin/xkbcomp", "native/xserver/usr/bin/xkbcomp"),
    "xvfb": ("xvfb", "bin/Xvfb", "native/xserver/Xvfb"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def emit(archive, name, data):
    require(name not in archive.NameToInfo and ".." not in name.split("/")
            and not name.startswith("/") and "\\" not in name and ":" not in name, name)
    archive.writestr(zipfile.ZipInfo(name), data, zipfile.ZIP_DEFLATED, compresslevel=6)


def include_deb(out, file):
    pkg, name, target = DEBIAN[file.stem]
    data = file.read_bytes()
    require(data.startswith(b"!<arch>\n"), "Not a deb")
    start = data.index(b"data.tar.xz") + 60
    with tarfile.open(fileobj=io.BytesIO(data[start:]), mode="r:xz") as deb:
        binary = deb.extractfile("./usr/" + name).read()
        if pkg == "xvfb":
            require(binary.count(b"/usr/bin\0") == 1, "Unknown Xvfb layout")
            binary = binary.replace(b"/usr/bin\0", b"/tmp/xkb\0")
            require(hashlib.sha256(binary).hexdigest() ==
                    "6dd02ae3458650350b1069c2922c5214874048c2c7493b5c34764d86f7efa8f7", "Xvfb")
        emit(out, target, binary)
        emit(out, "licenses/"+pkg+".txt", deb.extractfile("./usr/share/doc/"+pkg+"/copyright").read())
