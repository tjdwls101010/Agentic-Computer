# Contributing to Agentic Computer

This repository holds one skill, `computer`, and the tool it calls. The most useful contribution is a case: the app, the command, its output, and what happened on the screen instead. Take private text out of the output first.

## Layout

```
.claude/skills/computer/
├── SKILL.md                    what the tool's own help cannot say
└── scripts/
    ├── cli.py                  the command surface: steps, help, exit codes
    └── computer/
        ├── steps/              our rules: which control a name means, which route to try, what changed
        └── macos/              everything macOS owns: accessibility, input, captures
            └── driver/         the Objective-C helper, compiled on first use into data/
tests/
├── test_steps.py               the rules, against an app made of plain data
├── test_cli.py                 the command as it is really called
├── test_structure.py           what may import what
├── test_driving.py             the whole tool against real apps
└── testbeds/                   those apps, and one with planted flaws
.claude/plans/                  decisions, evidence and rejected alternatives (Korean)
```

Imports run one way: `cli.py` → `steps` → `macos`. When macOS changes, only `macos` should need fixing. `steps` decides and `macos` carries out, so a name starting with `AX` never appears outside `macos`; `test_structure.py` checks this.

## Tests

Without the screen, a few seconds:

```sh
uv run --with pytest pytest tests/test_steps.py tests/test_structure.py tests/test_cli.py
```

With real apps, about three minutes:

```sh
uv run --with pytest pytest tests/test_driving.py
```

**The second one takes over the Mac.** Test apps come to the front, the pointer moves, the input source changes for a moment, and a macOS password window opens and is withdrawn unanswered. Leave mouse and keyboard alone. It needs Accessibility and Screen Recording permission, `swiftc`, and npm once to fetch Electron; without Electron those tests are skipped.

These tests judge by the log each test app writes about what it received, not by what the tool says it did. Keep it that way.

## What a change has to keep

- **Never press on a partial match.** Offer near names in the error instead.
- **Never do a thing twice.** No answer from an app is not a refusal, and text that may have arrived is not typed again.
- **Always give the desk back.** The person's app, pointer, buttons and keys must be right after a failure, a signal, a kill of the Python process and the time limit. All judgment about who is in front lives in `Check` in `front.m`; extend that instead of adding a second place.
- **Never press macOS password or permission windows.** They exist to learn whether a person agrees.
- **Say only what is known.** If an action cannot be confirmed, the output says so.

A fix starts with a test that fails for the reason you are fixing.

## Help and SKILL.md

What a step does, takes and prints belongs in `--help`. `SKILL.md` keeps only what must shape the plan before the call, and each line has to change what Claude does. If you touch the `description`, check in a new session, in an empty folder, that the skill opens for a request to try out an app and stays closed for one about a web page.

`tests/testbeds/flawed` is an app with four planted flaws beside sound twins. After a model change, build it, give Claude only the app, ask it to find problems, and see whether it finds them.

## Pull requests

Say why the change is needed, what you ran and what you did not check.

```sh
claude plugin validate --strict .claude/skills
```
