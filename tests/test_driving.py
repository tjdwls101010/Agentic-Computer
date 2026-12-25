"""The whole tool against real apps. These bring the testbed apps to the front for a few seconds at a time, so tell the person at the Mac before running them, and leave mouse and keyboard alone meanwhile.

What happened is judged by the log each testbed writes and by the desk probe, never by what the tool says it did."""
import os
import signal
import struct
import subprocess
import time
import unicodedata

import pytest

from beds import BUILT, CLI, Bed, ElectronBed, build_desk, desk, run, wait_until


@pytest.fixture(scope="session", autouse=True)
def the_desk():
    """Nothing here copies or cuts, so whatever the person has on the clipboard must survive the whole run."""
    build_desk()
    before = desk("clipboard")
    front = desk("front")
    yield
    desk("activate", front)
    assert desk("clipboard") == before


def _bed(bed):
    @pytest.fixture(scope="module", name=bed.name)
    def started():
        yield bed.build().start()
        bed.quit()
    return started


swiftui, appkit, other = _bed(Bed("swiftui")), _bed(Bed("appkit")), _bed(Bed("other", source="appkit"))
MAIN = "window:앱킷 시험"


def _near(now: str, before: str) -> bool:
    """A hand resting on the mouse moves it by a few points; a pointer left behind would be far off."""
    (x, y, button), (x0, y0, _) = now.split(), before.split()
    return button == "up" and abs(int(x) - int(x0)) < 8 and abs(int(y) - int(y0)) < 8


@pytest.fixture(autouse=True)
def fresh(request):
    for name in ("swiftui", "appkit", "other", "electron"):
        if name in request.fixturenames:
            request.getfixturevalue(name).settled()


@pytest.fixture
def stays(fresh):
    """The person's app and pointer are the same afterwards, and no button is left down."""
    front, pointer = desk("front"), desk("pointer")
    yield
    wait_until(lambda: desk("front") == front, 3)
    assert _near(desk("pointer"), pointer)


class TestSwiftUI:
    def test_from_behind(self, swiftui, stays):
        swiftui.do("press:더하기", "set:켜기=1", "set:켜기=1", "press:시트 열기", "press:시트 닫기", "wait:!시트 안")
        assert swiftui.received() == ["add 1", "toggle true", "sheet open", "sheet close"]

    def test_the_end_of_a_long_lazy_list(self, swiftui, stays):
        assert "줄 300" not in swiftui.see().out
        swiftui.do("scroll:줄 1=bottom", "press:줄 300", "scroll:칸 1=right", "scroll:옆 목록=left", "scroll:긴 목록=top", "press:줄 1")
        assert swiftui.received() == ["row 300", "row 1"]

    def test_typing_whatever_the_input_source(self, swiftui, stays):
        before = desk("source", "com.apple.inputmethod.Korean.2SetKorean")
        try:
            swiftui.do("focus:이름", "type:한x", "focus:암호", "type:p1")
        finally:
            desk("source", before)
        got = [line for line in swiftui.received() if line != "event key"]
        assert got[-1] == "secret 2" and "name 한x" in got and "active" not in got

    def test_no_control_is_pressed_by_part_of_its_name(self, swiftui, stays):
        assert "모두 삭제" in swiftui.do("press:삭제", status=1).out
        assert "disabled" in swiftui.do("press:못 누름", status=1).out
        assert not {"DELETED ALL", "DISABLED PRESSED"} & set(swiftui.received())

    def test_the_pointer_presses_only_what_was_named(self, swiftui, stays):
        """Row 6 of the list is scrolled out of its frame, over other controls."""
        swiftui.do("click:줄 6")
        assert [line for line in swiftui.received() if not line.startswith(("event", "hover")) and "active" not in line] == ["row 6"]
        assert "outside" in swiftui.do("click:2000,20", status=1).out or not swiftui.received()
        swiftui.do("scroll:긴 목록=top")

    def test_the_pointer(self, swiftui, stays):
        swiftui.do("press:두드리기", "hover:올려 보기", "wait:올라와 있음", "drag:그리기->565,120->600,160->500,170", "longpress:길게=1")
        got = swiftui.received()
        assert got[0] == "active" and "tap" in got and "hover true" in got and "long press" in got and got[-1] == "inactive"
        assert any(line.startswith("drag end ") and int(line.split()[-1]) > 20 for line in got)

    def test_keys(self, swiftui, stays):
        swiftui.do("key:cmd+shift+j", "press:키 받을 준비", "hold:space=0.6")
        got = [line for line in swiftui.received() if not line.startswith("event")]
        assert "shortcut" in got and [line.strip() for line in got if line.startswith("key ")] == ["key down", "key up"]

    def test_trackpad_gestures(self, swiftui, stays):
        swiftui.do("pinch:확대=1.5", "pinch:확대=0.6", "rotate:회전=45")
        got = [line for line in swiftui.received() if line[:3] in ("mag", "rot")]
        assert got == ["magnify 1.50", "magnify 0.60", "rotate 45"]

    def test_menu_bar_icons(self, swiftui, stays):
        assert "icon#2" in swiftui.see().out
        opened = swiftui.do("icon#1")
        assert "막대 항목" in opened.out and "a menu is still open" in opened.out
        swiftui.do("press:막대 항목")
        swiftui.do("icon#1", "key:escape", "wait:!막대 항목")
        swiftui.do("icon#2", "press:막대 창 단추", "icon#2")
        got = swiftui.received()
        assert [line for line in got if line.startswith("icon")] == ["icon menu", "icon window"] and "active" not in got


