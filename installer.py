import os
import sys
import subprocess
import urllib.request
import shutil
import winreg


def ensure_python():
    try:
        subprocess.run(
            ["python", "--version"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return "python"
    except Exception:
        print("Python not found — downloading installer...")
        url = "https://www.python.org/ftp/python/3.12.6/python-3.12.6-amd64.exe"
        installer = "python_installer.exe"
        urllib.request.urlretrieve(url, installer)
        subprocess.run(
            [installer, "/quiet", "InstallAllUsers=1", "PrependPath=1"],
            check=True,
        )
        return "python"


def ensure_package(pkg, python_cmd="python"):
    try:
        subprocess.run(
            [python_cmd, "-m", "pip", "show", pkg],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except Exception:
        print(f"Installing {pkg}...")
        subprocess.run([python_cmd, "-m", "pip", "install", pkg], check=True)


def remove_old_ahk_startup():
    """Remove the old AHK-based startup entries if they exist."""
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


def build_exe(python_cmd):
    print("Building TextModifier.exe (standalone) ...")

    app_dir = os.path.dirname(os.path.abspath(__file__))
    modifier_dir = os.path.join(app_dir, ".text_modifier")

    # Everything that PyInstaller's import analyser might miss:
    hidden = [
        # your local modules
        "_key2key",
        "_translator",
        "_calculator",
        "_qr_coder",
        "_winpower",
        # windows bindings
        "win32clipboard",
        "win32api",
        "win32con",
        "win32gui",
        "winerror",
        # pynput backends (selected at runtime)
        "pynput.keyboard._win32",
        "pynput.mouse._win32",
        # pyperclip backends
        "pyperclip",
    ]

    # Third-party packages whose data files / submodules must be collected
    collect_all = [
        "pynput",
        "pyperclip",
        "translate",
        "sympy",
        "qrcode",
        "PIL",
        "lxml",
        "requests",
        "urllib3",
    ]

    cmd = [
        python_cmd,
        "-m",
        "PyInstaller",
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--name",
        "TextModifier",
        "--paths",
        modifier_dir,
    ]
    for h in hidden:
        cmd += ["--hidden-import", h]
    for c in collect_all:
        cmd += ["--collect-all", c]
    cmd.append(os.path.join(app_dir, "hotkey_manager.py"))

    subprocess.run(cmd, check=True, cwd=app_dir)

    # PyInstaller puts output in dist/
    src = os.path.join(app_dir, "dist", "TextModifier.exe")
    dst = os.path.join(app_dir, "TextModifier.exe")
    if os.path.exists(src):
        if os.path.exists(dst):
            os.remove(dst)
        shutil.move(src, dst)
        print(f"Executable ready: {dst}")

    # Optional: remove build/ and .spec to keep things clean
    for junk in ("build", "TextModifier.spec"):
        p = os.path.join(app_dir, junk)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
        elif os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass


def add_to_startup(exe_path):
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        )
        winreg.SetValueEx(key, "TextModifier", 0, winreg.REG_SZ, f'"{exe_path}"')
        winreg.CloseKey(key)
        print("Added TextModifier to Windows startup.")
    except Exception as e:
        print(f"Could not add to startup: {e}")


def build_uninstaller(python_cmd):
    """Create a small uninstaller exe that removes the app + registry entry."""
    uninstaller_src = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "uninstaller.py"
    )
    with open(uninstaller_src, "w", encoding="utf-8") as f:
        f.write(UNINSTALLER_SOURCE)

    subprocess.run(
        [
            python_cmd,
            "-m",
            "PyInstaller",
            "--onefile",
            "--windowed",
            "--noconfirm",
            "--name",
            "UninstallTextModifier",
            uninstaller_src,
        ],
        check=True,
    )
    src = os.path.join("dist", "UninstallTextModifier.exe")
    dst = os.path.abspath("UninstallTextModifier.exe")
    if os.path.exists(src):
        if os.path.exists(dst):
            os.remove(dst)
        shutil.move(src, dst)
        print(f"Uninstaller ready: {dst}")


UNINSTALLER_SOURCE = r"""
import os, sys, shutil, winreg

APP_NAME = "TextModifier"

def remove_startup():
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_SET_VALUE,
        )
        winreg.DeleteValue(key, APP_NAME)
        winreg.CloseKey(key)
        print("Removed from startup.")
    except FileNotFoundError:
        print("No startup entry found.")
    except Exception as e:
        print(f"Startup removal error: {e}")

def remove_files():
    here = os.path.dirname(os.path.abspath(sys.executable))
    for name in ("TextModifier.exe", "hotkey_config.json", "textmodifier.log"):
        p = os.path.join(here, name)
        if os.path.exists(p):
            try:
                os.remove(p)
                print(f"Deleted {name}")
            except Exception as e:
                print(f"Could not delete {name}: {e}")

if __name__ == "__main__":
    remove_startup()
    remove_files()
    input("Uninstall complete. Press Enter to exit...")
"""


def main():
    python_cmd = ensure_python()

    packages = [
        "pyperclip",
        "pyinstaller",
        "translate",
        "sympy",
        "qrcode[pil]",
        "pywin32",
        "pillow",
        "pynput",
    ]
    for pkg in packages:
        ensure_package(pkg, python_cmd)

    # Kill any currently-running old exe so files can be replaced
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", "TextModifier.exe"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass

    remove_old_ahk_startup()

    build_exe(python_cmd)
    build_uninstaller(python_cmd)

    exe_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "TextModifier.exe"
    )

    answer = input("Add TextModifier to Windows startup? (y/n): ").strip().lower()
    if answer == "y":
        add_to_startup(exe_path)

    print("\n✅ Installation complete.")
    print(f"   Run:         {exe_path}")
    print(
        f"   Uninstall:   {os.path.join(os.path.dirname(exe_path), 'UninstallTextModifier.exe')}"
    )


if __name__ == "__main__":
    main()
