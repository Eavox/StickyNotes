# Sticky Notes

[![CI](https://github.com/OWNER/REPO/actions/workflows/ci.yml/badge.svg)](https://github.com/OWNER/REPO/actions/workflows/ci.yml)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-blue)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

*Lire en français : [README.fr.md](README.fr.md)*

A free, open-source, lightweight **recreation of the Windows Sticky Notes app**,
with a few extras the original does not have: a **free colour picker with live
preview**, plain-JSON **portable storage**, and **Linux support**.

<p align="center"><img src="docs/screenshot.png" alt="Two sticky notes, one yellow and one pink" width="640"></p>

> **Not affiliated with Microsoft.** This is an independent project written from
> scratch. It contains no Microsoft code or assets; "Windows" and "Sticky Notes"
> are trademarks of their respective owners and are used here only to describe
> what this app is inspired by.

## Features

- **One frameless window per note**, with its own taskbar button and hover
  preview on Windows. The header is coloured when the note is selected and
  shrinks to a thin line when it is not.
- **Any colour you want.** Five presets, and a rainbow cell in the `...` menu
  that opens a picker (72-colour palette, RGB sliders, hex field, system
  picker). Every change is applied **live**.
- **Rich text:** bold, italic, underline, strikethrough, bullet lists, and
  inline images (PNG, JPG, GIF, BMP, WebP). Formatting is remembered for the
  text you are about to type, like in a word processor.
- **Clickable links:** `https://…` and `www.…` are underlined; one click opens
  them in your browser, dragging over them still selects text.
- **Notes list:** the `...` menu shows every note, open or closed; closing a
  note with `×` never deletes it.
- **Resize from any edge or corner**, with rounded corners on Windows.
  Position and size are remembered, and notes saved on a monitor you
  unplugged come back on screen.
- **Safe storage:** one JSON file, written atomically under a file lock, with an
  automatic backup of the last good version. Several notes can be edited at the
  same time without overwriting each other.
- **English and French** interface, detected from your system.

### Compared with the original Windows Sticky Notes

| | Original (Microsoft) | This project |
|---|---|---|
| Note colours | Fixed set of colours | 5 presets **+ any colour**, applied live |
| Storage | Internal database, Microsoft-account sync | **Plain JSON file**, local, portable, easy to back up |
| Account / telemetry | Microsoft account for sync | None, fully offline |
| Platforms | Windows only | **Windows and Linux** |
| Source code | Closed | **Open (MIT)**: fork it, script it |
| Rich text, images, notes list | Yes | Yes |
| Cloud sync, search, Insights, ink | Yes | Not included |

This comparison is based on the original app as we know it; features may change
between Microsoft releases.

## Install

### Windows (ready-to-run)

1. Download `StickyNotes-windows.zip` from the
   [Releases](../../releases) page and unzip it anywhere.
2. Double-click `StickyNotes.exe`. Keep the `_internal` folder next to it.

No installation, no Python needed. Launching it again brings your existing
notes to the front instead of opening copies.

### From source (Windows and Linux)

```bash
git clone https://github.com/OWNER/REPO.git
cd REPO
pip install -r requirements.txt     # Pillow, for JPEG/WebP images
python -m stickynotes
```

On Linux you also need Tk: `sudo apt install python3-tk` (Debian/Ubuntu),
`sudo dnf install python3-tkinter` (Fedora) or `sudo pacman -S tk` (Arch).
On Windows you can simply double-click `sticky_notes.pyw`.

> **Linux status:** the full test suite (including GUI tests under Xvfb) passes
> on Ubuntu, and notes run in separate processes as on Windows. Frameless
> windows depend on your window manager: there are no rounded corners and, on
> some desktops, no taskbar entry per note. Feedback is welcome.

## Usage

| Action | How |
|---|---|
| New note | `+` in the header, or `Ctrl+N` |
| Colour, notes list, delete | `...` in the header |
| Free colour | Rainbow cell at the end of the colour strip |
| Bold / italic / underline / strikethrough | `Ctrl+B` / `Ctrl+I` / `Ctrl+U` / `Ctrl+T`, or the bottom bar |
| Bullet list, image | Bottom bar |
| Open a link | Click it |
| Close a menu | `Esc` |
| Close the note (keeps it in the list) | `×` or `Alt+F4` |
| Move / resize | Drag the header / drag any edge or corner |

### Where are my notes?

| Mode | Location |
|---|---|
| Default (Windows) | `%APPDATA%\StickyNotes\sticky_notes.json` |
| Default (Linux) | `~/.local/share/StickyNotes/sticky_notes.json` |
| Portable | Next to the app, if a `sticky_notes.json` (or an empty file named `portable`) is already there |
| Custom | Set the `STICKYNOTES_DATA_DIR` environment variable |

Set `STICKYNOTES_LANG=en` or `fr` to force the language. Problems are logged
to `stickynotes.log` in the data folder.

## How it works

Each open note runs in its **own process**, which is what gives every note a
separate taskbar button on Windows 11 (an approach that proved far more
reliable than the window-property APIs). `StickyNotes.exe` without arguments
starts or raises one process per open note; processes coordinate through the
shared JSON file (locked, atomic writes) and tiny files in the `run` folder.

```
stickynotes/
  app.py          process-per-note application layer, launcher, logging
  window.py       the note window (header, menu, text, format bar)
  colorpane.py    the live colour picker
  storage.py      JSON file, locking, atomic writes, backup, per-note pid files
  geometry.py     window placement and hit-testing maths (pure)
  colors.py       colour maths (pure)
  links.py        link detection (pure)
  platform_utils.py  Windows taskbar / rounded corners / monitors; Linux fallbacks
  i18n.py         English and French strings
tests/            unit tests, storage tests, GUI tests (skipped without a display)
```

## Development

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m unittest discover -s tests -t . -v    # on Linux: xvfb-run -a python -m unittest ...
ruff check .
```

Build the Windows executable (one-folder app plus a zip):

```powershell
.\scripts\build_windows.ps1
```

Pushing a tag such as `v1.0.0` makes GitHub Actions build the Windows zip and
attach it to a release automatically.

## License

[MIT](LICENSE)
