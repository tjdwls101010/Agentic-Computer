"""One Mac app, read and operated through macOS. Everything macOS names or numbers its own way (accessibility attributes, key codes, screen coordinates) stays inside this unit; positions given out and taken in count from the current window's top left corner.

It carries out what it is told and says what came of it. Which control is meant, and which of several routes to try, is decided by its caller."""
import json
import os
import select
import subprocess
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .build import BuildError, driver as _driver

SANDBOX_HINT = "If this shell runs in a sandbox, that can be the cause: the command needs to run outside it."

_KEY_CODES = {
    "return": 36, "tab": 48, "space": 49, "delete": 51, "forwarddelete": 117, "escape": 53,
    "left": 123, "right": 124, "down": 125, "up": 126, "home": 115, "end": 119, "pageup": 116, "pagedown": 121,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111,
}
_CHARACTER_CODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22,
    "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44,
    "n": 45, "m": 46, ".": 47, "`": 50,
}
_SHIFTED = dict(zip('!@#$%^&*()_+{}|:"<>?~', "1234567890-=[]\\;',./`"))

KEY_NAMES = frozenset(_KEY_CODES)
CHARACTER_KEYS = frozenset(_CHARACTER_CODES) | frozenset(_SHIFTED)
MODIFIERS = ("cmd", "shift", "alt", "ctrl")


class Unavailable(Exception):
    """Nothing can be operated at all: no app, no permission, no helper."""


class Refused(Exception):
    """This one action did not happen; the message says why."""


class OutOfTime(Exception):
    """The app had been in front for as long as one call may keep it there, so the helper put things back and ended."""

    def __init__(self, back: "Back"):
        super().__init__("in front too long")
        self.back = back


@dataclass(frozen=True)
class App:
    pid: int
    name: str
    path: str
    bundle: str = ""
    stale: bool = False  # its file is newer than the running process

    @property
    def asks_the_person(self) -> bool:
        """macOS shows its password and permission windows through these, to learn whether a person agrees."""
        return self.bundle in ("com.apple.SecurityAgent", "com.apple.UserNotificationCenter")


@dataclass(frozen=True)
class Element:
    id: int
    role: str
    name: str = ""
    value: str | float | None = None
    states: tuple[str, ...] = ()  # disabled, focused, selected, expanded, secure
    depth: int = 0
    frame: tuple[int, int, int, int] = (0, 0, 0, 0)
    mark: str = ""
    shortcut: tuple[frozenset[str], str] | None = None
    unread: int = 0  # rows that exist but were left out because they are not on screen


@dataclass(frozen=True)
class Window:
    id: int
    title: str
    current: bool = True
    minimized: bool = False


@dataclass(frozen=True)
class Screen:
    """What the app shows now: its windows, the elements of the current one with everything open on top of it, and its menu bar icons."""
    running: bool = True
    front: bool = False
    windows: tuple[Window, ...] = ()
    elements: tuple[Element, ...] = ()
    icons: tuple[Element, ...] = ()
    cut: bool = False  # too much to read
    silent: bool = False  # the app stopped answering
    elsewhere: bool = False  # no window here, but one on another desktop space
    permission: tuple[tuple[int, str], ...] = ()  # windows with which macOS asks the person: (number, what it asks)


@dataclass(frozen=True)
class Back:
    """What happened when things were put back. seconds is None when the app was never brought forward."""
    seconds: float | None = None
    front: str = ""
    moved_on: bool = False


@dataclass(frozen=True)
class Picture:
    width: int
    height: int
    scale: float
    left: float
    top: float
    missed: int


def _element(raw: dict) -> Element:
    shortcut = None
    if "key_modifiers" in raw and (raw.get("key") or raw.get("key_code") is not None):
        key = raw.get("key", "")
        named = next((name for name, code in _KEY_CODES.items() if code == raw.get("key_code")), "")
        if (len(key) == 1 and key.isprintable()) or named:
            shortcut = (frozenset(raw["key_modifiers"]), named or key)
    return Element(
        id=raw["id"], role=raw["role"], name=raw["name"], value=raw.get("value"), states=tuple(raw["states"]), depth=raw["depth"], frame=tuple(int(n) for n in raw.get("frame", (0, 0, 0, 0))),
        mark=raw.get("mark", ""), shortcut=shortcut, unread=raw.get("unread", 0),
    )


