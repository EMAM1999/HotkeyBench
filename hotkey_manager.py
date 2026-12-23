import os
import sys
import json
import time
import threading
import traceback
from tkinter import (
    Tk,
    Toplevel,
    Frame,
    Label,
    Button,
    Listbox,
    Scrollbar,
    Text,
    StringVar,
    BooleanVar,
    messagebox,
    END,
    X,
    Y,
    LEFT,
    RIGHT,
    BOTH,
    W,
)
from tkinter import ttk

import pyperclip
from pynput import keyboard
from pynput.keyboard import Controller as KeyboardController, Key
from pynput.keyboard import KeyCode

import ctypes

_user32 = ctypes.windll.user32

_VK_MODS = (0x11, 0x12, 0x10, 0x5B, 0x5C)  # Ctrl, Alt, Shift, LWin, RWin

VK_C = KeyCode(vk=0x43)
VK_V = KeyCode(vk=0x56)
VK_X = KeyCode(vk=0x58)
import ctypes

_user32 = ctypes.windll.user32

KEYEVENTF_KEYUP = 0x0002
VK_LCONTROL = 0xA2
VK_C = 0x43
VK_V = 0x56


def _send_key(vk, up=False):
    sc = _user32.MapVirtualKeyW(vk, 0)  # hardware scancode
    _user32.keybd_event(vk, sc, KEYEVENTF_KEYUP if up else 0, 0)


def _send_ctrl_combo(vk, hold=0.06):
    """Press Ctrl+vk as a single, tightly-ordered chord."""
    _send_key(VK_LCONTROL)
    time.sleep(0.02)
    _send_key(vk)
    time.sleep(hold)
    _send_key(vk, up=True)
    time.sleep(0.02)
    _send_key(VK_LCONTROL, up=True)


def release_modifiers():
    # release both generic + left/right for Ctrl/Alt/Shift/Win
    for vk in (0x11, 0xA2, 0xA3, 0x12, 0xA4, 0xA5, 0x10, 0xA0, 0xA1, 0x5B, 0x5C):
        _send_key(vk, up=True)


def wait_for_hotkey_release(timeout=1.5):
    """Block until Ctrl/Alt/Shift/Win are all physically up."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not any(_user32.GetAsyncKeyState(vk) & 0x8000 for vk in _VK_MODS):
            return True
        time.sleep(0.03)
    return False


# ---------- Paths ----------
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

MODIFIER_DIR = os.path.join(APP_DIR, ".text_modifier")
if os.path.isdir(MODIFIER_DIR) and MODIFIER_DIR not in sys.path:
    sys.path.insert(0, MODIFIER_DIR)

CONFIG_FILE = os.path.join(APP_DIR, "hotkey_config.json")
LOG_FILE = os.path.join(APP_DIR, "textmodifier.log")


# ---------- Logging (--windowed has no console) ----------
def log(msg: str):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


# ---------- Action modules ----------
from _key2key import auto_convert
from _translator import translate
from _calculator import calculate
from _qr_coder import generate_qr_code
from _winpower import hibernate

# ---------- Constants ----------
ACTIONS = {
    "key2key": "Convert English <-> Arabic (key-to-key)",
    "calculate": "Calculate math equation",
    "translate": "Translate (system language based)",
    "qr_code": "Generate QR code image from text",
    "help": "Show help",
    "hibernate": "Hibernate computer",
}

DEFAULT_CONFIG = {
    "active": False,
    "hotkeys": {
        "<ctrl>+<shift>+m": "key2key",
        "<ctrl>+<shift>+c": "calculate",
        "<ctrl>+<shift>+t": "translate",
        "<ctrl>+<shift>+q": "qr_code",
        "<ctrl>+<shift>+p": "help",
        "<ctrl>+<shift>+h": "hibernate",
    },
    "custom_actions": {},
}


# ---------- Clipboard helpers ----------
def set_clipboard_text(text):
    pyperclip.copy(str(text))


def set_clipboard_image(img):
    import io
    import win32clipboard

    # qrcode may return a wrapper (PilImage) — unwrap if needed
    if hasattr(img, "get_image"):
        img = img.get_image()

    output = io.BytesIO()
    img.convert("RGB").save(output, "BMP")
    data = output.getvalue()[14:]  # strip 14-byte BMP header
    output.close()

    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32clipboard.CF_DIB, data)
    finally:
        win32clipboard.CloseClipboard()


def _is_image(obj):
    """True for PIL images and qrcode PilImage wrappers."""
    if hasattr(obj, "get_image"):
        return True
    try:
        from PIL import Image

        return isinstance(obj, Image.Image)
    except Exception:
        return False


# ---------- Keyboard helpers ----------
_kb = KeyboardController()


# def release_modifiers():
#     """Release Ctrl/Alt/Shift/Win so synthesized keys don't combine with them."""
#     for k in (Key.ctrl, Key.alt, Key.shift, Key.cmd):
#         try:
#             _kb.release(k)
#         except Exception:
#             pass


