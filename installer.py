import os
import sys
import time
import shutil
import tempfile
import subprocess
import urllib.request
import winreg

# ---------- Paths ----------
INSTALLER_DIR = os.path.dirname(os.path.abspath(__file__))
APP_ENTRY = os.path.join(INSTALLER_DIR, "hotkey_manager.py")
MODIFIER_DIR = os.path.join(INSTALLER_DIR, ".text_modifier")

EXE_NAME = "TextModifier"
UNINSTALLER_NAME = "UninstallTextModifier"
EXE_PATH = os.path.join(INSTALLER_DIR, f"{EXE_NAME}.exe")
UNINSTALLER_PATH = os.path.join(INSTALLER_DIR, f"{UNINSTALLER_NAME}.exe")
BUILD_DIR = os.path.join(INSTALLER_DIR, "build")
DIST_DIR = os.path.join(INSTALLER_DIR, "dist")
UNINSTALLER_SRC = os.path.join(INSTALLER_DIR, "_uninstaller_source.py")

DEBUG = "--debug" in sys.argv
WINDOWED_FLAG = "--console" if DEBUG else "--windowed"


# ---------- Python ----------
def ensure_python():
    """Return a usable python command.  Download 3.12 if missing."""
    # 1. The interpreter running this script is the best candidate
    try:
        subprocess.run(
            [sys.executable, "--version"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return sys.executable
    except Exception:
        pass

    # 2. Try PATH
    for cmd in ("python", "py"):
        try:
            r = subprocess.run(
                [cmd, "--version"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            out = (r.stdout + r.stderr).decode(errors="ignore")
            if "Python 3" in out:
                return cmd
        except Exception:
            continue

    # 3. Download the official installer
    print("Python 3 not found — downloading installer...")
    url = "https://www.python.org/ftp/python/3.12.6/python-3.12.6-amd64.exe"
    installer = os.path.join(tempfile.gettempdir(), "python_installer.exe")
    urllib.request.urlretrieve(url, installer)
    subprocess.run(
        [installer, "/quiet", "InstallAllUsers=1", "PrependPath=1"],
        check=True,
    )
    try:
        subprocess.run(
            ["python", "--version"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return "python"
    except Exception:
        print(
            "Python installed but not on PATH yet. "
            "Please restart the installer from a fresh terminal."
        )
        sys.exit(1)


# ---------- Packages ----------
def ensure_package(python_cmd, import_name, install_name=None):
    """
    Check by actually importing `import_name`.
    If that fails, pip-install `install_name` (which may include extras like
    "qrcode[pil]").

    This fixes the old `pip show qrcode[pil]` bug — pip show does not
    understand extras, so the old installer reinstalled qrcode every run.
    """
    install_name = install_name or import_name

    r = subprocess.run(
        [python_cmd, "-c", f"import {import_name}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if r.returncode == 0:
        return

    print(f"Installing {install_name}...")
    r = subprocess.run(
        [python_cmd, "-m", "pip", "install", install_name],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if r.returncode != 0:
        err = r.stderr.decode(errors="ignore")
        raise RuntimeError(f"pip install {install_name} failed:\n{err}")


def install_dependencies(python_cmd):
    # (import_name, install_name) — install_name=None means same as import
    packages = [
        ("pyperclip", None),
        ("PyInstaller", "pyinstaller"),
        ("translate", None),
        # ("deep_translator",  "deep-translator"),   # ← was ("translate", None)
        ("sympy", None),
        ("qrcode", "qrcode[pil]"),  # extras via install_name
        ("win32api", "pywin32"),  # import win32api, dist pywin32
        ("PIL", "pillow"),  # import PIL,      dist pillow
        ("pynput", None),
    ]
    for import_name, install_name in packages:
        ensure_package(python_cmd, import_name, install_name)


# ---------- Cleanup helpers ----------
def kill_running_instance():
    """Kill an old TextModifier.exe so its file can be replaced."""
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", f"{EXE_NAME}.exe"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.4)
    except Exception:
        pass


def remove_old_ahk_startup():
    """Remove AHK-based entries left behind by the previous installer."""
    startup = os.path.join(
        os.getenv("APPDATA"),
        r"Microsoft\Windows\Start Menu\Programs\Startup",
    )
    for name in ("modifier.ahk", "modifier_core.py"):
        p = os.path.join(startup, name)
        if os.path.exists(p):
            try:
                os.remove(p)
                print(f"Removed old startup file: {name}")
            except Exception as e:
                print(f"Could not remove {name}: {e}")


# ---------- Build ----------
def build_main(python_cmd):
    print("\nBuilding TextModifier.exe (standalone)...")

    hidden = [
        # Local action modules (imported by hotkey_manager.py)
        "_key2key",
        "_translator",
        "_calculator",
        "_qr_coder",
        "_winpower",
        # pywin32 / clipboard
        "win32clipboard",
        "win32api",
        "win32con",
        "win32gui",
        "winerror",
        "pywintypes",
        # pynput backends — picked at runtime, not visible to static analysis
        "pynput.keyboard._win32",
        "pynput.mouse._win32",
        "pynput._util.win32",
        # pyperclip's Windows backend
        "pyperclip",
        "pyperclip.windows",
    ]
    collect_all = [
        "pynput",
        "pyperclip",
        "translator",
        # "bs4",                   # ← deep_translator dependency (BeautifulSoup)
        # "soupsieve",             # ← bs4 dependency
        "sympy",
        "mpmath",  # sympy dependency
        "qrcode",
        "PIL",
        "lxml",  # translate dependency
        "requests",  # translate dependency
        "urllib3",
        "certifi",  # requests dependency (CA bundle)
        "charset_normalizer",
        "idna",
    ]

    cmd = [
        python_cmd,
        "-m",
        "PyInstaller",
        "--onefile",
        WINDOWED_FLAG,
        "--noconfirm",
        "--clean",
        "--name",
        EXE_NAME,
        "--paths",
        MODIFIER_DIR,
        "--distpath",
        DIST_DIR,
        "--workpath",
        BUILD_DIR,
        "--specpath",
        INSTALLER_DIR,
    ]
    for h in hidden:
        cmd += ["--hidden-import", h]
    for c in collect_all:
        cmd += ["--collect-all", c]
    cmd.append(APP_ENTRY)

    r = subprocess.run(cmd, cwd=INSTALLER_DIR)
    if r.returncode != 0:
        raise RuntimeError("PyInstaller failed for TextModifier")

    src = os.path.join(DIST_DIR, f"{EXE_NAME}.exe")
    if not os.path.exists(src):
        raise RuntimeError(f"Expected {src} but it was not created.")

    if os.path.exists(EXE_PATH):
        os.remove(EXE_PATH)
    shutil.move(src, EXE_PATH)

    size_mb = os.path.getsize(EXE_PATH) / (1024 * 1024)
    print(f"✓ TextModifier.exe ready ({size_mb:.1f} MB):\n  {EXE_PATH}")


# ---------- Uninstaller ----------
UNINSTALLER_SOURCE = r'''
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
'''


def build_uninstaller(python_cmd):
    print("\nBuilding UninstallTextModifier.exe...")

    with open(UNINSTALLER_SRC, "w", encoding="utf-8") as f:
        f.write(UNINSTALLER_SOURCE)

    cmd = [
        python_cmd,
        "-m",
        "PyInstaller",
        "--onefile",
        WINDOWED_FLAG,
        "--noconfirm",
        "--clean",
        "--name",
        UNINSTALLER_NAME,
        "--distpath",
        DIST_DIR,
        "--workpath",
        BUILD_DIR,
        "--specpath",
        INSTALLER_DIR,
        UNINSTALLER_SRC,
    ]
    r = subprocess.run(cmd, cwd=INSTALLER_DIR)
    if r.returncode != 0:
        raise RuntimeError("PyInstaller failed for uninstaller")

    src = os.path.join(DIST_DIR, f"{UNINSTALLER_NAME}.exe")
    if not os.path.exists(src):
        raise RuntimeError(f"Expected {src} but it was not created.")

    if os.path.exists(UNINSTALLER_PATH):
        os.remove(UNINSTALLER_PATH)
    shutil.move(src, UNINSTALLER_PATH)

    size_mb = os.path.getsize(UNINSTALLER_PATH) / (1024 * 1024)
    print(
        f"✓ UninstallTextModifier.exe ready ({size_mb:.1f} MB):\n  {UNINSTALLER_PATH}"
    )


# ---------- Startup ----------
def add_to_startup(exe_path):
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        )
        winreg.SetValueEx(key, EXE_NAME, 0, winreg.REG_SZ, f'"{exe_path}"')
        winreg.CloseKey(key)
        print("Added to Windows startup.")
    except Exception as e:
        print(f"Could not add to startup: {e}")


# ---------- Cleanup ----------
def cleanup_build_artifacts():
    for path in (BUILD_DIR, DIST_DIR):
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)

    for spec in (f"{EXE_NAME}.spec", f"{UNINSTALLER_NAME}.spec"):
        p = os.path.join(INSTALLER_DIR, spec)
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass

    if os.path.exists(UNINSTALLER_SRC):
        try:
            os.remove(UNINSTALLER_SRC)
        except Exception:
            pass


# ---------- Main ----------
def main():
    print("=" * 62)
    print("  ClipForge / TextModifier — Installer")
    print("=" * 62)
    if DEBUG:
        print("  [DEBUG MODE] — console window will be visible")
    print()

    # Fail fast if the source tree is incomplete
    if not os.path.exists(APP_ENTRY):
        raise FileNotFoundError(
            f"Cannot find {APP_ENTRY}\n" f"Put installer.py next to hotkey_manager.py."
        )
    if not os.path.isdir(MODIFIER_DIR):
        raise FileNotFoundError(
            f"Cannot find {MODIFIER_DIR}\n"
            f"Make sure the .text_modifier folder is present next to installer.py."
        )

    # 1. Python
    python_cmd = ensure_python()
    print(f"Python: {python_cmd}")

    # 2. Dependencies
    print("\nChecking dependencies...")
    install_dependencies(python_cmd)

    # 3. Kill old instance so its exe can be replaced
    kill_running_instance()

    # 4. Remove old AutoHotkey startup entries
    remove_old_ahk_startup()

    # 5. Build both executables
    build_main(python_cmd)
    build_uninstaller(python_cmd)

    # 6. Startup registration
    print()
    answer = input("Add TextModifier to Windows startup? (y/n): ").strip().lower()
    if answer == "y":
        add_to_startup(EXE_PATH)

    # 7. Clean up build artifacts
    cleanup_build_artifacts()

    print("\n" + "=" * 62)
    print("  ✅ Installation complete")
    print("=" * 62)
    print(f"  Run:       {EXE_PATH}")
    print(f"  Uninstall: {UNINSTALLER_PATH}")
    print("=" * 62)
    if not DEBUG:
        print("\nIf the app fails to start silently, rebuild with:")
        print("    python installer.py --debug")
        print("to get a console window showing errors.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n❌ Installation failed: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)
