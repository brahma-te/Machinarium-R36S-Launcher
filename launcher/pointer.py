"""Send pointer and key events to this port's Xwayland display as the game user."""
import ctypes as C


def ring(inner, outer):
    """One-pixel scanlines of a hollow cursor, in a 25 by 25 square."""
    result = []
    for y in range(-12, 13):
        start = None
        for x in range(-12, 14):
            if inner**2 <= x*x + y*y <= outer**2:
                if start is None:
                    start = x
            elif start is not None:
                result.append((12 + start, 12 + y, x - start, 1))
                start = None
    return result


class Pointer:
    def __init__(self):
        x = self.x = C.CDLL("libX11.so.6")
        self.test = C.CDLL("libXtst.so.6")
        x.XOpenDisplay.restype = C.c_void_p
        self.display = C.c_void_p(x.XOpenDisplay(None))
        if not self.display:
            raise RuntimeError("X display not available")
        x.XDefaultRootWindow.restype = C.c_ulong
        self.root = C.c_ulong(x.XDefaultRootWindow(self.display))
        x.XStringToKeysym.restype = C.c_ulong
        self.marker = None
        self.next_check = 0
        self.last_xy = None
        x.XCreateSimpleWindow.restype = C.c_ulong

    def desktop(self, window, depth=0):
        """Find the Wine desktop inside the Xwayland frame without shell tools."""
        x, d = self.x, self.display
        root, parent = C.c_ulong(), C.c_ulong()
        children, count = C.POINTER(C.c_ulong)(), C.c_uint()
        if not x.XQueryTree(d, window, C.byref(root), C.byref(parent),
                            C.byref(children), C.byref(count)):
            return None
        try:
            for i in range(count.value):
                child = C.c_ulong(children[i])
                title = C.c_char_p()
                if x.XFetchName(d, child, C.byref(title)) and title:
                    name = title.value
                    x.XFree(title)
                    if name == b"Machinarium - Wine Desktop":
                        return child
                if depth < 1:
                    result = self.desktop(child, depth + 1)
                    if result:
                        return result
        finally:
            if children:
                x.XFree(children)
        return None

    def layer(self, parent, color, inner, outer):
        x, d = self.x, self.display
        w = C.c_ulong(x.XCreateSimpleWindow(d, parent, 0, 0, 25, 25, 0, 0, color))
        rects = ring(inner, outer)
        data = ((C.c_short * 4) * len(rects))(*rects)
        # ShapeBounding limits paint. Empty ShapeInput lets clicks reach Wine.
        self.shape.XShapeCombineRectangles(d, w, 0, 0, 0, data, len(rects), 0, 0)
        self.shape.XShapeCombineRectangles(d, w, 2, 0, 0, None, 0, 0, 0)
        return w

    def refresh(self, now, visible):
        if now < self.next_check:
            return
        self.next_check = now + (0.3 if self.marker or not visible else 1.5)
        if not visible:
            return self.position()[:2]
        if not self.marker:
            desktop = self.desktop(self.root)
            if not desktop:
                return
            self.shape = C.CDLL("libXext.so.6")
            self.marker = self.layer(desktop, 0x111111, 7, 12)
            inner = self.layer(self.marker, 0xffe457, 8, 11)
            self.x.XMapWindow(self.display, inner)
            print("Cursor ready", flush=True)
        xy = self.position()[:2]
        self.place(*xy)
        self.x.XMapRaised(self.display, self.marker)
        self.x.XFlush(self.display)
        return xy

    def place(self, x, y):
        if self.marker and (x, y) != self.last_xy:
            self.last_xy = (x, y)
            self.x.XMoveWindow(self.display, self.marker, x - 12, y - 12)

    def position(self):
        root, child = C.c_ulong(), C.c_ulong()
        x, y, wx, wy, mask = (C.c_int() for _ in range(5))
        self.x.XQueryPointer(self.display, self.root, C.byref(root), C.byref(child),
                             C.byref(x), C.byref(y), C.byref(wx), C.byref(wy), C.byref(mask))
        return x.value, y.value, mask.value

    def move(self, x, y):
        self.test.XTestFakeMotionEvent(self.display, 0, int(x), int(y), 0)
        self.place(int(x), int(y))
        self.x.XFlush(self.display)

    def button(self, number, down):
        self.test.XTestFakeButtonEvent(self.display, number, int(down), 0)
        self.x.XFlush(self.display)

    def key(self, name, down):
        sym = self.x.XStringToKeysym(name.encode("ascii"))
        code = self.x.XKeysymToKeycode(self.display, C.c_ulong(sym))
        if not code:
            raise ValueError(name)
        self.test.XTestFakeKeyEvent(self.display, code, int(down), 0)
        self.x.XFlush(self.display)
