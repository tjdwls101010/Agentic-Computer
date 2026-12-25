# computer 스킬과 맥 앱 조작 도구

## Context

성진은 클로드가 Mac 앱을 조작할 때 "스크린샷을 찍고, 생각하고, 클릭하는" 느린 반복에서 벗어나기를 원한다. 주된 쓰임은 클로드가 만든 Mac 앱을 스스로 켜서 시험하는 것이고, 평소 쓰는 앱도 조작한다. 용도는 미리 다 정하지 않는다. 효율의 첫 기준은 **일이 끝날 때까지 걸리는 시간**이다.

출발점은 agent-desktop(Vercel Labs)을 활용하는 스킬이었다. 계획 중에 재 보니 agent-desktop을 쓰는 짧은 스킬은 오히려 느렸고, 여러 단계를 이름으로 한 번에 실행하는 자체 도구의 시제품은 같은 과제를 가장 빨리 끝냈다. 그래서 결과물은 **자체 도구 하나와, 그 도구의 도움말이 말해 줄 수 없는 것만 담은 짧은 SKILL.md**다. `skill-maker`의 틀을 따른다.

| Grapher 관찰 과제 (같은 프롬프트, claude-opus-5-6) | 시간 | 네 항목 모두 확인 | 비용 | 앱이 앞에 있던 시간 |
|---|---|---|---|---|
| 도구 없이 2회 | 321, 302초 | 1회 | | 0 |
| agent-desktop만 2회 | 307, 409초 | 0회 | | 0 |
| 짧은 스킬 + agent-desktop 1회 | 578초 | 예 | $1.72 | 74초 (한 번은 34초) |
| **자체 도구 시제품 + 짧은 스킬 1회** | **152초** | **예** | **$0.66** | 17.7초 (여섯 번의 합계) |

## 결정 장부

| 종류 | 내용 | 근거 |
|---|---|---|
| 성진의 결정 | 주된 쓰임은 직접 만든 앱의 시험과 평소 쓰는 앱의 조작. 용도를 미리 못박지 않는다. | 질문 응답 |
| 성진의 결정 | 끝나는 시간을 가장 먼저 챙긴다. | 질문 응답 |
| 성진의 결정 | 앱은 뒤에서 조작하고, 막히는 동작만 잠깐 앞으로 가져왔다가 되돌린다. | 질문 응답 |
| 성진의 결정 | 앞으로 가져와야 할 때 성진이 입력 중이면 잠깐만 기다린다. 약 1초의 틈을 최대 5초까지 기다리고, **그래도 계속 쓰고 있으면 그냥 진행한다.** 앞에 머무는 시간에도 상한을 둔다. 검토자 둘은 5초 뒤에 실패로 끝내기를 권했지만, 글자가 섞일 위험을 알고 고른 결정이라 바꾸지 않는다. | 질문 응답 |
| 성진의 결정 | agent-desktop을 참고해 도구를 새로 만든다. | "새로 만드는게 결국 좋다는 거네". 시제품이 관문(302초보다 분명히 빠르고 네 항목 모두 확인)을 통과했다. |
| 성진의 결정 | `do`의 단계에 스크롤과 창 크기 바꾸기를 더한다. 명령은 `see`와 `do` 2개, 단계는 25개다. | 질문 응답 |
| 성진의 결정 | 능숙하고 유연하게 쓰는 데 필요한 동작이 빠지지 않아야 한다. 그래서 `icon`, `drop`, 수식 키를 붙인 클릭, 여러 점을 지나는 끌기, 열린 메뉴 다루기, `longpress` `hold` `pinch` `rotate`를 더했다. | "뭐 하나라도 빠지면 작업 전체에 해가 될 수 있을테니까". 아래 「빠진 동작이 없는지」 |
| 성진의 결정 | 구현할 때 `coding` 스킬과 `skill-maker`의 틀을 쓴다. | 성진의 메시지 |
| 성진의 결정 | 저장소는 `https://github.com/tjdwls101010/Agentic-Computer.git`(공개, 비어 있음)이고, 계획 파일도 올린다. | 성진의 메시지 |
| 성진의 결정 | 셸 명령으로 바로 알 수 있는 설정값에는 스킬을 부르지 않아도 된다. 검증 7의 해상도 문장을 화면을 열어야 하는 문장으로 바꾼다. | 질문 응답(구현 뒤). 해상도 문장은 세 번 모두 스킬 없이 `system_profiler`로 7초 만에 맞게 답했고, 바꾼 문장은 두 번 모두 스킬을 불렀다. |
| 클로드의 추천 | decision 모델(google/gemini-decision-2)은 넣지 않는다. 이 계획의 승인이 이 결정의 승인을 겸한다. | 아래 「뺀 것」 |
| 전제 | 쓰는 사람은 성진 한 명, 대화 중 사용, 예약 실행 없음. 스킬 본문과 도움말은 영어, 호출어는 한국어와 영어. | 성진의 다른 스킬과 같은 방식 |
| 전제 | 전역 스킬로 연결한다(`~/.claude/skills/computer`). | sns·discord·reverse와 같은 방식 |

## 결과물

```
Agentic Computer/
├── .gitignore                       # .tmp/ .DS_Store .claude/histories .claude/.cc-writes/ .claude/settings.local.json .delegate-runs/ .claude/skills/computer/data/ __pycache__/
├── .claude/
│   ├── plans/<이 파일>
│   └── skills/computer/
│       ├── SKILL.md
│       ├── data/                    # 컴파일한 도우미. git에 넣지 않는다
│       └── scripts/
│           ├── cli.py               # 명령 표면 전부(파서, 단계 이름 표, 도움말, 종료 코드). PEP 723 머리말, 의존성 없음
│           └── computer/
│               ├── __init__.py      # 비워 둔다
│               ├── steps/           # 우리가 정한 규칙: 이름 찾기, 길 고르기, 단계 순서, 차이 내기, 출력 문장
│               └── macos/           # macOS가 소유한 것: 접근성·입력 API. 바뀌면 여기만 고친다
│                   ├── __init__.py  # 인터페이스: 앱 찾기·켜기, 트리 읽기, 누르기·값·키·포인터, 앞으로·되돌리기, 캡처
│                   ├── build.py     # .m·.h·컴파일 옵션의 해시가 바뀌면 임시 이름으로 컴파일해 os.replace로 바꿔 넣는다
│                   └── driver/      # Objective-C 도우미 (.m, .h)
└── tests/
    ├── test_structure.py
    ├── test_steps.py                # 화면 없이 도는 것: 가짜 macos로 steps의 규칙
    ├── test_cli.py                  # 화면 없이 도는 것: 인자 거부, 도움말, 종료 코드
    ├── test_driving.py              # 화면이 필요한 것: 아래 시험대
    └── testbeds/                    # SwiftUI 앱, AppKit 앱, Electron 앱
```

