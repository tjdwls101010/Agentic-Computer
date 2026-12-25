"""The rules steps go by, checked through `see` and `do` with an app made of plain data."""
import time
import unicodedata
from types import SimpleNamespace

import pytest

from cli import parse_step
from computer import steps
from computer.macos import Back, OutOfTime, Picture
from fake_mac import App, FakeMac, Refused, el


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    clock = SimpleNamespace(now=100.0)
    monkeypatch.setattr(time, "monotonic", lambda: clock.now)
    return clock


@pytest.fixture
def mac_with(clock):
    return lambda *content, **more: FakeMac(*content, clock=clock, **more)


def do(mac, *written, app="앱"):
    lines = []
    status = steps.do(app, [parse_step(text) for text in written], lines.append, mac)
    return status, "\n".join(lines)


def see(mac, only="", app="앱"):
    lines = []
    status = steps.see(app, only, lines.append, mac)
    return status, "\n".join(lines)


def button(name="", **more):
    return el("Button", name, **more)


class TestNames:
    def test_part_of_a_name_presses_nothing_and_is_offered(self, mac_with):
        mac = mac_with(button("모두 삭제"), button("저장"))
        status, out = do(mac, "press:삭제")
        assert status == 1 and not mac.done("press", "point", "front")
        assert 'nothing is called "삭제"' in out and 'Button "모두 삭제"' in out and "저장" not in out

    def test_without_a_near_name_the_failure_lists_what_is_there(self, mac_with):
        _, out = do(mac_with(button("열기"), button("닫기")), "press:저장")
        assert 'Button "열기" | Button "닫기"' in out

    @pytest.mark.parametrize("written", ["Save As…", "save as", "SAVE AS...", "Button:Save As", "Save As…#1"])
    def test_case_and_a_final_ellipsis_do_not_matter(self, mac_with, written):
        mac = mac_with(button("Save As…", id=7))
        assert do(mac, f"press:{written}")[0] == 0
        assert mac.done("press") == [("press", 7)]

    def test_composed_and_decomposed_hangul_are_the_same_name(self, mac_with):
        mac = mac_with(button(unicodedata.normalize("NFD", "저장"), id=7), title=unicodedata.normalize("NFD", "무제"))
        assert do(mac, "window:무제", "press:저장")[0] == 0
        assert mac.done("press") == [("press", 7)]

    @pytest.mark.parametrize("shown, written", [("Wi\u2011Fi", "Wi-Fi"), ("Don\u2019t Save", "Don't Save"), ("\u200e7\u200e+\u200e8", "7+8"), ("1\u00a0024", "1 024")])
    def test_what_looks_the_same_is_the_same_name(self, mac_with, shown, written):
        mac = mac_with(button(shown, id=7))
        assert do(mac, f"press:{written}", f"wait:{written}")[0] == 0 and mac.done("press") == [("press", 7)]

    def test_several_of_a_name_are_numbered_in_the_order_see_prints(self, mac_with):
        mac = mac_with(el("Group", "위", button("삭제", id=1)), el("Group", "아래", button("삭제", id=2)))
        status, out = do(mac, "press:삭제")
        assert status == 1 and not mac.done("press")
        assert '#1 Button "삭제" in "위"' in out and '#2 Button "삭제" in "아래"' in out
        assert do(mac, "press:삭제#2")[0] == 0
        assert mac.done("press") == [("press", 2)]
        assert "only 2" in do(mac, "press:삭제#3")[1]

    def test_a_nameless_control_goes_by_the_number_see_gives_it(self, mac_with):
        mac = mac_with(button("이름 있음"), button(id=5), button(id=6))
        assert "Button#2" in see(mac)[1] and "Button#3" in see(mac)[1]
        do(mac, "press:Button#3")
        assert mac.done("press") == [("press", 6)]

    def test_a_control_wins_over_its_caption(self, mac_with):
        mac = mac_with(el("text", "이름"), el("CheckBox", "이름", id=4, value=0))
        do(mac, "press:이름")
        assert mac.done("press") == [("press", 4)]

    def test_a_name_that_looks_like_a_selector_is_taken_as_a_name_first(self, mac_with):
        mac = mac_with(button("Button: 3", id=1), button("시도 #2", id=2), button("시도", id=3))
        do(mac, "press:Button: 3", "press:시도 #2")
        assert mac.done("press") == [("press", 1), ("press", 2)]

    def test_a_row_goes_by_its_only_text_and_prints_as_one_line(self, mac_with):
        mac = mac_with(el("Table", "", el("Row", "", el("Cell", "", el("text", "항목 1")), id=8), el("Row", "", el("Cell", "", el("text", "항목 2")), id=9)))
        assert see(mac)[1].count("항목 1") == 1 and 'Row "항목 1"' in see(mac)[1]
        do(mac, "press:항목 2")
        assert mac.done("select") == [("select", 9)]

    def test_a_row_of_an_older_table_goes_by_the_field_that_holds_its_text(self, mac_with):
        mac = mac_with(el("Table", "", el("Row", "", el("TextField", "", value="Default"), id=8), el("Row", "", el("TextField", "", value="둘"), el("TextField", "", value="2 KB"), id=9)))
        out = see(mac)[1]
        assert 'Row "Default"' in out and "TextField#1 = 둘" in out and out.count("Default") == 1
        do(mac, "press:default")
        assert mac.done("select") == [("select", 8)]

    def test_numbers_count_only_what_see_prints(self, mac_with):
        """The cell and the caption inside go by the same name as what holds them, and are not printed."""
        mac = mac_with(el("Group", "상세", el("Cell", "", el("text", "상세")), id=1), el("Group", "상세", el("Cell", "", el("text", "상세")), id=2), button("저장", id=3), el("Button", "저장하기", el("text", "저장하기")), el("text", "저장하기", id=4))
        do(mac, "click:상세#2", "click:text:저장하기")
        assert [call[2] for call in mac.done("point")] == [[2], [4]]

    def test_a_control_named_like_a_role_does_not_hide_the_nameless_ones(self, mac_with):
        mac = mac_with(button("Link", id=1), el("Link", id=2, can=("press",)), el("Link", id=3, can=("press",)))
        do(mac, "press:Link", "press:Link#2")
        assert mac.done("press") == [("press", 1), ("press", 3)]

    def test_a_long_name_can_be_given_back_as_it_is_printed(self, mac_with):
        mac = mac_with(button("긴" * 100, id=1))
        printed = see(mac)[1].split('"')[3]
        assert len(printed) < 90 and do(mac, f"press:{printed}")[0] == 0

    def test_another_window_is_named_but_not_touched(self, mac_with):
        mac = mac_with(button("여기"))
        mac.windows[2] = "둘째"
        mac.put(button("저기", id=3), window=2)
        status, out = do(mac, "press:저기")
        assert status == 1 and not mac.done("press") and 'it is in window "둘째"' in out
        assert do(mac, "window:둘째", "press:저기")[0] == 0
        assert mac.done("press") == [("press", 3)]

    def test_an_unfinished_list_is_mentioned(self, mac_with):
        mac = mac_with(el("ScrollArea", "", button("줄 1"), id=2))
        assert "not scrolled to its end" not in do(mac, "press:줄 99")[1]
        mac.bars[2] = {"vertical": (0.0, 0.1)}
        assert "not scrolled to its end" in do(mac, "press:줄 99")[1]


