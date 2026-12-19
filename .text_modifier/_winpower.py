import subprocess


def hibernate():
    r = subprocess.run(["shutdown", "/h"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(
            r.stderr.decode(errors="ignore").strip()
            or "Hibernation is not enabled on this machine"
        )