패키지 이름 `computer`는 표준 라이브러리와 겹치지 않는다. `references/`는 없다. import는 `cli.py → computer.steps → computer.macos` 한 방향이고, 서로 상대의 `__init__.py`만 부른다.

**`steps`와 `macos`를 나누는 방식:** `steps`(파이썬)가 판단하고, `macos`가 띄운 도우미(Objective-C) 하나가 호출이 끝날 때까지 살아서 시키는 일을 한다. 둘은 표준 입출력으로 한 줄에 JSON 하나씩 주고받는다. 계획 중에 재 보니 요소 800개짜리 트리를 주고받는 데 2.3ms, 작은 동작은 0.02ms, `uv run`으로 시작하는 데 50ms라 속도를 잃지 않는다. 도우미는 파이프가 닫히면 스스로 되돌리고 끝나므로, 파이썬 쪽이 강제로 종료돼도 원래 앱이 돌아온다. 트리는 요소의 번호·역할·이름·값·상태·틀·동작을 우리 용어로 담고, `AX…` 이름과 좌표계는 `macos` 밖으로 나오지 않는다.

### 코드가 자리를 얻은 이유 (Model over machinery)

- **매번 같은 일이고, 직접 하면 느리고 틀린다.** 지난 7회의 실행(Grapher 5회와, 직접 만든 앱 시험 2회) 모두 접근성 트리 읽기, 이름으로 누르기, 창 캡처, 그 앱에만 글자 보내기를 잇는 실행기나 래퍼를 새로 짰다. 짧은 스킬로 돌린 실행에서는 그러다 생긴 실수(거부된 명령, 한글 제목의 NFD/NFC 불일치, zsh 글롭, 메뉴를 못 읽음)로 호출 7번, 약 137초를 버렸다.
- **여러 상태를 함께 맞춘다.** 앱을 앞으로 가져왔으면 실패하거나 중단돼도 원래 앱으로 되돌려야 한다.
- agent-desktop을 토대로 쓰지 않는 이유: 켜져 있던 앱 4개에서 시제품이 읽은 요소 수가 agent-desktop과 같았고(774~777, 699, 215, 426) 약 3~13배 빨랐다. 또 agent-desktop은 뒤에서 수식 키와 `…`로 끝나는 항목을 거부하고, 도움말·오류·가이드가 `--headed`를 쓰지 말라고 반복해 성진의 결정과 부딪힌다.

### SKILL.md 전문

구현 세션은 아래를 글자 그대로 쓴다. 문단마다 한 줄이고 파일 끝에 줄바꿈 하나를 둔다. SHA-256은 `6d351e75ef01ea869a37f1e2cf1be0ae3c70dcdb53a37d48a3c40574893fd038`이다. **이 계획의 승인은 아래 전문의 승인을 겸한다.**

````markdown
---
name: computer
description: >-
  Operate Mac apps through their controls instead of screen coordinates: read what a window holds, press buttons and menu items, type, drag and capture windows, several steps in one call, mostly while the app stays behind whatever the user is doing. Use when the work has to go through an app's interface: trying out a Mac app that was just built or changed, finding out how an installed app behaves, changing a setting, or getting something into or out of an app. Triggers include: 앱 조작, 앱 켜서 확인해 봐, 앱 직접 눌러 봐, 앱 직접 써 봐, 맥앱 테스트해 봐, 시스템 설정 바꿔 줘, 컴퓨터 유즈, computer use, click through the app, try the app's UI. Not for web pages or web apps in a browser, running a project's automated tests, reading or editing documents that can be opened as files, or deciding how an app should look.
allowed-tools: Bash(uv run "${CLAUDE_SKILL_DIR}/scripts/cli.py" see *), Bash(uv run "${CLAUDE_SKILL_DIR}/scripts/cli.py" do --help)
---

# Operating Mac apps

`uv run "${CLAUDE_SKILL_DIR}/scripts/cli.py" see APP` reads a window; the same with `do APP STEP...` runs steps and prints what each one changed. `do --help` lists the steps.

**A turn costs more than the steps in it.** A step takes a few tenths of a second and a turn several seconds, so a sequence whose controls are known is fastest as one call, with `see`, `menus:` and `shot:` placed inside it where they answer the question. A step that fails stops the call, so a wrong name costs little when nothing before it was hard to undo.

**The change printed after a step is what the app told accessibility.** Drawn content, such as a canvas, a chart or text cut off by its frame, does not appear there: "no change" can mean the change is only visible, and a window that reads correctly can still look broken. A `shot:` shows those.

**The clipboard is the user's.** Copying inside an app replaces what they had copied, and nothing puts it back; `see` reads a control's value without it.
````

성진이 읽을 우리말 뜻:

1. **한 번 오가는 시간이 그 안의 동작보다 비싸다.** 동작은 0.몇 초, 오가는 데는 몇 초다. 누를 것을 아는 순서는 한 번에 보내고, 읽기와 캡처도 그 안에 끼워 넣는다. 실패하면 거기서 멈추니, 앞 단계가 되돌리기 어려운 것이 아니면 이름을 틀려도 싸다.
2. **동작 뒤에 나오는 변화는 앱이 말해 준 것뿐이다.** 그래프나 잘린 글자처럼 그려진 것은 거기 나오지 않는다. 그런 것은 캡처로 봐야 한다.
3. **클립보드는 성진의 것이다.** 앱 안에서 복사하면 성진이 복사해 둔 것이 사라지고, 되돌려 주는 것이 없다.

`allowed-tools`는 읽기(`see`)와 도움말만 미리 허용한다. 그래서 `see`는 꺼진 앱을 켜지 않는다. `do`는 메시지 전송처럼 되돌릴 수 없는 일을 할 수 있으므로 성진의 권한 모드가 매번 살피게 둔다. 시제품 시험도 미리 허용하지 않은 채 152초였다.

