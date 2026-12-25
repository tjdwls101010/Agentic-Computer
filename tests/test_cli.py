"""The command as it is really called. Nothing here opens an app or needs the screen."""
import re
import subprocess
from pathlib import Path

import pytest

from computer import steps

CLI = Path(__file__).parents[1] / ".claude/skills/computer/scripts/cli.py"


def run(*arguments):
    return subprocess.run(["uv", "run", str(CLI), *arguments], capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("arguments", [(), ("see",), ("do", "Finder"), ("look", "Finder"), ("see", "a", "b", "c")])
def test_missing_or_unknown_arguments_exit_2(arguments):
    assert run(*arguments).returncode == 2


@pytest.mark.parametrize("step", [
    "tap:X", "press", "press:", "menu:View", "menu:View > ", "type:", "key:", "key:hyper+x", "key:ㅁ", "set:이름", "set:=1", "click:", "drag:A", "drag:A->", "drop:파일", "longpress:X", "longpress:X=99", "hold:space",
    "hold:cmd+a=1", "pinch:X=0", "rotate:X=많이", "icon:", "icon#0", "wait:", "wait:11", "wait:!", "see:", "menus:", "shot:", "shot:a.jpg", "scroll:", "scroll:sideways", "size:600", "size:0x0", "window:", "front:1", "cmd+press:X", "fn+click:X",
])
def test_a_badly_written_step_exits_2_and_says_which(step):
    done = run("do", "없는 앱 9f3", step)
    assert done.returncode == 2 and f"step 1 ({step})" in done.stderr and done.stdout == ""


def test_one_bad_step_keeps_the_good_ones_before_it_from_running():
    done = run("do", "없는 앱 9f3", "press:하나", "press:둘", "tap:셋")
    assert done.returncode == 2 and "step 3 (tap:셋)" in done.stderr and "nothing was run" in done.stderr


@pytest.mark.parametrize("command", [("see",), ("do", "see")])
def test_an_app_that_does_not_exist_exits_3_with_the_reason(command):
    done = run(command[0], "없는 앱 9f3", *command[1:])
    assert done.returncode == 3 and "없는 앱 9f3" in done.stderr and "Traceback" not in done.stderr


def test_the_help_of_do_covers_exactly_the_steps_there_are():
    text = run("do", "--help").stdout
    forms = [line for line in text.splitlines() if re.match(r"  \S", line) and not re.match(r"  (APP|STEP|-h)", line)]
    named = set(re.findall(r"(?:^|\s)([a-z]+)(?=[:#\s]|$)", "\n".join(re.sub(r":\S+( > \S+ \S+)?", ":", form) for form in forms)))
    assert named == steps.VERBS and len(steps.VERBS) == 25


def test_each_help_stands_on_its_own():
    for command in ("see", "do"):
        done = run(command, "--help")
        assert done.returncode == 0
        for part in ("APP", "Output", "Exit: 0", "2 bad arguments", "3 "):
            assert part in done.stdout, (command, part)
    assert len(run("--help").stdout.splitlines()) < 20
