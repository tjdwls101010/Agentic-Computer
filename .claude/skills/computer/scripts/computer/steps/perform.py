"""How each step is carried out. The route that leaves the app behind the others comes first, and real input with the app in front only where that one does not work."""
import os
import time

from ..macos import Element, Mac, Refused, Screen
from .names import NotFound, find, find_icon, find_menu_item, find_window, item_with_shortcut
from .view import TEXT_FIELDS, Node, View, plain

COMES_ALIVE = 1.2  # an app just brought forward needs a moment before what acts on its active window is enabled
TAKES_TEXT = 1.0  # how long a field may take to show what was typed, before it counts as not having taken it
MENU_CLOSES = 1.0
APPEARS = 0.8
STAYS_SILENT = 6
TOGGLES = frozenset({"CheckBox", "RadioButton", "DisclosureTriangle", "Switch"})
READ_ONLY = frozenset({"see", "menus", "shot", "wait", "window"})
RUNS_ALONG = {"up": "vertical", "down": "vertical", "top": "vertical", "bottom": "vertical", "left": "horizontal", "right": "horizontal"}


class Performer:
    def __init__(self, mac: Mac):
        self.mac = mac
        self.in_front = False
        self.chosen: int | None = None  # the window a step named, while that is worked in
        self.windows_at_choice: set[int] = set()

    # Looking

    def view(self) -> View:
        view = self._answered()
        if self.chosen and self._choice_is_over(view.screen):
            self.chosen = None
            self.mac.use_window(None)
            view = self._answered()
        return view

    def _answered(self) -> View:
        """An app that stops answering halfway leaves a reading in which most of it seems to be gone."""
        end = time.monotonic() + STAYS_SILENT
        while (screen := self.mac.screen()).silent and time.monotonic() < end:
            self.mac.pause(0.2)
        return View(screen)

    def _choice_is_over(self, screen: Screen) -> bool:
        """A chosen window is worked in until it closes or a new one opens, which is then what the app is about."""
        now = {window.id for window in screen.windows}
        return screen.running and (not any(window.current for window in screen.windows) or bool(now - self.windows_at_choice))

    def _find(self, target: str, view: View | None = None) -> Node:
        """What the step before opened can take a moment to appear, so a name gets one before it counts as wrong."""
        end = time.monotonic() + APPEARS
        view = view or self.view()
        while True:
            try:
                return find(view, target)
            except NotFound as problem:
                missing = problem
            if time.monotonic() > end:
                break
            self.mac.pause(0.1)
            view = self.view()
        raise NotFound(f"{missing}{self._where_else(view, target)}") from None

    def _where_else(self, view: View, target: str) -> str:
        for window in [window for window in view.screen.windows if not window.current][:6]:
            self.mac.use_window(window.id)
            other = View(self.mac.screen())
            self.mac.use_window(self.chosen)
            try:
                find(other, target)
            except NotFound:
                continue
            except Refused:
                pass
            return f'; it is in window "{window.title}", and window:TITLE works there'
        for area in (node for node in view.nodes if node.role == "ScrollArea"):
            if any(at < 0.999 and page for at, page in self.mac.scroll_bars(area.id).values()):
                return "; a list here is not scrolled to its end, and some apps name only the rows on screen"
        return ""

    def _again(self, seconds: float, look):
        """Repeats look until it returns something, for at most this long; the last try may raise."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                if found := look():
                    return found
            except Refused:
                pass
            self.mac.pause(0.1)
        return look()

    def forward(self) -> None:
        self.mac.front()
        self.in_front = True

    # Steps. Each returns what was done, or raises Refused with why not.

    def press(self, target: str) -> str:
        node = self._find(target)
        if node.has("disabled"):
            node = self._enabled(target)
        return self._press(node, target)

    def _enabled(self, target: str) -> Node:
        """An app behind another reads some controls as disabled that are not, so only the app in front can tell."""
        self.forward()

        def look():
            node = self._find(target)
            return None if node.has("disabled") else node
        if node := self._again(COMES_ALIVE, look):
            return node
        raise Refused(f"{target} is disabled, also with the app in front")

    def _press(self, node: Node, target: str) -> str:
        for holder in [node, *node.ancestors()]:
            if holder.role in ("Window", "Sheet", "Popover"):
                break
            can = self.mac.abilities(holder.id)
            which = "" if holder is node else f" the {holder.label()} around it"
            if "press" in can:
                try:
                    answered = self.mac.press(holder.id)
                except Refused:
                    break
                if holder.role == "MenuItem":
                    self._menu_closed(holder)
                return f"pressed{which}" + ("" if answered else " (the app did not answer)")
            if holder.role == "Row" and "select" in can and self._select(holder):
                return f"selected{which}"
        if node.role in TEXT_FIELDS:
            return self._focus(node, target)
        for holder in [node, *node.ancestors()]:
            if holder.role in ("Cell", "Image", "Group") and "select" in self.mac.abilities(holder.id) and self._select(holder):
                return f"selected the {holder.label()}"
        self.point("click", [target])
        return "clicked with the pointer (it takes no press)"

    def _menu_closed(self, item: Node) -> None:
        """A menu flashes the chosen item before it closes, and the app acts only then; a step sent earlier would overtake it."""
        end = time.monotonic() + MENU_CLOSES
        while time.monotonic() < end:
            screen = self.mac.screen()
            if not screen.running or not any(element.id == item.id for element in screen.elements):
                return
            self.mac.pause(0.04)

    def _select(self, row: Node) -> bool:
        try:
            self.mac.select(row.id)
        except Refused:
            return False
        for holder in row.ancestors():
            if holder.role in ("Outline", "Table", "List", "Browser"):
                # A click on a row also gives its list the focus, which is what makes the arrow keys work there.
                try:
                    self.mac.focus(holder.id)
                except Refused:
                    pass
                break
        return self._soon(lambda: "selected" in self.mac.look(row.id).states)

    def _soon(self, check, seconds: float = 0.4) -> bool:
        end = time.monotonic() + seconds
        while not (done := check()) and time.monotonic() < end:
            self.mac.pause(0.04)
        return done

    def menu(self, path: list[str]) -> str:
        def look():
            item = find_menu_item(self.mac.menu_bar(), path)
            return None if "disabled" in item.states else item
        try:
            item = look()
        except NotFound:
            item = None
        if not item:
            self.forward()
            item = self._again(COMES_ALIVE, look)
        if not item:
            raise Refused(f'"{path[-1]}" is disabled, also with the app in front')
        answered = self.mac.press(item.id)
        return f'chose "{item.name}"' + ("" if answered else " (the app did not answer)")

    def click(self, kind: str, targets: list, modifiers=frozenset(), amount: float = 0) -> str:
        return self.point(kind, targets, modifiers, amount)

    doubleclick = rightclick = hover = drag = longpress = pinch = rotate = click

    def type(self, text: str) -> str:
        if self.mac.ignores_keys_behind:
            self.forward()
        field = self.mac.focused()
        readable = field is not None and field.role in TEXT_FIELDS and not isinstance(field.value, float | int) and "\n" not in text
        self.mac.type(text)
        if not readable:
            return "sent, not confirmed" + ("" if field else "; the app names no focused element")
        before = field.value or ""
        if self._soon(lambda: self._value(field) != before, TAKES_TEXT):
            return "typed"
        if "secure" in field.states:
            return "sent, not confirmed (what it holds cannot be read)"
        if self.in_front or self.mac.screen().front:
            raise Refused(f"the focused {Node(field, None).label()} did not change")
        self.forward()
        try:
            self.mac.focus(field.id)
        except Refused:
            pass  # it had the focus already
        self.mac.pause(0.1)
        # Once more only if nothing arrived meanwhile, or the text would be there twice.
        if self._value(field) == before:
            self.mac.type(text)
            if not self._soon(lambda: self._value(field) != before, TAKES_TEXT):
                raise Refused(f"the focused {Node(field, None).label()} did not change")
        return "typed (it took no keys from behind)"

    def _value(self, element: Element) -> str | float:
        return self.mac.look(element.id).value or ""

    def key(self, name: str, modifiers: frozenset[str]) -> str:
        if modifiers - {"shift"}:
            item = item_with_shortcut(self.mac.menu_bar(), modifiers, name)
            if item and "disabled" not in item.states:
                self.mac.press(item.id)
                return f'chose the menu item with that shortcut, "{item.name}"'
        if modifiers - {"shift"} or self.mac.ignores_keys_behind:
            self.forward()
        self.mac.key(name, modifiers)
        return "sent"

    def hold(self, name: str, seconds: float) -> str:
        self.forward()
        self.mac.key(name, hold=seconds)
        return f"held for {seconds:g}s"

    def focus(self, target: str) -> str:
        return self._focus(self._find(target), target)

    def _focus(self, node: Node, target: str) -> str:
        def focused():
            return "focused" in self.mac.look(node.id).states

        for attempt in range(2):
            if attempt:
                self.forward()
            try:
                self.mac.focus(node.id)
            except Refused:
                continue
            if self._soon(focused):
                return "focused"
        self.point("click", [target])
        if self._soon(focused):
            return "focused with a click"
        raise Refused("it does not take the focus")

    def set(self, target: str, value: str) -> str:
        node = self._find(target)
        if node.has("disabled"):
            node = self._enabled(target)
        now = node.element.value
        if node.role in TOGGLES:
            return self._set_toggle(node, target, value)
        if node.role in ("PopUpButton", "MenuButton"):
            return self._set_popup(node, value)
        if isinstance(now, float | int):
            try:
                wanted: str | float = float(value)
            except ValueError:
                raise Refused(f"it holds a number, now {node.value}") from None
        else:
            wanted = value
            try:
                self.mac.focus(node.id)
            except Refused:
                pass
        self.mac.write(node.id, wanted)
        if node.has("secure"):
            return "set, not confirmed (what it holds cannot be read)"

        def arrived():
            got = self.mac.look(node.id).value
            return abs(got - wanted) < 1e-6 * max(1, abs(wanted)) if isinstance(wanted, float) and isinstance(got, float | int) else plain(str(got or "")) == plain(str(wanted)) and len(str(got or "")) == len(str(wanted))
        if self._soon(arrived):
            return "set"
        left = Node(self.mac.look(node.id), None)
        raise Refused(f"it now holds {left.value!r}, not {value!r}")

    def _set_toggle(self, node: Node, target: str, value: str) -> str:
        if value not in ("0", "1"):
            raise Refused("it is on or off; write 1 or 0")
        if node.value == value:
            return f"already {value}; not pressed"
        did = self._press(node, target)
        if not self._soon(lambda: Node(self.mac.look(node.id), None).value == value, 1.0):
            raise Refused(f"{did}, but it still reads {Node(self.mac.look(node.id), None).value or 'nothing'}")
        return f"set ({did})"

    def _set_popup(self, node: Node, value: str) -> str:
        if plain(node.value) == plain(value):
            return f'already "{node.value}"; not pressed'
        self.mac.press(node.id)

        def items():
            nodes = [other for other in self.view().nodes if other.role == "MenuItem" and other.name]
            own = [item for item in nodes if any(above.id == node.id for above in item.ancestors())]
            return own or nodes  # some buttons open their menu apart from themselves
        offered = self._again(1.0, items)
        chosen = next((item for item in offered if plain(item.name) == plain(value)), None)
        if not chosen or chosen.has("disabled"):
            for menu in {item.parent for item in offered if item.parent}:
                self.mac.cancel(menu.id)
            raise Refused(f'it does not offer "{value}"; it offers: ' + " | ".join(item.name + (" (disabled)" if item.has("disabled") else "") for item in offered))
        self.mac.press(chosen.id)
        self._menu_closed(chosen)
        if node.role == "PopUpButton" and not self._soon(lambda: plain(Node(self.mac.look(node.id), None).value) == plain(value), 1.0):
            raise Refused(f'"{chosen.name}" was chosen, but it now reads "{Node(self.mac.look(node.id), None).value}"')
        return "set"

    def point(self, kind: str, targets: list, modifiers=frozenset(), amount: float = 0) -> str:
        self.forward()
        view = self.view()
        places = [target if isinstance(target, tuple) else self._find(target, view).id for target in targets]
        self.mac.point(kind, places, modifiers, amount)
        return {"hover": "the pointer is on it", "drag": "dragged", "pinch": "pinched", "rotate": "turned"}.get(kind, "clicked" if kind != "longpress" else f"pressed for {amount:g}s")

    def drop(self, file: str, target) -> str:
        path = os.path.abspath(os.path.expanduser(file))
        if not os.path.exists(path):
            raise Refused(f"there is no file {path}")
        self.mac.drop(path, target if isinstance(target, tuple) else self._find(target).id)
        return "dropped"

    def icon(self, target: str) -> str:
        icon = find_icon(self.view().icons, target)
        self.mac.press(icon.id)
        return f'pressed "{icon.name}"'

    def scroll(self, target: str, way: str) -> str:
        view = self.view()
        axis = RUNS_ALONG[way]
        onward, to_end = way in ("down", "bottom", "right"), way in ("top", "bottom")
        area, bars = self._scrollable(view, target, axis)
        if not bars:
            return self._scroll_by_wheel(view, target, area, way)
        at, page = bars[axis]
        if (at >= 0.999) if onward else (at <= 0.001):
            return f"it is already at the {'end' if onward else 'start'}"
        goal = (1.0 if onward else 0.0) if to_end else min(1.0, max(0.0, at + (1 if onward else -1) * (page * 0.9 or 0.25)))
        for _ in range(6):
            self.mac.scroll_to(area.id, axis, goal)
            self.mac.pause(0.1)
            now, now_page = self.mac.scroll_bars(area.id).get(axis, (goal, page))
            # Lists that make their rows as they come into view grow while they are scrolled, which moves the end away.
            if abs(now - goal) < 0.001 and (goal not in (0.0, 1.0) or now_page == page):
                break
            page = now_page
        return "scrolled to the end" if now >= 0.999 else "scrolled to the start" if now <= 0.001 else f"scrolled to {now:.0%}"

    def _scrollable(self, view: View, target: str, axis: str) -> tuple[Node | None, dict]:
        if target:
            named = self._find(target, view)
            areas = [node for node in [named, *named.ancestors()] if node.role == "ScrollArea"]
        else:
            areas = sorted((node for node in view.nodes if node.role == "ScrollArea"), key=lambda node: -node.element.frame[2] * node.element.frame[3])
        for area in areas:
            bars = self.mac.scroll_bars(area.id)
            if axis in bars:
                return area, bars
        return (areas[0] if areas else None), {}

    def _scroll_by_wheel(self, view: View, target: str, area: Node | None, way: str) -> str:
        page = next((node for node in view.nodes if node.role == "WebArea"), None)
        over = self._find(target, view) if target else area or page or next(iter(view.nodes), None)
        if not over:
            raise Refused("there is nothing here to scroll")
        self.forward()
        width, height = (area or page or view.nodes[0]).element.frame[2:]
        right, down = {"up": (0, -height), "down": (0, height), "top": (0, -height), "bottom": (0, height), "left": (-width, 0), "right": (width, 0)}[way]
        before = {node.id: node.element.frame for node in view.nodes}
        self.mac.wheel(over.id, right * 0.9, down * 0.9, to_end=way in ("top", "bottom"))

        def moved():
            return any(before.get(node.id, node.element.frame) != node.element.frame for node in self.view().nodes)
        return "scrolled with the wheel" if self._soon(moved, 0.6) else "turned the wheel, but nothing moved; it can be at its end already"

    def size(self, width: int, height: int) -> str:
        window = next((window for window in self.view().screen.windows if window.current), None)
        if not window:
            raise Refused("there is no window to resize")
        self.mac.resize(window.id, width, height)
        self.mac.pause(0.15)  # the app applies its own limits a moment later
        got = self.mac.resize(window.id, width, height)
        return f"now {got[0]}x{got[1]}" + ("" if got == (width, height) else ", the closest the app allows")

    def window(self, title: str) -> str:
        windows = self.view().screen.windows
        chosen = find_window(windows, title)
        self.windows_at_choice = {window.id for window in windows}
        self.chosen = chosen.id
        self.mac.use_window(chosen.id)
        return f'working in "{chosen.title}"' + (" (it is minimized)" if chosen.minimized else "")

    def front(self) -> str:
        self.forward()
        return "in front until this call ends"

    def shot(self, file: str) -> str:
        path = os.path.abspath(os.path.expanduser(file))
        if not os.path.isdir(os.path.dirname(path)):
            raise Refused(f"there is no folder {os.path.dirname(path)}")
        got = self.mac.capture(path)
        corner = f", then add {got.left:g},{got.top:g}" if got.left or got.top else ""
        lost = f"; {got.missed} menu or popover windows could not be captured" if got.missed else ""
        return f"saved, {got.width}x{got.height}; for the X,Y of a point in it, divide by {got.scale:.3g}{corner}{lost}"

    def menus(self, only: str) -> list[str]:
        bar = self.mac.menu_bar()
        titles = [item.name for item in bar if item.depth == 0]
        if not only:
            return titles
        if not any(plain(title) == plain(only) for title in titles):
            raise Refused(f'no menu is called "{only}"; there: ' + " | ".join(titles))
        lines, inside = [], False
        for item in bar:
            if item.depth == 0:
                inside = plain(item.name) == plain(only)
            elif inside and item.role == "MenuItem" and item.name:
                states = [state for state in item.states if state == "disabled"] + ([item.mark] if item.mark else [])
                keys = "  " + "+".join([name for name in ("ctrl", "alt", "shift", "cmd") if name in item.shortcut[0]] + [item.shortcut[1]]) if item.shortcut else ""
                lines.append("  " * (item.depth // 2 - 1) + item.name + "".join(f" ({state})" for state in states) + keys)
        if any("(disabled)" in line for line in lines) and not self.mac.screen().front:
            lines.append("(items that act on the active window read as disabled while the app is behind; put front before this step for their real state)")
        return lines