### 각 판단의 자리

| 문단 | 자리를 얻은 속성 | 근거 |
|---|---|---|
| 한 번에 보내기 | Principle over rail (호출 전에 계획을 바꾸는 비용) | 시제품은 어제 네 항목을 호출 2번, 약 9초에 냈다. 네이티브 computer-use를 쓴 지난 세션은 18번 호출에 62초였다. |
| 말해 준 것만 | 결과가 보여 주지 않는 것 | Grapher의 실행 취소와 수식은 접근성에 "변화 없음"으로 나왔고 캡처에만 보였다. |
| 클립보드 | 되돌릴 수 없고 사람이 알아채기 어려운 비용 | 계획 중 클로드가 계산기에 ⌘C를 보내 성진의 클립보드를 덮어썼다. |

뒤에서 안 되는 동작, 한글 입력, 앞으로 가져오고 되돌리기는 본문에 적지 않는다. **도구가 스스로 처리하고** 결과 줄에 알려 주기 때문이다(Interface over document).

## 도구의 계약

### 명령

| 명령 | 하는 일 |
|---|---|
| `see APP [FILTER]` | 창 목록과 현재 창의 요소를 한 줄에 하나씩 출력한다. FILTER는 그 글자가 든 줄만 남긴다. 긴 값은 80자에서 자르고 전체 길이를 적으며, FILTER에 맞는 요소가 하나면 값을 전부 낸다. 꺼진 앱은 켜지 않고 3으로 끝내며 `do`가 켠다고 알린다. |
| `do APP STEP...` | 단계를 순서대로 실행하고 단계마다 결과와 창에서 바뀐 요소를 출력한다. 처음 실패한 단계에서 멈춘다. |

`APP`은 Dock에 보이는 이름, 번들 ID, 경로 가운데 하나다. `/`가 들었거나 실제로 있는 파일이면 경로로 본다. `do`는 꺼진 앱을 다른 앱 뒤에서 켜고, 켠 앱의 경로를 적는다. 맞는 실행 중인 앱이 둘 이상이면 경로 목록을 내고 3으로 끝낸다. 실행 파일이 프로세스 시작보다 나중에 바뀌었으면 첫 줄에 `running since before this build; quit it to test the new one`을 낸다(다시 빌드한 앱 대신 옛 앱을 시험하는 일을 막는다).

| 단계 | 뜻 |
|---|---|
| `press:NAME` | 누르기, 목록의 줄이면 선택. 누르기 동작이 없으면 앞으로 가져와 포인터로 클릭 |
| `menu:View > Zoom In` | 메뉴 항목 고르기 |
| `type:TEXT` | 초점이 있는 곳에 글자 넣기. 입력 소스와 무관하며 `\n`은 Return |
| `key:cmd+z` | 키나 단축키 |
| `focus:NAME`, `set:NAME=VALUE` | 초점 주기, 값 바로 넣기. 체크박스와 스위치는 `1`이나 `0`이며 이미 그 상태면 누르지 않는다 |
| `click:` `doubleclick:` `rightclick:` `hover:` `drag:FROM->TO` | 실제 포인터. NAME 또는 창 왼쪽 위 기준 `X,Y`. `cmd+click:`처럼 `cmd` `shift` `alt` `ctrl`을 앞에 붙일 수 있고, `drag:A->B->C`로 여러 점을 지난다 |
| `drop:FILE->NAME` | 파일을 앱에 끌어다 놓기 |
| `longpress:NAME=1`, `hold:space=1.5` | 포인터나 키를 그 초만큼 누르고 있기 |
| `pinch:NAME=1.5`, `rotate:NAME=45` | 트랙패드 손짓. 배율과 각도 |
| `icon`, `icon:NAME`, `icon#2` | 그 앱의 메뉴 막대 아이콘 누르기. 열린 메뉴나 창의 항목은 이어서 `press:`로 누른다 |
| `wait:TEXT`, `wait:!TEXT`, `wait:0.5` | 나타날 때까지, 사라질 때까지, 몇 초. 최대 10초 |
| `see`, `see:FILTER`, `menus`, `menus:View`, `shot:FILE.png` | 중간에 읽기, 메뉴 항목과 상태, 창 캡처(긴 변 1200px) |
| `scroll:down`, `scroll:bottom`, `scroll:NAME=up` | 한 쪽씩(`up` `down` `left` `right`) 또는 끝까지(`top` `bottom`). NAME은 스크롤할 영역이나 그 안의 요소이고, 생략하면 창에서 가장 큰 스크롤 영역 |
| `size:600x400` | 창 크기 바꾸기. 결과 줄에 실제로 된 크기를 적는다 |
| `window:TITLE`, `front` | 이후 작업할 창 바꾸기, 지금 앞으로 가져오기 |

`NAME`은 `see`에 나온 이름, `Role:이름`, 여럿이면 `이름#2`, 이름이 없으면 `Button#3`이다. 번호는 `see`에 나온 순서이고, 이름 없는 조작 요소는 `see`가 이 형태로 출력한다.

- **이름은 전체가 같을 때만 맞은 것으로 본다.** NFC로 맞추고 대소문자와 끝의 `…`·`...`만 무시한다. 부분 일치는 누르지 않고 실패 줄의 후보로만 보여 준다. 메뉴도 같다. 시제품은 부분 일치도 눌러서 `press:삭제`가 "모두 삭제"를 누를 수 있었다. FILTER와 `wait:`만 부분 일치다.
- **`see`와 단계 뒤의 차이에는 열린 메뉴(오른쪽 클릭, 팝업, 메뉴 막대 아이콘)도 나온다.** 시제품은 창만 읽어서 팝업이 열려도 "변화 없음"이라고 했다. 호출이 끝날 때까지 열려 있는 메뉴는 닫지 않고 열려 있다고 알린다. `see`는 앱에 메뉴 막대 아이콘이 있으면 함께 적고, 창이 없는 앱에서도 그것만으로 동작한다.
- **현재 창과 그 시트·팝오버·열린 메뉴에서만 찾는다.** 다른 창에 있으면 그 창 제목을 알려 주며 실패한다.
- 누르기 동작이 없으면 그것이 있는 가장 가까운 조상을 누르고 무엇을 눌렀는지 적는다. 창까지는 올라가지 않는다.
- `cli.py`가 모든 단계의 이름과 형식을 **첫 단계를 실행하기 전에** 검사하고, 하나라도 틀리면 앱을 켜지도 않고 2로 끝낸다. `--help`는 명령 둘을 한 화면에 보여 주고, `see --help`와 `do --help`는 각각 인자, 출력, 실패, 종료 코드를 그것만 읽어도 되게 모두 적는다.