class Mac:
    """A helper process for the length of one call. Closing it, or this process dying in any way, puts the person's app and pointer back."""

    def __init__(self):
        try:
            path = _driver()
            # Its own session, so that a signal sent to this process group leaves it alive to put things back.
            self._process = subprocess.Popen([str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
        except BuildError as problem:
            raise Unavailable(f"{problem}\n{SANDBOX_HINT}") from None
        except OSError as problem:
            raise Unavailable(f"the helper could not start: {problem.strerror}. {SANDBOX_HINT}") from None
        self._read = b""
        self._window: int | None = None
        self._chromium = False
        if not self._ask("hello")["trusted"]:
            self.close()
            raise Unavailable("no accessibility permission: the person has to allow the app this shell runs in, in System Settings > Privacy & Security > Accessibility. " + SANDBOX_HINT)

    # Finding the app

    def find(self, name: str) -> list[App]:
        """The running apps that go by this name, bundle id or path. Background helpers count only when nothing a person can see does."""
        path = os.path.realpath(os.path.expanduser(name)) if _is_path(name) else None
        wanted = _plain(name)
        found: dict[str, list[App]] = {"regular": [], "accessory": [], "background": []}
        for each in self._ask("apps")["apps"]:
            if path:
                same = os.path.realpath(each["path"]) == path
            else:
                same = wanted in (_plain(each["name"]), _plain(each["bundle"]), _plain(Path(each["path"]).stem))
            if same:
                found[each["kind"]].append(_app(each))
        return next((apps for apps in found.values() if apps), [])

    def start(self, name: str) -> App:
        """Starts the app behind the others."""
        path = os.path.realpath(os.path.expanduser(name)) if _is_path(name) else self._ask("locate", name=name).get("path")
        if not path or not os.path.exists(path):
            raise Unavailable(f'no app called "{name}" is running or installed')
        try:
            return _app(self._ask("launch", path=path)["app"])
        except Refused as problem:
            raise Unavailable(f"{path} could not be started: {problem}") from None

    def attach(self, app: App) -> None:
        self._window = None
        self._chromium = bool(self._ask("attach", pid=app.pid)["chromium"])

    @property
    def ignores_keys_behind(self) -> bool:
        """Chromium drops keys sent to it while another app is in front, without a sign that it did."""
        return self._chromium

    @property
    def web_inside(self) -> bool:
        """The app draws its windows as web pages, whose elements appear only a moment after they are first asked for."""
        return self._chromium

    # Reading

    def screen(self) -> Screen:
        raw = self._ask("screen")
        if not raw["running"]:
            return Screen(running=False)
        return Screen(
            running=True, front=bool(raw["front"]), windows=tuple(Window(w["id"], w["title"], bool(w["current"]), bool(w["minimized"])) for w in raw["windows"]),
            elements=tuple(map(_element, raw["elements"])), icons=tuple(map(_element, raw["icons"])), cut=bool(raw["cut"]), silent=bool(raw["silent"]), elsewhere=bool(raw["elsewhere"]),
            permission=tuple((p["window"], p.get("asks") or p["owner"]) for p in raw["permission"]),
        )

    def menu_bar(self) -> tuple[Element, ...]:
        return tuple(map(_element, self._ask("menu_bar")["elements"]))

    def focused(self) -> Element | None:
        raw = self._ask("focused").get("element")
        return _element(raw) if raw else None

    def look(self, element: int) -> Element:
        return _element(self._act("describe", element)["element"])

    def abilities(self, element: int) -> set[str]:
        """Which of "press" and "select" the element takes without a pointer."""
        return set(self._act("abilities", element)["can"])

    def use_window(self, window: int | None) -> None:
        """Works in this window from here on; None follows whichever window the app itself is working in."""
        self._window = window

    # Acting without a pointer. Each returns False when the app gave no answer, which is not a refusal: it may have taken the action.

    def press(self, element: int) -> bool:
        return bool(self._act("press", element)["answered"])

    def select(self, element: int) -> bool:
        return bool(self._act("select", element)["answered"])

    def focus(self, element: int) -> bool:
        return bool(self._act("focus", element)["answered"])

    def write(self, element: int, value: str | float) -> bool:
        return bool(self._act("write", element, value=value)["answered"])

    def cancel(self, element: int) -> bool:
        return bool(self._act("cancel", element)["answered"])

    def scroll_bars(self, element: int) -> dict[str, tuple[float, float]]:
        """For each of "vertical" and "horizontal" the area can be scrolled along: where it is, from 0 to 1, and how much of that range one page is (0 when not known)."""
        return {axis: (float(bar["at"]), float(bar["page"])) for axis, bar in self._act("scroll_bars", element).items()}

    def scroll_to(self, element: int, axis: str, at: float) -> None:
        self._act("scroll_to", element, axis=axis, at=at)

    def resize(self, window: int, width: int, height: int) -> tuple[int, int]:
        """The size the window took, which the app may have limited."""
        got = self._act("resize", window, width=width, height=height)
        return int(got["width"]), int(got["height"])

    # Keys, to the app's own process

    def type(self, text: str) -> None:
        self._ask("type", text=text)

    def key(self, name: str, modifiers=(), hold: float = 0) -> None:
        if name in _KEY_CODES:
            code, text = _KEY_CODES[name], None
        else:
            plain = _SHIFTED.get(name, name)
            if name != plain:
                modifiers = {*modifiers, "shift"}
            # The character goes along with the key code, or a Korean input source would turn x into ㅌ.
            code, text = _CHARACTER_CODES[plain], None if set(modifiers) - {"shift"} else name
        self._ask("key", code=code, text=text or "", modifiers=sorted(modifiers), hold=hold)

    # Real input, which needs the app in front

    def front(self) -> None:
        """Brings the app forward for the rest of the call, after waiting for a pause in the person's own input."""
        self._ask("front")

    def point(self, kind: str, places: list, modifiers=(), amount: float = 0) -> None:
        """kind: hover, click, doubleclick, rightclick, longpress (amount in seconds), drag, pinch (a factor), rotate (degrees, clockwise). A place is an element's id or an (x, y) pair."""
        self._ask("pointer", kind=kind, places=[_place(place) for place in places], modifiers=sorted(modifiers), amount=amount)

    def wheel(self, place, right: float, down: float, to_end: bool = False) -> None:
        self._ask("wheel", **_place(place), right=right, down=down, to_end=to_end)

    def drop(self, path: str, place) -> None:
        self._ask("drop", path=path, **_place(place))

    # The rest

    def capture(self, path: str) -> Picture:
        got = self._ask("capture", path=path)
        return Picture(int(got["width"]), int(got["height"]), got["scale"], got["left"], got["top"], int(got["missed"]))

    def pause(self, seconds: float) -> None:
        """Waits, but notices at once when the helper has ended the call."""
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if select.select([self._process.stdout], [], [], left)[0]:
                self._stopped(self._line())

    def back(self) -> Back:
        """Puts back the app and the pointer the person had. Nothing is put back when they have moved on themselves."""
        return _back(self._ask("back"))

    def close(self) -> Back:
        """Ends the helper, which puts things back first even if it is in the middle of something."""
        last: dict = {}
        if self._process.stdout.closed:
            return Back()
        try:
            self._process.stdin.close()
        except OSError:
            pass
        while line := self._line():
            if "stopped" in (reply := json.loads(line)):  # a reply to an interrupted request can come before or after it
                last = reply
        self._process.stdout.close()
        self._process.wait()
        return _back(last)

    def _act(self, action: str, element: int, **more) -> dict:
        return self._ask("act", action=action, id=element, **more)

    def _ask(self, op: str, **more) -> dict:
        request = {"op": op, **more}
        if self._window and op != "act":
            request["window"] = self._window
        try:
            self._process.stdin.write(json.dumps(request).encode() + b"\n")
            self._process.stdin.flush()
        except OSError:
            pass  # it has ended; its last line says why
        reply = self._stopped(self._line())
        if "error" in reply:
            raise Refused(reply["error"])
        return reply

    def _stopped(self, line: bytes) -> dict:
        if not line:
            raise Refused("the helper ended unexpectedly; the app may have been left in front")
        reply = json.loads(line)
        if reply.get("stopped") == "limit":
            raise OutOfTime(_back(reply))
        if "stopped" in reply:
            raise Refused(f"the helper was ended from outside ({reply['stopped']})")
        return reply

    def _line(self) -> bytes:
        """Reads by hand rather than through a buffered file, because a signal may interrupt it and the rest must still be readable afterwards."""
        while b"\n" not in self._read:
            more = os.read(self._process.stdout.fileno(), 1 << 16)
            if not more:
                return b""
            self._read += more
        line, self._read = self._read.split(b"\n", 1)
        return line


def _back(raw: dict) -> Back:
    return Back(raw.get("in_front_for"), raw.get("front_now", ""), bool(raw.get("moved_on")))


def _app(raw: dict) -> App:
    return App(int(raw["pid"]), raw["name"] or Path(raw["path"]).stem, raw["path"], raw["bundle"], bool(raw["stale"]))


def _place(place) -> dict:
    return {"id": place} if isinstance(place, int) else {"x": place[0], "y": place[1]}


def _is_path(name: str) -> bool:
    return "/" in name or os.path.exists(name)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()