class TestRoutes:
    def test_a_press_stays_behind(self, mac_with):
        mac = mac_with(button("켜기", id=1))
        status, out = do(mac, "press:켜기")
        assert status == 0 and "pressed" in out and not mac.done("front", "point") and "in front" not in out

    def test_the_nearest_holder_that_takes_a_press_is_pressed_and_named(self, mac_with):
        mac = mac_with(el("Button", "카드", el("Group", "", el("text", "제목"), el("text", "설명")), id=5))
        assert 'the Button "카드" around it' in do(mac, "press:설명")[1]
        assert mac.done("press") == [("press", 5)]

    def test_the_window_itself_is_never_pressed(self, mac_with):
        mac = mac_with(el("text", "글", id=3))
        mac.contents[1][0] = el("Window", "창", can=("press",))[0]
        do(mac, "press:글")
        assert not mac.done("press") and mac.done("front", "point") == [("front",), ("point", "click", [3], frozenset(), 0)]

    def test_a_disabled_control_is_looked_at_again_in_front(self, mac_with):
        mac = mac_with(button("실행", id=1, states=("disabled",)))
        mac.on["front"] = lambda: mac.later.append((mac.clock.now + 0.5, lambda: mac.change(1, states=())))
        assert do(mac, "press:실행")[0] == 0 and mac.done("front", "press") == [("front",), ("press", 1)]

    def test_a_control_that_stays_disabled_is_not_pressed(self, mac_with):
        mac = mac_with(button("실행", id=1, states=("disabled",)))
        status, out = do(mac, "press:실행")
        assert status == 1 and "disabled" in out and not mac.done("press")

    def test_no_answer_is_not_pressed_again(self, mac_with):
        mac = mac_with(button("경고", id=1))
        mac.answers = False
        status, out = do(mac, "press:경고")
        assert status == 0 and "did not answer" in out and mac.done("press", "point") == [("press", 1)]

    @pytest.fixture
    def undo(self, mac_with):
        mac = mac_with(button("그냥"))
        mac.bar = [*el("MenuBarItem", "편집", el("Menu", "", el("MenuItem", "실행 취소", id=70, shortcut=(frozenset({"cmd"}), "z"), states=("disabled",)), el("MenuItem", "찾기…", id=71, shortcut=(frozenset({"cmd"}), "f"))))]
        return mac

    def test_a_menu_item_is_chosen_from_behind(self, undo):
        assert do(undo, "menu:편집 > 찾기")[0] == 0
        assert undo.done("press", "front") == [("press", 71)]

    def test_a_menu_item_disabled_behind_is_tried_in_front(self, undo):
        undo.on["front"] = lambda: undo.change(70, states=())
        assert do(undo, "menu:편집 > 실행 취소")[0] == 0
        assert undo.done("press", "front") == [("front",), ("press", 70)]

    def test_a_title_that_only_an_active_app_shows_is_found_in_front(self, undo):
        """Grapher's View menu says Show Toolbar behind and Hide Toolbar in front."""
        undo.on["front"] = lambda: undo.change(71, name="도구 막대 가리기")
        assert do(undo, "menu:편집 > 도구 막대 가리기")[0] == 0 and undo.done("press") == [("press", 71)]

    def test_no_such_menu_or_a_submenu_fails_without_coming_forward(self, undo):
        undo.bar += el("MenuBarItem", "파일", el("Menu", "", el("MenuItem", "최근 사용", el("Menu", "", el("MenuItem", "하나")))))
        assert do(undo, "menu:없음 > 하나")[0] == 1 and "하나" in do(undo, "menu:파일 > 최근 사용")[1] and not undo.done("front")

    def test_part_of_a_menu_title_chooses_nothing(self, undo):
        status, out = do(undo, "menu:편집 > 실행")
        assert status == 1 and not undo.done("press") and "실행 취소 | 찾기…" in out

    def test_a_shortcut_goes_through_its_menu_item_when_that_is_enabled(self, undo):
        do(undo, "key:cmd+f")
        assert undo.done("press", "front", "key") == [("press", 71)]
        do(undo, "key:cmd+z", "key:return")
        assert undo.done("press", "front", "key") == [("press", 71), ("front",), ("key", "z", frozenset({"cmd"}), 0), ("key", "return", frozenset(), 0)]

    def test_the_names_of_one_key_are_one_key(self, undo):
        undo.bar += el("MenuBarItem", "파일", el("Menu", "", el("MenuItem", "휴지통으로 이동", id=72, shortcut=(frozenset({"cmd"}), "delete"))))
        do(undo, "key:cmd+backspace", "key:cmd+delete")
        assert undo.done("press", "front") == [("press", 72), ("press", 72)]

    def test_modifiers_reach_the_pointer(self, mac_with):
        mac = mac_with(button("줄", id=1))
        do(mac, "cmd+shift+click:줄", "drag:줄->10,20->30.5,40")
        assert mac.done("point") == [("point", "click", [1], frozenset({"cmd", "shift"}), 0), ("point", "drag", [1, (10.0, 20.0), (30.5, 40.0)], frozenset(), 0)]