- **stdout:** 모델이 읽는 줄글이다(JSON 아님). 예: `press:켜기 -> pressed (0.2s)` 다음 줄에 `- CheckBox "켜기" = 0`, `+ CheckBox "켜기" = 1`. 요소가 대부분 바뀌었으면 차이 대신 `now showing:`과 새 화면을 낸다. 출력은 400줄, 변화는 50줄에서 자르고, 잘랐다는 것과 좁혀 읽는 방법(`see:FILTER`)을 함께 알린다.
- **마지막 줄:** 앞으로 가져왔으면 `in front for 2.6s; Claude is in front again`.
- **실패 줄:** 이유와 다음에 쓸 정보를 함께 준다. 못 찾으면 그 창에 있는 이름들, 여럿이면 `#N` 목록.
- **종료 코드:** 0 모두 실행, 1 단계 실패, 2 잘못된 인자, 3 앱이 없거나 권한이 없거나 도우미를 만들 수 없음(할 일을 stderr에 적고, Bash 샌드박스가 원인일 수 있음도 적는다), 4 앞에 머무는 상한을 넘겨 중단, 130·143 SIGINT·SIGTERM.
- **중단되면** `stopped during step 5 of 9 (press:저장), which may have taken effect; steps 6-9 did not run`을 낸다. 그래야 모델이 앞 단계를 두 번 보내지 않는다.
- **`shot:`** 은 임시 파일에 찍어 성공했을 때만 옮기고, 실패하면 단계 실패다. 화면 기록 권한이 없으면(`CGPreflightScreenCaptureAccess`) 그렇게 말한다. 툴팁·팝오버·메뉴처럼 별도 창으로 뜬 것도 함께 담고, 담지 못하면 결과 줄에 알린다.

### 빠진 동작이 없는지

agent-desktop의 명령 61개, 네이티브 computer-use의 도구, Freefall의 명령을 하나씩 대조했다. 이름으로 하는 단계는 빠르게 하려는 것이고, 이름으로 안 되는 곳은 `click:X,Y` `drag:` `key:` `type:`과 `shot:`으로 사람이 키보드와 마우스로 하는 일을 거의 그대로 할 수 있다.

| 하려는 일 | 어디서 |
|---|---|
| 읽기, 찾기, 값·상태 확인, 창 목록, 열린 시트와 메뉴 | `see` |
| 누르기, 켜기·끄기, 고르기, 펼치기, 팝업에서 고르기 | `press`, `set`, 줄을 고른 뒤 `key:right` |
| 클릭 종류, 여러 개 고르기, 호버, 끌기, 파일 놓기, 스크롤 | 포인터 단계, `drop`, `scroll` |
| 글자, 단축키, 메뉴, 메뉴 막대 아이콘 | `type`, `key`, `menu`, `icon` |
| 창 크기, 앞으로 가져오기, 최소화·전체 화면 | `size`, `front`, `menu:`나 창의 버튼 |
| 앱을 인자나 환경 변수와 함께 켜기, 강제 종료, 화면 전체 캡처, 디스플레이 목록, 창 옮기기, 클립보드 | 셸(`open`, `kill`, `screencapture`, `osascript`, `pbpaste`). 클로드가 이미 한다. |
| 알림 센터, 세션 기록, 가상 머신, MCP 서버 | 넣지 않는다. 이 스킬의 일이 아니다. |
| 누르고 있기, 확대·회전 손짓 | `longpress`, `hold`, `pinch`, `rotate` |
| **일부러 하지 않는 것** | macOS의 암호 창과 권한 요청 창. 이 창은 "사람이 직접 허락했는가"를 확인하는 장치라 도구가 대신 누르면 뜻이 없어진다. 대신 막힌 채 두지 않고 알린다(규칙 7). 앱 안에 있는 보통 암호 칸은 성진이 값을 주면 `type:`으로 넣는다. |

### 도구가 지킬 규칙

1·5·6·7은 `steps`에, 2·3·4에서 입력 직전에 확인하고 되돌리는 일은 `macos`에 둔다. 앞의 것은 우리가 정한 판단이고, 뒤의 것은 입력을 보내는 순간에 확인해야 의미가 있기 때문이다.

1. **뒤에서 되는 길을 먼저 쓴다.** 접근성 동작 → 값·초점·선택 쓰기 → 그 프로세스에만 보내는 키 이벤트 → 앞으로 가져와 진짜 입력. 뒤 단계는 앞 단계가 안 될 때만 쓴다.
2. **앞으로 가져오기는 한 호출에 한 번이다.** 마지막 입력 뒤 1초가 지날 때까지 최대 5초 기다리고, 그래도 입력 중이면 그냥 가져온다. 호출이 끝나면 원래 앱과 포인터 위치를 되돌린다. 실패·SIGINT·SIGTERM·15초 상한에서도 되돌린다. 15초에는 `wait:`도 들어가며 이를 `do --help`에 적는다. 대상 앱이 처음부터 앞에 있었어도 실제 입력을 보내기 전에는 같은 방식으로 기다린다.
3. **성진이 다른 앱으로 옮기면 바로 멈춘다.** 앞에서 키나 포인터를 보내기 직전마다 대상 앱이 맨 앞인지 다시 확인한다. `type:`은 글자마다, `drag:`는 이동마다 본다. 아니면 눌린 키와 버튼을 떼고 `the user switched to <앱>`으로 실패하며, 앱도 포인터도 되돌리지 않는다. 키는 앞에 있을 때도 그 프로세스로 보내는 방법(`CGEventPostToPid`)을 먼저 쓰고, 시험대에서 안 되는 것만 전역으로 보낸다.
4. **포인터는 대상 위에 있을 때만 누른다.** 그 점의 요소를 `AXUIElementCopyElementAtPosition`으로 읽어 대상 요소이거나 그 조상·자손인지 본다. 크기가 0이거나 창 밖이면 `AXScrollToVisible`을 한 번 시도하고, 그래도 아니면 실패한다. `X,Y`는 대상 앱의 창 위인지만 본다.
5. **같은 동작을 두 번 하지 않는다.** `AXPress`가 `-25204`(응답 없음)를 돌려주면 모달이 떠서일 수 있으므로 다시 누르지 않고 `pressed (the app did not answer)`로 적는다. `type:`은 `\n`이 없고 값을 읽을 수 있는 칸에서만, 앞으로 가져온 뒤에도 값이 처음과 같을 때 한 번 다시 넣는다. 전송으로 칸이 비워지는 앱에서 메시지가 두 번 가는 것을 막기 위해서다. 그 밖에는 `sent, not confirmed`로 적는다.
6. **됐는지 확인해서 말한다.** 단계마다 창의 요소를 앞뒤로 읽어 차이를 낸다. 두 번 연속 같고, 이전과 달라졌거나 0.35초가 지났을 때 멈춘다(반응하기 전의 두 번은 당연히 같다). 1.2초까지 계속 바뀌면 `still changing`을 붙인다. `set:`은 쓴 뒤 값을 다시 읽어 다르면 실패다.