class TestAppKit:
    def test_from_behind(self, appkit, stays):
        out = appkit.do(MAIN, "press:항목 3", "press:고르기", "press:둘", "set:고르기=셋", "set:이미 켜짐=1", "set:크기=42", "menu:편집 > 찾기", "key:cmd+f").out
        got = [line for line in appkit.received() if line != "event key"]
        assert got == ["select 3", "pick 둘", "pick 셋", "slide 42", "find", "find"] and "already 1" in out

    def test_a_window_with_a_decomposed_title(self, appkit, stays):
        appkit.do("window:" + unicodedata.normalize("NFC", "둘째 창"), "press:둘째 단추")
        assert appkit.received() == ["second"]

    def test_what_only_an_active_app_can_undo(self, appkit, stays):
        out = appkit.do(MAIN, "press:바꾸기", "press:바꾸기", "menu:편집 > 실행 취소", "key:cmd+z").out
        got = appkit.received()
        assert [line for line in got if line[:3] in ("cha", "und")] == ["change 1", "change 2", "undone to 1", "undone to 0"] and "active" in got
        assert "is in front again" in out.splitlines()[-1]

    def test_saving_under_another_name(self, appkit, stays):
        saved = BUILT / "saved"
        saved.mkdir(exist_ok=True)
        for file in saved.iterdir():
            file.unlink()
        sheet = appkit.do(MAIN, "press:다른 이름으로", "wait:처음 이름").out
        save, name = ("저장", "별도 저장") if '"저장"' in sheet else ("Save", "Save As:")
        appkit.do(MAIN, f"set:TextField:{name}=바꾼 이름.txt", f"press:{save}", "wait:!바꾼 이름")
        assert [unicodedata.normalize("NFC", file.name) for file in saved.iterdir()] == ["바꾼 이름.txt"]
        assert "active" not in appkit.received()

    def test_choosing_several(self, appkit, stays):
        appkit.do(MAIN, "press:항목 1", "cmd+click:항목 3", "shift+click:항목 5")
        assert [line for line in appkit.received() if line.startswith("select")] == ["select 1", "select 1,3", "select 1,3,4,5"]

    def test_clicks_on_what_accessibility_knows_nothing_about(self, appkit, stays):
        appkit.do(MAIN, "doubleclick:그림판", "rightclick:그림판", "press:지우기", "click:330,372")
        assert [line for line in appkit.received() if line[:3] in ("can", "con")] == ["canvas click 1 plain", "canvas click 2 plain", "context 지우기", "canvas click 1 plain"]

    def test_dropping_a_file(self, appkit, stays, tmp_path):
        file = tmp_path / "떨어뜨릴 것.txt"
        file.write_text("글")
        appkit.do(MAIN, f"drop:{file}->놓는 곳")
        assert [unicodedata.normalize("NFC", line) for line in appkit.received() if line.startswith("drop")] == ["drop 떨어뜨릴 것.txt"]
        assert "did not take" in appkit.do(MAIN, f"drop:{file}->그림판", status=1).out

    def test_an_app_that_comes_forward_for_a_dropped_file_goes_back(self, appkit, stays, tmp_path):
        file = tmp_path / "a.front"
        file.write_text("글")
        appkit.do(MAIN, f"drop:{file}->놓는 곳", "click:그림판")
        got = appkit.received()
        assert "drop a.front" in got and "canvas click 1 plain" in got

    def test_a_window_covered_by_another_of_the_app_is_raised(self, appkit, stays):
        appkit.do(MAIN, "size:900x600", "front", "window:둘째 창", "click:둘째 단추", MAIN, "size:460x452")
        assert "second" in appkit.received()

    def test_the_size_a_window_takes(self, appkit, stays):
        out = appkit.do(MAIN, "size:700x600", "size:100x100").out
        assert "now 700x600" in out and "now 460x452, the closest the app allows" in out

    def test_a_capture(self, appkit, stays, tmp_path):
        picture = tmp_path / "창.png"
        appkit.do(MAIN, f"shot:{picture}")
        head = picture.read_bytes()[:24]
        assert head[:8] == b"\x89PNG\r\n\x1a\n" and 400 < max(struct.unpack(">II", head[16:])) <= 1200
        assert "FAILED" in appkit.do(MAIN, f"shot:{tmp_path}/none/창.png", status=1).out

    def test_a_modal_alert_is_raised_once(self, appkit, stays):
        out = appkit.do(MAIN, "press:경고 띄우기", "press:알겠음").out
        assert "did not answer" in out and [line for line in appkit.received() if line.startswith("alert")] == ["alert", "alert closed"]

    def test_an_app_that_puts_itself_in_front_goes_back(self, appkit, stays):
        out = appkit.do(MAIN, "press:나서기", "wait:0.3").out
        got = appkit.received()
        assert got[0] == "step forward" and ("active" not in got or "is in front again" in out)

    def test_text_goes_in_once(self, appkit, stays):
        appkit.do(MAIN, "focus:늦게 보이는 칸", "type:ab", "focus:보내는 칸", "type:안녕\\n")
        got = [line for line in appkit.received() if not line.startswith("event")]
        assert [line for line in got if line.startswith("late")] == ["late a", "late ab"] and [line for line in got if line.startswith("sent")] == ["sent 안녕"]


