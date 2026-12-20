
import os
import sys
import time
import shutil
import subprocess
import winreg

APP_NAME = "TextModifier"
RUN_KEY  = r"Software\Microsoft\Windows\CurrentVersion\Run"


def remove_startup():
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                             winreg.KEY_SET_VALUE)
        winreg.DeleteValue(key, APP_NAME)
        winreg.CloseKey(key)
        print("Removed startup entry.")
    except FileNotFoundError:
        print("No startup entry found.")
    except Exception as e:
        print(f"Startup removal error: {e}")


def kill_running():
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", f"{APP_NAME}.exe"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        time.sleep(0.5)
    except Exception:
        pass


def remove_files():
    here = os.path.dirname(os.path.abspath(sys.executable))
    targets = [
        f"{APP_NAME}.exe",
        "hotkey_config.json",
        "textmodifier.log",
        f"{APP_NAME}.spec",
        "UninstallTextModifier.spec",
    ]
    for name in targets:
        p = os.path.join(here, name)
        if os.path.exists(p):
            try:
                os.remove(p)
                print(f"Deleted {name}")
            except Exception as e:
                print(f"Could not delete {name}: {e}")

    for folder in ("build", "dist"):
        p = os.path.join(here, folder)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
            print(f"Deleted {folder}/")


def schedule_self_delete():
    """Spawn a detached cmd that waits ~5s then deletes this exe."""
    exe = sys.executable
    cmd = f'ping -n 5 127.0.0.1 >nul & del /f /q "{exe}"'
    try:
        subprocess.Popen(
            ["cmd", "/c", cmd],
            creationflags=(
                subprocess.CREATE_NO_WINDOW
                | subprocess.DETACHED_PROCESS
                | subprocess.CREATE_NEW_PROCESS_GROUP
            ),
        )
    except Exception as e:
        print(f"Could not schedule self-delete: {e}")


def show_done():
    """Brief confirmation dialog."""
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(
            "TextModifier Uninstall",
            "TextModifier has been removed.\n\n"
            "This uninstaller will delete itself in a moment.",
        )
        root.destroy()
    except Exception:
        time.sleep(2)


if __name__ == "__main__":
    remove_startup()
    kill_running()
    remove_files()
    show_done()               # wait for the user, *then* schedule self-delete
    schedule_self_delete()