def press_hotkey(*keys, delay=0.05):
    """Press a chord. 50 ms hold is enough for 99% of apps (AHK uses ~50 ms)."""
    for k in keys:
        _kb.press(k)
    time.sleep(delay)
    for k in reversed(keys):
        _kb.release(k)


def _grab_selection(timeout=2.0, retries=3):
    """Send Ctrl+C and wait for the clipboard sequence to advance.
    Retries if the copy didn't land."""
    for _ in range(retries):
        seq_before = _user32.GetClipboardSequenceNumber()
        _send_ctrl_combo(VK_C)
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(0.03)
            if _user32.GetClipboardSequenceNumber() != seq_before:
                try:
                    return pyperclip.paste()
                except Exception:
                    pass
    # fallback — return whatever is on the clipboard
    try:
        return pyperclip.paste()
    except Exception:
        return ""


# ---------- Custom action executor ----------
def execute_custom_action(code: str, text: str):
    """
    Wrap the user's snippet as:

        def _entry(text):
            <user code>

    and call it. Returns whatever the user code returns.
    """
    body = code.strip() or "pass"
    indented = "\n".join("    " + line for line in body.splitlines())
    wrapper = f"def _entry(text):\n{indented}\n"

    namespace = {"__name__": "__custom__"}
    try:
        exec(compile(wrapper, "<custom_action>", "exec"), namespace)
    except SyntaxError as e:
        raise RuntimeError(f"Syntax error in custom code: {e}") from e

    return namespace["_entry"](text)


def validate_custom_code(code: str):
    """Raise SyntaxError if the code won't compile inside the wrapper."""
    body = code.strip() or "pass"
    indented = "\n".join("    " + line for line in body.splitlines())
    compile(f"def _entry(text):\n{indented}\n", "<custom_action>", "exec")


# ---------- Main application ----------
from pynput.keyboard import Listener  # add this import


class HotkeyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("ClipForge — Hotkey Manager")
        self.root.geometry("680x520")
        self.root.minsize(620, 460)

        self.config = self.load_config()
        self.listener = None
        self.active = BooleanVar(value=False)

        self.build_ui()
        self.refresh_list()
        self.update_status()

        # Ask about activation after the window renders
        self.root.after(250, self.ask_activate)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---- config ----
    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data.get("hotkeys"), dict):
                    data["hotkeys"] = {}
                if not isinstance(data.get("custom_actions"), dict):
                    data["custom_actions"] = {}
                return data
            except Exception as e:
                log(f"Failed to load config: {e}")
        return {
            "active": False,
            "hotkeys": dict(DEFAULT_CONFIG["hotkeys"]),
            "custom_actions": {},
        }

    def save_config(self):
        self.config["active"] = self.active.get()
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            log(f"Failed to save config: {e}")

    # ---- UI ----
    def build_ui(self):
        top = Frame(self.root, pady=10)
        top.pack(fill=X, padx=12)

        Label(top, text="Status:", font=("Segoe UI", 11)).pack(side=LEFT)
        self.status_label = Label(
            top, text="Inactive", fg="#c0392b", font=("Segoe UI", 11, "bold")
        )
        self.status_label.pack(side=LEFT, padx=8)

        self.toggle_btn = Button(
            top, text="Activate", command=self.toggle_active, width=12
        )
        self.toggle_btn.pack(side=RIGHT)

        Label(
            self.root,
            text="Tip: Minimising keeps hotkeys working in the background.",
            fg="#7f8c8d",
            font=("Segoe UI", 9),
        ).pack(anchor=W, padx=14, pady=(0, 4))

        mid = Frame(self.root)
        mid.pack(fill=BOTH, expand=True, padx=12, pady=6)

        Label(mid, text="Hotkey Mappings:", font=("Segoe UI", 10, "bold")).pack(
            anchor=W, pady=(0, 4)
        )

        list_frame = Frame(mid)
        list_frame.pack(fill=BOTH, expand=True)

        self.listbox = Listbox(list_frame, font=("Consolas", 10), activestyle="none")
        self.listbox.pack(side=LEFT, fill=BOTH, expand=True)

        scroll = Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        scroll.pack(side=RIGHT, fill=Y)
        self.listbox.config(yscrollcommand=scroll.set)

        bot = Frame(self.root, pady=10)
        bot.pack(fill=X, padx=12)

        Button(bot, text="Add Hotkey", command=self.add_hotkey, width=11).pack(
            side=LEFT, padx=2
        )
        Button(bot, text="Edit", command=self.edit_hotkey, width=7).pack(
            side=LEFT, padx=2
        )
        Button(bot, text="Remove", command=self.remove_hotkey, width=7).pack(
            side=LEFT, padx=2
        )
        Button(
            bot, text="Custom Actions…", command=self.manage_custom_actions, width=14
        ).pack(side=LEFT, padx=2)
        Button(bot, text="Save & Apply", command=self.save_and_apply, width=13).pack(
            side=RIGHT, padx=2
        )

    def refresh_list(self):
        self.listbox.delete(0, END)
        for hk, action in self.config["hotkeys"].items():
            readable = self._readable_hotkey(hk)
            label = self._action_label(action)
            self.listbox.insert(END, f"  {readable:<26s} →  {label}")

    def _action_label(self, action):
        if action.startswith("custom:"):
            name = action[7:]
            ca = self.config["custom_actions"].get(name)
            if ca:
                desc = ca.get("description", "")
                return f"custom:{name}" + (f" — {desc}" if desc else "")
            return f"custom:{name} (missing)"
        return action

    @staticmethod
    def _readable_hotkey(hk):
        parts = []
        for p in hk.split("+"):
            p = p.strip()
            if p.startswith("<") and p.endswith(">"):
                parts.append(p[1:-1].capitalize())
            else:
                parts.append(p.upper())
        return " + ".join(parts)

    def update_status(self):
        if self.active.get():
            self.status_label.config(text="Active", fg="#27ae60")
            self.toggle_btn.config(text="Deactivate")
        else:
            self.status_label.config(text="Inactive", fg="#c0392b")
            self.toggle_btn.config(text="Activate")

    # ---- activation ----
    def ask_activate(self):
        answer = messagebox.askyesno(
            "Activate Hotkeys?",
            "Do you want to activate the hotkeys now?\n\n"
            "You can toggle this at any time from the main window.",
        )
        self.active.set(answer)
        if answer:
            self.start_listener()
        self.update_status()
        self.save_config()

    def toggle_active(self):
        if self.active.get():
            self.stop_listener()
            self.active.set(False)
        else:
            self.active.set(True)
            self.start_listener()
        self.update_status()
        self.save_config()

    # Physical modifier VKs (layout independent)
    _VK_LCTRL, _VK_RCTRL = 0xA2, 0xA3
    _VK_LALT, _VK_RALT = 0xA4, 0xA5
    _VK_LSHIFT, _VK_RSHIFT = 0xA0, 0xA1
    # --- TEMP DIAGNOSTIC — add near _current_mods ---
    import ctypes as _ct

    _DIAG_U32 = _ct.windll.user32

    def _diag_mods(self):
        names = [
            ("LCtrl", 0xA2),
            ("RCtrl", 0xA3),
            ("LAlt", 0xA4),
            ("RAlt", 0xA5),
            ("LShift", 0xA0),
            ("RShift", 0xA1),
        ]
        return {
            n: bool(self._DIAG_U32.GetAsyncKeyState(vk) & 0x8000) for n, vk in names
        }

    def _current_mods(self):
        u = _user32

        def logical(vk):  # GetKeyState returns negative for "down"
            return u.GetKeyState(vk) & 0x8000

        mods = set()
        if logical(0x11) or logical(0xA2) or logical(0xA3):
            mods.add("ctrl")
        if logical(0x12) or logical(0xA4) or logical(0xA5):
            mods.add("alt")
        if logical(0x10) or logical(0xA0) or logical(0xA1):
            mods.add("shift")
        return frozenset(mods)

    @staticmethod
    def _parse_hotkey_spec(hk):
        """'<ctrl>+<alt>+m' → (frozenset({'ctrl','alt'}), 'm')"""
        mods, key = set(), None
        for part in hk.split("+"):
            p = part.strip()
            if p.startswith("<") and p.endswith(">"):
                t = p[1:-1].lower()
                mods.add({"control": "ctrl", "win": "cmd"}.get(t, t))
            else:
                key = p.lower()
        return frozenset(mods), key

    @staticmethod
    def _vk_to_token(key):
        """Return a layout-independent token for a pynput key."""
        vk = getattr(key, "vk", None)
        if vk is not None:
            if 0x41 <= vk <= 0x5A:  # A–Z
                return chr(vk).lower()
            if 0x30 <= vk <= 0x39:  # 0–9
                return chr(vk)
            if 0x70 <= vk <= 0x7B:  # F1–F12
                return f"f{vk - 0x70 + 1}"
            if vk == 0x20:  # space
                return "space"
        ch = getattr(key, "char", None)
        return ch.lower() if ch else None

    def start_listener(self):
        self.stop_listener()
        parsed = []
        for hk, action in self.config["hotkeys"].items():
            mods, key = self._parse_hotkey_spec(hk)
            if key:
                parsed.append((mods, key, action))

        MOD_KEYS = {
            keyboard.Key.ctrl,
            keyboard.Key.ctrl_l,
            keyboard.Key.ctrl_r,
            keyboard.Key.alt,
            keyboard.Key.alt_l,
            keyboard.Key.alt_r,
            keyboard.Key.alt_gr,
            keyboard.Key.shift,
            keyboard.Key.shift_l,
            keyboard.Key.shift_r,
            keyboard.Key.cmd,
            keyboard.Key.cmd_l,
            keyboard.Key.cmd_r,
        }

        def on_press(key):
            if key in MOD_KEYS:
                return
            token = self._vk_to_token(key)
            log(
                f"on_press key={key!r} token={token!r} mods={sorted(self._current_mods())} async={self._diag_mods()}"
            )
            if not token:
                return
            mods = self._current_mods()
            for req_mods, req_key, action in parsed:
                if mods == req_mods and token == req_key:
                    self._run_action_async(action)
                    break

        try:
            self.listener = Listener(on_press=on_press, suppress=False)
            self.listener.daemon = True
            self.listener.start()
        except Exception as e:
            log(f"Listener start failed: {e}\n{traceback.format_exc()}")
            messagebox.showerror("Error", f"Failed to register hotkeys:\n{e}")
            self.active.set(False)
            self.listener = None
        self.update_status()

    def stop_listener(self):
        if self.listener is not None:
            try:
                self.listener.stop()
            except Exception:
                pass
            self.listener = None
        self.update_status()

    # ---- action execution ----
    def _run_action_async(self, action):
        threading.Thread(target=self._run_action, args=(action,), daemon=True).start()

    def _run_action(self, action):
        try:
            if action == "hibernate":
                try:
                    hibernate()
                except Exception as e:
                    log(f"hibernate failed: {e}")
                    self._show_error(f"Hibernate failed:\n{e}")
                return

            if action == "help":
                snapshot = dict(self.config["hotkeys"])
                custom_snapshot = dict(self.config["custom_actions"])
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Help", self._get_help_text(snapshot, custom_snapshot)
                    ),
                )
                return

            # ---- resolve custom vs built-in FIRST ----
            custom = None
            needs_text = True
            if action.startswith("custom:"):
                custom = self.config["custom_actions"].get(action[7:])
                if not custom:
                    log(f"Custom action not found: {action}")
                    self._show_error(f"Custom action '{action[7:]}' not found.")
                    return
                needs_text = custom.get("needs_text", True)

            # ---- grab the selection only ONCE ----
            print("====== 0")
            text = ""
            print(text)
            if needs_text:
                print("====== 1")
                if not wait_for_hotkey_release(timeout=3.0):
                    log(f"hotkey still held after 3s for {action}")
                time.sleep(0.08)
                release_modifiers()
                time.sleep(0.05)
                text = _grab_selection()  # only one Ctrl+C

            # ---- run the action ----
            try:
                if custom is not None:
                    result = execute_custom_action(custom["code"], text)
                    print(result)
                    print("==========")
                elif action == "key2key":
                    result = auto_convert(text)
                elif action == "calculate":
                    result = str(calculate(text))
                elif action == "translate":
                    result = translate(text)
                elif action == "qr_code":
                    result = generate_qr_code(text)
                else:
                    return
            except Exception as e:
                log(f"Action '{action}' error: {e}\n{traceback.format_exc()}")
                if needs_text:
                    set_clipboard_text(f"Error: {e}")
                    time.sleep(0.2)
                    _send_ctrl_combo(VK_V)
                else:
                    self._show_error(f"Action '{action}' failed:\n{e}")
                return

            if result is None or not needs_text:
                return

            if _is_image(result):
                set_clipboard_image(result)
            else:
                set_clipboard_text(str(result))

            time.sleep(0.2)
            _send_ctrl_combo(VK_V)

        except Exception as e:
            log(f"Action '{action}' failed: {e}\n{traceback.format_exc()}")

    def _show_error(self, msg):
        self.root.after(0, lambda: messagebox.showerror("ClipForge", msg))

    def _get_help_text(self, hotkeys, custom_actions):
        lines = ["Current Hotkeys:\n"]
        for hk, action in hotkeys.items():
            readable = self._readable_hotkey(hk)
            if action.startswith("custom:"):
                name = action[7:]
                ca = custom_actions.get(name, {})
                desc = ca.get("description", "")
                label = f"custom:{name}" + (f" — {desc}" if desc else "")
            else:
                label = ACTIONS.get(action, action)
            lines.append(f"  {readable:<26s} →  {label}")
        lines.append("\n\nTip: Select text, then press a hotkey.")
        return "\n".join(lines)

    # ---- hotkey management ----
    def add_hotkey(self):
        dialog = HotkeyDialog(self.root, self.config)
        self.root.wait_window(dialog.top)
        if dialog.result:
            hk, action = dialog.result
            self.config["hotkeys"][hk] = action
            self.save_config()
            self.refresh_list()
            if self.active.get():
                self.start_listener()

    def edit_hotkey(self):
        sel = self.listbox.curselection()
        if not sel:
            messagebox.showinfo("Info", "Please select a hotkey first.")
            return
        keys = list(self.config["hotkeys"].keys())
        old_hk = keys[sel[0]]
        old_action = self.config["hotkeys"][old_hk]

        dialog = HotkeyDialog(self.root, self.config, initial=(old_hk, old_action))
        self.root.wait_window(dialog.top)
        if dialog.result:
            new_hk, new_action = dialog.result
            del self.config["hotkeys"][old_hk]
            self.config["hotkeys"][new_hk] = new_action
            self.save_config()
            self.refresh_list()
            if self.active.get():
                self.start_listener()

    def remove_hotkey(self):
        sel = self.listbox.curselection()
        if not sel:
            messagebox.showinfo("Info", "Please select a hotkey first.")
            return
        keys = list(self.config["hotkeys"].keys())
        hk = keys[sel[0]]
        if messagebox.askyesno(
            "Confirm", f"Remove this hotkey?\n\n{self._readable_hotkey(hk)}"
        ):
            del self.config["hotkeys"][hk]
            self.save_config()
            self.refresh_list()
            if self.active.get():
                self.start_listener()

    def manage_custom_actions(self):
        dialog = CustomActionsDialog(self.root, self)
        self.root.wait_window(dialog.top)
        self.refresh_list()
        if self.active.get():
            self.start_listener()

    def save_and_apply(self):
        self.save_config()
        if self.active.get():
            self.start_listener()
        messagebox.showinfo("Saved", "Configuration saved and applied.")

    def on_close(self):
        if self.active.get():
            if not messagebox.askyesno(
                "Quit?",
                "Hotkeys are currently ACTIVE.\n\n"
                "Closing will stop the hotkey listener.\n"
                "Are you sure you want to quit?",
            ):
                return
        self.stop_listener()
        self.save_config()
        self.root.destroy()