class TestTyping:
    @pytest.fixture
    def field(self, mac_with):
        mac = mac_with(el("TextField", "칸", id=1))
        mac.focused_id = 1
        return mac

    def test_text_that_shows_up_late_is_typed_once(self, field):
        field.on["type"] = lambda: field.later.append((field.clock.now + 0.8, lambda: field.change(1, value="글")))
        status, out = do(field, "type:글")
        assert status == 0 and "-> typed" in out and field.done("type", "front") == [("type", "글", "behind")]

    def test_a_field_that_ignores_keys_from_behind_gets_them_once_more_in_front(self, field):
        field.on["type"] = lambda: field.forward and field.change(1, value="글")
        assert do(field, "type:글")[0] == 0
        assert field.done("type") == [("type", "글", "behind"), ("type", "글", "front")]

    def test_text_that_arrives_while_coming_forward_is_not_typed_again(self, field):
        field.on["front"] = lambda: field.change(1, value="글")
        assert do(field, "type:글")[0] == 0 and len(field.done("type")) == 1

    def test_a_password_that_cannot_be_read_back_is_typed_once(self, mac_with):
        mac = mac_with(el("TextField", "암호", id=1, states=("secure",)))
        mac.focused_id = 1
        status, out = do(mac, "type:비밀")
        assert status == 0 and "not confirmed" in out and len(mac.done("type")) == 1

    def test_the_second_try_does_not_need_the_field_to_take_the_focus_again(self, field):
        def refuse():
            raise Refused("no")
        field.on["focus"] = refuse
        field.on["type"] = lambda: field.forward and field.change(1, value="글")
        assert do(field, "type:글")[0] == 0

    def test_text_with_a_return_is_never_sent_twice(self, field):
        status, out = do(field, "type:안녕\\n")
        assert status == 0 and "sent, not confirmed" in out and field.done("type") == [("type", "안녕\n", "behind")]

    def test_what_cannot_be_read_back_is_never_typed_twice(self, mac_with):
        mac = mac_with(el("Group", "캔버스"))
        assert "not confirmed" in do(mac, "type:글")[1] and len(mac.done("type")) == 1

    def test_a_field_that_never_takes_it_fails_after_two_tries(self, field):
        status, out = do(field, "type:글")
        assert status == 1 and "did not change" in out and len(field.done("type")) == 2

    def test_an_app_that_drops_keys_behind_comes_forward_before_a_return(self, field):
        field.ignores_keys_behind = True
        do(field, "type:안녕\\n", "key:tab")
        assert field.calls.index(("front",)) < field.calls.index(("type", "안녕\n", "front"))

    @pytest.mark.parametrize("focused", [None, 1])
    def test_such_an_app_comes_forward_for_any_text(self, mac_with, focused):
        """In a rich text editor nothing would show that the keys were dropped."""
        mac = mac_with(el("Group", "편집기", id=1))
        mac.ignores_keys_behind, mac.focused_id = True, focused
        do(mac, "type:글")
        assert mac.done("type") == [("type", "글", "front")]

    def test_backslashes_can_be_typed(self, field):
        do(field, "type:C:\\\\new\\d")
        assert field.done("type")[0][1] == "C:\\new\\d"


