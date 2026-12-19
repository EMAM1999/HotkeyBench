import os
import sys
import json
import time
import threading
from tkinter import (
    Tk,
    Toplevel,
    Frame,
    Label,
    Button,
    Listbox,
    Scrollbar,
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

# ---------- Paths ----------
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
    MODIFIER_DIR = os.path.join(APP_DIR, ".text_modifier")
    if os.path.isdir(MODIFIER_DIR) and MODIFIER_DIR not in sys.path:
        sys.path.insert(0, MODIFIER_DIR)

CONFIG_FILE = os.path.join(APP_DIR, "hotkey_config.json")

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
        "<ctrl>+<alt>+m": "key2key",
        "<ctrl>+<alt>+c": "calculate",
        "<ctrl>+<alt>+t": "translate",
        "<ctrl>+<alt>+q": "qr_code",
        "<ctrl>+<alt>+p": "help",
        "<ctrl>+<alt>+h": "hibernate",
    },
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


# ---------- Keyboard helpers ----------
_kb = KeyboardController()


def release_modifiers():
    for k in (Key.ctrl, Key.alt, Key.shift, Key.cmd):
        try:
            _kb.release(k)
        except Exception:
            pass


def press_hotkey(*keys):
    for k in keys:
        _kb.press(k)
    time.sleep(0.03)
    for k in reversed(keys):
        _kb.release(k)


# ---------- Main application ----------
class HotkeyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Text Modifier — Hotkey Manager")
        self.root.geometry("640x480")
        self.root.minsize(580, 420)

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
                    if isinstance(data.get("hotkeys"), dict):
                        return data
            except Exception:
                pass
        return dict(DEFAULT_CONFIG)

    def save_config(self):
        self.config["active"] = self.active.get()
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Failed to save config: {e}")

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
            text="Tip: You can minimize this window — hotkeys keep working in the background.",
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

        Button(bot, text="Add Hotkey", command=self.add_hotkey, width=12).pack(
            side=LEFT, padx=2
        )
        Button(bot, text="Edit", command=self.edit_hotkey, width=8).pack(
            side=LEFT, padx=2
        )
        Button(bot, text="Remove", command=self.remove_hotkey, width=8).pack(
            side=LEFT, padx=2
        )
        Button(bot, text="Save & Apply", command=self.save_and_apply, width=14).pack(
            side=RIGHT, padx=2
        )

    def refresh_list(self):
        self.listbox.delete(0, END)
        for hk, action in self.config["hotkeys"].items():
            readable = self._readable_hotkey(hk)
            self.listbox.insert(END, f"  {readable:<24s} →  {action}")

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

    def start_listener(self):
        self.stop_listener()
        hotkey_map = {
            hk: (lambda a=action: self._run_action_async(a))
            for hk, action in self.config["hotkeys"].items()
        }
        try:
            self.listener = keyboard.GlobalHotKeys(hotkey_map)
            self.listener.daemon = True
            self.listener.start()
        except Exception as e:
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
                hibernate()
                return

            if action == "help":
                self.root.after(
                    0, lambda: messagebox.showinfo("Help", self._get_help_text())
                )
                return

            # Let the user's modifier keys release before we synthesize input
            release_modifiers()
            time.sleep(0.08)

            # Cut selection so we capture the text the user highlighted
            press_hotkey(Key.ctrl, "x")
            time.sleep(0.15)

            try:
                text = pyperclip.paste()
            except Exception:
                text = ""

            # Process
            try:
                if action == "key2key":
                    set_clipboard_text(auto_convert(text))
                elif action == "calculate":
                    set_clipboard_text(str(calculate(text)))
                elif action == "translate":
                    set_clipboard_text(translate(text))
                elif action == "qr_code":
                    set_clipboard_image(generate_qr_code(text))
                else:
                    return
            except Exception as e:
                set_clipboard_text(f"Error: {e}")

            time.sleep(0.12)
            press_hotkey(Key.ctrl, "v")
        except Exception as e:
            print(f"Action '{action}' failed: {e}")

    def _get_help_text(self):
        lines = ["Current Hotkeys:\n"]
        for hk, action in self.config["hotkeys"].items():
            lines.append(
                f"  {self._readable_hotkey(hk):<24s} →  {ACTIONS.get(action, action)}"
            )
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
        self.top = Toplevel(parent)
        self.top.title("Configure Hotkey")
        self.top.geometry("440x320")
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
        action_menu = ttk.Combobox(
            self.top,
            textvariable=self.action_var,
            values=list(ACTIONS.keys()),
            state="readonly",
            font=("Segoe UI", 10),
        )
        action_menu.pack(fill=X, padx=20)
        action_menu.bind("<<ComboboxSelected>>", lambda e: self.update_desc())

        self.desc_label = Label(
            self.top,
            text="",
            fg="#555",
            wraplength=400,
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

    def update_desc(self):
        self.desc_label.config(text=ACTIONS.get(self.action_var.get(), ""))

    def record_hotkey(self):
        rec = Toplevel(self.top)
        rec.title("Record Hotkey")
        rec.geometry("400x170")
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
                    result_label.config(text=hk, fg="#27ae60")
                    self.hk_var.set(hk)
                    rec.after(500, rec.destroy)
                    return False
            except Exception:
                pass

        listener = keyboard.Listener(on_press=on_press)
        listener.start()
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


# ---------- Entry point ----------
if __name__ == "__main__":
    root = Tk()
    app = HotkeyApp(root)
    root.mainloop()
