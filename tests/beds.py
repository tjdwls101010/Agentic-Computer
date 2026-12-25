"""Builds the testbed apps into .tmp/testbeds and drives them through the real command. What an app received is read from the log it writes itself."""
import hashlib
import os
import plistlib
import shutil
import signal
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).parents[1]
SOURCES = ROOT / "tests/testbeds"
BUILT = ROOT / ".tmp/testbeds"
CLI = ROOT / ".claude/skills/computer/scripts/cli.py"


def _swift(out: Path, *sources: Path) -> None:
    """Compiles only when a source changed."""
    digest = hashlib.sha256(b"".join(source.read_bytes() for source in sources)).hexdigest()
    mark = out.with_name(out.name + ".sha")
    if out.exists() and mark.exists() and mark.read_text() == digest:
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["swiftc", "-O", "-o", str(out), *map(str, sources)], check=True, capture_output=True)
    mark.write_text(digest)


def desk(*words) -> str:
    """The front app, the pointer, the clipboard and the input source, asked without the tool."""
    return subprocess.run([str(BUILT / "desk"), *map(str, words)], capture_output=True, text=True, check=True).stdout.strip()


def wait_until(check, seconds=10):
    end = time.monotonic() + seconds
    while not (found := check()):
        assert time.monotonic() < end, "it did not come about in time"
        time.sleep(0.05)
    return found


class Result:
    def __init__(self, done):
        self.status, self.out, self.err = done.returncode, done.stdout, done.stderr

    def __repr__(self):
        return f"exit {self.status}\n{self.out}{self.err}"


def run(*arguments, timeout=60) -> Result:
    return Result(subprocess.run(["uv", "run", str(CLI), *map(str, arguments)], capture_output=True, text=True, timeout=timeout))


class Bed:
    """One testbed app."""

    def __init__(self, name: str, source: str | None = None):
        self.name = name
        self.path = BUILT / f"{name}.app"
        self.log = BUILT / f"{name}.log"
        self.source = source or name
        self.mark = 0

    def build(self) -> "Bed":
        folder = SOURCES / self.source
        _swift(self.path / "Contents/MacOS" / self.name, folder / "main.swift", SOURCES / "log.swift")
        info = {
            "CFBundleIdentifier": f"test.computer.{self.name}", "CFBundleExecutable": self.name, "CFBundleName": self.name, "CFBundlePackageType": "APPL", "NSHighResolutionCapable": True, "LSMinimumSystemVersion": "15.0",
            "LSAppNapIsDisabled": True,  # how soon a napping app answers depends on the load of the Mac, which is not what is tested
        }
        with open(self.path / "Contents/Info.plist", "wb") as file:
            plistlib.dump(info, file)
        return self

    @property
    def pid(self) -> int:
        found = subprocess.run(["pgrep", "-f", str(self.path / "Contents/MacOS")], capture_output=True, text=True).stdout.split()
        return int(found[0]) if found else 0

    def quit(self) -> None:
        while pid := self.pid:
            os.kill(pid, signal.SIGKILL)
            time.sleep(0.05)

    def start(self) -> "Bed":
        return self._start(["open", "-g", str(self.path)], 'window "')

    def _start(self, command: list[str], shows: str) -> "Bed":
        self.quit()
        self.log.write_text("")
        self.mark = 0
        front = desk("front")
        wait_until(lambda: subprocess.run(command, capture_output=True).returncode == 0)  # refused while the last one is still on its way out
        wait_until(lambda: self.pid and shows in run("see", self.path).out, 30)
        if int(desk("front")) == self.pid:
            desk("activate", front)
            wait_until(lambda: desk("front") == front)
        return self

    def settled(self) -> None:
        """Leaves out what an earlier test still causes."""
        time.sleep(0.3)
        self.received()

    def received(self) -> list[str]:
        """What the app logged since this was last asked."""
        lines = self.log.read_text().splitlines()
        new, self.mark = lines[self.mark:], len(lines)
        return new

    def do(self, *steps, status=0) -> Result:
        done = run("do", self.path, *steps)
        assert done.status == status, done
        return done

    def see(self, *more) -> Result:
        return run("see", self.path, *more)


class ElectronBed(Bed):
    def __init__(self):
        super().__init__("electron")

    def build(self) -> "Bed":
        """The electron package is fetched once and kept; without npm or a network this raises."""
        home = BUILT / "electron-home"
        home.mkdir(parents=True, exist_ok=True)
        for file in (SOURCES / "electron").iterdir():
            shutil.copy(file, home)
        self.path = home / "node_modules/electron/dist/Electron.app"
        if not self.path.exists():
            subprocess.run(["npm", "install", "--no-save", "--no-audit", "--no-fund", "electron@45"], cwd=home, check=True, capture_output=True, timeout=300)
        self.home = home
        return self

    def start(self) -> "Bed":
        return self._start(["open", "-g", "-n", "--env", f"TESTBED_LOG={self.log}", str(self.path), "--args", str(self.home)], "더하기")


def build_desk() -> None:
    _swift(BUILT / "desk", SOURCES / "desk.swift")
