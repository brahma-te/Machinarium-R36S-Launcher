"""Small on-device progress screen. All setup work runs in the other end of the pipe."""
import ctypes as C
import os
import sys
import textwrap
import time

P, I, B = C.c_void_p, C.c_int, C.c_char_p
Rect = I * 4
INK = (236, 240, 224)
TEAL = (117, 214, 193)
GOLD = (249, 183, 94)
GRAY = (157, 176, 180)
STEPS = {
    "Checking your GOG": (3, "Checking game files"),
    "Game verified": (10, "All 36 game files verified"),
    "Checking the offline": (12, "Verifying the offline package"),
    "Installing Box64": (20, "Unpacking libraries"),
    "Copying 36": (78, "Copying game files"),
    "Runtime verified": (89, "Runtime ready"),
    "Creating a separate": (93, "Creating your save profile"),
    "Wine profile created": (98, "Save profile ready"),
    "Initializing": (94, "Setting up Wine"),
    "Machinarium is ready": (100, "Starting Machinarium"),
}


def bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn


class Screen:
    def __init__(self):
        os.environ["SDL_VIDEODRIVER"] = "kmsdrm"
        s = C.CDLL("libSDL2-2.0.so.0")
        t = C.CDLL("libSDL2_ttf-2.0.so.0")
        self.close = bind(s, "SDL_Quit", None)
        self.error = bind(s, "SDL_GetError", B)
        if bind(s, "SDL_Init", I, C.c_uint)(32) or bind(t, "TTF_Init", I)():
            raise RuntimeError(self.error())
        self.window = bind(s, "SDL_CreateWindow", P, B, I, I, I, I, I)(
            b"Machinarium", 0, 0, 640, 480, 0x1005)
        self.r = bind(s, "SDL_CreateRenderer", P, P, I, I)(self.window, -1, 0) if self.window else None
        if not self.r:
            raise RuntimeError(self.error())
        bind(s, "SDL_RenderSetLogicalSize", I, P, I, I)(self.r, 640, 480)
        bind(s, "SDL_ShowCursor", I, I)(0)
        self.color = bind(s, "SDL_SetRenderDrawColor", I, P, I, I, I, I)
        self.clear = bind(s, "SDL_RenderClear", I, P)
        self.fill = bind(s, "SDL_RenderFillRect", I, P, P)
        self.present = bind(s, "SDL_RenderPresent", None, P)
        self.texture = bind(s, "SDL_CreateTextureFromSurface", P, P, P)
        self.free = bind(s, "SDL_FreeSurface", None, P)
        self.destroy = bind(s, "SDL_DestroyTexture", None, P)
        self.measure = bind(s, "SDL_QueryTexture", I, P, P, P, P, P)
        self.copy = bind(s, "SDL_RenderCopy", I, P, P, P, P)
        self.render = bind(t, "TTF_RenderUTF8_Blended", P, P, B, C.c_uint32)
        font = bind(t, "TTF_OpenFont", P, B, I)
        path = b"/opt/system/Tools/PortMaster/resources/DejaVuSans.ttf"
        self.fonts = {size: font(path, size) for size in (17, 19, 23, 38)}
        if not all(self.fonts.values()):
            raise RuntimeError("PortMaster font unavailable")

    def rect(self, x, y, w, h, color):
        self.color(self.r, *color, 255)
        self.fill(self.r, Rect(x, y, w, h))

    def text(self, text, y, size, color, right=False):
        rgba = int.from_bytes(bytes((*color, 255)), "little")
        surface = self.render(self.fonts[size], text.encode("utf8"), rgba)
        if not surface:
            raise RuntimeError(self.error())
        tex = self.texture(self.r, surface)
        self.free(surface)
        if not tex:
            raise RuntimeError(self.error())
        w, h = I(), I()
        self.measure(tex, None, None, C.byref(w), C.byref(h))
        width = min(536, w.value)
        self.copy(self.r, tex, None, Rect(588-width if right else 52, y, width, h.value))
        self.destroy(tex)

    def draw(self, line):
        failure = line.startswith("ERROR:")
        self.color(self.r, 19, 29, 36, 255)
        self.clear(self.r)
        self.rect(52, 55, 34, 4, GOLD)
        self.text("R36S   /   GOG", 76, 17, GRAY)
        self.text("0.7", 76, 17, GRAY, True)
        self.text("Machinarium", 109, 38, INK)
        if failure:
            self.text("Setup could not finish", 198, 23, GOLD)
            for idx, row in enumerate(textwrap.wrap(line[6:].strip(), 48)[:5]):
                self.text(row, 241+idx*25, 19, INK)
            self.text("Fix the issue, then launch the port again.", 393, 17, GRAY)
        else:
            pct, title = next((v for key, v in STEPS.items() if line.startswith(key)),
                              (1, "Preparing setup"))
            if line.startswith("Libraries:"):
                pct = 20 + int(line.split()[1].rstrip("%")) * 55 // 100
                title = "Unpacking libraries"
            if line.startswith("Initializing Wine... "):
                title = "Setting up Wine     " + line.split()[-1]
            self.text(title, 234, 23, INK)
            self.text(str(pct)+"%", 234, 23, TEAL, True)
            self.rect(52, 283, 536, 9, (48, 68, 75))
            self.rect(52, 283, 536*pct//100, 9, TEAL)
            self.text("First-time setup. Keep your console powered on.", 393, 17, GRAY)
        self.present(self.r)


def show():
    screen = None
    try:
        screen = Screen()
    except Exception as exc:
        print("Setup UI:", exc, file=sys.stderr)
    try:
        for raw in sys.stdin:
            line = raw.strip()
            if screen:
                try:
                    screen.draw(line)
                except Exception as exc:
                    print("Setup UI:", exc, file=sys.stderr)
            elif os.access("/dev/tty1", os.W_OK):
                with open("/dev/tty1", "w") as tty:
                    print(line, file=tty)
            if line.startswith("ERROR:"):
                time.sleep(9)
            if line.startswith("Machinarium is ready"):
                time.sleep(1)
    finally:
        if screen:
            screen.close()


show()