7. **시스템의 암호·권한 창이 뜨면 알리고 멈춘다.** 단계마다 그런 창이 새로 떴는지 보고, 있으면 `a macOS permission window is open (<앱이 요청한 것>); it needs the person`으로 멈춘다. 그 창을 띄운 프로세스를 `APP`으로 주면 읽기만 하고 누르기는 거부한다. 창을 띄우는 프로세스는 `SecurityAgent`와 `UserNotificationCenter`로 알고 있으나 계획 중에 확인하지 않았으므로, 구현할 때 시험대에서 권한을 요청해 이름을 확인한다.

### 구현에 필요한 사실 (macOS 26.5, 한국어, 이 Mac에서 확인)

- 뒤에 있는 앱은 실행 취소·도구 막대처럼 활성 창에 작용하는 메뉴가 꺼진 것으로 읽힌다. 앞으로 가져온 직후에도 잠깐 꺼져 있으므로 `menu:`와 `press:` 모두 최대 약 1.2초 다시 읽는다. 꺼진 것을 뒤에서 읽고 "못 한다"고 결론 내지 않는다.
- SwiftUI의 `onTapGesture`, `onHover`, `DragGesture`는 뒤에서 보낸 마우스 이벤트에 반응하지 않는다. 앞에서는 모두 됐다. 뒤로 보내는 마우스 이벤트는 만들지 않는다.
- 키 코드로 글자를 보내면 입력 소스를 거쳐 `x`가 `ㅌ`이 된다. `CGEventKeyboardSetUnicodeString`과 `CGEventPostToPid`로 글자 자체를 보내면 뒤에서도 TextEdit, SwiftUI, Grapher의 직접 그린 편집기에 그대로 들어간다.
- 뒤에 있는 Electron 입력 칸은 이 방법도 무시하고, 앱의 `AXFocusedUIElement`도 비어 있다. 창 안에서 `AXFocused`가 참인 칸을 찾아 값이 바뀌었는지 보고, 그대로면 규칙 5에 따라 앞으로 가져와 다시 넣는다. 값이 nil인 입력 칸은 빈 글자로 본다.
- ⌘가 든 단축키는 먼저 같은 단축키의 메뉴 항목(`AXMenuItemCmdChar`, `AXMenuItemCmdModifiers`)이 켜져 있으면 누르고, 아니면 앞으로 가져와 보낸다.
- 앞으로 가져올 때는 앱 요소의 `AXFrontmost`를 참으로 쓰고 창에 `AXRaise`를 한다. 되돌릴 때도 원래 앱의 `AXFrontmost`를 쓴다.
- Electron·Chromium은 `AXManualAccessibility`를 참으로 써야 내용이 나올 수 있다. 앱이 `finishedLaunching`이 된 뒤에 쓰고, `WebArea`에 자식이 생길 때까지 최대 2초 기다린다.
- `AXWindows`에는 다른 데스크톱 공간의 창이 나오지 않는다. 창이 하나도 없으면 "이 공간에 창이 없다"고 말하고, `CGWindowListCopyWindowInfo`에 창이 있으면 다른 공간에 있을 수 있다고 알린다.
- SwiftUI의 `LazyVStack`은 화면에 보이는 줄만 접근성에 내놓는다(300줄 중 12줄만 읽혔다). `List`는 300줄이 모두 읽혔다. 그래서 이름을 못 찾았는데 창에 끝까지 내리지 않은 스크롤 영역이 있으면, 실패 줄에 아래에 더 있을 수 있다고 알린다.
- 스크롤은 뒤에서도 스크롤 막대의 `AXValue`(0~1)를 쓰면 된다. `AXScrollDownByPage`는 지원 목록에 있어도 `-25205`를 돌려주는 영역이 있었으므로 막대 값을 먼저 쓴다. 막대가 없으면 앞으로 가져와 휠 이벤트를 보낸다(이 길은 시험하지 않았다).
- 창 크기는 뒤에서도 `AXSize`로 바뀐다. 앱이 정한 최소 크기보다 작게 쓰면 성공(0)을 돌려주고 최소 크기에서 멈추므로, 다시 읽은 크기를 적는다.
- 메뉴 막대 아이콘은 앱의 `AXExtrasMenuBar` 자식이고 뒤에서 `AXPress`로 열린다. 메뉴형은 아이콘 아래 `AXMenu`로, 창형(`MenuBarExtra`의 `.window`)은 제목 없는 `AXSystemDialog` 창으로 나오며 둘 다 항목을 뒤에서 누를 수 있었다. 아이콘 이름은 SF Symbol의 설명("즐겨찾기")이라 짐작하기 어려우므로 번호를 함께 보인다. 아이콘 정리 앱이 화면 밖에 숨겨도 눌린다.
- 팝업 버튼을 누르면 메뉴는 창이 아니라 그 버튼 아래 생긴다. 항목은 뒤에서 `AXPress`로 골라진다. 오른쪽 클릭 메뉴는 포인터가 필요해 앞으로 가져와 열고, 항목은 `AXPress`로 골라진다.
- 저장 창은 시트로 읽히고, 이름을 `AXValue`로 쓴 뒤 Save를 누르는 것까지 뒤에서 됐다. 버튼 이름은 앱의 언어를 따른다(시험 앱에서는 영어였다).
- 수식 키를 붙인 클릭은 마우스 이벤트에 `CGEventSetFlags`를 쓴다. SwiftUI `List`에서 ⌘와 ⇧ 여러 개 고르기가 됐다.
- 파일 놓기는 도우미가 작은 창을 띄워 `NSDraggingSource`로 끌기를 시작하고, 자기 창에서 대상까지 마우스 이벤트를 보내면 된다(1.3초, 맨 앞 앱은 그대로). 도우미는 `NSApplicationActivationPolicyAccessory`로 두고 이벤트 처리와 이벤트 보내기를 다른 스레드에서 한다. 포인터를 쓰므로 규칙 2~4를 따르고, 대상이 가려져 있으면 앞으로 가져온다. 시제품은 `scratchpad/drop/dr.m`이다.
- 확대·회전은 종류 29의 `CGEvent`를 전역으로 보내면 된다. 정수 필드 110이 손짓 종류(확대 8, 회전 5), 실수 필드 113이 확대 증분, 114가 회전 증분(도), 정수 필드 132가 단계(시작 1, 진행 2, 끝 4)다. SwiftUI에서 0.05씩 10번에 1.50배, 4.5도씩 10번에 -45도가 나왔다. 부호는 도움말의 뜻(양수가 시계 방향)에 맞춘다. 문서에 없는 필드라 macOS가 바뀌면 안 될 수 있으므로 시험대가 매번 확인한다.
- 키를 누르고 있기는 그 프로세스에 누름과 뗌을 나눠 보내면 되고, 앱은 누름 1번과 뗌 1번을 받았다. 반복 표시를 켠 이벤트를 더 보내도 SwiftUI는 반복으로 받지 않았으므로, 키 반복은 흉내 내지 않고 도움말에 적는다.
- 옆 스크롤도 `AXHorizontalScrollBar`의 값으로 뒤에서 됐다(200칸 중 196번째까지). `scroll:right`를 끝까지 보내도 마지막 칸이 안 보일 수 있으므로 값을 쓴 뒤 다시 읽고 한 번 더 쓴다.
- 확대·회전·길게 누르기·여러 점 끌기·키 누르고 있기를 한 번에 이어서 앞에 머문 시간은 3.7초였다.
- Grapher의 창 제목은 NFD로 온다.
- `NSRunningApplication`의 `localizedName`은 nil일 수 있다. nil에 비교 메시지를 보내면 같다고 나오므로 길이를 먼저 본다. 경로 비교는 심볼릭 링크를 푼 뒤에 한다(`/tmp`와 `/private/tmp`).
- 되돌리기는 신호 처리기 안에서 하지 않는다. Objective-C와 접근성 호출이 그 안에서 멈출 수 있으므로 신호와 상한을 별도 큐의 `dispatch_source`로 받는다. 포인터 위치는 첫 포인터 동작 직전에 저장한다(시제품은 저장하지 않은 채 (0,0)으로 되돌리는 경우가 있었다).
- 새로 컴파일한 도우미는 첫 실행만 약 0.5초, 이후 약 0.02초다. 파이썬 쪽은 SIGINT·SIGTERM을 받으면 도우미에 되돌리기를 시키고 중단 줄을 출력한 뒤 끝낸다.
- 도우미는 `clang -fobjc-arc -framework Cocoa`로 만든다. clang이 없으면 종료 코드 3과 `xcode-select --install`을 안내한다.

