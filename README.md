# InputBot

[![CI](https://github.com/TopStarAIStudio/Inputbot/actions/workflows/ci.yml/badge.svg)](https://github.com/TopStarAIStudio/Inputbot/actions/workflows/ci.yml)

Human-grade keyboard & mouse automation for Windows. Built with Python + PySide6 and calls the Win32 input APIs directly through `ctypes`, with no third-party automation libraries.

```
pip install -r requirements.txt
python main.py
```

Data (settings, tasks, page state) is stored in `%APPDATA%\InputBot\data.json`.

## Build a standalone app

```
pip install pyinstaller
python build.py             # dist\InputBot\InputBot.exe  (folder, fast start)
python build.py --onefile   # dist\InputBot.exe           (single file, slower start)
```

Every push to `main` also builds `InputBot.exe` in GitHub Actions. Download it from the run's *Artifacts* section. The target PC does not need Python. Copy the whole `dist\InputBot` folder there and run `InputBot.exe`. The built app writes errors to `%APPDATA%\InputBot\inputbot.log`.

## Tests

```
python -m unittest discover -s tests -t .
```

Code editor mode is tested against simulated editors (`tests/sim_editor.py`): a VS Code-like one with auto-closing pairs, auto-indent, electric braces, HTML tags and list continuation, and a plain Notepad-like one. The tests need no real keyboard input.

## Features

| Page | What it does |
|---|---|
| **Dashboard** | Live stats, running jobs (stop individually), upcoming schedule, hotkey cheat-sheet |
| **Human typer** | Types text with a natural rhythm: log-normal key intervals, fast/slow speed drift, bigram & same-hand timing, pauses after punctuation, "thinking" pauses, realistic key-hold times. **Typos**: neighbouring key, doubled letter, skipped letter, swapped letters, wrong case. Mistakes are noticed 0–N characters later, then a short "oops" pause, fast backspaces, and a retype. Presets range from *Hunt & peck* to *Robotic*. Spintax `{Hi\|Hello}`, `{date}`, `{time}`, `{rand:1-100}`. In-app **live preview** simulates the exact keystroke plan. |
| **Clicker & scroll** | Auto clicker, auto scroller, key repeater. Each has an interval with ± jitter, repeat count, cursor or fixed point, random offset radius, and human mouse paths |
| **Tasks** | Step sequences (click, drag, scroll, type, key/shortcut, move, wait, *wait for pixel color*, *focus window*). Triggers: manual, interval (+ jitter, run limit), daily (times + weekdays), once. Loops per run, test a single step, drag-reorder, import/export JSON |
| **Recorder** | Low-level hooks record real clicks, double-clicks, drags, wheel and typing. Converts them to steps (typed text becomes human-typed text, shortcuts stay shortcuts), keeps pauses at an adjustable speed, plays back or saves as a task |
| **Activity** | Filterable log |
| **Settings** | Dark/light theme, 5 accents, rebindable global hotkeys, mouse speed, failsafe, always-on-top, close-to-tray, restart as admin |

### Code editor mode

Code editors insert text on their own: closing brackets and quotes, closing tags, indentation after Enter, and list markers. Typing blindly into them gives results like `print("hi"))` or doubled indentation. With **Code editor mode** (a toggle on the typer page, or a checkbox on a *Type text* step), InputBot types line by line and checks what the editor actually shows:

* After Enter it looks at what the editor already put on the new line (auto-indent, `- ` list continuation). It keeps what is right, removes what is wrong, and only types what is missing.
* Before each Enter and at the end, it removes characters the editor added after the caret (`)`, `"`, `</div>`, a `}` pushed to the next line). It then compares the current line with the intended line and fixes any difference.
* At the end it compares the whole typed text and logs either "verified" or the first line that differs.

**Auto-detection:** when typing starts, InputBot checks which app is in front. If it is a known code editor (VS Code, Cursor, Windsurf, Visual Studio, JetBrains IDEs, Sublime Text, Notepad++, Zed, ...), code editor mode switches on by itself, even if the toggle is off. This prevents swallowed line breaks (Enter accepting an autocomplete suggestion) and doubled indentation. You can turn this off in *Settings → Auto code editor mode*.

It reads the editor's text through the clipboard (select, Ctrl+C, then put the cursor back) and restores your clipboard text afterwards. This needs the active window (physical delivery). Don't use it in terminals, where Ctrl+C means "interrupt".

Every point field has a **Pick** button: a freeze-frame overlay with a magnifier loupe (arrow keys nudge 1 px) that captures X/Y, pixel color and the window under the cursor.

## Delivery modes

* **Physical (`SendInput`)**: events enter the OS input stream where a real device driver puts them. Apps see normal, trusted input (`event.isTrusted === true` in browsers). The only trace is the *injected* flag that low-level hooks and anti-cheat drivers can read.
* **Stealth flash**: one atomic `SendInput` batch (move → click → move back), so the pointer looks like it never moved.
* **Background (`PostMessage`)**: clicks, wheel and typing go straight into a window's message queue, so the cursor and focus are untouched. Typing is hybrid: plain keys go as `WM_KEYDOWN/UP` and shifted or Unicode characters as `WM_CHAR`. Apps that read raw input (games, some canvas surfaces) ignore this mode.

A click that is indistinguishable from hardware at every level needs a hardware HID device (a microcontroller acting as a USB mouse/keyboard) or a signed kernel filter driver. That is outside the scope of this app.

## Safety

* **Emergency stop** hotkey (default `F8`) and a sidebar button.
* **Corner failsafe**: push the cursor into the top-left corner to abort everything.
* Held keys and mouse buttons are always released when a job stops or fails.
* Windows blocks input to elevated windows from a non-elevated process (UIPI). Use *Restart as admin* in Settings when you need that.

## Default hotkeys

`F8` stop all · `F6` auto clicker · `F7` type now into active window · `F9` recorder · `Ctrl+Alt+P` log cursor position/color and copy X,Y