# ---------- Hotkey dialog ----------
class HotkeyDialog:
    def __init__(self, parent, config, initial=None):
        self.config = config
        self.top = Toplevel(parent)
        self.top.title("Configure Hotkey")
        self.top.geometry("460x340")
        self.top.resizable(False, False)
        self.top.grab_set()
        self.result = None

        Label(self.top, text="Hotkey:", font=("Segoe UI", 10, "bold")).pack(
            anchor=W, padx=20, pady=(15, 4)
        )

        hk_frame = Frame(self.top)
        hk_frame.pack(fill=X, padx=20)

        self.hk_var = StringVar(value=initial[0] if initial else "<ctrl>+<alt>+")
        ttk.Entry(hk_frame, textvariable=self.hk_var, font=("Consolas", 10)).pack(
            side=LEFT, fill=X, expand=True
        )
        Button(hk_frame, text="Record", command=self.record_hotkey, width=8).pack(
            side=LEFT, padx=(6, 0)
        )

        Label(
            self.top,
            text="Format: <ctrl>+<alt>+m  |  <ctrl>+<shift>+f1  |  <alt>+space",
            fg="#7f8c8d",
            font=("Segoe UI", 8),
        ).pack(anchor=W, padx=20, pady=(4, 0))

        Label(self.top, text="Action:", font=("Segoe UI", 10, "bold")).pack(
            anchor=W, padx=20, pady=(15, 4)
        )

        self.action_var = StringVar(value=initial[1] if initial else "key2key")
        values = self._available_actions()
        action_menu = ttk.Combobox(
            self.top,
            textvariable=self.action_var,
            values=values,
            state="readonly",
            font=("Segoe UI", 10),
        )
        action_menu.pack(fill=X, padx=20)
        action_menu.bind("<<ComboboxSelected>>", lambda e: self.update_desc())

        self.desc_label = Label(
            self.top,
            text="",
            fg="#555",
            wraplength=420,
            font=("Segoe UI", 9),
            justify=LEFT,
        )
        self.desc_label.pack(anchor=W, padx=20, pady=8)
        self.update_desc()

        btn_frame = Frame(self.top)
        btn_frame.pack(pady=10)
        Button(btn_frame, text="OK", command=self.ok, width=12).pack(side=LEFT, padx=6)
        Button(btn_frame, text="Cancel", command=self.cancel, width=12).pack(
            side=LEFT, padx=6
        )

        self.top.bind("<Return>", lambda e: self.ok())
        self.top.bind("<Escape>", lambda e: self.cancel())

    def _available_actions(self):
        base = list(ACTIONS.keys())
        custom = [f"custom:{n}" for n in self.config.get("custom_actions", {})]
        return base + custom

    def update_desc(self):
        val = self.action_var.get()
        if val.startswith("custom:"):
            name = val[7:]
            ca = self.config.get("custom_actions", {}).get(name, {})
            text = ca.get("description") or "(custom action)"
            needs = ca.get("needs_text", True)
            self.desc_label.config(text=f"{text}\nRuns user code; needs text: {needs}")
        else:
            self.desc_label.config(text=ACTIONS.get(val, ""))

    def record_hotkey(self):
        rec = Toplevel(self.top)
        rec.title("Record Hotkey")
        rec.geometry("420x180")
        rec.resizable(False, False)
        rec.grab_set()

        Label(
            rec, text="Press your hotkey combination now...", font=("Segoe UI", 11)
        ).pack(pady=(22, 8))
        result_label = Label(
            rec, text="Waiting for input...", fg="#7f8c8d", font=("Consolas", 12)
        )
        result_label.pack(pady=10)

        held_mods = set()
        captured = {"done": False}

        def safe_destroy():
            try:
                if rec.winfo_exists():
                    rec.destroy()
            except Exception:
                pass

        def finish(hk):
            try:
                result_label.config(text=hk, fg="#27ae60")
                self.hk_var.set(hk)
            except Exception:
                pass
            rec.after(400, safe_destroy)

        def on_press(key):
            if captured["done"]:
                return False
            try:
                if key in (keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r):
                    held_mods.add("ctrl")
                elif key in (keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r):
                    held_mods.add("alt")
                elif key in (
                    keyboard.Key.shift,
                    keyboard.Key.shift_l,
                    keyboard.Key.shift_r,
                ):
                    held_mods.add("shift")
                elif key in (keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r):
                    held_mods.add("cmd")
                else:
                    if hasattr(key, "char") and key.char:
                        k = key.char.lower()
                    else:
                        k = f"<{str(key).replace('Key.', '')}>"

                    mods = sorted(held_mods)
                    hk = ("+".join(f"<{m}>" for m in mods) + f"+{k}") if mods else k

                    captured["done"] = True
                    # Bounce back to the Tk main thread — pynput's thread must
                    # never touch widgets directly.
                    rec.after(0, lambda hk=hk: finish(hk))
                    return False
            except Exception as e:
                log(f"record on_press error: {e}")
            return None

        listener = keyboard.Listener(on_press=on_press)
        listener.daemon = True
        listener.start()

        rec.bind("<Escape>", lambda e: safe_destroy())
        rec.wait_window()
        try:
            listener.stop()
        except Exception:
            pass

    def ok(self):
        hk = self.hk_var.get().strip()
        action = self.action_var.get()

        if not hk:
            messagebox.showerror("Error", "Hotkey cannot be empty.")
            return

        try:
            keyboard.HotKey.parse(hk)
        except Exception as e:
            messagebox.showerror(
                "Invalid Hotkey",
                f"Could not parse hotkey:\n{e}\n\nExample: <ctrl>+<alt>+m",
            )
            return

        self.result = (hk, action)
        self.top.destroy()

    def cancel(self):
        self.result = None
        self.top.destroy()


