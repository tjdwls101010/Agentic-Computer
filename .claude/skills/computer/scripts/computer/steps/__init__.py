"""The two things a caller can do with a Mac app: see it, and do steps in it.

`see` and `do` write lines for a reader to the given function and return the exit status. What a step may be, and how it is written, is checked by the caller before `do` is given any."""
import time
from dataclasses import dataclass, field

from ..macos import CHARACTER_KEYS, KEY_NAMES, MODIFIERS, App, Back, Mac, OutOfTime, Refused, Unavailable
from .perform import READ_ONLY, Performer
from .view import View, changes, shorten, MOST_LINES

DONE, FAILED, UNAVAILABLE, OUT_OF_TIME = 0, 1, 3, 4
LONGEST_WAIT = 10
SETTLES_AFTER, SETTLES_WITHIN = 0.35, 1.2

VERBS = frozenset({
    "press", "menu", "type", "key", "focus", "set", "click", "doubleclick", "rightclick", "hover", "drag", "drop", "longpress", "hold", "pinch", "rotate", "icon", "wait", "see", "menus", "shot", "scroll", "size", "window", "front",
})
__all__ = ["CHARACTER_KEYS", "KEY_NAMES", "LONGEST_WAIT", "MODIFIERS", "VERBS", "Interrupted", "Step", "Unavailable", "do", "see"]


class Interrupted(BaseException):
    """Raised by the caller's signal handler; `do` puts things back and says how far it got."""

    def __init__(self, signal: int):
        super().__init__(signal)
        self.signal = signal


@dataclass(frozen=True)
class Step:
    text: str  # as it was written
    verb: str  # one of VERBS
    arguments: dict = field(default_factory=dict)  # by the names the verb's method in Performer takes


def _the_app(mac: Mac, name: str, start: bool) -> tuple[App, bool]:
    found = mac.find(name)
    if len(found) > 1:
        raise Unavailable(f'{len(found)} running apps go by "{name}"; give the path of one, or quit the others:\n' + "\n".join(f"  {app.path} (pid {app.pid})" for app in found))
    if found:
        return found[0], False
    if not start:
        raise Unavailable(f'no running app goes by "{name}"; do starts one that is installed')
    return mac.start(name), True


def _first_look(performer: Performer, app: App, started: bool) -> View:
    """Waits for what a new app, or a web page asked for its elements the first time, takes a moment to show."""
    end = time.monotonic() + (5 if started else 2)
    while True:
        view = performer.view()
        page = [node for node in view.nodes if node.role == "WebArea"]
        there = view.screen.windows or view.icons or not started
        ready = all(node.children for node in page) if page else there and not (performer.mac.web_inside and view.screen.windows)
        if ready or time.monotonic() > end:
            return view
        performer.mac.pause(0.1)


def _about(app: App) -> list[str]:
    return ["running since before this build; quit it to test the new one"] if app.stale else []


def see(name: str, only: str, say, mac: Mac | None = None) -> int:
    """mac stands in for the real one in tests."""
    mac = mac or Mac()
    try:
        app, _ = _the_app(mac, name, start=False)
        mac.attach(app)
        view = _first_look(Performer(mac), app, False)
        for line in _about(app) + view.text(only):
            say(line)
        return DONE
    except Refused as problem:
        raise Unavailable(str(problem)) from None
    finally:
        mac.close()


def do(name: str, steps: list[Step], say, mac: Mac | None = None) -> int:
    mac = mac or Mac()
    at = 0
    try:
        app, started = _the_app(mac, name, start=True)
        mac.attach(app)
        for line in _about(app):
            say(line)
        if started:
            say(f"started {app.path}")
        run = _Run(Performer(mac), app, started, say)
        status = DONE
        for at, step in enumerate(steps, 1):
            if not run.step(step):
                status = FAILED
                if at < len(steps):
                    say(f"stopped at step {at} of {len(steps)}; {_the_rest(at, len(steps))}")
                break
        _say_back(mac.back(), say)
        run.say_open_menu()
        return status
    except OutOfTime as problem:
        say(_stopped(at, steps))
        say("the app may stay in front for 15s in one call, and that is over")
        _say_back(problem.back, say)
        return OUT_OF_TIME
    except Interrupted as problem:
        back = mac.close()
        if at:
            say(_stopped(at, steps))
        _say_back(back, say)
        return 128 + problem.signal
    except Refused as problem:  # outside any step
        raise Unavailable(str(problem)) from None
    finally:
        mac.close()


def _the_rest(at: int, count: int) -> str:
    return f"step {count} did not run" if at + 1 == count else f"steps {at + 1}-{count} did not run"


