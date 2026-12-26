#!/bin/bash
# Build into a previously created directory containing the inputs in packages.json.
set -euo pipefail
cd "$(dirname "$0")"
out=$(realpath "$1")
case "$2" in
bridge)
    [[ $(uname -m) == aarch64 ]]
    gcc -O3 -mcpu=cortex-a35 -I/usr/include/libdrm -Wall -Wextra -Werror \
        -shared -fPIC -Wl,-Bsymbolic-functions -Wl,-z,defs -o "$out/mg07.so" adapters/bridge.c \
        -Wl,--no-as-needed -lMali -ldrm -ldl -l:libX11.so.6
    exit 0 ;;
cross) ;;
*) echo "Usage: bash build-arm.sh ABSOLUTE_INPUT_DIR cross|bridge" >&2; exit 2 ;;
esac
python3 -IB - "$out" <<'PY'
import json, pathlib, hashlib, sys
spec=json.loads(pathlib.Path("packages.json").read_text())
for name in ("box64.tar.gz","gl4es-pinned.tar.gz"):
    with (pathlib.Path(sys.argv[1])/name).open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest()!=spec[name]["sha256"]:
            raise RuntimeError("Source mismatch: "+name)
PY
work=$(mktemp -d)
echo "Build directory: $work"
cd "$work"
mkdir -p box gl dev/usr/include dev/usr/lib
tar -xzf "$out/box64.tar.gz" --strip-components=1 -C box
tar -xzf "$out/gl4es-pinned.tar.gz" --strip-components=1 -C gl
tar -xzf "$out/headers.tgz" -C dev/usr/include
cp "$out/libX11.so.6" dev/usr/lib/libX11.so
configure() {
    cmake -DCMAKE_C_COMPILER=aarch64-linux-gnu-gcc -DCMAKE_CXX_COMPILER=aarch64-linux-gnu-gcc \
        -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 "$@"
}
configure -S box -B boxbuild -DRK3326=ON -DCMAKE_BUILD_TYPE=RelWithDebInfo -DNOGIT=1
cmake --build boxbuild --target box64 --parallel
aarch64-linux-gnu-strip boxbuild/box64 -o "$out/box64"
configure -S gl -B glbuild -DCMAKE_BUILD_TYPE=Release -DNOX11=OFF -DGBM=OFF \
    -DCMAKE_C_FLAGS="-I$work/dev/usr/include -mcpu=cortex-a35 -ffile-prefix-map=$work/gl=GL4ES" \
    -DCMAKE_SKIP_RPATH=ON -DCMAKE_SHARED_LINKER_FLAGS="-L$work/dev/usr/lib"
cmake --build glbuild --target GL --parallel
target=$(find glbuild gl/lib -name libGL.so.1 -type f -print -quit)
aarch64-linux-gnu-strip "$target" -o "$out/libGL.so.1"
sha256sum "$out/box64" "$out/libGL.so.1"