# ---------- Custom Actions manager ----------
class CustomActionsDialog:
    def __init__(self, parent, app):
        self.app = app
        self.config = app.config

        self.top = Toplevel(parent)
        self.top.title("Custom Actions")
        self.top.geometry("560x400")
        self.top.minsize(480, 320)
        self.top.grab_set()

        Label(self.top, text="Custom Actions:", font=("Segoe UI", 10, "bold")).pack(
            anchor=W, padx=14, pady=(12, 4)
        )

        frame = Frame(self.top)
        frame.pack(fill=BOTH, expand=True, padx=12)

        self.listbox = Listbox(frame, font=("Consolas", 10))
        self.listbox.pack(side=LEFT, fill=BOTH, expand=True)
        sb = Scrollbar(frame, orient="vertical", command=self.listbox.yview)
        sb.pack(side=RIGHT, fill=Y)
        self.listbox.config(yscrollcommand=sb.set)

        bar = Frame(self.top)
        bar.pack(fill=X, padx=12, pady=8)
        Button(bar, text="Add", command=self.add, width=8).pack(side=LEFT, padx=2)
        Button(bar, text="Edit", command=self.edit, width=8).pack(side=LEFT, padx=2)
        Button(bar, text="Remove", command=self.remove, width=8).pack(side=LEFT, padx=2)
        Button(bar, text="Close", command=self.top.destroy, width=8).pack(
            side=RIGHT, padx=2
        )

        self.refresh()

    def refresh(self):
        self.listbox.delete(0, END)
        for name, c in self.config.get("custom_actions", {}).items():
            tag = "📝" if c.get("needs_text", True) else "⚙️"
            desc = c.get("description", "")
            self.listbox.insert(END, f"  {tag}  {name:<20s} — {desc}")

    def add(self):
        dlg = CustomActionEditor(self.top, None)
        self.top.wait_window(dlg.top)
        if dlg.result:
            name, data = dlg.result
            self.config.setdefault("custom_actions", {})[name] = data
            self.app.save_config()
            self.refresh()

    def edit(self):
        sel = self.listbox.curselection()
        if not sel:
            messagebox.showinfo("Info", "Select an action first.")
            return
        names = list(self.config.get("custom_actions", {}).keys())
        if sel[0] >= len(names):
            return
        name = names[sel[0]]
        dlg = CustomActionEditor(self.top, (name, self.config["custom_actions"][name]))
        self.top.wait_window(dlg.top)
        if dlg.result:
            new_name, data = dlg.result
            if new_name != name:
                del self.config["custom_actions"][name]
            self.config["custom_actions"][new_name] = data
            self.app.save_config()
            self.refresh()

    def remove(self):
        sel = self.listbox.curselection()
        if not sel:
            messagebox.showinfo("Info", "Select an action first.")
            return
        names = list(self.config.get("custom_actions", {}).keys())
        if sel[0] >= len(names):
            return
        name = names[sel[0]]
        if messagebox.askyesno("Confirm", f"Remove custom action '{name}'?"):
            del self.config["custom_actions"][name]
            self.app.save_config()
            self.refresh()