class TestSetting:
    def test_a_box_that_already_reads_so_is_left_alone(self, mac_with):
        mac = mac_with(el("CheckBox", "켜기", id=1, value=1))
        assert "already 1" in do(mac, "set:켜기=1")[1] and not mac.done("press")

    def test_a_box_is_pressed_and_read_back(self, mac_with):
        mac = mac_with(el("CheckBox", "켜기", id=1, value=0))
        assert do(mac, "set:켜기=1")[0] == 1
        mac.on[1] = lambda: mac.change(1, value=1)
        assert do(mac, "set:켜기=1")[0] == 0

    def test_a_value_the_app_changes_is_a_failure_that_says_what_it_holds(self, mac_with):
        mac = mac_with(el("TextField", "수", id=1, value=""))
        assert do(mac, "set:수=1=2")[0] == 0 and mac.done("write") == [("write", 1, "1=2")]
        mac.on[1] = lambda: mac.change(1, value="1,000")
        status, out = do(mac, "set:수=1000")
        assert status == 1 and "'1,000'" in out

    def test_a_number_is_written_as_one(self, mac_with):
        mac = mac_with(el("Slider", "크기", id=1, value=10))
        assert do(mac, "set:크기=42")[0] == 0 and mac.done("write") == [("write", 1, 42.0)]
        assert do(mac, "set:크기=큰")[0] == 1

    def test_a_popup_takes_one_of_its_items(self, mac_with):
        mac = mac_with(el("PopUpButton", "고르기", id=1, value="하나"))
        opened = lambda: mac.put(el("PopUpButton", "고르기", el("Menu", "", el("MenuItem", "하나", id=2), el("MenuItem", "둘", id=3), id=4), id=1, value="하나"))
        mac.on[1] = opened
        mac.on[3] = lambda: mac.put(el("PopUpButton", "고르기", id=1, value="둘"))
        assert do(mac, "set:고르기=둘")[0] == 0 and mac.done("press") == [("press", 1), ("press", 3)]
        status, out = do(mac, "set:고르기=셋")
        assert status == 1 and "하나 | 둘" in out and mac.done("cancel") == [("cancel", 4)]


    def test_a_popup_whose_menu_opens_apart_from_it(self, mac_with):
        mac = mac_with(el("MenuButton", "더 보기", id=1))
        mac.on[1] = lambda: mac.contents[1].extend(el("Menu", "", el("MenuItem", "복제", id=3), id=4))
        mac.on[3] = lambda: mac.put(el("MenuButton", "더 보기", id=1))
        assert do(mac, "set:더 보기=복제")[0] == 0 and mac.done("press") == [("press", 1), ("press", 3)]

    def test_a_popup_that_keeps_its_value_is_a_failure(self, mac_with):
        mac = mac_with(el("PopUpButton", "고르기", id=1, value="하나"))
        mac.on[1] = lambda: mac.put(el("PopUpButton", "고르기", el("Menu", "", el("MenuItem", "둘", id=3)), id=1, value="하나"))
        mac.on[3] = lambda: mac.put(el("PopUpButton", "고르기", id=1, value="하나"))
        status, out = do(mac, "set:고르기=둘")
        assert status == 1 and "하나" in out

    def test_a_password_is_set_without_a_claim_to_have_read_it(self, mac_with):
        mac = mac_with(el("TextField", "암호", id=1, states=("secure",)))
        mac.on[1] = lambda: None
        assert "not confirmed" in do(mac, "set:암호=비밀")[1]

    def test_focus_tries_behind_then_in_front_then_a_click(self, mac_with):
        mac = mac_with(el("TextField", "칸", id=1))
        assert do(mac, "focus:칸")[0] == 0 and not mac.done("front", "point")
        mac = mac_with(el("TextField", "칸", id=1))
        mac.focus = lambda element: mac.calls.append(("focus", element))
        status, out = do(mac, "focus:칸")
        assert status == 1 and "does not take the focus" in out
        assert [call[0] for call in mac.calls if call[0] in ("focus", "front", "point")] == ["focus", "front", "focus", "point"]