@pytest.fixture(scope="module")
def electron():
    bed = ElectronBed()
    try:
        bed.build()
    except (OSError, subprocess.SubprocessError) as problem:
        pytest.skip(f"the electron package could not be fetched: {problem}")
    yield bed.start()
    bed.quit()


class TestElectron:
    def test_from_behind(self, electron, stays):
        electron.do("press:더하기", "set:켜기=1", "set:켜기=1")
        assert electron.received() == ["button", "check true"]

    def test_text_goes_in_once(self, electron, stays):
        electron.do("focus:이름", "type:한x", "focus:메시지", "type:안녕\\n")
        got = electron.received()
        assert [line for line in got if line[:4] in ("inpu", "sent")] == ["input 한", "input 한x", "sent 안녕"]

    def test_scrolling_with_the_wheel(self, electron, stays):
        electron.do("scroll:down", "scroll:bottom", "press:맨 아래")
        got = electron.received()
        assert any(line.startswith("scroll ") for line in got) and got[-1] in ("bottom", "inactive") and "bottom" in got


def test_the_ways_to_name_an_app(swiftui, tmp_path):
    (tmp_path / "바로가기.app").symlink_to(swiftui.path)
    for name in ("test.computer.swiftui", "SwiftUI", tmp_path / "바로가기.app"):
        assert 'window "스위프트 시험"' in run("see", name).out, name


