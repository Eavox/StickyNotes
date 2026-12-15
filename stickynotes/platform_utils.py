"""OS-specific helpers. Everything degrades gracefully off Windows."""
import ctypes
import os
import sys
import tkinter.font as tkfont

IS_WINDOWS = os.name == "nt"

_FONT_CANDIDATES = ("Segoe UI", "Noto Sans", "DejaVu Sans", "Ubuntu", "Cantarell",
                    "Liberation Sans", "Helvetica")
_family = None


def ui_family(root=None):
    """Best available UI font family (resolved once a Tk root exists)."""
    global _family
    if _family is None:
        try:
            available = set(tkfont.families(root))
        except Exception:
            available = set()
        _family = next((f for f in _FONT_CANDIDATES if f in available), "TkDefaultFont")
    return _family


def ui_font(size, *styles):
    """Tk font tuple in the UI family."""
    return (ui_family(), size) + tuple(styles)


# ---------------------------------------------------------------- processes
def pid_alive(pid):
    """True if a process with this pid is currently running."""
    if not pid:
        return False
    if not IS_WINDOWS:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False
        return True
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_errno=True)
        kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_bool, ctypes.c_ulong]
        kernel32.OpenProcess.restype = ctypes.c_void_p
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong(0)
            kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle(handle)
    except Exception:
        return False


def popen_kwargs():
    """subprocess.Popen options that detach a child note process from its launcher."""
    if IS_WINDOWS:
        # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        return {"creationflags": 0x00000008 | 0x00000200, "close_fds": True}
    return {"start_new_session": True, "close_fds": True}


def child_executable():
    """Interpreter used to start a note process (pythonw.exe avoids a console on Windows)."""
    exe = sys.executable
    if IS_WINDOWS and not getattr(sys, "frozen", False):
        pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(pyw):
            return pyw
    return exe


# ------------------------------------------------------------------ windows
def set_process_aumid(app_id):
    """Give this process its own Windows taskbar identity (one button per note)."""
    if not IS_WINDOWS:
        return
    try:
        shell32 = ctypes.windll.shell32
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
        shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_int
        shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def _hwnd(window):
    user32 = ctypes.windll.user32
    user32.GetParent.argtypes = [ctypes.c_void_p]
    user32.GetParent.restype = ctypes.c_void_p
    return user32.GetParent(window.winfo_id()) or window.winfo_id()


def show_in_taskbar(window):
    """Frameless (override-redirect) windows are hidden from the taskbar by
    default on Windows; flip the extended style so the note gets a button."""
    if not IS_WINDOWS:
        return
    try:
        user32 = ctypes.windll.user32
        user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
        user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        hwnd = _hwnd(window)
        gwl_exstyle, ws_ex_appwindow, ws_ex_toolwindow = -20, 0x00040000, 0x00000080
        style = user32.GetWindowLongW(hwnd, gwl_exstyle)
        user32.SetWindowLongW(hwnd, gwl_exstyle, (style | ws_ex_appwindow) & ~ws_ex_toolwindow)
        swp_nosize, swp_nomove, swp_framechanged = 0x0001, 0x0002, 0x0020
        user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, swp_nomove | swp_nosize | swp_framechanged)
    except Exception:
        pass


def round_corners(window, width, height, radius):
    """Round the window corners with a GDI region. Returns True on success."""
    if not IS_WINDOWS or width < radius * 2 or height < radius * 2:
        return False
    try:
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        gdi32.CreateRoundRectRgn.restype = ctypes.c_void_p
        gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
        user32.SetWindowRgn.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool]
        user32.SetWindowRgn.restype = ctypes.c_int
        region = gdi32.CreateRoundRectRgn(0, 0, width + 1, height + 1, radius, radius)
        if region:
            user32.SetWindowRgn(_hwnd(window), region, True)
            return True
    except Exception:
        pass
    return False


def monitor_rects():
    """Work areas of the connected monitors [(x, y, w, h)]; [] when unknown."""
    if not IS_WINDOWS:
        return []
    try:
        user32 = ctypes.windll.user32

        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                        ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT),
                        ("rcWork", RECT), ("dwFlags", ctypes.c_ulong)]

        rects = []
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p,
                                           ctypes.POINTER(RECT), ctypes.c_void_p)

        def callback(hmon, _hdc, _rect, _param):
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(info)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                r = info.rcWork
                rects.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
            return True

        user32.EnumDisplayMonitors.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                               callback_type, ctypes.c_void_p]
        user32.EnumDisplayMonitors(None, None, callback_type(callback), None)
        return rects
    except Exception:
        return []