class TestWhatChanged:
    def test_only_the_difference_is_printed(self, mac_with):
        mac = mac_with(el("CheckBox", "켜기", id=1, value=0), button("하나"), button("둘"), button("셋"))
        mac.on[1] = lambda: mac.change(1, value=1)
        out = do(mac, "press:켜기")[1]
        assert '- CheckBox "켜기" = 0' in out and '+ CheckBox "켜기" = 1' in out and "하나" not in out

    def test_nothing_changed_is_said(self, mac_with):
        assert "no change" in do(mac_with(button("켜기")), "press:켜기")[1]

    def test_a_new_screen_is_printed_whole(self, mac_with):
        mac = mac_with(button("다음", id=1), button("가"), button("나"))
        mac.on[1] = lambda: mac.put(*(button(f"새 {i}") for i in range(6)))
        out = do(mac, "press:다음")[1]
        assert "now showing:" in out and 'Button "새 5"' in out and '- Button "가"' not in out

    def test_one_more_nameless_button_does_not_renumber_the_rest(self, mac_with):
        mac = mac_with(button("추가", id=1), button(id=2), button(id=3), button("라"), button("마"))
        mac.on[1] = lambda: mac.put(button("추가", id=1), button(id=9), button(id=2), button(id=3), button("라"), button("마"))
        out = do(mac, "press:추가")[1]
        assert out.count("+ Button") == 1 and "- " not in out

    def test_long_output_is_cut_and_says_how_to_read_on(self, mac_with):
        mac = mac_with(button("채우기", id=1), *(button(f"처음 {i}") for i in range(100)))
        mac.on[1] = lambda: mac.put(button("채우기", id=1), *(button(f"처음 {i}") for i in range(100)), *(button(f"새 {i}") for i in range(90)))
        out = do(mac, "press:채우기")[1]
        assert out.count("+ Button") == 50 and "40 more lines" in out and "see:FILTER" in out
        mac.put(*(button(f"줄 {i}") for i in range(500)))
        out = see(mac)[1]
        assert len(out.splitlines()) == 401 and "101 more lines" in out

    def test_a_long_value_is_cut_with_its_length_and_whole_when_it_is_the_only_match(self, mac_with):
        mac = mac_with(el("TextArea", "글", value="가" * 300), button("나"))
        assert "가" * 80 + "… (300 characters)" in see(mac)[1] and "가" * 81 not in see(mac)[1]
        assert "가" * 300 in see(mac, "글")[1]

    def test_a_change_far_into_a_long_value_is_visible(self, mac_with):
        mac = mac_with(el("TextArea", "글", id=1, value="가" * 300 + "끝"), button("고치기", id=2))
        mac.on[2] = lambda: mac.change(1, value="가" * 300 + "새 끝")
        out = do(mac, "press:고치기")[1]
        assert "새 끝 (303 characters)" in out

    def test_a_reading_cut_short_by_silence_is_not_a_change(self, mac_with):
        mac = mac_with(button("느림", id=1), button("가"), button("나"))
        mac.on[1] = lambda: (mac.screen_facts.update(silent=True), mac.put())
        out = do(mac, "press:느림")[1]
        assert "stopped answering" in out and "- Button" not in out

    def test_an_app_that_takes_a_moment_to_react_is_waited_for(self, mac_with, clock):
        mac = mac_with(button("시작", id=1), button("가"), button("나"))
        mac.on[1] = lambda: mac.later.append((clock.now + 0.25, lambda: mac.change(1, name="멈춤")))
        assert '+ Button "멈춤"' in do(mac, "press:시작")[1]

    def test_a_state_that_is_not_printed_is_no_change(self, mac_with):
        mac = mac_with(el("Cell", "칸", id=2), button("가", id=1))
        mac.on[1] = lambda: mac.change(2, states=("focused",))
        assert "no change" in do(mac, "press:가")[1]

    def test_what_see_has_shown_is_not_the_next_steps_doing(self, mac_with):
        mac = mac_with(el("text", "느린", id=2), button("가", id=1), button("나"))
        lines = []

        def say(line):
            lines.append(line)
            if line.startswith("press:가"):  # that step is over
                mac.change(2, name="빠른")
        steps.do("앱", [parse_step(text) for text in ("press:가", "see:빠른", "press:나")], say, mac)
        assert '  text "빠른"' in lines and "- text" not in "".join(lines)

    def test_still_changing_is_said(self, mac_with, clock):
        mac = mac_with(el("text", "0", id=2), button("시작", id=1))

        def count():
            mac.change(2, name=str(clock.now))
            mac.later.append((clock.now + 0.05, count))
        mac.on[1] = count
        assert "still changing" in do(mac, "press:시작")[1]