def test_an_app_rebuilt_while_running_is_flagged(swiftui):
    assert "running since before" not in swiftui.see().out
    binary = swiftui.path / "Contents/MacOS/swiftui"
    built = binary.stat()
    try:
        os.utime(binary)
        assert swiftui.see().out.startswith("running since before this build")
    finally:
        os.utime(binary, ns=(built.st_atime_ns, built.st_mtime_ns))


def test_a_reader_that_stops_reading_does_not_stop_the_steps(swiftui):
    subprocess.run(f'uv run "{CLI}" do "{swiftui.path}" see press:더하기 press:더하기 | head -1', shell=True, check=True, capture_output=True, timeout=30)
    assert len([line for line in swiftui.received() if line.startswith("add")]) == 2


class TestThePerson:
    """What must hold for whoever is using the Mac meanwhile."""

    def test_an_app_started_by_a_call_ends_up_behind(self, swiftui, stays):
        swiftui.quit()
        assert "started" in swiftui.do("press:더하기").out
        assert "add 1" in swiftui.log.read_text()

    def test_going_to_another_app_stops_it_there(self, swiftui, other):
        front, pointer = desk("front"), desk("pointer")
        other.received()
        path = "->".join(f"{500 + i % 2 * 150},{120 + i}" for i in range(40))
        process = subprocess.Popen(["uv", "run", str(CLI), "do", str(swiftui.path), f"drag:{path}", "key:a", "press:두드리기"], stdout=subprocess.PIPE, text=True)
        wait_until(lambda: "drag begin" in swiftui.received())
        desk("activate", other.pid)
        out = process.communicate(timeout=30)[0]
        time.sleep(0.3)
        assert process.returncode == 1 and "the user switched to other" in out, out
        assert [line for line in other.received() if line.startswith("event") and line != "event up"] == []
        assert int(desk("front")) == other.pid and not _near(desk("pointer"), pointer) and desk("pointer").endswith("up")
        assert "tap" not in swiftui.received()
        desk("activate", front)

    def test_typing_elsewhere_is_not_taken_for_going_to_the_app(self, appkit, stays):
        typing = subprocess.Popen([str(BUILT / "desk"), "type", "4"])
        appkit.do(MAIN, "press:나서기", "wait:0.3")
        typing.wait()
        assert "step forward" in appkit.received()

    def test_the_person_is_given_a_pause_but_not_forever(self, swiftui, stays):
        """Two seconds of typing are waited out; typing that goes on is not waited for beyond five."""
        for typing, least, most in ((2, 2.5, 5), (9, 4.5, 8)):
            began = time.monotonic()
            person = subprocess.Popen([str(BUILT / "desk"), "type", str(typing)])
            process = subprocess.Popen(["uv", "run", str(CLI), "do", str(swiftui.path), "front"], stdout=subprocess.PIPE)
            wait_until(lambda: "active" in swiftui.received(), 15)
            assert least < time.monotonic() - began < most
            process.communicate(timeout=20)
            person.wait()

    def test_going_elsewhere_while_a_key_is_held_lets_it_go(self, swiftui, other):
        front = desk("front")
        process = subprocess.Popen(["uv", "run", str(CLI), "do", str(swiftui.path), "press:키 받을 준비", "hold:space=5"], stdout=subprocess.PIPE, text=True)
        wait_until(lambda: any(line.startswith("key down") for line in swiftui.received()))
        desk("activate", other.pid)
        out = process.communicate(timeout=20)[0]
        assert process.returncode == 1 and "the user switched to other" in out
        wait_until(lambda: any(line.startswith("key up") for line in swiftui.received()), 3)
        assert not any(line.startswith("event") for line in other.received())
        desk("activate", front)

    def test_a_password_window_stops_the_call(self, swiftui):
        """macOS asks for a password in the middle of the call. It is withdrawn again without an answer."""
        swiftui.settled()
        process = subprocess.Popen(["uv", "run", str(CLI), "do", str(swiftui.path), "wait:4", "press:더하기"], stdout=subprocess.PIPE, text=True)
        time.sleep(1)
        asking = subprocess.Popen(["osascript", "-e", 'do shell script "true" with prompt "computer 스킬 시험" with administrator privileges'], stderr=subprocess.DEVNULL)
        try:
            out = process.communicate(timeout=20)[0]
            assert run("do", "com.apple.SecurityAgent", "press:취소").status in (1, 3)
        finally:
            asking.kill()
        assert process.returncode == 1 and "a macOS permission window is open (" in out and "computer 스킬 시험" in out and "it needs the person" in out, out
        assert not any(line.startswith("add") for line in swiftui.received())

    def test_an_app_that_quits_in_front_leaves_the_desk_as_it_was(self, swiftui, stays):
        assert "the app quit" in swiftui.do("hover:그리기", "key:cmd+q").out
        swiftui.start()

    def test_a_failure_puts_things_back(self, swiftui, stays):
        out = swiftui.do("hover:올려 보기", "press:없는 것", status=1).out
        assert "is in front again" in out.splitlines()[-1]

    @pytest.mark.parametrize("victim, number, status", [("uv", signal.SIGTERM, 143), ("uv", signal.SIGINT, 130), ("python", signal.SIGKILL, None)])
    def test_being_killed_during_a_drag_puts_things_back(self, swiftui, stays, victim, number, status):
        swiftui.received()
        path = "->".join(f"{500 + i % 2 * 150},{120 + i}" for i in range(60))
        process = subprocess.Popen(["uv", "run", str(CLI), "do", str(swiftui.path), f"drag:{path}", "press:더하기"], stdout=subprocess.PIPE, text=True)
        wait_until(lambda: "drag begin" in swiftui.received())
        assert desk("pointer").endswith("down") and int(desk("front")) == swiftui.pid
        target = process.pid if victim == "uv" else int(subprocess.run(["pgrep", "-P", str(process.pid)], capture_output=True, text=True).stdout.split()[0])
        os.kill(target, number)
        out = process.communicate(timeout=20)[0]
        wait_until(lambda: any(line.startswith("drag end") for line in swiftui.received()), 5)
        if status:
            assert process.returncode == status and "stopped during step 1 of 2" in out and "step 2 did not run" in out, out

    def test_being_stopped_while_the_app_is_on_its_way_forward(self, swiftui, stays):
        front = desk("front")
        for moment in range(8):
            process = subprocess.Popen(["uv", "run", str(CLI), "do", str(swiftui.path), "front", "hover:그리기", "wait:5"], stdout=subprocess.DEVNULL)
            time.sleep(0.15 + moment * 0.04)
            process.terminate()
            process.wait(20)
            time.sleep(0.3)
            assert desk("front") == front, moment

    def test_fifteen_seconds_in_front_are_the_most(self, swiftui, stays):
        done = run("do", swiftui.path, "hover:올려 보기", "wait:8", "wait:9", "press:더하기")
        assert done.status == 4 and "stopped during step 3 of 4" in done.out, done
        assert not any(line.startswith("add") for line in swiftui.received())

    def test_the_limit_is_reported_as_such_in_the_middle_of_input(self, swiftui, stays):
        done = run("do", swiftui.path, "front", "wait:8", "longpress:길게=10", "press:더하기")
        assert done.status == 4 and "stopped during step 3 of 4" in done.out and "FAILED" not in done.out and "is in front again" in done.out, done
