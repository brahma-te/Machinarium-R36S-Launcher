#!/bin/bash
# Machinarium - R36S 0.7. Binary archive after the final exit.
# Use --check to verify game + bundle, --sources to export public sources.
set -eo pipefail
self=$(readlink -f -- "$0")
cd -- "$(dirname -- "$self")"
mode=$1
setup_game() {
    python3 -IBu - "$self" "$mode" <<'MACHINARIUM_PYTHON'
@BOOTSTRAP@
MACHINARIUM_PYTHON
}
if [[ $mode == --check || $mode == --sources ]]; then
    setup_game
    exit 0
fi
[[ $(id -un) == ark && $EUID -ne 0 && $HOME == /home/ark ]] || exit 1
profile="$HOME/.local/share/machinarium-r36s-07"
[[ ! -L $profile ]] || exit 1
mkdir -m 700 -p "$profile"
exec 9>"$profile/lock"
flock -n 9 || exit 1
exec 2>"$profile/launch.log"
echo "Machinarium 0.7 $(date -Iseconds) $(uname -mr)" >&2

progress() {
    python3 -IBu /dev/fd/3 3<<'MACHINARIUM_PROGRESS'
@PROGRESS@
MACHINARIUM_PROGRESS
}

private_display() (
    cd /roms/ports/machinarium_07 || exit 1
    # Only namespace creation, tmpfs and dropping privileges run as root.
    # The shell commands below are literal. No extracted script runs as root.
    sudo -n /usr/bin/unshare --net --mount --pid --fork --mount-proc --propagation private \
      /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/bin HOME=/root LANG=C.UTF-8 /bin/bash -ec '
        [[ $$ == 1 && $EUID == 0 && $(pwd -P) == /roms/ports/machinarium_07 ]]
        mount -t tmpfs -o mode=1777,size=96m,nosuid,nodev tmpfs /tmp
        mkdir /tmp/.X11-unix
        chmod 1777 /tmp/.X11-unix
        ln -s /roms/ports/machinarium_07/native/xserver/usr/bin /tmp/xkb
        exec /usr/bin/setpriv --reuid=ark --regid=ark --init-groups --no-new-privs \
          /usr/bin/env -i HOME=/home/ark USER=ark LOGNAME=ark PATH=/usr/local/bin:/usr/bin:/bin \
          LANG=C.UTF-8 DISPLAY=:0 /bin/bash ./display.txt "$1"
      ' r36s "$1"
)
prepare() {
    setup_game || return 1
    if [[ ! -f "$profile/wine/.machinarium-07" ]]; then
        echo 'Creating a separate Wine profile...'
        local started=$SECONDS init_pid elapsed
        private_display init >&2 &
        init_pid=$!
        while kill -0 "$init_pid" 2>/dev/null; do
            elapsed=$((SECONDS-started))
            printf 'Initializing Wine... %d:%02d\n' "$((elapsed/60))" "$((elapsed%60))"
            sleep 3
        done
        if ! wait "$init_pid"; then
            echo 'ERROR: Wine setup failed. Check the free space and prefix.log, then retry.'
            return 1
        fi
        echo 'Wine profile created.'
    fi
    echo 'Machinarium is ready.'
}
if [[ $mode == --prepare ]]; then
    prepare | tee -a "$profile/setup.log"
    exit 0
fi
if [[ ! -e machinarium_07/.installed || ! -e "$profile/wine/.machinarium-07" ]]; then
    prepare | tee "$profile/setup.log" | progress
else
    if ! prepare >"$profile/check.log"; then
        progress <"$profile/check.log"
        exit 1
    fi
fi
if ! private_display play >&2; then
    echo 'ERROR: Game launch failed. Check game.log and launch.log in your profile.' | progress
    exit 1
fi
exit 0
# MACHINARIUM_BINARY_PAYLOAD