class TestTheCall:
    def test_what_a_step_opens_a_moment_later_is_still_found(self, mac_with, clock):
        mac = mac_with(button("열기", id=1), button("가"), button("나"))
        mac.on[1] = lambda: mac.later.append((clock.now + 0.9, lambda: mac.put(button("가"), button("닫기", id=2))))
        assert do(mac, "press:열기", "press:닫기")[0] == 0 and mac.done("press") == [("press", 1), ("press", 2)]

    def test_the_first_failure_ends_it(self, mac_with):
        mac = mac_with(button("하나", id=1), button("둘", id=2))
        status, out = do(mac, "press:하나", "press:없음", "press:둘", "press:하나")
        assert status == 1 and mac.done("press") == [("press", 1)] and "steps 3-4 did not run" in out and mac.closed

    def test_coming_forward_is_reported_and_undone_even_after_a_failure(self, mac_with):
        mac = mac_with(button("하나"))
        status, out = do(mac, "front", "press:없음")
        assert status == 1 and out.splitlines()[-1] == "in front for 1.5s; 원래 앱 is in front again" and not mac.forward

    def test_an_app_that_is_not_running_is_started_by_do_alone(self, mac_with):
        mac = mac_with(button("하나"), running=())
        with pytest.raises(steps.Unavailable, match="do starts"):
            see(mac)
        assert not mac.done("start")
        assert "started /Applications/앱.app" in do(mac, "see")[1]

    def test_two_running_apps_of_a_name_are_listed_by_path(self, mac_with):
        mac = mac_with(running=(App(1, "앱", "/a/앱.app"), App(2, "앱", "/b/앱.app")))
        with pytest.raises(steps.Unavailable, match="(?s)/a/앱.app.*/b/앱.app"):
            do(mac, "see")
        assert mac.closed and not mac.done("attach")

    def test_a_web_page_is_given_time_to_show_its_elements(self, mac_with, clock):
        mac = mac_with()
        mac.web_inside = True
        mac.later.append((clock.now + 0.5, lambda: mac.put(el("WebArea", "쪽"))))
        mac.later.append((clock.now + 1.0, lambda: mac.put(el("WebArea", "쪽", button("보내기")))))
        assert "보내기" in see(mac)[1]

    def test_an_app_older_than_its_build_is_flagged_first(self, mac_with):
        mac = mac_with(button("하나"), running=(App(1, "앱", "/a/앱.app", stale=True),))
        assert see(mac)[1].startswith("running since before this build") and do(mac, "see")[1].startswith("running since before this build")

    def test_an_open_menu_is_shown_and_reported_at_the_end(self, mac_with):
        mac = mac_with(button("더 보기", id=1), button("가"), button("나"))
        mac.on[1] = lambda: mac.put(button("더 보기", id=1), button("가"), button("나"), el("Menu", "", el("MenuItem", "복제", id=5)))
        out = do(mac, "press:더 보기")[1]
        assert '+ MenuItem "복제"' in out and "a menu is still open: 복제" in out.splitlines()[-1]

    def test_the_next_step_waits_until_a_chosen_menu_has_closed(self, mac_with, clock):
        """The app acts on the choice only when its menu has closed."""
        mac = mac_with(el("Menu", "", el("MenuItem", "복제", id=5)), button("다음", id=6))
        closed = []
        mac.on[5] = lambda: mac.later.append((clock.now + 0.4, lambda: (closed.append(True), mac.put(button("다음", id=6)))))
        mac.on[6] = lambda: closed.append("next")
        assert do(mac, "press:복제", "press:다음")[0] == 0 and closed == [True, "next"]

    def test_a_new_permission_window_stops_the_call(self, mac_with):
        mac = mac_with(button("허락 받기", id=1), button("다음", id=2), permission=((7, "예전 창"),))
        mac.on[1] = lambda: mac.screen_facts.update(permission=((7, "예전 창"), (8, "연락처에 접근하려고 합니다")))
        status, out = do(mac, "press:허락 받기", "press:다음")
        assert status == 1 and "a macOS permission window is open (연락처에 접근하려고 합니다); it needs the person" in out and "예전" not in out
        assert mac.done("press") == [("press", 1)]

    def test_a_permission_window_stops_the_call_even_while_the_app_is_silent(self, mac_with):
        mac = mac_with(button("허락 받기", id=1), button("다음", id=2))
        mac.on[1] = lambda: mac.screen_facts.update(silent=True, permission=((8, "연락처"),))
        assert do(mac, "press:허락 받기", "press:다음")[0] == 1 and mac.done("press") == [("press", 1)]

    def test_a_permission_window_is_read_but_not_pressed(self, mac_with):
        mac = mac_with(button("허용", id=1), running=(App(1, "앱", "/a", "com.apple.UserNotificationCenter"),))
        assert 'Button "허용"' in see(mac)[1]
        status, out = do(mac, "see", "press:허용")
        assert status == 1 and not mac.done("press") and "the person has to answer it" in out

    def test_running_out_of_time_says_what_did_not_run(self, mac_with):
        mac = mac_with(button("하나", id=1), button("둘"))

        def over():
            raise OutOfTime(Back(15.0, "원래 앱"))
        mac.on[1] = over
        status, out = do(mac, "see", "press:하나", "press:둘")
        assert status == 4 and "stopped during step 2 of 3 (press:하나), which may have taken effect; step 3 did not run" in out and "원래 앱 is in front again" in out

    def test_an_interruption_puts_things_back_and_says_how_far_it_got(self, mac_with):
        mac = mac_with(button("하나", id=1))

        def signalled():
            raise steps.Interrupted(15)
        mac.on[1] = signalled
        status, out = do(mac, "front", "press:하나", "see", "see")
        assert status == 143 and "stopped during step 2 of 4 (press:하나), which may have taken effect; steps 3-4 did not run" in out and "in front again" in out and not mac.forward

    def test_quitting_is_a_change_like_any_other(self, mac_with):
        mac = mac_with(button("종료", id=1))
        mac.on[1] = lambda: mac.screen_facts.update(running=False)
        status, out = do(mac, "press:종료")
        assert status == 0 and "the app quit" in out
        assert do(mac, "press:종료")[0] == 1

    def test_waiting(self, mac_with, clock):
        mac = mac_with(el("text", "불러오는 중", id=1))
        mac.later.append((clock.now + 3, lambda: mac.change(1, name="다 됐음")))
        status, out = do(mac, "wait:!불러오는", "wait:됐음", "wait:0.5")
        assert status == 0 and '+ text "다 됐음"' in out
        started = clock.now
        assert do(mac, "wait:없는 글")[0] == 1 and 9.9 < clock.now - started < 11

    def test_a_chosen_window_gives_way_to_a_new_one(self, mac_with):
        mac = mac_with(button("새 창", id=1), title="처음")

        def opened():
            mac.windows[2] = "새것"
            mac.put(button("새 단추", id=2), window=2)
            mac.current = 2
        mac.on[1] = opened
        assert do(mac, "window:처음", "press:새 창", "press:새 단추")[0] == 0 and mac.done("press") == [("press", 1), ("press", 2)]


    def test_a_chosen_window_that_closes_gives_way_to_the_apps_own(self, mac_with):
        mac = mac_with(button("여기", id=1), title="처음")
        mac.windows[2] = "둘째"
        mac.put(button("닫기", id=2), window=2)
        mac.on[2] = lambda: mac.windows.pop(2)
        assert do(mac, "window:둘째", "press:닫기", "press:여기")[0] == 0 and mac.done("press") == [("press", 2), ("press", 1)]

    def test_windows_of_the_same_title_are_numbered(self, mac_with):
        mac = mac_with(title="무제")
        mac.windows[2] = "무제"
        mac.put(button("둘째 것", id=2), window=2)
        assert "add #N" in do(mac, "window:무제")[1]
        assert do(mac, "window:무제#2", "press:둘째 것")[0] == 0

    def test_a_window_on_another_desktop_space_is_mentioned(self, mac_with):
        mac = mac_with(elsewhere=True)
        mac.windows.clear()
        assert "has one on another" in see(mac)[1]

    def test_going_to_another_app_is_told_apart_from_going_back(self, mac_with):
        mac = mac_with(button("가"))
        mac.back = lambda: Back(2.0, "사파리", moved_on=True)
        assert "사파리 had come to the front since, so nothing was put back" in do(mac, "front")[1]


