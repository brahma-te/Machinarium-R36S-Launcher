"""R36S joystick to XTEST. No /dev/uinput permissions or root process needed."""
import json
import os
from pathlib import Path
import select
import struct
import sys
import time

HERE = Path(__file__).resolve().parent
EVENT = struct.Struct("=IhBB")


def cycle_limit(path):
    """Save the next frame limit atomically. 0 means uncapped."""
    try:
        current = path.read_text(encoding="ascii").strip()
    except (FileNotFoundError, UnicodeError):
        current = "60"
    value = {"30": "60", "60": "0", "0": "30"}.get(current, "60")
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as handle:
        handle.write(value + "\n")
    try:
        os.replace(handle.name, path)
    finally:
        Path(handle.name).unlink(missing_ok=True)
    return int(value)


class Mapper:
    def __init__(self, pointer, cfg, limit_file=None):
        self.limit_file = limit_file
        self.p = pointer
        self.cfg = cfg
        self.axes = [0] * 4
        self.active = set()
        self.hold = None
        self.combo = False
        self.pos = list(pointer.position()[:2])
        self.last = None
        self.hint = None

    def event(self, kind, number, value, now):
        if kind & 127 == 2 and number < 4:
            self.axes[number] = value
            return
        if kind != 1:
            return
        action = self.cfg["buttons"].get(str(number))
        if not action:
            return
        if value:
            self.hint = None
        prior = {self.cfg["buttons"][str(i)] for i in self.active}
        if value:
            self.active.add(number)
        else:
            self.active.discard(number)
        down = {self.cfg["buttons"][str(i)] for i in self.active}
        if (self.limit_file is not None and action == "inventory" and value
                and "select" in prior and "inventory" not in prior and "start" not in prior):
            try:
                print("Frame limit", cycle_limit(self.limit_file), flush=True)
            except OSError as exc:
                print("Frame limit unchanged", exc, flush=True)
            return
        if {"start", "select"} <= down:
            if not self.combo:
                self.hold = now
            self.combo = True
        else:
            self.hold = None
        if not value and action == "start" and not self.combo:
            self.p.key("Escape", True)
            time.sleep(.14)
            self.p.key("Escape", False)
        if not ({"start", "select"} & down):
            self.combo = False
        if (action in prior) == (action in down):
            return
        if action in ("left", "right"):
            self.p.button(1 if action == "left" else 3, bool(value))
        elif action == "Escape":
            self.p.key(action, bool(value))
        elif action in ("inventory", "hint") and value:
            # First reveal the toolbar. The lamp isn't active while it is hidden.
            self.pos[:] = [317, 42]
            self.p.move(*self.pos)
            if action == "hint":
                self.hint = ("aim", now + .75)

    def sync_pointer(self, xy):
        # The game recenters the pointer when loading a scene. Keep subpixel
        # stick movement when the rounded coordinates are unchanged.
        if xy is not None and tuple(map(round, self.pos)) != xy:
            self.pos[:] = xy
            self.hint = None

    def tick(self, now):
        if self.hold is not None and now - self.hold >= self.cfg["quit_hold"]:
            return False
        dt = min(.045, max(0, now - self.last)) if self.last is not None else 0
        self.last = now
        held = {self.cfg["buttons"][str(i)] for i in self.active}
        dead = self.cfg["deadzone"]

        def axis(i):
            a = self.axes[i]
            v = max(0, abs(a) - dead) / (32767 - dead)
            return v if a >= 0 else -v

        moved = False
        for j, (neg, pos) in enumerate((("west", "east"), ("up", "down"))):
            velocity = (axis(j) * self.cfg["left_speed"] + axis(j + 2) * self.cfg["right_speed"]
                        + ((pos in held) - (neg in held)) * self.cfg["dpad_speed"])
            if velocity:
                self.pos[j] = max(0, min((639, 479)[j], self.pos[j] + velocity * dt))
                moved = True
        if moved:
            self.hint = None
            self.p.move(*map(round, self.pos))
        if self.hint and now >= self.hint[1]:
            if self.hint[0] == "aim":
                self.pos[:] = [563, 58]
                self.p.move(*self.pos)
                self.hint = ("click", now + .55)
            else:
                self.hint = None
                self.p.button(1, True)
                time.sleep(.28)
                self.p.button(1, False)
        return True


def main():
    from pointer import Pointer
    if os.geteuid() == 0:
        raise RuntimeError("Controller must run as ark")
    device = next(Path("/dev/input") / p.name for p in Path("/sys/class/input").glob("js*")
                  if (p / "device/name").read_text().strip() == "GO-Super Gamepad")
    config = json.loads((HERE / "controls.json").read_text())
    limit_file = os.environ.get("MG_LIMIT_FILE")
    overlay = config.get("cursor_ring", False) and not limit_file
    with device.open("rb", buffering=0) as joy:
        mapper = Mapper(Pointer(), config, Path(limit_file) if limit_file else None)
        print("Ready", device, flush=True)
        while mapper.tick(time.monotonic()):
            mapper.sync_pointer(mapper.p.refresh(time.monotonic(), overlay))
            if select.select([joy], [], [], .016)[0]:
                data = joy.read(EVENT.size * 32)
                if not data:
                    raise RuntimeError("Gamepad disconnected")
                for _, value, kind, axis in EVENT.iter_unpack(data):
                    mapper.event(kind, axis, value, time.monotonic())
        print("Select + Start", flush=True)
        mapper.p.key("Alt_L", True)
        mapper.p.key("F4", True)
        time.sleep(.15)
        mapper.p.key("F4", False)
        mapper.p.key("Alt_L", False)
        return 42


if __name__ == "__main__":
    sys.exit(main())