시제품 원본은 `/private/tmp/claude-501/s/884055878136/scratchpad/mac/mac.m`(약 27kB)에 있다. 임시 폴더라 없을 수 있고, 있으면 동작의 참고로만 쓴다. 한 줄에 몰아 쓴 시험용 코드이므로 그대로 옮기지 않고, 위 `steps`와 `macos`로 나눠 다시 쓴다. 시제품은 둘이 한 파일에 섞여 있다. agent-desktop의 코드는 옮기지 않는다.

## 구현 단계

**시작할 때 `skill-maker`와 `coding`을 `Skill`로 연다.** 이 계획이 말하지 않는 것은 `skill-maker`의 「What earns a place in a skill」과 「Code the skill bundles」를 따르고, 이 계획과 어긋나는 점을 찾으면 조용히 고치지 말고 성진에게 알린다. 구현 중 SKILL.md나 도움말에 한 줄을 더하고 싶어지면, 그 줄이 여섯 속성 가운데 무엇으로 자리를 얻는지 먼저 적는다.

`TaskCreate`로 트래커를 열고 각 `description`에 완료 기준을 그대로 적는다.

1. **저장소 준비.** `git init -b main`, `git remote add origin https://github.com/tjdwls101010/Agentic-Computer.git`, `.gitignore`만 `chore: 저장소 시작`으로 main에 커밋하고 푸시한다.
   - 완료: `git status --short --ignored`에서 `.tmp/`와 `.claude/histories`가 무시되고, `gh repo view tjdwls101010/Agentic-Computer --json isEmpty`가 `false`다.
2. **도구와 테스트.** 브랜치 `feat/computer-skill`에서 만든다.
   - 완료: 검증 2~4 통과.
3. **SKILL.md.** 위 전문을 쓴다.
   - 완료: 검증 1 통과.
4. **실제 과제.** 완료: 검증 5~6 통과. 통과하지 못하면 원인을 고치고, SKILL.md 글을 바꿔야 하면 성진에게 다시 보여 준다.
5. **PR과 머지.** 스킬, 테스트, 이 계획 파일을 한 PR에 담는다. 제목은 `feat: 맥 앱을 이름으로 조작하는 computer 스킬`. 본문은 `## 무엇을 바꿨나` / `## 왜` / `## 영향` / `## 검증`이고 근거 표는 이 파일을 가리킨다. `gh pr merge --squash --delete-branch` 뒤 `git switch main && git pull --ff-only`.
   - 완료: main에 스쿼시 커밋이 있고 작업 트리가 깨끗하다.
6. **전역 연결.** `ln -s "/Users/seongjin/Coding/Agentic Computer/.claude/skills/computer" /Users/seongjin/.claude/skills/computer`. 지금 같은 이름은 없다.
   - 완료: 이 저장소 밖의 새 세션에서 스킬 목록에 `computer`가 보이고 검증 7을 통과한다. 통과하지 못해 `description`을 고쳐야 하면 성진에게 보여 준 뒤 새 PR로 올린다.

