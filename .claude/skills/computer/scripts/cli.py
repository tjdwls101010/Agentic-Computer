# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""The command surface: which steps exist, how each is written, help and exit codes. What a step does is in computer.steps."""
import argparse
import difflib
import os
import re
import signal
import sys

from computer import steps
from computer.steps import Step

BAD_ARGUMENTS = 2

# One entry per line of help: the step names it covers, how they are written, what they do.
STEPS = [
    (("press",), "press:NAME", "press a control; select a row; clicks with the pointer if it takes no press"),
    (("menu",), "menu:View > Zoom In", "choose a menu item"),
    (("type",), "type:TEXT", "enter characters where the focus is, whatever the input source; \\n is Return, \\\\ a backslash; one character at a time, so undo can take them back in other portions than a person's typing"),
    (("key",), "key:cmd+z  key:return", "send a key, with cmd shift alt ctrl in front of it; named keys: {keys}; delete is the backspace key"),
    (("focus", "set"), "focus:NAME  set:NAME=VALUE", "give the focus; put a value in directly. Checkboxes and switches take 1 or 0 and are left alone when they already read so; a popup button takes one of its items"),
    (("click", "doubleclick", "rightclick", "hover"), "click:NAME  doubleclick:  rightclick:  hover:", "the real pointer, on a NAME or on X,Y counted from the window's top left; cmd+click: and the like hold cmd shift alt ctrl"),
    (("drag",), "drag:FROM->TO", "drag, through more points with drag:A->B->C; each a NAME or X,Y; takes cmd+ and the like too"),
    (("drop",), "drop:FILE->NAME", "drag a file from outside into the app"),
    (("longpress", "hold"), "longpress:NAME=1  hold:space=1.5", "keep the pointer or a key down for that many seconds; a held key does not repeat"),
    (("pinch", "rotate"), "pinch:NAME=1.5  rotate:NAME=45", "trackpad gestures: by a factor, by degrees clockwise"),
    (("icon",), "icon  icon:NAME  icon#2", "press the app's menu bar icon; press: then reaches what it opened"),
    (("wait",), "wait:TEXT  wait:!TEXT  wait:0.5", "until text appears, until it is gone, or seconds; 10 s at most"),
    (("see", "menus", "shot"), "see  see:FILTER  menus  menus:View  shot:FILE.png", "read here; list the menus, or one menu's items with their state; capture the window with its menus and popovers, 1200 px at most"),
    (("scroll",), "scroll:down  scroll:bottom  scroll:NAME=up", "by a page (up down left right) or to the end (top bottom), in the area that is or holds NAME, otherwise the largest one"),
    (("size",), "size:600x400", "resize the window; tells the size the app allowed"),
    (("window",), "window:TITLE", "work in that window from here on, until it closes or a new one opens"),
    (("front",), "front", "bring the app forward now"),
]
NAMES = [name for names, _, _ in STEPS for name in names]

OVERVIEW = """\
Read and operate a Mac app through its controls.

  see APP [FILTER]     print the app's windows and the elements of the current one
  do APP STEP...       run steps in order and print what each one changed

APP is a name as the Dock shows it, a bundle id, or a path.
Each command's own --help tells its arguments, output and failures; do --help lists the steps."""

APP_HELP = "a name as the Dock shows it, a bundle id, or a path (anything with a / in it, or an existing file)"

SEE_HELP = """\
Output: the windows, the app's menu bar icons, then one line per element of the current window and of any menu open in it:
  Button "Save" (disabled)      a role, the name, the state; a value follows an = sign
  Button#3                      it has no name; this is what a step can call it
Long values are cut at 80 characters with their full length; a FILTER that matches one element prints its value whole. At most 400 lines.
A first line "running since before this build" means the app's file is newer than the process.

Exit: 0 printed, 2 bad arguments, 3 the app is not running (do starts it), several running apps go by the name (their paths are listed), or accessibility permission or the helper is missing; stderr says what to do."""

DO_HELP = """\
Quote each step. NAME is a name from see, matched whole, ignoring case and a final …; Role:Name narrows it, Name#2 takes the second in see's order, Button#3 one without a name. A control wins over plain text of the same name. Only the current window, its sheets and popovers, and open menus are searched.

{steps}

All steps are checked before the first one runs. An app that is not running is started behind the others.

Output: per step a line "step -> what was done (seconds)" and below it the elements that went (-) and came (+), or "now showing:" with the new content; "still changing" when it had not settled within 1.2 s. "sent, not confirmed" and "the app did not answer" mean it may have worked: the changes tell. The first step that fails ends the call, with the reason and the names there are.

The app stays behind the others. Steps that cannot work there (the pointer, shortcuts without a menu item, drawn controls, keys and text in Electron apps) bring it forward for the rest of the call: after up to 5 s of waiting for a pause in the user's own input, for 15 s at most, waits included. Then the user's app and pointer are put back, also after a failure. If the user goes to another app meanwhile, the call fails there and nothing is put back.
macOS password and permission windows are reported, never pressed.

Exit: 0 all steps ran, 1 a step failed, 2 bad arguments and nothing was run, 3 no such app, several by that name, or no permission or helper (stderr says what to do), 4 stopped after 15 s in front, 130 or 143 interrupted."""