def _stopped(at: int, steps: list[Step]) -> str:
    line = f"stopped during step {at} of {len(steps)} ({steps[at - 1].text}), which may have taken effect"
    return line + (f"; {_the_rest(at, len(steps))}" if at < len(steps) else "")


def _say_back(back: Back, say) -> None:
    if back.seconds is not None:
        say(f"in front for {back.seconds:.1f}s; " + (f"{back.front} had come to the front since, so nothing was put back" if back.moved_on else f"{back.front} is in front again"))


class _Run:
    """The steps of one call, each seen against what the one before it left."""

    def __init__(self, performer: Performer, app: App, started: bool, say):
        self.performer, self.mac, self.app, self.say = performer, performer.mac, app, say
        self.last = _first_look(performer, app, started)
        self.asked_before = {window for window, _ in self.last.screen.permission}

    def step(self, step: Step) -> bool:
        """Runs one step and says what came of it; False when the call has to stop there."""
        began = time.monotonic()
        try:
            if self.app.asks_the_person and step.verb not in READ_ONLY:
                raise Refused("this window asks whether a person agrees, so it is only read here; the person has to answer it")
            if not self.last.screen.running:
                raise Refused("the app is no longer running")
            if step.verb == "wait":
                return self._wait(step, began)
            if step.verb in ("see", "menus"):
                if step.verb == "see":
                    self.last = self._view()  # what it shows is not the next step's doing
                    lines = self.last.text(**step.arguments)
                else:
                    lines = self.performer.menus(**step.arguments)
                self.say(step.text)
                for line in shorten(lines, MOST_LINES + 10, "narrow it with menus:NAME or see:FILTER"):
                    self.say("  " + line)
                return True
            did = getattr(self.performer, step.verb)(**step.arguments)
        except Refused as problem:
            self._say_failure(step, str(problem))
            return False
        if step.verb in ("shot", "window", "front"):
            self.say(f"{step.text} -> {did}")
            if step.verb != "shot":
                self.last = self._view()
            return True
        view, settled = self._settle()
        self.say(f"{step.text} -> {did}{', in front' if self.performer.in_front else ''} ({time.monotonic() - began:.1f}s{'' if settled else '; still changing'})")
        return self._say_changes(view)

    def _view(self) -> View:
        return self.performer.view()

    def _settle(self) -> tuple[View, bool]:
        """Reads until two readings agree. An app that has not reacted yet also reads the same twice, so agreement counts only after a change or a while."""
        began = time.monotonic()
        previous = None
        while True:
            self.mac.pause(0.06)
            view = self._view()
            waited = time.monotonic() - began
            if previous and view.same_as(previous) and (not view.same_as(self.last) or waited > SETTLES_AFTER):
                return view, True
            if waited > SETTLES_WITHIN:
                return view, False
            previous = view

    def _say_changes(self, view: View) -> bool:
        """Says what changed since the last step; False when a system window now waits for the person."""
        if not view.screen.running:
            self.say("  the app quit")
        elif view.screen.silent:
            self.say("  the app stopped answering, so what changed is not known")
            return not self._say_permission(view)
        else:
            for line in changes(self.last, view):
                self.say("  " + line)
        self.last = view
        return not self._say_permission(view)

    def _say_permission(self, view: View) -> bool:
        new = [asks for window, asks in view.screen.permission if window not in self.asked_before]
        for asks in new:
            self.say(f"a macOS permission window is open ({asks}); it needs the person")
        return bool(new)

    def _say_failure(self, step: Step, why: str) -> None:
        self.say(f"{step.text} -> FAILED: {why}")
        try:
            self._say_permission(self._view())
        except Refused:
            pass

    def _wait(self, step: Step, began: float) -> bool:
        seconds, text, gone = (step.arguments.get(name) for name in ("seconds", "text", "gone"))
        if seconds is not None:
            self.mac.pause(seconds)
            view = self._view()
        else:
            while (view := self._view()).holds(text) == bool(gone):
                if time.monotonic() - began > LONGEST_WAIT or not view.screen.running:
                    self._say_failure(step, f'"{text}" is ' + ("still there" if gone else "not there") + f" after {time.monotonic() - began:.0f}s")
                    return False
                self.mac.pause(0.1)
        self.say(f"{step.text} -> {time.monotonic() - began:.1f}s")
        if view.same_as(self.last):
            return not self._say_permission(view)
        return self._say_changes(view)

    def say_open_menu(self) -> None:
        if not self.last.screen.running:
            return
        view = self._view()
        items = [node.name for node in view.nodes if node.role == "MenuItem" and node.name]
        if items:
            self.say("a menu is still open: " + " | ".join(shorten(items, 12, "see lists them")) + "; press: one of them, or key:escape closes it")