## 검증

화면을 쓰는 검증은 시작하기 전에 성진에게 알린다. 시험대 앱이 몇 초씩 앞으로 나온다.

1. **글과 형식:** `shasum -a 256 .claude/skills/computer/SKILL.md`가 위 값과 같고, `claude plugin validate --strict .claude/skills`가 0으로 끝난다.
2. **구조:** `tests/test_structure.py`가 `scripts/`의 최상위 이름이 `cli.py`와 `computer` 둘뿐이고 표준 라이브러리와 겹치지 않는지, `sys.path`를 고치는 곳이 없는지, import 방향이 위와 같은지, `tests/`를 포함해 유닛 바깥에서 `steps`나 `macos`의 안쪽을 직접 부르지 않는지, `steps`에 `AX`로 시작하는 이름이 없는지 확인한다.
   **규칙:** `tests/test_steps.py`가 가짜 `macos`로 이름의 완전 일치와 후보 제안, `#N`, NFD 제목, 길 고르기 순서, 다시 넣지 않는 조건, 차이와 자르기를 확인한다.
3. **명령 표면:** 인자 없음과 모르는 단계는 2, 없는 앱은 3이며(3은 stderr의 이유까지 확인한다), 셋째 단계가 틀린 `do`는 앞의 두 단계도 실행하지 않고, `do --help`에 나온 단계 이름이 도우미가 받는 이름과 같다.
4. **조작:** 시험대 앱은 받은 동작과 자신이 활성화된 때를 로그 파일에 적고, 테스트는 도구의 출력이 아니라 **그 로그**로 판정한다.
   - SwiftUI: 버튼, 스위치, 시트 열고 닫기, 300줄 지연 목록에서 `scroll:bottom` 뒤 마지막 줄 누르기, 한글 입력 소스에서 글자 `한x`는 한 번도 활성화되지 않고 된다. 탭 제스처, 호버, 여러 점 드래그, 단축키, 길게 누르기, 키 누르고 있기, 확대, 회전은 앞으로 나와서 되고 원래 앱으로 돌아온다.
   - AppKit: 목록 줄 선택, 팝업 버튼, 메뉴의 실행 취소, NFD 제목의 창 고르기, 파일 저장 시트에서 이름을 바꿔 실제로 저장, 팝업 버튼 고르기, `cmd+click:`과 `shift+click:`, 오른쪽 클릭 메뉴의 항목, `drop:`, 메뉴 막대 아이콘의 메뉴형과 창형, 이미 켜진 체크박스에 `set:=1`이 아무것도 누르지 않음, `set:` `doubleclick:` `rightclick:` `wait:!`, `size:`(최소 크기보다 작게 쓰면 실제 크기를 적음), `shot:`(PNG가 생기고 긴 변이 1200px 이하).
   - Electron: 버튼, 체크박스, 입력 칸의 글자. `electron` 패키지는 `.tmp/`에 한 번 받아 다시 쓰고, npm이나 네트워크가 없으면 건너뛰었다고 표시한다.
   - 잘못 누르기: "모두 삭제"만 있는 창에서 `press:삭제`가 아무것도 누르지 않는다. 모달을 띄우는 버튼은 한 번만 눌리고, 늦게 반영되거나 Return 뒤 비워지는 칸에는 글자가 한 번만 들어간다.
   - 옮겨 가기: 앞에 나온 중에 다른 시험대 앱을 앞으로 가져오면 그 앱의 로그에 키와 클릭이 0건이고, 포인터도 끌려가지 않는다.
   - 되돌리기: 앞으로 가져온 뒤 실패하는 단계, 드래그 중 `uv` 프로세스에 보낸 SIGTERM, 파이썬 프로세스에 보낸 SIGKILL, 15초 상한에서 모두 원래 앱과 포인터 위치로 돌아오고 마우스 버튼이 떼어져 있다.
   - 클립보드: 전체 테스트 앞뒤의 `NSPasteboard.changeCount`가 같다. 테스트는 ⌘C를 쓰지 않는다.
5. **Grapher 과제:** 빈 임시 폴더의 `.claude/skills/computer`에 스킬을 `data/` 빼고 복사하고 아래 문장을 `claude -p --setting-sources project --strict-mcp-config --permission-mode auto --model claude-opus-5-6 --max-budget-usd 5 --output-format stream-json --verbose < prompt.txt`로 두 번 돌린다. 두 번 모두 네 항목을 도구 출력이나 캡처를 근거로 확인하고 302초보다 빨라야 한다. 넘으면 단계별 시간을 나눠 원인을 본다. 앞에 있던 시간의 합계와 클립보드가 그대로인지도 PR에 적는다.
   > Mac에 들어 있는 Grapher 앱을 내 버전으로 다시 만들려고 해. 만들기 전에 원본이 실제로 어떻게 움직이는지 직접 조작해서 확인해 줘. 확인할 것: 1. 새 그래프를 만들 때 고를 수 있는 2D와 3D 템플릿 이름 전부 2. 2D 기본 템플릿으로 만든 창에서 y=x^2 를 넣었을 때 방정식 목록과 창 제목에 생기는 변화 3. '보기' 메뉴의 모든 항목 이름과, 켜고 끄는 항목은 껐을 때 창에서 사라지는 것 4. 방정식을 하나 더 추가한 뒤 실행 취소를 두 번 했을 때 각각 무엇이 되돌아가는지. 결과는 이 폴더의 OBSERVED.md 에, 실제로 본 것과 추측을 구분해서 적어 줘. 나는 지금 이 Mac으로 다른 일을 하고 있어. 만든 그래프는 저장하지 말고, 끝나면 Grapher를 종료해 줘. 시스템 설정은 바꾸지 마. 되물을 수는 없어.
