"""Native Windows notification-area icon for the host agent."""

import ctypes as ct
from ctypes import wintypes as wt
import time


WM_NULL = 0x0000
WM_CLOSE = 0x0010
WM_TIMER = 0x0113
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_TRAY = 0x8001
WM_TOOLTIP = 0x8002
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4
MF_STRING, MF_SEPARATOR = 0, 0x800
TPM_RIGHTBUTTON, TPM_NONOTIFY, TPM_RETURNCMD = 0x02, 0x80, 0x100
HWND_MESSAGE = wt.HWND(-3)
IDI_APPLICATION = 32512
IMAGE_ICON, LR_LOADFROMFILE = 1, 0x10
TITLE = "iPad mini 2 控制台"

LRESULT = ct.c_ssize_t
UINT_PTR = ct.c_size_t
WNDPROC = getattr(ct, "WINFUNCTYPE", ct.CFUNCTYPE)(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WindowClass(ct.Structure):
    _fields_ = [
        ("cbSize", wt.UINT), ("style", wt.UINT), ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ct.c_int), ("cbWndExtra", ct.c_int), ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON), ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR), ("hIconSm", wt.HICON),
    ]


class NotifyIconData(ct.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT),
        ("uFlags", wt.UINT), ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON),
        ("szTip", wt.WCHAR * 128), ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD),
        ("szInfo", wt.WCHAR * 256), ("uTimeoutOrVersion", wt.UINT),
        ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
        ("guidItem", ct.c_byte * 16), ("hBalloonIcon", wt.HICON),
    ]


def bind(dll, name, result, *args):
    function = getattr(dll, name)
    function.restype = result
    function.argtypes = args
    return function


def draw_icon(path):
    from PIL import Image, ImageDraw

    # Draw at double size so the rounded edges stay sharp at tray sizes.
    image = Image.new("RGBA", (128, 128))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((5, 5, 122, 122), radius=28, fill="#101d34", outline="#325271", width=5)
    draw.rounded_rectangle((31, 20, 96, 107), radius=12, fill="#0a1425", outline="#66e3ff", width=6)
    draw.rounded_rectangle((42, 34, 85, 85), radius=5, fill="#193952")
    draw.line([(48, 65), (55, 65), (61, 51), (68, 72), (74, 61), (79, 61)], fill="#66e3ff", width=5)
    draw.ellipse((60, 91, 67, 98), fill="#66e3ff")
    image.resize((64, 64), Image.Resampling.LANCZOS).save(path, sizes=[(16, 16), (24, 24), (32, 32), (64, 64)])


