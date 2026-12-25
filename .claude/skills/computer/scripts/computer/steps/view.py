"""What a screen looks like in words: one line per element that means something to someone operating the app, and what changed between two of them."""
import re
import unicodedata
from collections import Counter

from ..macos import Element, Screen, Window

LONGEST_TEXT = 80
MOST_LINES = 400
MOST_CHANGES = 50

CONTROLS = frozenset({
    "Button", "CheckBox", "RadioButton", "PopUpButton", "MenuButton", "MenuItem", "TextField", "TextArea", "ComboBox", "Slider", "Incrementor", "DisclosureTriangle", "Row", "Link", "ColorWell",
    "DateTimeArea", "Stepper", "Switch",
})
TEXT_FIELDS = frozenset({"TextField", "TextArea", "ComboBox"})
_SHOWN_UNNAMED = CONTROLS | {"Sheet", "Popover", "Menu", "Table", "Outline", "List", "Browser", "WebArea", "ProgressIndicator", "BusyIndicator"}
_NEVER_SHOWN = frozenset({"ValueIndicator", "Column", "ScrollBar"})
_NAMED_BY_TEXT = CONTROLS - TEXT_FIELDS | {"Cell"}


# Characters that look the same as the ones people and models write.
_LOOKALIKES = str.maketrans({"\n": "⏎", "\u2010": "-", "\u2011": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " ", "\u2009": " ", "\u202f": " "})
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")


def plain(text: str) -> str:
    """The form in which two names count as the same."""
    text = _INVISIBLE.sub("", unicodedata.normalize("NFC", text).translate(_LOOKALIKES)).strip().casefold()
    return re.sub(r"\s*(…|\.\.\.)$", "", text)


def _one_line(text: str) -> str:
    return text.replace("\n", "⏎")


def cut(text: str) -> str:
    text = _one_line(text)
    return text if len(text) <= LONGEST_TEXT else f"{text[:LONGEST_TEXT]}… ({len(text)} characters)"


def _number(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".")


class Node:
    """An element in its place in the tree, with the name it goes by here."""

    def __init__(self, element: Element, parent: "Node | None"):
        self.element = element
        self.parent = parent
        self.children: list[Node] = []
        self.name = element.name
        self.shown = False
        self.number = 0  # its place among the shown elements of its role
        if parent:
            parent.children.append(self)

    @property
    def id(self) -> int:
        return self.element.id

    @property
    def role(self) -> str:
        return self.element.role

    @property
    def value(self) -> str:
        value = self.element.value
        return "" if value is None else value if isinstance(value, str) else _number(value)

    def has(self, state: str) -> bool:
        return state in self.element.states

    def ancestors(self):
        node = self.parent
        while node:
            yield node
            node = node.parent

    def below(self):
        for child in self.children:
            yield child
            yield from child.below()

    def states(self) -> list[str]:
        """The ones worth saying: every cell of a table claims the focus, and a password field looks like any other."""
        states = [state for state in self.element.states if state != "secure" and not (state == "focused" and self.role in ("Cell", "Window"))]
        return [*states, self.element.mark] if self.element.mark else states

    def label(self) -> str:
        """How a step can name it."""
        if len(self.name) > LONGEST_TEXT:
            return f'{self.role} "{_one_line(self.name[:LONGEST_TEXT])}…" ({len(self.name)} characters)'
        return f'{self.role} "{_one_line(self.name)}"' if self.name else f"{self.role}#{self.number}" if self.number else self.role

    def line(self, whole: bool = False, value: str | None = None) -> str:
        parts = [self.label()]
        if value is None:
            value = self.value if whole else cut(self.value)
        if value and value != self.name:
            parts.append(f"= {value}")
        parts.extend(f"({state})" for state in self.states())
        if self.element.unread:
            parts.append(f"({self.element.unread} more rows are not on screen; scroll to read them)")
        return " ".join(parts)

    def key(self) -> tuple:
        """What must stay the same for the element not to count as changed. Its number is left out: one button more would renumber all that follow."""
        return self.role, self.name, self.value, *self.states(), self.element.unread


def _is_label_field(node: Node) -> bool:
    """A field that only holds a row's text. It has no name, or the one of the whole table."""
    if node.role != "TextField" or not node.value or not any(above.role == "Row" for above in node.ancestors()):
        return False
    return not node.name or any(above.name == node.name for above in node.ancestors())


