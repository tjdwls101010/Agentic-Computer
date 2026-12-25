"""Compiles the helper once per version of its source, so that a skill copied or updated needs no install step."""
import hashlib
import os
import subprocess
from pathlib import Path

SOURCE = Path(__file__).parent / "driver"
DATA = Path(__file__).parents[3] / "data"
COMMAND = ["/usr/bin/clang", "-fobjc-arc", "-O2", "-framework", "Cocoa", "-framework", "ImageIO", "-sectcreate", "__TEXT", "__info_plist", "Info.plist"]


class BuildError(Exception):
    pass


def driver() -> Path:
    files = sorted(file for file in SOURCE.iterdir() if file.suffix in (".m", ".h", ".plist"))
    digest = hashlib.sha256(" ".join(COMMAND).encode())
    for file in files:
        digest.update(file.name.encode() + b"\0" + file.read_bytes() + b"\0")
    ready = DATA / f"driver-{digest.hexdigest()[:16]}"
    if ready.exists():
        return ready
    # Without the developer tools /usr/bin/clang is a stub that opens an install dialog on the person's screen.
    if subprocess.run(["/usr/bin/xcode-select", "-p"], capture_output=True).returncode != 0:
        raise BuildError("the helper needs Apple's command line tools once, to compile itself; the person can install them with: xcode-select --install")
    partial = DATA / f"partial-{os.getpid()}"
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        made = subprocess.run([*COMMAND, "-o", str(partial), *(str(file) for file in files if file.suffix == ".m")], cwd=SOURCE, capture_output=True, text=True)
        if made.returncode != 0:
            raise BuildError(f"the helper did not compile:\n{made.stderr.strip()}")
        os.replace(partial, ready)
    except OSError as problem:
        raise BuildError(f"the helper could not be written to {DATA}: {problem.strerror}") from None
    finally:
        partial.unlink(missing_ok=True)
    for old in DATA.glob("driver-*"):
        if old != ready:
            old.unlink(missing_ok=True)
    return ready