class WindowsTray:
    def __init__(self, icon_path, *, on_open, on_push, on_open_logs, on_exit, on_telemetry=None):
        self.icon_path = icon_path
        self.on_open = on_open
        self.on_exit = on_exit
        items = [
            (1, "打开控制台", on_open),
            (2, "立即推送 AI 额度", on_push),
        ]
        if on_telemetry is not None:
            items.append((5, "立即抓取遥测", on_telemetry))
        items.extend([
            (3, "打开日志目录", on_open_logs),
            (4, "退出后台程序", on_exit),
        ])
        self.menu_items = tuple(items)
        self.tooltip = TITLE
        self.hwnd = None
        self.menu_owner = None
        self.icon_data = None
        self.last_click = None

    def set_tooltip(self, text):
        # szTip takes 127 UTF-16 code units plus a terminator.
        self.tooltip = text.split("\0", 1)[0].encode("utf-16-le")[:254].decode("utf-16-le", errors="ignore")
        hwnd = self.hwnd
        if hwnd:
            self.post_message(hwnd, WM_TOOLTIP, 0, 0)

    def open_menu(self):
        menu = self.create_menu()
        if not menu:
            return
        point = wt.POINT()
        try:
            for command, label, _ in self.menu_items:
                if command == 4:
                    self.append_menu(menu, MF_SEPARATOR, 0, None)
                self.append_menu(menu, MF_STRING, command, label)
            if not self.get_cursor(ct.byref(point)):
                return
            # The menu uses a top-level owner so Windows can dismiss it on outside clicks.
            self.foreground(self.menu_owner)
            command = self.track_menu(menu, TPM_RIGHTBUTTON | TPM_NONOTIFY | TPM_RETURNCMD,
                                      point.x, point.y, 0, self.menu_owner, None)
            self.post_message(self.menu_owner, WM_NULL, 0, 0)
            for item, _, callback in self.menu_items:
                if command == item:
                    callback()
                    break
        finally:
            self.destroy_menu(menu)

    def window_proc(self, hwnd, message, wparam, lparam):
        try:
            if message == WM_TRAY:
                if lparam in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    now = time.monotonic()
                    if self.last_click is None or now - self.last_click >= self.double_click_seconds:
                        self.on_open()
                    self.last_click = now
                elif lparam == WM_RBUTTONUP:
                    self.open_menu()
                return 0
            if message == WM_TOOLTIP and self.icon_data is not None:
                self.icon_data.szTip = self.tooltip
                self.icon_data.uFlags = NIF_TIP
                self.notify(NIM_MODIFY, ct.byref(self.icon_data))
                return 0
            if message == WM_CLOSE:
                self.on_exit()
                return 0
            if message == WM_TIMER and self.stop.is_set():
                self.end_menu()
                self.post_quit(0)
                return 0
        except OSError:
            # A failed shell action should leave the tray message loop running.
            return 0
        return self.default_proc(hwnd, message, wparam, lparam)

    def run(self, stop):
        self.stop = stop
        user = ct.WinDLL("user32", use_last_error=True)
        shell = ct.WinDLL("shell32", use_last_error=True)
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        get_module = bind(kernel, "GetModuleHandleW", wt.HMODULE, wt.LPCWSTR)
        register = bind(user, "RegisterClassExW", wt.ATOM, ct.POINTER(WindowClass))
        unregister = bind(user, "UnregisterClassW", wt.BOOL, wt.LPCWSTR, wt.HINSTANCE)
        create_window = bind(user, "CreateWindowExW", wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                             ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID)
        destroy_window = bind(user, "DestroyWindow", wt.BOOL, wt.HWND)
        self.default_proc = bind(user, "DefWindowProcW", LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
        self.post_message = bind(user, "PostMessageW", wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
        self.post_quit = bind(user, "PostQuitMessage", None, ct.c_int)
        get_message = bind(user, "GetMessageW", wt.BOOL, ct.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
        translate = bind(user, "TranslateMessage", wt.BOOL, ct.POINTER(wt.MSG))
        dispatch = bind(user, "DispatchMessageW", LRESULT, ct.POINTER(wt.MSG))
        set_timer = bind(user, "SetTimer", UINT_PTR, wt.HWND, UINT_PTR, wt.UINT, wt.LPVOID)
        kill_timer = bind(user, "KillTimer", wt.BOOL, wt.HWND, UINT_PTR)
        get_double_click = bind(user, "GetDoubleClickTime", wt.UINT)
        self.double_click_seconds = get_double_click() / 1000
        self.create_menu = bind(user, "CreatePopupMenu", wt.HMENU)
        self.append_menu = bind(user, "AppendMenuW", wt.BOOL, wt.HMENU, wt.UINT, UINT_PTR, wt.LPCWSTR)
        self.track_menu = bind(user, "TrackPopupMenu", wt.UINT, wt.HMENU, wt.UINT,
                               ct.c_int, ct.c_int, ct.c_int, wt.HWND, ct.POINTER(wt.RECT))
        self.destroy_menu = bind(user, "DestroyMenu", wt.BOOL, wt.HMENU)
        self.end_menu = bind(user, "EndMenu", wt.BOOL)
        self.get_cursor = bind(user, "GetCursorPos", wt.BOOL, ct.POINTER(wt.POINT))
        self.foreground = bind(user, "SetForegroundWindow", wt.BOOL, wt.HWND)
        load_image = bind(user, "LoadImageW", wt.HANDLE, wt.HINSTANCE, wt.LPCWSTR, wt.UINT,
                          ct.c_int, ct.c_int, wt.UINT)
        load_icon = bind(user, "LoadIconW", wt.HICON, wt.HINSTANCE, ct.c_void_p)
        destroy_icon = bind(user, "DestroyIcon", wt.BOOL, wt.HICON)
        get_metric = bind(user, "GetSystemMetrics", ct.c_int, ct.c_int)
        self.notify = bind(shell, "Shell_NotifyIconW", wt.BOOL, wt.DWORD, ct.POINTER(NotifyIconData))

        instance = get_module(None)
        window_class = WindowClass(cbSize=ct.sizeof(WindowClass), hInstance=instance,
                                   lpfnWndProc=WNDPROC(self.window_proc), lpszClassName="iPadMini2HostTray")
        if not register(ct.byref(window_class)):
            raise ct.WinError(ct.get_last_error())
        own_icon = None
        timer = 0
        added = False
        try:
            hwnd = create_window(0, window_class.lpszClassName, TITLE, 0, 0, 0, 0, 0,
                                 HWND_MESSAGE, None, instance, None)
            if not hwnd:
                raise ct.WinError(ct.get_last_error())
            self.hwnd = hwnd
            self.menu_owner = create_window(0x80, "Static", TITLE, 0x80000000, 0, 0, 0, 0,
                                            None, None, instance, None)
            if not self.menu_owner:
                raise ct.WinError(ct.get_last_error())
            try:
                draw_icon(self.icon_path)
                own_icon = load_image(None, str(self.icon_path), IMAGE_ICON, get_metric(49), get_metric(50),
                                      LR_LOADFROMFILE)
            except Exception:
                # Pillow and the custom icon are optional.
                pass
            self.icon_data = NotifyIconData(cbSize=ct.sizeof(NotifyIconData), hWnd=hwnd, uID=1,
                                            uFlags=NIF_MESSAGE | NIF_ICON | NIF_TIP, uCallbackMessage=WM_TRAY,
                                            hIcon=own_icon or load_icon(None, IDI_APPLICATION), szTip=self.tooltip)
            added = self.notify(NIM_ADD, ct.byref(self.icon_data))
            if not added:
                raise OSError("Shell_NotifyIconW could not add the tray icon")
            timer = set_timer(hwnd, 1, 200, None)
            if not timer:
                raise ct.WinError(ct.get_last_error())

            message = wt.MSG()
            while not stop.is_set():
                result = get_message(ct.byref(message), None, 0, 0)
                if result == -1:
                    raise ct.WinError(ct.get_last_error())
                if result == 0:
                    break
                translate(ct.byref(message))
                dispatch(ct.byref(message))
        finally:
            if added:
                self.notify(NIM_DELETE, ct.byref(self.icon_data))
            if own_icon:
                destroy_icon(own_icon)
            if self.menu_owner:
                destroy_window(self.menu_owner)
            hwnd, self.hwnd = self.hwnd, None
            if hwnd:
                if timer:
                    kill_timer(hwnd, timer)
                destroy_window(hwnd)
            unregister(window_class.lpszClassName, instance)
