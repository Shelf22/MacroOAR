# MacroOAR

Mouse and keyboard automation for Linux, with human like movement and typing instead of robotic straight lines and fixed intervals.

The project has two parts:

- `mouse_humanizer.py`, a command line tool and library for humanized mouse movement and typing.
- `macro_gui.py`, a Tkinter app that records mouse clicks and keystrokes into a macro and replays them.

## Features

- Curved, eased mouse movement (cubic Bezier path, ease in/ease out speed, small hand tremor, occasional overshoot and correction) instead of an instant straight line jump.
- Humanized typing: variable words per minute, longer pauses at punctuation and word boundaries, and occasional realistic typos that get noticed, backspaced, and corrected.
- A GUI macro recorder: click anywhere on screen to record a waypoint, type to record text, and replay the whole sequence with the humanizer algorithms connecting the recorded points.
- A separate Quick Loop slot (up to 10 steps) that repeats continuously via a global hotkey, using raw instant input instead of the humanizer, for maximum speed.
- Global F9 hotkey to start and stop recording from anywhere on screen, without needing to click back into the app window.

## Requirements

Python packages, listed in `requirements.txt`:

- `numpy`
- `pyautogui`
- `pynput`
- `Pillow`

One system level dependency that pip cannot install, needed only for the GUI:

- `python3-tk` (Tkinter). On Debian, Ubuntu, and Linux Mint, install it with:

  ```bash
  sudo apt install python3-tk
  ```

## Installation

```bash
git clone <your-repo-url>
cd MacroOAR
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

## Usage

### CLI mouse and keyboard automation

```bash
venv/bin/python3 mouse_humanizer.py --to 800,400
venv/bin/python3 mouse_humanizer.py --to 800,400 --from 100,100 --duration 0.8 --click
venv/bin/python3 mouse_humanizer.py --type "hello there" --wpm 55
venv/bin/python3 mouse_humanizer.py --demo
venv/bin/python3 mouse_humanizer.py --to 800,400 --dry-run
```

Run `venv/bin/python3 mouse_humanizer.py --help` for the full list of options (curviness, jitter, mistake chance, and so on).

### GUI macro recorder

```bash
venv/bin/python3 macro_gui.py
```

or use the launcher script, which activates the venv for you:

```bash
./run_macro_gui.sh
```

In the app:

- Set "Recording target" to Full Macro or Quick Loop, then press Start Recording or F9 to begin.
- Click anywhere on screen to record a waypoint, or type to record text.
- Press F9 again anywhere to stop recording.
- Press Play Macro to replay the full macro with humanized movement and typing.
- Press the loop hotkey (F6 by default, configurable) anywhere to start or stop continuously replaying the Quick Loop steps at raw, non humanized speed.
- Save and load macros as JSON files.

### Desktop shortcut

`Macro Recorder.desktop` launches the GUI from your file manager or desktop. It finds `run_macro_gui.sh` next to itself, so it works wherever the project folder is. To put it in your applications menu, copy it to `~/.local/share/applications/` and change its `Exec` line to the full path of `run_macro_gui.sh`.

## Notes and caveats

- Global keyboard and mouse capture in `macro_gui.py` depends on `pynput`, which needs a working X11 session on Linux. Some virtual or nested displays deliver special keys (Tab, Enter, function keys) to listeners but drop plain character keys; if live typed text recording does not work on your setup, use the "Add Typed Text..." button instead, which does not depend on global capture.
- This tool is intended for legitimate automation: UI testing, accessibility tooling, repetitive task automation, and similar uses. It does not attempt to defeat anti bot, anti cheat, or CAPTCHA systems.
