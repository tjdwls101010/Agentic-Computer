"""Which element a name means. A press on the wrong control can be hard to undo, so a name counts only when it matches in full; near misses are offered in the error instead."""
import re

from ..macos import Element, Refused, Window
from .view import CONTROLS, Node, View, plain, shorten, LONGEST_TEXT

MOST_OFFERED = 40


class NotFound(Refused):
    pass


def _split_number(text: str) -> tuple[str, int]:
    found = re.fullmatch(r"(.*)#([1-9]\d*)", text, re.DOTALL)
    return (found[1], int(found[2])) if found else (text, 0)


def _goes_by(node: Node, wanted: str) -> bool:
    if plain(node.name) == wanted:
        return True
    # A long name can only be given back the way it was printed.
    return len(node.name) > LONGEST_TEXT and plain(node.name[:LONGEST_TEXT]) == wanted


def _rank(node: Node) -> int:
    return 0 if node.role in CONTROLS else 2 if node.role == "text" else 1


def _named(nodes: list[Node], wanted: str) -> list[Node]:
    """A control wins over plain text of the same name, which is usually its caption."""
    found = [node for node in nodes if node.name and _goes_by(node, wanted)]
    best = min(map(_rank, found), default=0)
    return [node for node in found if _rank(node) == best]


def _matches(view: View, selector: str) -> tuple[list[Node], int]:
    nodes = [node for node in view.nodes if node.shown]
    # The whole text first: a name may itself contain a colon or end in #2.
    if found := _named(nodes, plain(selector)):
        return found, 0
    text, number = _split_number(selector)
    role, colon, name = text.partition(":")
    of_role = [node for node in nodes if node.role.casefold() == role.strip().casefold()]
    if number and (found := _named(nodes, plain(text))) and (number <= len(found) or not of_role):
        return found, number
    if colon and of_role:
        return _named(of_role, plain(name)), number
    if number and not colon:
        return of_role, number
    return [], number


def find(view: View, selector: str) -> Node:
    """The one element that goes by this selector, or Refused with what the caller could write instead."""
    found, number = _matches(view, selector)
    if number:
        if number <= len(found):
            return found[number - 1]
        if found:
            raise Refused(f"there are only {len(found)} of them")
    if len(found) == 1:
        return found[0]
    if found:
        listed = "; ".join(f"#{i} {_place(node)}" for i, node in enumerate(found[:12], 1))
        raise Refused(f'{len(found)} elements go by "{selector}"; add #N to choose: {listed}')
    raise NotFound(_not_found(view, selector))


def _place(node: Node) -> str:
    """The element with what tells it from its namesakes."""
    around = next((above.name for above in node.ancestors() if above.name and plain(above.name) != plain(node.name) and above.role != "Window"), "")
    return node.line() + (f' in "{around}"' if around else "")


def _not_found(view: View, selector: str) -> str:
    current = next((window.title for window in view.screen.windows if window.current), None)
    where = f'window "{current}"' if current is not None else "what the app shows"
    wanted = plain(_split_number(selector)[0].rpartition(":")[2] or selector)
    labels = list(dict.fromkeys(node.label() for node in view.nodes if node.shown))
    near = [label for label in labels if wanted and wanted in plain(label)]
    text = f'nothing is called "{selector}" in {where}'
    if near:
        text += "; names that contain it: " + " | ".join(near[:12])
    else:
        text += "; there: " + " | ".join(shorten(labels, MOST_OFFERED, "see lists them"))
    return " ".join([text, *view.notes()])


def find_window(windows: tuple[Window, ...], selector: str) -> Window:
    text, number = _split_number(selector)
    found = [window for window in windows if plain(window.title) == plain(selector)]
    if not found and number:
        found = [window for window in windows if not text or plain(window.title) == plain(text)]
        if number > len(found):
            raise Refused(f"there are only {len(found)} such windows")
        return found[number - 1]
    if len(found) == 1:
        return found[0]
    if found:
        raise Refused(f'{len(found)} windows have that title; add #N')
    raise Refused(f'no window is titled "{selector}"; there: ' + (" | ".join(window.title or "(no title)" for window in windows) or "none"))


def find_icon(icons: list[Node], selector: str) -> Node:
    if not icons:
        raise Refused("the app has no icon in the menu bar")
    listed = " | ".join(f'icon#{i} "{icon.name}"' for i, icon in enumerate(icons, 1))
    if selector.startswith("#"):
        number = int(selector[1:])
        if number > len(icons):
            raise Refused(f"there are only {len(icons)}: {listed}")
        return icons[number - 1]
    found = [icon for icon in icons if not selector or plain(icon.name) == plain(selector)]
    if len(found) == 1:
        return found[0]
    raise Refused(f"the app has {len(icons)} icons there; choose one: {listed}" if found or not selector else f'no icon there is called "{selector}"; there: {listed}')


def find_menu_item(bar: tuple[Element, ...], path: list[str]) -> Element:
    """Follows the titles down from the menu bar."""
    start, end, depth = 0, len(bar), 0
    item = None
    for title in path:
        level = [i for i in range(start, end) if bar[i].depth == depth and bar[i].name]
        hit = next((i for i in level if plain(bar[i].name) == plain(title)), None)
        if hit is None:
            names = " | ".join(bar[i].name for i in level)
            # Titles inside a menu can differ while the app is behind; the menus themselves do not.
            raise (NotFound if item else Refused)(f'no menu item is called "{title}"' + (f' in "{item.name}"' if item else "") + f"; there: {names or 'nothing'}")
        item = bar[hit]
        start = hit + 1
        end = next((i for i in range(start, end) if bar[i].depth <= depth), end)
        depth += 2  # an item, the menu below it, that menu's items
    if any(element.role == "MenuItem" for element in bar[start:end]):
        raise Refused(f'"{item.name}" opens a submenu; add one of: ' + " | ".join(bar[i].name for i in range(start, end) if bar[i].depth == depth and bar[i].name))
    return item


def item_with_shortcut(bar: tuple[Element, ...], modifiers: frozenset[str], key: str) -> Element | None:
    return next((item for item in bar if item.shortcut == (modifiers, key) and item.name), None)
