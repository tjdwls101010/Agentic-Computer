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