# ---------- Custom Action editor ----------
class CustomActionEditor:
    def __init__(self, parent, initial=None):
        self.result = None
        self.top = Toplevel(parent)
        self.top.title("Custom Action")
        self.top.geometry("600x480")
        self.top.minsize(520, 420)
        self.top.grab_set()

        frm = Frame(self.top)
        frm.pack(fill=X, padx=14, pady=(12, 0))

        Label(frm, text="Name (identifier):").grid(row=0, column=0, sticky=W)
        self.name_var = StringVar(value=initial[0] if initial else "my_action")
        ttk.Entry(frm, textvariable=self.name_var, width=30).grid(
            row=0, column=1, padx=8, pady=3, sticky=W
        )

        Label(frm, text="Description:").grid(row=1, column=0, sticky=W)
        self.desc_var = StringVar(
            value=(initial[1].get("description", "") if initial else "")
        )
        ttk.Entry(frm, textvariable=self.desc_var, width=42).grid(
            row=1, column=1, padx=8, pady=3, sticky=W
        )

        self.needs_var = BooleanVar(
            value=initial[1].get("needs_text", True) if initial else True
        )
        ttk.Checkbutton(
            frm,
            text="Needs selected text (otherwise run-only)",
            variable=self.needs_var,
        ).grid(row=2, column=0, columnspan=2, sticky=W, pady=6)

        Label(
            self.top,
            text="Python code  (use `text` for the selection):",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor=W, padx=14, pady=(8, 2))

        code_frame = Frame(self.top)
        code_frame.pack(fill=BOTH, expand=True, padx=14, pady=(0, 6))

        self.code_text = Text(code_frame, font=("Consolas", 10), wrap="word", undo=True)
        self.code_text.pack(side=LEFT, fill=BOTH, expand=True)
        csb = Scrollbar(code_frame, orient="vertical", command=self.code_text.yview)
        csb.pack(side=RIGHT, fill=Y)
        self.code_text.config(yscrollcommand=csb.set)

        if initial:
            self.code_text.insert("1.0", initial[1].get("code", ""))
        else:
            self.code_text.insert("1.0", "return text.upper()")

        hint = Label(
            self.top,
            text="Return a str (pasted as text), a PIL/qrcode image "
            "(pasted as image), or None (just run, nothing pasted).",
            fg="#7f8c8d",
            font=("Segoe UI", 8),
            wraplength=560,
            justify=LEFT,
        )
        hint.pack(anchor=W, padx=14, pady=(0, 4))

        bar = Frame(self.top)
        bar.pack(fill=X, padx=14, pady=8)
        Button(bar, text="Test (uses current clipboard)", command=self.test_code).pack(
            side=LEFT
        )
        Button(bar, text="OK", command=self.ok, width=10).pack(side=RIGHT, padx=4)
        Button(bar, text="Cancel", command=self.cancel, width=10).pack(side=RIGHT)

    def test_code(self):
        if self.needs_var.get():
            try:
                text = pyperclip.paste()
            except Exception:
                text = ""
        else:
            text = ""

        code = self.code_text.get("1.0", "end-1c")
        try:
            result = execute_custom_action(code, text)
            msg = f"OK ✔\n\nReturned: {type(result).__name__}\n{repr(result)[:300]}"
            if isinstance(result, str):
                msg += f"\n\nWould paste:\n{result[:300]}"
            messagebox.showinfo("Test", msg)
        except Exception as e:
            messagebox.showerror("Test failed", f"{type(e).__name__}: {e}")

    def ok(self):
        name = self.name_var.get().strip()
        if not name or not name.isidentifier():
            messagebox.showerror(
                "Invalid name", "Name must be a valid Python identifier."
            )
            return
        code = self.code_text.get("1.0", "end-1c")
        try:
            validate_custom_code(code)
        except SyntaxError as e:
            messagebox.showerror("Syntax error", str(e))
            return
        self.result = (
            name,
            {
                "name": name,
                "description": self.desc_var.get().strip(),
                "needs_text": self.needs_var.get(),
                "code": code,
            },
        )
        self.top.destroy()

    def cancel(self):
        self.result = None
        self.top.destroy()


# ---------- Entry point ----------
if __name__ == "__main__":
    root = Tk()
    app = HotkeyApp(root)
    root.mainloop()
