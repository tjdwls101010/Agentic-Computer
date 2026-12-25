"""Stands in for computer.macos.Mac with an app made of plain data, so the rules of computer.steps can be checked without a screen. That the real one keeps the same promises is what test_driving.py checks."""
import itertools
from dataclasses import replace

from computer.macos import App, Back, Element, Picture, Refused, Screen, Window

_ids = itertools.count(1000)


def el(role: str, name: str = "", *children, **more) -> list[Element]:
    """An element and what is inside it, flat and in order."""
    can = more.pop("can", ("press",) if role in ("Button", "CheckBox", "MenuItem", "PopUpButton") else ("select",) if role == "Row" else ())
    top = Element(more.pop("id", next(_ids)), role, name, **more)
    ABILITIES[top.id] = set(can)
    return [top, *(replace(inner, depth=inner.depth + 1) for child in children for inner in child)]


ABILITIES: dict[int, set] = {}


class FakeMac:
    def __init__(self, *content, title="창", clock=None, running=("앱",), **screen):
        self.clock = clock
        self.calls: list[tuple] = []
        self.on: dict = {}  # an element's id, or a call's name -> what happens then
        self.later: list[tuple[float, object]] = []
        self.forward = False
        self.answers = True
        self.ignores_keys_behind = self.web_inside = False
        self.closed = 0
        self.apps = [name if isinstance(name, App) else App(1, name, f"/Applications/{name}.app") for name in running]
        self.windows = {1: title}
        self.contents = {1: el("Window", title, *content)}
        self.current = 1
        self.chosen = None
        self.screen_facts = screen
        self.bar: list[Element] = []
        self.bars: dict = {}
        self.text_seen_after = 0.0
        self.focused_id = None

    # What the tests change

    def put(self, *content, window=1):
        self.contents[window] = el("Window", self.windows[window], *content)

    def change(self, element: int, **more):
        for window, content in self.contents.items():
            self.contents[window] = [replace(each, **more) if each.id == element else each for each in content]
        self.bar = [replace(each, **more) if each.id == element else each for each in self.bar]

    def at(self, element: int) -> Element:
        return next(each for each in [*itertools.chain(*self.contents.values()), *self.bar, *self.screen_facts.get("icons", ())] if each.id == element)

    def done(self, *names) -> list[tuple]:
        return [call for call in self.calls if call[0] in names]

    def _do(self, name, *what):
        self.calls.append((name, *what))
        for key in (name, what[0] if what and isinstance(what[0], int) else None):
            if key in self.on:
                self.on[key]()

    def _tick(self, seconds):
        self.clock.now += seconds
        for due in [each for each in self.later if each[0] <= self.clock.now]:
            self.later.remove(due)
            due[1]()

    # What computer.steps calls

    def find(self, name):
        return [app for app in self.apps if app.name == name or app.path == name]

    def start(self, name):
        self._do("start", name)
        return App(1, name, f"/Applications/{name}.app")

    def attach(self, app):
        self.calls.append(("attach", app.pid))

    def screen(self):
        self._tick(0.005)
        current = self.chosen if self.chosen in self.windows else self.current
        return Screen(front=self.forward, windows=tuple(Window(number, title, number == current) for number, title in self.windows.items()), elements=tuple(self.contents.get(current, ())), **self.screen_facts)

    def menu_bar(self):
        self._tick(0.005)
        return tuple(self.bar)

    def focused(self):
        return self.at(self.focused_id) if self.focused_id else None

    def look(self, element):
        return self.at(element)

    def abilities(self, element):
        return ABILITIES.get(element, set())

    def use_window(self, window):
        self.chosen = window

    def press(self, element):
        self._do("press", element)
        return self.answers

    def select(self, element):
        self._do("select", element)
        self.change(element, states=("selected",))
        return True

    def focus(self, element):
        self._do("focus", element)
        self.change(element, states=("focused",))
        self.focused_id = element
        return True

    def write(self, element, value):
        self._do("write", element, value)
        if element not in self.on:
            self.change(element, value=value)
        return True

    def cancel(self, element):
        self._do("cancel", element)
        return True

    def scroll_bars(self, element):
        return self.bars.get(element, {})

    def scroll_to(self, element, axis, at):
        self._do("scroll_to", element, axis, at)
        self.bars[element] = {**self.bars[element], axis: (at, self.bars[element][axis][1])}

    def resize(self, window, width, height):
        self._do("resize", window, width, height)
        return max(width, 200), max(height, 200)

    def type(self, text):
        self._do("type", text, "front" if self.forward else "behind")

    def key(self, name, modifiers=(), hold=0):
        self._do("key", name, frozenset(modifiers), hold)

    def front(self):
        if not self.forward:
            self.forward = True
            self._do("front")

    def point(self, kind, places, modifiers=(), amount=0):
        self._do("point", kind, places, frozenset(modifiers), amount)

    def wheel(self, place, right, down, to_end=False):
        self._do("wheel", place, right, down, to_end)

    def drop(self, path, place):
        self._do("drop", path, place)

    def capture(self, path):
        self._do("capture", path)
        return Picture(1200, 800, 2.0, 0, 0, 0)

    def pause(self, seconds):
        self._tick(seconds)

    def back(self):
        self._do("back")
        was, self.forward = self.forward, False
        return Back(1.5, "원래 앱") if was else Back()

    def close(self):
        self.closed += 1
        return self.back() if self.forward else Back()


__all__ = ["App", "FakeMac", "Refused", "el"]
