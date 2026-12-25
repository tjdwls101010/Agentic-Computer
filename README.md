# Agentic Computer

**A Claude Code skill that lets Claude operate Mac apps by the names of their controls instead of by looking at screenshots.** It reads what a window holds, then presses, types, drags and captures, many steps in one call, mostly while the app stays behind whatever you are doing.

The usual loop of taking a screenshot, thinking and clicking is slow because every round trip to the model costs seconds, while a click costs a fraction of one. So the skill, `computer`, sends a whole sequence at once and gets back only what each step changed:

```console
$ uv run cli.py do Grapher "menu:Equation > New Equation" "type:x^2" key:return shot:graph.png
menu:Equation > New Equation -> chose "New Equation" (0.3s)
  + Row#1
type:x^2 -> sent, not confirmed (0.4s)
  no change in what the app tells accessibility
key:return -> sent (0.2s)
  + CheckBox#1 = 1
shot:graph.png -> saved, 1200x826; for the X,Y of a point in it, divide by 1.16
```

![Grapher showing a parabola for y=x², captured by the last step](docs/grapher.png)

Grapher never came to the front during this call. The parabola is drawn, not a control, so only the capture shows it; the skill tells Claude about that difference.

## What it does

- **Reads** windows, sheets, popovers, open menus and menu bar icons, with the state and value of each control.
- **Presses, selects, sets and types**, whatever your input source. A name counts only when it matches in full: asked for "Delete" in a window that has only "Delete All", it presses nothing and says what is there.
- **Uses the real pointer and trackpad** where nothing else works: clicks with modifiers, hovering, dragging through several points, dropping files, long presses, pinching and rotating.
- **Says what changed** after every step and stops at the first one that fails.

Claude calls it by itself when work has to go through an app's interface. `do --help` lists all 25 steps.

- "Open the app you just built and check that every button works."
- "Try Calculator's scientific mode and tell me what it can do."
- "Which switches are on in the Menu Bar page of System Settings?"

It is not for web pages, for running a project's automated tests, or for documents that can be read as files.

## What happens on your Mac meanwhile

- **Apps stay in the background.** A step that cannot work there brings the app forward after waiting for a pause in your typing, five seconds at most, and then goes ahead even if you are still typing. **What you type while that app is in front goes into it.**
- **You get your place back.** Your app and pointer return when the call ends, also when it fails or is interrupted, and an app stays in front for 15 seconds at most.
- **If you switch to another app, it stops there** and leaves everything as you put it. One exception: if you go with ⌘Tab to the very app it has just acted on, it cannot tell that from the app coming forward by itself, and takes you back when the call ends.
- **macOS password and permission windows are never pressed.** They are reported, and you answer them.
- **Reading is approved in advance, acting is not.** `see` runs without asking; every `do` goes through your own Claude Code permission mode.
- **What it reads goes into your conversation with Claude**, window text and captures included. The tool itself sends nothing anywhere.

## Install

```sh
npx skills add tjdwls101010/Agentic-Computer
```

Or clone it and link the skill, so that `git pull` updates it:

```sh
git clone https://github.com/tjdwls101010/Agentic-Computer.git
mkdir -p ~/.claude/skills
ln -s "$PWD/Agentic-Computer/.claude/skills/computer" ~/.claude/skills/computer
```

You need:

- [Claude Code](https://claude.com/claude-code) and [uv](https://docs.astral.sh/uv/)
- Apple's command line tools (`xcode-select --install`). The skill compiles its small helper on first use.
- **Accessibility** permission for the app Claude Code runs in, such as your terminal: System Settings > Privacy & Security > Accessibility. For captures, **Screen & System Audio Recording** as well.

## How fast it is

One task, given to Claude Opus 5.6 with the same words each time: find out how Grapher behaves in four respects and write it down.

| | Time | Found all four |
|---|---|---|
| No tool, Claude writing its own scripts | 321 s, 302 s | 1 of 2 |
| [agent-desktop](https://github.com/vercel-labs/agent-desktop) alone | 307 s, 409 s | 0 of 2 |
| agent-desktop with a short skill | 578 s | 1 of 1 |
| **This skill** | 158 s, 123 s, 167 s, 113 s | 4 of 4 |

This is one task and a handful of runs, so take the direction from it, not the ratio. In another trial, Claude found all four flaws planted in a small app, including a button label that was cut off.

## Limits

- **Tested only on macOS 26.5 with Claude Opus 5.6.** Within that, SwiftUI, AppKit and Electron apps are covered by tests.
- **Not tested:** Catalyst and Qt apps, games, several displays, full-screen spaces, and menu bar apps without any window.
- **Apps that tell accessibility little** can only be worked by position and capture, which is slower.
- Pinching and rotating rely on macOS event fields that Apple does not document, so a macOS update can break them.

If it pressed the wrong thing or missed a control, an [issue](https://github.com/tjdwls101010/Agentic-Computer/issues) with the app, the command and its output is the most useful thing you can send. Take private text out of the output first.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The design, its evidence and the rejected alternatives are in [`.claude/plans`](.claude/plans) (Korean).

## License

[MIT](LICENSE). agent-desktop was the starting point for the idea; none of its code is used. This project is not affiliated with Apple. macOS, Grapher and Calculator are products of Apple Inc.