class BadStep(Exception):
    pass


def _step_help() -> str:
    keys = " ".join(sorted(steps.KEY_NAMES, key=lambda key: (len(key) > 1 and key[0] == "f" and key[1:].isdigit(), len(key), key)))
    return "\n".join(f"  {form}\n      {meaning.replace('{keys}', keys)}" for _, form, meaning in STEPS)


def _need(argument: str, form: str) -> str:
    if not argument.strip():
        raise BadStep(f"write {form}")
    return argument


def _place(text: str):
    text = text.strip()
    if point := re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", text):
        return float(point[1]), float(point[2])
    return text


def _amount(argument: str, form: str, least: float, most: float) -> tuple[str, float]:
    name, equals, number = argument.rpartition("=")
    try:
        amount = float(number)
    except ValueError:
        amount = float("nan")
    if not equals or not name.strip() or not least <= amount <= most:
        raise BadStep(f"write {form}, with a number from {least:g} to {most:g}")
    return name, amount


def _key(argument: str) -> tuple[str, frozenset[str]]:
    *modifiers, name = argument.casefold().split("+") if not argument.endswith("+") else [*argument.casefold()[:-1].rstrip("+").split("+"), "+"]
    modifiers = [{"option": "alt", "control": "ctrl", "command": "cmd"}.get(each.strip(), each.strip()) for each in modifiers if each.strip()]
    if unknown := [each for each in modifiers if each not in steps.MODIFIERS]:
        raise BadStep(f'"{unknown[0]}" is no modifier; there are {" ".join(steps.MODIFIERS)}')
    name = {"enter": "return", "esc": "escape", "backspace": "delete"}.get(name.strip(), name.strip())
    if name not in steps.KEY_NAMES and name not in steps.CHARACTER_KEYS:
        raise BadStep(f'"{name}" is no key; type:TEXT enters characters, and named keys are in do --help')
    return name, frozenset(modifiers)


def _unescape(text: str) -> str:
    return re.sub(r"\\([n\\])", lambda found: "\n" if found[1] == "n" else "\\", text)


def _arguments(verb: str, argument: str, colon: bool, modifiers: frozenset[str]) -> dict:
    """Checks how a step is written and names its parts; raises BadStep with how to write it."""
    if verb in ("press", "focus"):
        return {"target": _need(argument, f"{verb}:NAME")}
    if verb == "menu":
        path = [part.strip() for part in argument.split(">")]
        if len(path) < 2 or not all(path):
            raise BadStep("write menu:Menu > Item")
        return {"path": path}
    if verb == "type":
        if not argument:
            raise BadStep("write type:TEXT")
        return {"text": _unescape(argument)}
    if verb == "key":
        name, held = _key(_need(argument, "key:cmd+z"))
        return {"name": name, "modifiers": held}
    if verb == "set":
        name, equals, value = argument.partition("=")
        if not equals or not name.strip():
            raise BadStep("write set:NAME=VALUE")
        return {"target": name, "value": value}
    if verb in ("click", "doubleclick", "rightclick", "hover"):
        return {"kind": verb, "targets": [_place(_need(argument, f"{verb}:NAME or {verb}:X,Y"))], "modifiers": modifiers}
    if verb == "drag":
        places = [_place(part) for part in argument.split("->")]
        if len(places) < 2 or "" in places:
            raise BadStep("write drag:FROM->TO")
        return {"kind": verb, "targets": places, "modifiers": modifiers}
    if verb == "drop":
        file, arrow, target = argument.rpartition("->")
        if not arrow or not file.strip() or not target.strip():
            raise BadStep("write drop:FILE->NAME")
        return {"file": file.strip(), "target": _place(target)}
    if verb == "longpress":
        name, seconds = _amount(argument, "longpress:NAME=1", 0.1, 10)
        return {"kind": verb, "targets": [_place(name)], "amount": seconds}
    if verb == "hold":
        name, seconds = _amount(argument, "hold:space=1.5", 0.1, 10)
        key, held = _key(name)
        if held:
            raise BadStep("hold takes one key without modifiers")
        return {"name": key, "seconds": seconds}
    if verb == "pinch":
        name, factor = _amount(argument, "pinch:NAME=1.5", 0.1, 10)
        return {"kind": verb, "targets": [_place(name)], "amount": factor}
    if verb == "rotate":
        name, degrees = _amount(argument, "rotate:NAME=45", -360, 360)
        return {"kind": verb, "targets": [_place(name)], "amount": degrees}
    if verb == "icon":
        if colon:
            _need(argument, "icon:NAME, or icon alone")
        return {"target": argument}
    if verb == "wait":
        if re.fullmatch(r"\d+(\.\d+)?|\.\d+", argument.strip()):
            if float(argument) > steps.LONGEST_WAIT:
                raise BadStep(f"wait takes {steps.LONGEST_WAIT} s at most")
            return {"seconds": float(argument)}
        gone = argument.startswith("!")
        return {"text": _need(argument[gone:], "wait:TEXT, wait:!TEXT or wait:0.5"), "gone": gone}
    if verb in ("see", "menus"):
        if colon:
            _need(argument, f"{verb}:{'FILTER' if verb == 'see' else 'NAME'}, or {verb} alone")
        return {"only": argument}
    if verb == "shot":
        if not argument.strip().lower().endswith(".png") or not argument.strip()[:-4]:
            raise BadStep("write shot:FILE.png")
        return {"file": argument.strip()}
    if verb == "scroll":
        target, _, way = argument.rpartition("=")
        if way.strip() not in ("up", "down", "left", "right", "top", "bottom"):
            raise BadStep("write scroll:down or scroll:NAME=down, with one of up down left right top bottom")
        return {"target": target, "way": way.strip()}
    if verb == "size":
        size = re.fullmatch(r"\s*([1-9]\d{1,4})\s*[xX]\s*([1-9]\d{1,4})\s*", argument)
        if not size:
            raise BadStep("write size:600x400")
        return {"width": int(size[1]), "height": int(size[2])}
    if verb == "window":
        return {"title": _need(argument, "window:TITLE")}
    if colon:
        raise BadStep(f"{verb} stands alone")
    return {}


