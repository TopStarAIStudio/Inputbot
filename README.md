<div align="center">

<img src="docs/hero.png" alt="InputBot: keyboard and mouse automation that types like a human" width="100%">

<br>

[![CI](https://github.com/TopStarAIStudio/Inputbot/actions/workflows/ci.yml/badge.svg)](https://github.com/TopStarAIStudio/Inputbot/actions/workflows/ci.yml)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?logo=windows&logoColor=white)
![Ubuntu](https://img.shields.io/badge/Ubuntu-X11-E95420?logo=ubuntu&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.13%2B-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/Qt-PySide6-41CD52?logo=qt&logoColor=white)
![No dependencies](https://img.shields.io/badge/automation%20libs-none-7C5CFF)

**Keyboard and mouse automation for Windows and Ubuntu that types like a real person.**<br>
It has a varying rhythm and real typos with self-corrections, curved mouse paths, scheduled clicks and a macro recorder.<br>
It also keeps code editors' auto-closed brackets and auto-indent from ruining your text.

[Download](#-download) · [Features](#-features) · [Screenshots](#-screenshots) · [Code editor mode](#-code-editor-mode) · [Build from source](#-build-from-source)

</div>

---

## ✨ Highlights

<table>
<tr>
<td width="50%" valign="top">

### ⌨️ Types like a human
Key intervals follow a log-normal distribution, and the speed drifts between fast bursts and slow stretches. Common letter pairs are typed faster, and there are pauses after punctuation and "thinking" pauses between words. Typos (neighbouring key, doubled, skipped or swapped letters) are **noticed a few characters later and corrected**, just like you would.

</td>
<td width="50%" valign="top">

### 🧠 Understands code editors
VS Code, Cursor, JetBrains IDEs, Sublime and other editors insert `)`, `"`, `</div>` and indentation on their own. InputBot **detects the editor automatically**, compares what is really on screen with what it meant to type, and fixes the difference line by line.

</td>
</tr>
<tr>
<td valign="top">

### 🖱️ Clicks and scrolls on a schedule
Auto clicker, auto scroller and key repeater, each with ± jitter, a random offset radius and human-like Bézier mouse paths. Tasks can run manually, on an interval, daily at set times, or once.

</td>
<td valign="top">

### 🎬 Records your macros
Low-level hooks capture your real clicks, drags, wheel movements and typing, and turn them into editable steps. Typed text is replayed with human timing and shortcuts stay shortcuts.

</td>
</tr>
</table>

## 📥 Download

| Platform | How |
|---|---|
| 🪟 **Windows 10 / 11** | Open the [latest CI run](https://github.com/TopStarAIStudio/Inputbot/actions/workflows/ci.yml?query=branch%3Amain), scroll to **Artifacts** and download **InputBot-windows**: one `InputBot.exe`, no Python needed. |
| 🐧 **Ubuntu (X11)** | From the same run, download **InputBot-linux-x86_64**, then `tar -xzf InputBot-linux-x86_64.tar.gz && ./install.sh`. InputBot appears in your app menu. |
| 🐍 **From source** | `pip install -r requirements.txt` then `python main.py` (works on both) |

> [!NOTE]
> The exe isn't code-signed, so on first launch Windows SmartScreen may show *"Windows protected your PC"*. Click **More info → Run anyway**.

### 🐧 Ubuntu notes

- **Use an X11 session.** Ubuntu logs in with Wayland by default, and Wayland doesn't let apps send input to other apps' windows. On the login screen, click your name, then the ⚙️ gear in the bottom-right corner, and pick **Ubuntu on Xorg**. On Wayland, InputBot only reaches X11/XWayland windows and says so in the Activity log.
- **Runs on Ubuntu 20.04, 22.04, 24.04 and newer.** The binary is built on an older base (glibc 2.31) and bundles the Qt libraries it needs, so nothing extra has to be installed. CI installs and starts it on clean Ubuntu 20.04 and 22.04 for every change.
- **Not available on Linux:** *Background* delivery, because it relies on Windows messages. *Physical* and *Stealth flash* both work.
- Settings live in `~/.config/InputBot/`.

## 📸 Screenshots

<div align="center">

| Dashboard | Human typer | Clicker & scroller |
|:---:|:---:|:---:|
| <img src="docs/screenshots/home.png" width="260"> | <img src="docs/screenshots/typer.png" width="260"> | <img src="docs/screenshots/clicker.png" width="260"> |
| **Tasks & schedules** | **Macro recorder** | **Settings** |
| <img src="docs/screenshots/tasks.png" width="260"> | <img src="docs/screenshots/recorder.png" width="260"> | <img src="docs/screenshots/settings.png" width="260"> |
| **Light theme** | **Light theme** | **Activity log** |
| <img src="docs/screenshots/home_light.png" width="260"> | <img src="docs/screenshots/typer_light.png" width="260"> | <img src="docs/screenshots/activity.png" width="260"> |

*A compact, phone-sized window with dark and light themes and 5 accent colours.*

</div>

## 🧩 Features

| Page | What it does |
|---|---|
| 🏠 **Dashboard** | Live stats, running jobs (stop each one separately), upcoming schedule and a hotkey cheat sheet |
| ⌨️ **Human typer** | Natural rhythm, typos and corrections, presets from *Hunt & peck* to *Robotic*, and spintax: `{Hi\|Hello}`, `{date}`, `{time}`, `{rand:1-100}`. An in-app **live preview** simulates the exact keystroke plan |
| 🖱️ **Clicker & scroll** | Auto clicker, auto scroller and key repeater: interval ± jitter, repeat count, cursor or fixed point, random offset radius, human mouse paths |
| 📋 **Tasks** | Step sequences: click, drag, scroll, type, key or shortcut, move, wait, *wait for pixel colour*, *focus window*. Triggers: manual, interval (with jitter and a run limit), daily (times and weekdays), once. Loops, single-step tests, drag to reorder, JSON import and export |
| ⏺️ **Recorder** | Records real clicks, double-clicks, drags, wheel and typing, converts them to steps, keeps pauses at an adjustable speed, and plays them back or saves them as a task |
| 📜 **Activity** | Filterable log of everything InputBot did |
| ⚙️ **Settings** | Theme, accent, rebindable global hotkeys, mouse speed, failsafe, auto code editor mode, always on top, close to tray, restart as admin (Windows) |

🎯 Every point field has a **Pick** button: a freeze-frame overlay with a magnifier (arrow keys nudge 1 px) that captures X/Y, the pixel colour and the window under the cursor.

## 🧠 Code editor mode

Code editors insert text on their own: closing brackets and quotes, closing tags, indentation after Enter, list markers. If you type blindly into them, you get this:

```python
import argparseimport csv          # Enter accepted an autocomplete suggestion
CONDITION_MAP = {
        "new": "New",
            "used": "Used",        # auto-indent + typed indent = doubled
}"""                               # leftovers from auto-closed quotes
```

With code editor mode, InputBot types **line by line and checks the editor's real text**:

1. **After Enter**, it looks at what the editor already put on the new line (auto-indent, a `- ` list marker). It keeps what's right, removes what's wrong, and types only what's missing.
2. **Before each Enter**, it deletes anything the editor added after the cursor (`)`, `"`, `]`, `>`, `</div>`, a `}` pushed down a line). It then compares the current line with the intended one and fixes any difference.
3. **At the end**, it compares the whole text and logs either ✅ *verified* or the first line that differs.

It switches on **automatically** in VS Code, Cursor, Windsurf, Visual Studio, IntelliJ, PyCharm and the other JetBrains IDEs, Sublime Text, Notepad++, Zed and more. You can also turn it on by hand on the Typer page or in a *Type text* step.

<details>
<summary><b>How it reads the editor, and tips</b></summary>

<br>

- It reads the text through the clipboard: select, <kbd>Ctrl</kbd>+<kbd>C</kbd>, then put the cursor back. Selections never start empty, because many editors copy the whole line when nothing is selected. Your clipboard text is restored afterwards.
- Set **Editor tab size** to match your file (VS Code shows it in the status bar, e.g. "Spaces: 4").
- Snooze Copilot-style inline suggestions while typing, because <kbd>Tab</kbd> accepts them.
- Turn off the Vim extension while typing (it can map <kbd>Ctrl</kbd>+<kbd>C</kbd> to Escape).
- Don't use it in terminals, where <kbd>Ctrl</kbd>+<kbd>C</kbd> means "interrupt".

</details>

## 🚚 Delivery modes

| Mode | How it works | Good for |
|---|---|---|
| **Physical** (`SendInput` on Windows, XTEST on Linux) | Events enter the OS input stream where a real device driver would put them. Apps see normal, trusted input (`isTrusted === true` in browsers). | Almost everything |
| **Stealth flash** | One atomic batch: move, click, move back, so the pointer looks like it never moved | Clicking without losing your cursor |
| **Background** (`PostMessage`, Windows only) | Clicks, wheel and typing go straight into a window's message queue, without changing the cursor or focus | Standard Win32 and Qt apps (games and raw-input surfaces ignore it) |

> [!IMPORTANT]
> Software can't produce input that is indistinguishable from hardware at every level. Injected events carry a flag that low-level hooks and anti-cheat drivers can read. That would need a USB HID microcontroller or a signed kernel driver, which is out of scope.

## 🛡️ Safety

- **Emergency stop**: <kbd>F8</kbd> or the red button in the top bar stops every job.
- **Corner failsafe**: push the mouse into the top-left corner to abort everything.
- Held keys and mouse buttons are **always released** when a job stops or fails.
- Windows blocks input from normal apps into elevated (admin) windows. Use *Settings → Restart as admin* when you need that. (Linux/X11 has no such restriction.)

## ⌨️ Default hotkeys

| Key | Action |
|---|---|
| <kbd>F8</kbd> | Stop everything |
| <kbd>F6</kbd> | Toggle auto clicker |
| <kbd>F7</kbd> | Type the typer text into the active window |
| <kbd>F9</kbd> | Start / stop recording |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>P</kbd> | Log the cursor position and colour, and copy `X,Y` |

All hotkeys can be changed in Settings.

## 🛠️ Build from source

```powershell
pip install -r requirements.txt
python main.py                       # run

pip install pyinstaller
python build.py --onefile            # dist\InputBot.exe       (single file)
python build.py                      # dist\InputBot\InputBot.exe (folder, starts faster)
```

On Ubuntu the same commands build `dist/InputBot`, plus `InputBot.png`, `inputbot.desktop` and `install.sh`:

```bash
sudo apt install libxcb-cursor0           # Qt runtime dependency
pip install -r requirements.txt pyinstaller
python build.py --onefile && ./dist/install.sh
```

Every push to `main` runs the tests on Windows and Ubuntu and builds both apps in GitHub Actions.

Settings, tasks and page state are stored in `data.json`: `%APPDATA%\InputBot\` on Windows, `~/.config/InputBot/` on Linux. The built app writes errors to `inputbot.log` in the same folder.

### 🧪 Tests

```powershell
python -m unittest discover -s tests -t .
```

Code editor mode is tested against **simulated editors** (`tests/sim_editor.py`), so no real keyboard is needed:

- A VS Code-like editor with auto-closing pairs, overtype, auto-indent, braces that re-indent themselves, HTML closing tags, Markdown list continuation, and whole-line copy when nothing is selected.
- A plain Notepad-like editor with none of that.

On Ubuntu, CI also runs `tests/test_linux_x11.py` on a virtual X display (Xvfb + Openbox). It sends **real XTEST input** to a Qt window and checks:

- typing with symbols, Unicode, newlines and typo corrections;
- code editor mode through the real clipboard;
- clicks, the wheel and pixel colours;
- window lookup and focus;
- global hotkeys and the recorder.

### 🗂️ Project structure

```
inputbot/
├── core/
│   ├── osinput.py    # picks the backend for the running OS
│   ├── win32.py      # Windows: SendInput, PostMessage, hooks, clipboard, windows (ctypes)
│   ├── linux.py      # Linux/X11: XTEST, EWMH, XGrabKey, RECORD, clipboard (python-xlib)
│   ├── keys.py       # shared key names and combo parsing
│   ├── human.py      # typing model: rhythm, typos, corrections; Bézier mouse paths
│   ├── editor.py     # code editor mode: read, compare and correct
│   ├── engine.py     # job runner with stop, failsafe and stuck-key protection
│   ├── scheduler.py  # interval, daily and once triggers
│   ├── recorder.py   # low-level hooks → steps
│   └── steps.py      # task step schemas
└── ui/               # PySide6 interface: pages, widgets, theme, pick overlay
tests/                # simulated editors, unit tests, real X11 tests
tools/                # icon font generator (Tabler Icons → Segoe code points)
packaging/linux/      # .desktop file and install.sh
build.py              # PyInstaller build script (Windows and Linux)
```

---

<div align="center">

**Use responsibly.** Automate your own work and respect the terms of the apps and sites you use.

Icons on Linux: [Tabler Icons](https://tabler.io/icons) (MIT). Made with ❤️ by [TopStarAIStudio](https://github.com/TopStarAIStudio)

</div>