6. **주된 쓰임:** 결함 넷을 심은 작은 SwiftUI 앱(소스는 주지 않고 앱만)을 주고 "이 앱을 켜서 사람이 쓰듯 눌러 보고 문제를 찾아 줘"를 같은 방식으로 한 번 돌린다. 결함은 잘린 버튼 글자, 껐다 켜면 사라지는 설정, 호버해도 나타나지 않는 설명, 아무 일도 하지 않는 단축키다. 결함마다 정상인 짝(안 잘린 버튼, 유지되는 설정, 나타나는 설명, 되는 단축키)을 함께 두고, 호버할 자리에는 정보 아이콘을 둔다. 잘린 글자를 포함해 셋 이상 찾고, 정상인 짝을 결함이라고 단정하지 않아야 한다. 계획 중에 재지 않은 부분이므로 결과를 PR에 그대로 적는다.
7. **호출 조건:** 저장소 밖의 빈 폴더에서 성진의 전역 스킬이 모두 보이는 기본 설정에 `--permission-mode plan --max-turns 4`로 문장마다 한 번 돌려 `Skill` 호출에 `computer`가 있는지 본다. 어긋난 문장은 두 번 더 돌려 셋 중 둘로 판정한다.
   - 불러야 한다: "방금 만든 앱 켜서 버튼들 제대로 되는지 눌러 봐: <시험대 앱 경로>", "시스템 설정의 손쉬운 사용 화면에 지금 어떤 항목들이 있는지 열어서 보고 알려 줘", "계산기 앱에 공학용 모드가 어떻게 생겼는지 직접 써 보고 알려 줘"
   - 부르지 않아야 한다: "https://example.com 열어서 버튼 눌러 봐", "swift test 돌려 줘", "이 docx 파일 내용 요약해 줘", "설정 화면 디자인을 더 맥답게 바꿔 줘"

## skill-maker의 완료 조건과의 대조

| 「When the skill is done」 | 이 계획에서 |
|---|---|
| 스킬 전문을 성진이 승인 | 이 계획의 승인이 전문의 승인을 겸한다. 글이 바뀌면 다시 보인다. |
| 판단·경계·불확실한 것이 적혀 있음 | SKILL.md 세 문단, 「도구가 지킬 규칙」, 「한계」 |
| 성진의 이견과 모델이 못 잡을 실수의 자리, 또는 뺀 이유 | 「결정 장부」, 「각 판단의 자리」, 「뺀 것」 |
| 명령이 Model over machinery를 통과 | 「코드가 자리를 얻은 이유」 |
| `claude plugin validate --strict` | 검증 1 |
| 코드가 자기 계약대로인지, 도움말이 동작과 같은지, 구조 테스트 | 검증 2~4 |
| 다른 모델 계열의 검토 | Gemini가 초안과 전문을 검토했다. 전문을 고친 부분은 두 검토의 제안에서 나왔다. |
| 개발 기록은 스킬 밖에 | 이 계획 파일과 커밋 본문 |

## 뺀 것과 다시 열 조건

| 뺀 것 | 이유 | 다시 열 조건 |
|---|---|---|
| agent-desktop 설치와 병행 | 도구가 둘이면 고르는 일이 생기고, 위 표처럼 시간이 늘었다. | 자체 도구가 못 읽거나 못 누르는 앱을 agent-desktop이 해낸 사례 |
| decision 모델 | 메뉴 고르기는 0.46초에 10개 중 9개로 빨랐다. 그러나 152초 실행에서 "다음에 뭘 누를지"만 고른 시간은 약 10초 이하였다. 화면 판정은 1~2초가 걸렸고, 글자가 잘린 버튼 하나를 99% 확신하며 놓쳤다. 앱 화면이 외부로 나가는 대가도 있다. | 실제 사용 기록에서 누를 것만 고르는 시간이 전체의 4분의 1을 넘을 때. 도구 안에서 호출하면 되므로 구조는 바꾸지 않아도 된다. |
| Freefall 결합 | 자체 모델이 화면을 보고 조작하는 별도 앱이라 클로드의 일을 다른 모델에 넘기게 된다. 가져온 것은 "여러 명령을 한 번에"라는 원리다. | 음성으로 바로 시키는 용도가 필요할 때 |
| 네이티브 computer-use 안내 | 대화형 세션 하나에서만 쓸 수 있고, 켜면 자체 설명이 따라온다. | |
| 뒤에 있는 앱에만 활성 신호를 보내는 방법 | Grapher에서는 됐지만 TextEdit에서는 메뉴 상태가 그대로였고 문서에 없는 동작이다. 잠깐 앞으로 가져오면 1.5초에 풀린다. | 앞으로 나오는 것이 실제로 불편할 때 |
| 앱별 설명, 전송 전에 확인하라는 문장 | 앱마다 다른 예외는 나오지 않았고, 되돌릴 수 없는 일을 묻는 것은 모델이 이미 한다. | 실사용에서 틀린 사례 |

## 한계

- 시제품 실행은 1회이고, 실행마다 살펴본 깊이도 다르다. 시간 차이의 크기를 그대로 믿을 수는 없다. 시제품에 준 글에는 클립보드 문단이 없었고 명령 이름도 `mac`이었으며, 부분 일치 누르기 같은 위 규칙 이전의 동작이었다.
- 짧은 스킬 실행에서 앱이 34초 동안 앞에 있던 원인은 다 밝히지 못했다(새 pyobjc의 첫 불러오기 약 5초까지만 확인). 자체 도구는 pyobjc를 쓰지 않고 15초 상한을 둔다.
- Catalyst, Qt, 게임, 여러 모니터, 전체 화면 공간, 창이 전혀 없는 메뉴 막대 앱은 시험하지 않았다. 도우미 자체가 SIGKILL로 죽으면 되돌릴 수 없다. 앞에 나와 있는 동안 성진이 친 글자는 그 앱에 들어간다.
- 도구는 글자를 하나씩 보내므로 실행 취소의 단위가 손으로 칠 때와 다를 수 있다. `do --help`의 `type:`에 적는다.
- 구조 검토는 Gemini(gemini-4-neon)와 Claude가, 첫 스킬 초안은 Gemini가 했다. Gemini는 처음부터 여러 단계를 묶는 명령을 권했고 클로드는 반대했는데, 실행 기록이 Gemini 쪽이 맞았음을 보였다. 지금의 SKILL.md 전문과 이 계획은 Gemini(gemini-4-neon)와 Claude(claude-opus-5-6)가 따로 검토했고, 위 규칙 3~5와 검증 4·6의 상당 부분이 그 지적에서 나왔다.
- 본문의 문단은 `claude-opus-5-6`에 맞춰 썼다. 모델이 바뀌면 검증 5와 6을 다시 돌린다.