class TestTheRest:
    def test_scrolling_by_a_page_and_to_the_end(self, mac_with):
        mac = mac_with(el("ScrollArea", "작은", button("가"), id=1, frame=(0, 0, 50, 50)), el("ScrollArea", "", button("나"), id=2, frame=(0, 0, 500, 500)))
        mac.bars = {1: {"vertical": (0.5, 0.2)}, 2: {"vertical": (0.0, 0.5)}}
        assert "scrolled to 45%" in do(mac, "scroll:down")[1] and mac.done("scroll_to")[-1] == ("scroll_to", 2, "vertical", 0.45)
        assert "to the end" in do(mac, "scroll:가=bottom")[1] and mac.done("scroll_to")[-1][1] == 1
        assert "already at the end" in do(mac, "scroll:가=down")[1] and not mac.done("front", "wheel")

    def test_without_a_scroll_bar_the_wheel_turns_in_front(self, mac_with):
        mac = mac_with(el("WebArea", "쪽", button("가"), id=1, frame=(0, 0, 400, 300)))
        assert do(mac, "scroll:down")[0] == 0 and mac.done("front", "wheel") == [("front",), ("wheel", 1, 0, 270.0, False)]

    def test_the_size_the_app_allowed_is_told(self, mac_with):
        assert "now 600x400\n" in do(mac_with(button("가")), "size:600x400")[1].replace(" (", "\n(")
        assert "now 200x200, the closest the app allows" in do(mac_with(button("가")), "size:100x100")[1]

    def test_icons_are_numbered_and_named(self, mac_with):
        icons = (el("MenuBarItem", "별", id=1)[0], el("MenuBarItem", "달", id=2)[0])
        mac = mac_with(icons=icons)
        assert 'icon#2 "달" in the menu bar' in see(mac)[1]
        assert do(mac, "icon#2", "icon:별")[0] == 0 and mac.done("press") == [("press", 2), ("press", 1)]
        assert "choose one" in do(mac, "icon")[1]

    def test_menus_list_state_and_shortcut(self, mac_with):
        mac = mac_with()
        mac.bar = [*el("MenuBarItem", "보기", el("Menu", "", el("MenuItem", "눈금자", mark="✓", shortcut=(frozenset({"cmd", "shift"}), "r")), el("MenuItem", ""), el("MenuItem", "확대", states=("disabled",))))]
        out = do(mac, "menus", "menus:보기")[1]
        assert "눈금자 (✓)  shift+cmd+r" in out and "확대 (disabled)" in out and "put front before" in out

    def test_a_capture_says_how_to_turn_a_point_in_it_into_one_in_the_window(self, mac_with, tmp_path):
        mac = mac_with()
        assert "divide by 2" in do(mac, f"shot:{tmp_path}/a.png")[1]
        mac.capture = lambda path: Picture(1200, 800, 2.0, -10, 0, 1)
        assert "add -10,0" in do(mac, f"shot:{tmp_path}/a.png")[1] and "1 menu or popover windows could not be captured" in do(mac, f"shot:{tmp_path}/a.png")[1]
        mac = mac_with()
        assert do(mac, f"shot:{tmp_path}/none/a.png")[0] == 1 and not mac.done("capture")

    def test_dropping_needs_the_file(self, mac_with, tmp_path):
        mac = mac_with(el("Group", "곳", id=1))
        assert do(mac, f"drop:{tmp_path}/none.txt->곳")[0] == 1 and not mac.done("drop")
        (tmp_path / "a.txt").write_text("")
        assert do(mac, f"drop:{tmp_path}/a.txt->곳")[0] == 0 and mac.done("drop") == [("drop", f"{tmp_path}/a.txt", 1)]