def parse_step(text: str) -> Step:
    head, colon, argument = text.partition(":")
    if found := re.fullmatch(r"icon(#[1-9]\d*)", head.strip()):
        head, argument = "icon", found[1]
        if colon:
            raise BadStep("write icon#2 or icon:NAME")
    *modifiers, verb = head.strip().split("+")
    if verb not in NAMES:
        near = difflib.get_close_matches(verb, NAMES, 1)
        raise BadStep(f'there is no step "{verb}"' + (f", did you mean {near[0]}?" if near else "") + "; do --help lists them")
    if modifiers and verb not in ("click", "doubleclick", "rightclick", "hover", "drag"):
        raise BadStep(f"{verb} takes no modifiers")
    if unknown := [each for each in modifiers if each not in steps.MODIFIERS]:
        raise BadStep(f'"{unknown[0]}" is no modifier; there are {" ".join(steps.MODIFIERS)}')
    return Step(text, verb, _arguments(verb, argument, bool(colon), frozenset(modifiers)))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cli.py", usage="cli.py {see,do} APP ...", description=OVERVIEW, formatter_class=argparse.RawDescriptionHelpFormatter, add_help=False)
    parser.add_argument("-h", "--help", action="help", help=argparse.SUPPRESS)
    commands = parser.add_subparsers(dest="command", required=True, help=argparse.SUPPRESS)
    see = commands.add_parser("see", usage="cli.py see APP [FILTER]", description="Print what a running app shows.", epilog=SEE_HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    see.add_argument("app", metavar="APP", help=APP_HELP)
    see.add_argument("filter", metavar="FILTER", nargs="?", default="", help="print only the element lines that contain this text")
    do = commands.add_parser("do", usage="cli.py do APP STEP...", description="Run steps in an app, in order.", epilog=DO_HELP.replace("{steps}", _step_help()), formatter_class=argparse.RawDescriptionHelpFormatter)
    do.add_argument("app", metavar="APP", help=APP_HELP)
    do.add_argument("steps", metavar="STEP", nargs="+", help="one or more of the steps below")
    return parser


def _say(line: str) -> None:
    try:
        print(line, flush=True)
    except BrokenPipeError:
        # Whoever read the output has had enough of it, which is no reason to leave the steps half done.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def _interrupt(number, _frame) -> None:
    # Only once: a second signal must not cut off putting things back.
    for each in (signal.SIGINT, signal.SIGTERM):
        signal.signal(each, signal.SIG_IGN)
    raise steps.Interrupted(number)


def main() -> int:
    arguments = _parser().parse_args()
    parsed = []
    if arguments.command == "do":
        bad = []
        for number, text in enumerate(arguments.steps, 1):
            try:
                parsed.append(parse_step(text))
            except BadStep as problem:
                bad.append(f"step {number} ({text}): {problem}")
        if bad:
            print("\n".join(bad) + "\nnothing was run", file=sys.stderr)
            return BAD_ARGUMENTS
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, _interrupt)
    try:
        return steps.see(arguments.app, arguments.filter, _say) if arguments.command == "see" else steps.do(arguments.app, parsed, _say)
    except steps.Unavailable as problem:
        print(problem, file=sys.stderr)
        return 3
    except steps.Interrupted as problem:
        return 128 + problem.signal


if __name__ == "__main__":
    sys.exit(main())
