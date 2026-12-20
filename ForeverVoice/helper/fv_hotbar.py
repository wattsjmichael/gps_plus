"""Opt-in hotbar signal: read only the small, visible addon marker in foreground WoW.

No game memory, file writes, image storage, network, or input injection here.
"""
import ctypes
from ctypes import wintypes
import logging
import os

# RGB primaries form a distinctive header; yellow/magenta encode the
# session byte and press pulse bit. Cyan terminates the sequence.
PALETTE = {'R': (255, 0, 0), 'G': (0, 255, 0), 'B': (0, 0, 255),
           '0': (255, 255, 0), '1': (255, 0, 255), 'W': (255, 255, 255), 'C': (0, 255, 255)}
COLORS = {tuple(c > 127 for c in rgb): symbol for symbol, rgb in PALETTE.items()}
CAPTURE_SIZE = (256, 64)


def classify(rgb):
    values = rgb[:3]
    if any(85 < c < 170 for c in values):
        return '?'
    return COLORS.get(tuple(c >= 170 for c in values), '?')


def decode_marker(image):
    """Decode a header, eight session bits, one press bit, and footer.
    Require two adjacent rows, valid width, and full color-run signature.
    Accept integer and fractional UI scaling without relying on a pixel offset.
    """
    image = image.convert('RGB')
    pixels = image.load()
    previous = None
    for y in range(image.height):
        runs = []
        for x in range(image.width):
            c = classify(pixels[x, y])
            if runs and runs[-1][0] == c:
                runs[-1][1] += 1
            else:
                runs.append([c, 1])
        # White separators keep equal neighboring bits distinct even at fractional scaling.
        found = None
        for start in range(len(runs) - 20):
            cells = runs[start:start + 21]
            if [r[0] for r in cells[:3]] != ['R', 'G', 'B'] or cells[-1][0] != 'C':
                continue
            widths = [r[1] for r in cells]
            if min(widths) < 2 or max(widths) > 24 or max(widths) - min(widths) > 2:
                continue
            bits = ''.join(cells[i][0] for i in range(3, 20, 2))
            if any(c not in '01' for c in bits) or any(cells[i][0] != 'W' for i in range(4, 19, 2)):
                continue
            found = (int(bits[:8], 2), int(bits[8]))
            break
        if found is not None and found == previous:
            return found
        previous = found
    return None


class HotbarEdges:
    """Ignore first frame, new sessions, focus loss, and repeated frames."""
    def __init__(self):
        self.previous = None

    def observe(self, observation):
        prior, self.previous = self.previous, observation
        if observation is None or prior is None:
            return False
        window, session, bit = observation
        old_window, old_session, old_bit = prior
        return window == old_window and session == old_session and old_bit == 0 and bit == 1


def read_wow_marker():
    """Return (window handle, session code, press bit) or None.

    Only capture when the foreground executable is WoW; sample a small bounding
    box from its client area. Pillow returns the crop in memory, never to disk.
    """
    if os.name != 'nt':
        return None
    import psutil
    from PIL import ImageGrab
    from fv_install import WOW_EXES

    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    user.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        if psutil.Process(pid.value).name().lower() not in {name.lower() for name in WOW_EXES}:
            return None
    except (psutil.Error, OSError):
        return None
    rect = wintypes.RECT()
    origin = wintypes.POINT(0, 0)
    if not user.GetClientRect(hwnd, ctypes.byref(rect)) or not user.ClientToScreen(hwnd, ctypes.byref(origin)):
        return None
    width, height = CAPTURE_SIZE
    if rect.right < width or rect.bottom < height:
        return None
    if user.GetForegroundWindow() != hwnd:
        return None
    with ImageGrab.grab(bbox=(origin.x, origin.y, origin.x + width, origin.y + height),
                        all_screens=True) as image:
        token = decode_marker(image)
    if token is None or user.GetForegroundWindow() != hwnd:
        return None
    return (hwnd, *token)


class HotbarWatcher:
    def __init__(self, app, read=read_wow_marker):
        self.app, self.read = app, read
        self.edges = HotbarEdges()

    def tick(self):
        if not self.app.hotbar_enabled:
            self.edges.observe(None)
            self.app.hotbar_status = 'Off (direct controller mode)'
            return
        try:
            sample = self.read()
        except Exception:
            self.edges.observe(None)
            if self.app.hotbar_status != 'Capture unavailable':
                logging.exception('Could not read hotbar marker')
            self.app.hotbar_status = 'Capture unavailable'
            return
        self.app.hotbar_status = 'Ready (WoW marker found)' if sample else 'Waiting for WoW marker'
        if self.edges.observe(sample) and self.app.hotbar_enabled:
            self.app.on_hotbar_press()

    def run(self):
        # Use physical desktop coordinates for borderless/windowed mixed-DPI monitors.
        if os.name == 'nt':
            try:
                ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
            except (AttributeError, OSError):
                pass
        while not self.app.stopping.is_set():
            self.tick()
            self.app.stopping.wait(0.10)