class View:
    """One reading of the screen, ready to be printed, searched and compared."""

    def __init__(self, screen: Screen):
        self.screen = screen
        self.nodes: list[Node] = []
        path: list[Node] = []
        for element in screen.elements:
            del path[element.depth:]
            node = Node(element, path[-1] if path else None)
            path.append(node)
            self.nodes.append(node)
        self.icons = [Node(icon, None) for icon in screen.icons]
        for node in self.nodes:
            self._name_by_its_text(node)
        numbers: Counter[str] = Counter()
        for node in self.nodes:
            node.shown = self._worth_a_line(node)
            if node.shown:
                numbers[node.role] += 1
                node.number = numbers[node.role]

    @staticmethod
    def _name_by_its_text(node: Node) -> None:
        """A row or button without a name of its own goes by the only text in it. Older tables keep that text in a nameless field."""
        if node.name or node.role not in _NAMED_BY_TEXT:
            return
        texts = []
        for inner in node.below():
            if _is_label_field(inner):
                texts.append(inner.value)
                continue
            if inner.role in CONTROLS:
                return
            if inner.role == "text" and inner.name.strip():
                texts.append(inner.name)
        if len(texts) == 1:
            node.name = texts[0]

    @staticmethod
    def _worth_a_line(node: Node) -> bool:
        if node.role in _NEVER_SHOWN or (node.role == "Window" and not node.parent):
            return False
        if node.role == "text" or (node.role == "Cell" and node.name):
            holder = next((above for above in node.ancestors() if above.name), None)
            return bool(node.name.strip()) and not (holder and plain(holder.name) == plain(node.name))
        if _is_label_field(node):
            return next(above for above in node.ancestors() if above.role == "Row").name != node.value
        if node.role == "MenuItem" and not node.name:
            return False  # a separator
        return bool(node.name) or bool(node.value) or node.role in _SHOWN_UNNAMED

    # In words

    def head(self) -> list[str]:
        """The windows and menu bar icons."""
        lines = [f'window "{window.title}"' + (" (current)" if window.current else "") + (" (minimized)" if window.minimized else "") for window in self.screen.windows]
        if not self.screen.windows and self.screen.elsewhere:
            lines.append("no window on this desktop space; the app has one on another")
        elif not self.screen.windows:
            lines.append("no window on this desktop space")
        for number, icon in enumerate(self.icons, 1):
            lines.append(f'icon#{number} "{icon.name}" in the menu bar' + (" (open)" if icon.has("selected") else ""))
        return lines

    def body(self, only: str = "") -> list[str]:
        shown = [node for node in self.nodes if node.shown]
        if only:
            wanted = plain(only)
            shown = [node for node in shown if wanted in plain(node.line(whole=True))]
            return [node.line(whole=len(shown) == 1) for node in shown]
        depths: dict[Node, int] = {}
        lines = []
        for node in shown:
            depth = next((depths[above] + 1 for above in node.ancestors() if above in depths), 0)
            depths[node] = depth
            lines.append("  " * depth + node.line())
        return lines

    def notes(self) -> list[str]:
        notes = []
        if self.screen.cut:
            notes.append("(the window holds more than could be read at once)")
        if self.screen.silent:
            notes.append("(the app stopped answering while it was read; this can be incomplete)")
        return notes

    def text(self, only: str = "") -> list[str]:
        """The whole reading, as `see` prints it."""
        lines = [] if only else self.head()
        body = self.body(only)
        lines += shorten(body, MOST_LINES - len(lines), "narrow it with FILTER, or see:FILTER inside do")
        if only and not body:
            lines.append(f'nothing here contains "{only}"')
        return lines + self.notes()

    def holds(self, text: str) -> bool:
        wanted = plain(text)
        return any(wanted in plain(line) for line in [*self.head(), *(node.line(whole=True) for node in self.nodes if node.shown)])

    # Comparing

    def same_as(self, other: "View") -> bool:
        return self.head() == other.head() and [node.key() for node in self.nodes] == [node.key() for node in other.nodes]


def shorten(lines: list[str], most: int, how: str) -> list[str]:
    if len(lines) <= most:
        return lines
    return [*lines[:most], f"… {len(lines) - most} more lines; {how}"]


def changes(before: View, after: View) -> list[str]:
    """What is gone and what is new, or the whole new content when most of it is new."""
    old, new = [node for node in before.nodes if node.shown], [node for node in after.nodes if node.shown]
    old_keys, new_keys = Counter(node.key() for node in old), Counter(node.key() for node in new)
    old_heads, new_heads = Counter(before.head()), Counter(after.head())
    kept = sum(1 for key in new_keys if key in old_keys)
    if len(new_keys) > 4 and kept * 3 < len(new_keys):
        return ["now showing:", *shorten([*after.head(), *after.body(), *after.notes()], MOST_CHANGES * 2, "read on with see or see:FILTER")]
    gone = _left_over(old, new_keys)
    come = _left_over(new, old_keys)
    lines = [f"- {line}" for line in (old_heads - new_heads)]
    lines += [f"+ {line}" for line in (new_heads - old_heads)]
    by_id = {node.id: node for node in come}
    for node in gone:
        now = by_id.get(node.id)
        lines.append("- " + node.line(value=_around_change(node, now)))
    was = {node.id: node for node in gone}
    for node in come:
        lines.append("+ " + node.line(value=_around_change(node, was.get(node.id))))
    return shorten(lines, MOST_CHANGES, "read them with see or see:FILTER") or ["no change in what the app tells accessibility"]


def _left_over(nodes: list[Node], others: Counter) -> list[Node]:
    left = Counter(others)
    rest = []
    for node in nodes:
        if left[node.key()]:
            left[node.key()] -= 1
        else:
            rest.append(node)
    return rest


def _around_change(node: Node, other: Node | None) -> str | None:
    """Two long values that differ past the cut would print the same, so they are shown from where they part."""
    if not other or len(node.value) <= LONGEST_TEXT or cut(node.value) != cut(other.value) and node.value[:LONGEST_TEXT] != other.value[:LONGEST_TEXT]:
        return None
    mine, theirs = node.value, other.value
    start = next((i for i, (a, b) in enumerate(zip(mine, theirs)) if a != b), min(len(mine), len(theirs)))
    begin = max(0, start - 20)
    piece = mine[begin:begin + LONGEST_TEXT].replace("\n", "⏎")
    return f"{'…' if begin else ''}{piece}{'…' if begin + LONGEST_TEXT < len(mine) else ''} ({len(mine)} characters)"
