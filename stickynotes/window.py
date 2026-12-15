"""The note window: frameless Tk window with header, menu, body and format bar."""
import base64
import io
import os
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox

from . import storage
from .colorpane import ColorPane
from .colors import normalize_hex, shade, text_on
from .constants import (
    BAR_BG,
    BODY_BG,
    BODY_FG,
    CORNER,
    EDGE_PX,
    FLAT_BUTTON,
    FMT_TAGS,
    FORMAT_BITS,
    FORMAT_BTN_PADY,
    FORMAT_TAGS,
    FORMAT_TOOL_DEFS,
    HEADER_H,
    HOVER_BG,
    IMAGE_MAX_SIZE,
    IMG_BUTTON_H,
    IMG_BUTTON_W,
    IMG_ICON_H,
    IMG_ICON_W,
    LINK_FG,
    LIST_BG,
    MENU_BG,
    PRESETS,
    RAINBOW,
    THIN_H,
)
from .geometry import edge_flags_at, placement_near, pos_on_any_monitor, resized_geometry, restored_geometry
from .i18n import tr
from .links import find_links, link_range_at, normalize_url
from .platform_utils import IS_WINDOWS, monitor_rects, round_corners, show_in_taskbar, ui_font

try:  # Pillow opens JPEG/WebP and resizes; without it only PNG/GIF are embedded as-is
    from PIL import Image as PILImage
except ImportError:  # pragma: no cover
    PILImage = None

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
CTRL = 0x0004
ICON_LIST = "☰"
ICON_TRASH = "\U0001F5D1" if IS_WINDOWS else "✕"
FORMAT_FONT_SIZES = {"s": 10, "list": 12}


class NoteWindow:
    """One note: header (selected) / thin line (unselected) / menu, grey body, format bar."""

    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.withdraw()  # hidden until the taskbar style is applied (see show)
        self.win.title(storage.note_title(self.data))
        self._set_icon()
        self.win.overrideredirect(True)  # no system title bar
        self.win.configure(bg=BODY_BG)
        self._place_window()

        self.pane = ColorPane(self)
        self._images = {}  # embedded image name -> (PhotoImage, base64 PNG)
        self.focused = True
        self.menu_open = False
        self._focus_job = None
        self._links_job = None
        self._drag = None
        self._resize = None
        self._cursor_widget = None
        self._rounded_size = None
        self._typing_mask = 0  # bold=1, italic=2, underline=4 for upcoming typing
        self._typing_strike = False
        self._type_start = None
        self._link_press = None  # (range, x, y) at press on a link, for the single click
        self._format_buttons = {}
        self._hovered_format = None

        self._build_ui()
        self._load_note()
        self._refresh_mode()
        self._bind_window()

    # ------------------------------------------------------------ basics
    @property
    def data(self):
        return self.app.note

    def _rect(self):
        return (self.win.winfo_x(), self.win.winfo_y(),
                self.win.winfo_width(), self.win.winfo_height())

    def _set_icon(self):
        try:
            if IS_WINDOWS:
                self.win.iconbitmap(os.path.join(ASSETS, "StickyNotes.ico"))
            else:
                self._icon_image = tk.PhotoImage(file=os.path.join(ASSETS, "icon.png"))
                self.win.iconphoto(True, self._icon_image)
        except tk.TclError:
            pass

    def _place_window(self):
        pos = self.data.get("pos")
        try:
            vroot = (self.win.winfo_vrootx(), self.win.winfo_vrooty(),
                     self.win.winfo_vrootwidth(), self.win.winfo_vrootheight())
        except tk.TclError:
            vroot = (0, 0, 1920, 1080)
        monitors = monitor_rects() or [vroot]
        n = self.app.open_count()
        if pos is not None and pos_on_any_monitor(pos, monitors):
            w, h, x, y = restored_geometry(pos, vroot, n)
        elif self.app.near is not None:
            # New note, or saved position now off-screen: next to the source window
            w, h, x, y = placement_near(self.app.near, monitors, n)
        else:
            w, h, x, y = restored_geometry(pos, vroot, n)
        self.win.geometry("%dx%d+%d+%d" % (w, h, x, y))

    def show(self):
        """Make the window visible with its own taskbar button and focus the text."""
        show_in_taskbar(self.win)
        self.win.deiconify()
        self.win.lift()
        self.focus_body()

    def raise_window(self):
        """Bring the note to the foreground (also used by a second launch)."""
        self.win.deiconify()
        self.win.lift()
        self.win.attributes("-topmost", True)  # defeat foreground-lock rules, then release
        self.win.after(120, lambda: self.win.attributes("-topmost", False))
        self._set_focused(True)
        self.focus_body()

    def focus_body(self):
        self.win.lift()
        if not IS_WINDOWS:
            self.body.focus_force()  # override-redirect windows get no WM focus on X11
        else:
            self.body.focus_set()

    def refresh_title(self):
        self.win.title(storage.note_title(self.data))

    def destroy(self):
        self.pane.close()
        self.win.destroy()

    def _bind_window(self):
        win = self.win
        win.bind("<Escape>", self._on_escape)
        win.bind("<Alt-F4>", lambda _e: self.app.close())
        win.bind("<FocusIn>", lambda _e: self._set_focused(True))
        win.bind("<FocusOut>", lambda _e: self._schedule_focus_check())
        win.bind("<Button-1>", self._maybe_start_resize)
        win.bind("<Motion>", self._edge_motion)
        win.bind("<ButtonRelease-1>", self._end_resize)
        win.bind("<Configure>", self._on_configure)
        # Shortcuts bind on the text widget: its class bindings (Emacs-style
        # Ctrl+B/I/T/N) would otherwise run first and move the cursor.
        for key, action in (("n", self._new_note_from_list), ("b", lambda: self._format("b")),
                            ("i", lambda: self._format("i")), ("u", lambda: self._format("u")),
                            ("t", lambda: self._format("s"))):
            for k in (key, key.upper()):
                self.body.bind("<Control-%s>" % k, lambda _e, a=action: self._shortcut(a))

    @staticmethod
    def _shortcut(action):
        action()
        return "break"

    def _on_escape(self, _event=None):
        if self.pane.is_open:
            self.pane.close()
        elif self.menu_open:
            self.menu_open = False
            self._refresh_mode()
        else:
            self._close_list()

    # --------------------------------------------------------------- UI
    def _build_ui(self):
        win = self.win
        color0 = self.data["color"]

        # Full header (selected note): "+", drag area, "...", "x"
        self.header_full = tk.Frame(win, bg=color0, height=HEADER_H)
        self.header_full.pack_propagate(False)
        self.header_buttons = []
        self._header_button("+", 16, lambda: self.app.add_note(self.data["color"], near=self._rect()),
                            "left", padx=6, pady=3)
        self.header_drag = tk.Label(self.header_full, bg=color0)
        self.header_drag.pack(side="left", fill="both", expand=True)
        self._header_button("×", 15, self.app.close, "right")
        self._header_button("...", 12, self._toggle_menu, "right")
        for w in (self.header_full, self.header_drag):
            self._bind_drag(w)

        # Thin coloured line (unselected note)
        self.header_thin = tk.Frame(win, bg=color0, height=THIN_H)
        self.header_thin.pack_propagate(False)
        self._bind_drag(self.header_thin)

        # "..." menu: colour strip, then list / delete. The last cell is the free picker.
        self.menu_panel = tk.Frame(win, bg=MENU_BG)
        strip = tk.Frame(self.menu_panel, bg=MENU_BG, height=HEADER_H)
        strip.pack(side="top", fill="x")
        strip.pack_propagate(False)
        for col in range(len(PRESETS) + 1):
            strip.grid_columnconfigure(col, weight=1, uniform="cell")
        self.preset_cells = []
        for idx, (_name, col) in enumerate(PRESETS):
            cell = tk.Label(strip, bg=col, text="", font=ui_font(13, "bold"))
            cell.grid(row=0, column=idx, sticky="nsew")
            cell.bind("<Button-1>", lambda _e, c=col: self._pick_preset(c))
            cell.bind("<Enter>", lambda _e, w=cell: w.configure(cursor="hand2"))
            cell.bind("<Leave>", lambda _e, w=cell: w.configure(cursor=""))
            self.preset_cells.append(cell)
        self.custom_cell = tk.Canvas(strip, height=HEADER_H, highlightthickness=0, cursor="hand2")
        self.custom_cell.grid(row=0, column=len(PRESETS), sticky="nsew")
        self.custom_cell.bind("<Button-1>", lambda _e: self.pane.toggle())
        self.menu_panel.bind("<Map>", lambda _e: self._refresh_header(self.data["color"]))
        self._menu_row("%s   %s" % (ICON_LIST, tr("notes_list")), self._open_list)
        self._menu_row("%s   %s" % (ICON_TRASH, tr("delete_note")), self._delete_note)

        # Notes list panel (hidden by default)
        self.list_panel = tk.Frame(win, bg=LIST_BG)
        self.list_inner = tk.Frame(self.list_panel, bg=LIST_BG)
        self.list_inner.pack(fill="x", padx=6, pady=6)

        # Body: always dark grey with light text
        self.body = tk.Text(win, bg=BODY_BG, fg=BODY_FG, borderwidth=0, highlightthickness=0,
                            font=ui_font(11), wrap="word", insertbackground=BODY_FG,
                            selectbackground="#5A5A5A", selectforeground="#FFFFFF",
                            padx=14, pady=12, undo=True)
        self.body.bind("<<Modified>>", self._on_modified)
        self.body.bind("<Button-1>", self._body_clicked)
        self.body.bind("<Control-Button-1>", self._open_link)
        self.body.bind("<ButtonRelease-1>", self._link_release)
        self.body.bind("<KeyPress>", self._on_keypress)
        self.body.bind("<<Selection>>", lambda _e: self.win.after_idle(self._sync_typing_from_cursor))

        # Bottom format bar (visible while the note is selected)
        self.format_bar = tk.Frame(win, bg=BAR_BG)
        self.format_bar.pack(side="bottom", fill="x")
        self.body.pack(side="top", fill="both", expand=True)
        for label, key, styles in FORMAT_TOOL_DEFS:
            if key == "img":  # drawn icon (frame + mountain + sun), not a font glyph
                btn = tk.Canvas(self.format_bar, bg=BAR_BG, width=IMG_BUTTON_W,
                                height=IMG_BUTTON_H, highlightthickness=0, cursor="hand2")
                btn.bind("<Map>", lambda _e: self._draw_image_icon())
                btn.bind("<Configure>", lambda _e: self._draw_image_icon())
            else:
                font = ui_font(FORMAT_FONT_SIZES.get(key, 11), *styles)
                btn = tk.Button(self.format_bar, text=label, bg=BAR_BG, fg="#DDDDDD",
                                activebackground=HOVER_BG, activeforeground="#FFFFFF",
                                **FLAT_BUTTON, padx=12, pady=FORMAT_BTN_PADY,
                                cursor="hand2", font=font)
            btn.pack(side="left", expand=True, fill="x")
            self._format_buttons[key] = btn
            btn.bind("<Button-1>", lambda e, k=key: self._format_press(e, k))
            btn.bind("<ButtonRelease-1>", self._button_release_guard)
            btn.bind("<Enter>", lambda _e, k=key: self._hover_format(k, True))
            btn.bind("<Leave>", lambda _e, k=key: self._hover_format(k, False))
        for mask in range(1, 8):
            styles = [name for bit, name in ((1, "bold"), (2, "italic"), (4, "underline"))
                      if mask & bit]
            self.body.tag_configure("fmt%d" % mask, font=ui_font(11, *styles))
        self.body.tag_configure("s", overstrike=True)
        self.body.tag_configure("link", underline=True, foreground=LINK_FG)
        self._refresh_format_buttons()

        # Bottom grab strip: full-width hot zone to lengthen the note downwards
        self.bottom_grip = tk.Frame(win, bg=BAR_BG, cursor="bottom_side", height=EDGE_PX)
        self.bottom_grip.place(relx=0.0, rely=1.0, relwidth=1.0, height=EDGE_PX, anchor="sw")
        self.bottom_grip.bind("<Button-1>", self._start_bottom_grip)
        self.bottom_grip.bind("<B1-Motion>", self._edge_motion)
        self.bottom_grip.bind("<ButtonRelease-1>", self._end_resize)

    def _bind_drag(self, widget):
        widget.bind("<Button-1>", self._start_drag)
        widget.bind("<B1-Motion>", self._drag_move)
        widget.bind("<ButtonRelease-1>", self._end_drag)

    def _header_button(self, label, size, command, side, padx=8, pady=4):
        color = self.data["color"]
        btn = tk.Button(self.header_full, text=label, bg=color, fg=text_on(color),
                        **FLAT_BUTTON, padx=padx, pady=pady, cursor="hand2",
                        activebackground=shade(color, 0.3), activeforeground=text_on(color),
                        font=ui_font(size), command=command)
        btn.pack(side=side)
        btn.bind("<Button-1>", self._button_press_guard)
        btn.bind("<ButtonRelease-1>", self._button_release_guard)
        btn.bind("<Enter>", lambda _e, b=btn: b.configure(bg=shade(self.data["color"], 0.22)))
        btn.bind("<Leave>", lambda _e, b=btn: b.configure(bg=self.data["color"]))
        self.header_buttons.append(btn)
        return btn

    def _menu_row(self, label, command):
        row = tk.Frame(self.menu_panel, bg=MENU_BG)
        row.pack(side="top", fill="x")
        lbl = tk.Label(row, text=label, bg=MENU_BG, fg="#EDEDED", anchor="w",
                       font=ui_font(11), padx=16, pady=11)
        lbl.pack(fill="x")
        for w in (row, lbl):
            w.bind("<Button-1>", lambda _e, c=command: c())
            w.bind("<Enter>", lambda _e, r=row, c=lbl: (r.configure(bg=HOVER_BG),
                                                         c.configure(bg=HOVER_BG, cursor="hand2")))
            w.bind("<Leave>", lambda _e, r=row, c=lbl: (r.configure(bg=MENU_BG),
                                                         c.configure(bg=MENU_BG)))

    def _on_modified(self, _event=None):
        self.body.edit_modified(False)
        self.app.request_save()
        if self._links_job:
            self.win.after_cancel(self._links_job)
        self._links_job = self.win.after(250, self._refresh_links)

    # -------------------------------- modes: selected / unselected / menu
    def _refresh_mode(self):
        self.bottom_grip.configure(bg=BAR_BG if (self.focused or self.menu_open) else BODY_BG)
        for w in (self.header_full, self.header_thin, self.menu_panel):
            w.pack_forget()
        if self.menu_open:
            self.menu_panel.pack(side="top", fill="x", before=self.body)
        elif self.focused:
            self.header_full.pack(side="top", fill="x", before=self.body)
        else:
            self.header_thin.pack(side="top", fill="x", before=self.body)
        if self.focused or self.menu_open:
            if not self.format_bar.winfo_ismapped():
                self.format_bar.pack(side="bottom", fill="x")
                self.body.pack_forget()
                self.body.pack(side="top", fill="both", expand=True)
        else:
            self.format_bar.pack_forget()

    def _set_focused(self, value):
        if self._focus_job:
            self.win.after_cancel(self._focus_job)
            self._focus_job = None
        if value == self.focused and not (value is False and self.menu_open):
            return
        self.focused = value
        if not value:
            self.menu_open = False
        self._refresh_mode()
        if value:
            self._sync_typing_from_cursor()

    def _schedule_focus_check(self):
        if self._focus_job:
            self.win.after_cancel(self._focus_job)
        self._focus_job = self.win.after(150, self._check_focus)

    def _check_focus(self):
        self._focus_job = None
        w = self.win.focus_get()
        if w is None or w.winfo_toplevel() not in (self.win, self.pane.top):
            self._set_focused(False)

    def _toggle_menu(self):
        self.menu_open = not self.menu_open
        if self.menu_open:
            self.focused = True
        self._refresh_mode()
        if self.menu_open:
            self.win.update_idletasks()
            self._refresh_header(self.data["color"])

    def _body_clicked(self, event=None):
        if event is not None and not (event.state & CTRL):  # Ctrl+click: see _open_link
            hit = self._link_at(event)
            self._link_press = (hit, event.x, event.y) if hit is not None else None
        if self.menu_open:
            self.menu_open = False
            self._refresh_mode()
        self._close_list()
        self.win.after_idle(self._sync_typing_from_cursor)

    # ------------------------------------------------------ move / resize
    def _start_drag(self, event):
        if self._edge_flags(event):
            return  # a border resizes, it never moves the window
        self._drag = (event.x_root, event.y_root, self.win.winfo_x(), self.win.winfo_y())

    def _end_drag(self, _event=None):
        self._drag = None
        self.app.request_save()

    def _drag_move(self, event):
        if not self._drag or self._resize:
            return
        x0, y0, wx, wy = self._drag
        self.win.geometry("+%d+%d" % (wx + event.x_root - x0, wy + event.y_root - y0))

    def _edge_flags(self, event):
        relx = event.x_root - self.win.winfo_rootx()
        rely = event.y_root - self.win.winfo_rooty()
        return edge_flags_at(relx, rely, self.win.winfo_width(), self.win.winfo_height())

    # A drag started on a border must never trigger the button released under
    # it: the window follows the mouse, so the button would stay under the cursor.
    def _button_press_guard(self, event):
        if self._edge_flags(event):
            self._maybe_start_resize(event)
            return "break"
        return None

    def _button_release_guard(self, event):
        if self._resize is not None:
            self._end_resize(event)
            return "break"
        return None

    def _maybe_start_resize(self, event):
        if event.widget.winfo_toplevel() is not self.win:
            return
        flags = self._edge_flags(event)
        if flags:
            self._drag = None
            self._begin_resize(flags, event)

    def _start_bottom_grip(self, event):
        self._begin_resize(("bottom",), event)

    def _begin_resize(self, flags, event):
        self._resize = (flags, event.x_root, event.y_root, self.win.winfo_x(),
                        self.win.winfo_y(), self.win.winfo_width(), self.win.winfo_height())

    def _end_resize(self, _event=None):
        if self._resize:
            self._resize = None
            self.app.request_save()

    def _edge_motion(self, event):
        if event.widget.winfo_toplevel() is not self.win:
            self._set_edge_cursor(None, "")
            return
        if self._resize:
            flags, x0, y0, wx, wy, ww, wh = self._resize
            nw, nh, nx, ny = resized_geometry(flags, event.x_root - x0, event.y_root - y0,
                                              wx, wy, ww, wh)
            self.win.geometry("%dx%d+%d+%d" % (nw, nh, nx, ny))
            return
        flags = self._edge_flags(event)
        if not flags:
            self._set_edge_cursor(None, "")
            return
        vertical = "top" if "top" in flags else "bottom" if "bottom" in flags else None
        horizontal = "left" if "left" in flags else "right" if "right" in flags else None
        if vertical and horizontal:
            cursor_name = "%s_%s_corner" % (vertical, horizontal)
        else:
            cursor_name = "%s_side" % (vertical or horizontal)
        if event.widget.winfo_class() in ("Frame", "Label", "Text", "Button"):
            self._set_edge_cursor(event.widget, cursor_name)

    def _set_edge_cursor(self, widget, cursor):
        # _cursor_widget = (widget, cursor to restore); buttons keep their hand
        if self._cursor_widget is not None and self._cursor_widget[0] is not widget:
            old, restore = self._cursor_widget
            try:
                old.configure(cursor=restore)
            except tk.TclError:
                pass
            self._cursor_widget = None
        if widget is not None and (self._cursor_widget is None or self._cursor_widget[0] is not widget):
            restore = "hand2" if widget.winfo_class() == "Button" else ""
            widget.configure(cursor=cursor)
            self._cursor_widget = (widget, restore)

    def _on_configure(self, event):
        if event.widget is not self.win:
            return
        size = (event.width, event.height)
        if size != self._rounded_size and round_corners(self.win, size[0], size[1], CORNER):
            self._rounded_size = size

    # --------------------------------------------------------- colours
    def _refresh_header(self, color):
        """Header(s) take the note colour; the menu strip shows the check mark."""
        fg = text_on(color)
        for w in (self.header_full, self.header_thin, self.header_drag):
            w.configure(bg=color)
        for btn in self.header_buttons:
            btn.configure(bg=color, fg=fg, activebackground=shade(color, 0.3), activeforeground=fg)
        for (_name, preset), cell in zip(PRESETS, self.preset_cells):
            cell.configure(text="✓" if preset == color else "", fg=text_on(preset))
        c = self.custom_cell
        c.delete("all")
        c.update_idletasks()
        w, h = max(c.winfo_width(), 1), max(c.winfo_height(), 1)
        custom = self.app.custom_color
        if color == custom and color not in [p for _n, p in PRESETS]:
            c.create_rectangle(0, 0, w, h, fill=custom, outline="")
            c.create_text(w / 2, h / 2, text="✓", fill=text_on(custom), font=ui_font(13, "bold"))
        else:
            step = w / len(RAINBOW)
            for i, col in enumerate(RAINBOW):
                x0 = i * step
                c.create_polygon(x0, h, x0 + step, h, x0 + step + h * 0.45, 0, x0 + h * 0.45, 0,
                                 fill=col, outline="")
            c.create_text(w / 2, h / 2, text="+", fill="#FFFFFF", font=ui_font(16, "bold"))

    def apply_color(self, hex_color, from_custom=False):
        """Apply a colour live to the header. The body stays grey."""
        color = normalize_hex(hex_color)
        if from_custom:
            self.app.custom_color = color
        self.data["color"] = color
        self._refresh_header(color)
        if not self.pane.syncing:
            self.pane.sync(color)
        self.app.request_save()

    def _pick_preset(self, color):
        self.pane.close()
        self.menu_open = False
        self.apply_color(color)
        self._refresh_mode()

    # ------------------------------------------------ load / save the note
    def _offset(self, index):
        res = self.body.count("1.0", index)  # (number of characters,)
        if isinstance(res, (list, tuple)):
            res = res[0] if res else 0
        return int(res or 0)

    @staticmethod
    def _index_at(offset):
        return "1.0+%dc" % int(offset)

    def _ranges(self, tag):
        """[(start, end)] character offsets of a tag."""
        r = self.body.tag_ranges(tag)
        return [(self._offset(r[i]), self._offset(r[i + 1])) for i in range(0, len(r) - 1, 2)]

    def _embed_image(self, png_bytes, index="insert"):
        """Embed a PNG/GIF in the text; remembers its bytes for saving."""
        photo = tk.PhotoImage(data=png_bytes)
        name = self.body.image_create(index, image=photo)
        self._images[str(name)] = (photo, base64.b64encode(png_bytes).decode("ascii"))

    def _load_note(self):
        data = self.data
        if data["text"]:
            self.body.insert("1.0", data["text"])
        for tag in FORMAT_TAGS:
            for pair in data.get("tags", {}).get(tag, []):
                try:
                    self.body.tag_add(tag, self._index_at(pair[0]), self._index_at(pair[1]))
                except (TypeError, ValueError, IndexError, tk.TclError):
                    continue
        # Insert from the end so earlier offsets stay valid
        for im in sorted(data.get("images", []), key=lambda i: -int(i.get("offset", 0))):
            try:
                self._embed_image(base64.b64decode(im["data"]), self._index_at(im.get("offset", 0)))
            except (ValueError, tk.TclError):
                continue
        self.body.edit_modified(False)
        self._refresh_header(data["color"])
        self._refresh_links()

    def sync_to_data(self):
        """Copy the widget state (text, formatting, images, geometry) into the note."""
        data = self.data
        data["text"] = self.body.get("1.0", "end-1c")
        data["tags"] = {tag: [list(p) for p in self._ranges(tag)]
                        for tag in FORMAT_TAGS if self.body.tag_ranges(tag)}
        images = []
        for name in self.body.image_names():
            entry = self._images.get(str(name))
            if entry is not None:
                images.append({"offset": self._offset(self.body.index(name)), "data": entry[1]})
        data["images"] = images
        data["pos"] = [self.win.winfo_x(), self.win.winfo_y(),
                       self.win.winfo_width(), self.win.winfo_height()]

    # -------------------------------------------------------- notes list
    def _open_list(self):
        self.menu_open = False
        self._refresh_mode()
        self._toggle_list()

    def _close_list(self):
        if self.list_panel.winfo_ismapped():
            self.list_panel.pack_forget()

    def _toggle_list(self):
        if self.list_panel.winfo_ismapped():
            self.list_panel.pack_forget()
            return
        for w in self.list_inner.winfo_children():
            w.destroy()
        for note_id, title, opened in self.app.list_notes():
            mark = ("● " if opened else "○ ") + ("✓ " if note_id == self.app.note_id else "")
            btn = tk.Button(self.list_inner, text=mark + title[:42], anchor="w", bg=LIST_BG,
                            fg="#EEEEEE", **FLAT_BUTTON, padx=8, pady=4,
                            activebackground=HOVER_BG, activeforeground="#FFFFFF",
                            cursor="hand2", font=ui_font(10),
                            command=lambda nid=note_id: (self.list_panel.pack_forget(),
                                                         self.app.open_note(nid, near=self._rect())))
            btn.pack(fill="x")
        add = tk.Button(self.list_inner, text=tr("new_note"), anchor="w", bg=LIST_BG,
                        fg="#DDDDDD", **FLAT_BUTTON, padx=8, pady=4,
                        activebackground=HOVER_BG, activeforeground="#FFFFFF",
                        cursor="hand2", font=ui_font(10, "bold"), command=self._new_note_from_list)
        add.pack(fill="x")
        self.list_panel.pack(side="top", fill="x", before=self.body)

    def _new_note_from_list(self):
        self.list_panel.pack_forget()
        self.app.add_note(self.data["color"], near=self._rect())

    def _delete_note(self):
        if messagebox.askyesno(tr("delete_title"), tr("delete_confirm"), parent=self.win):
            self.app.delete()

    # ------------------------------------------------------- format bar
    def _selection_range(self):
        try:
            return self.body.index("sel.first"), self.body.index("sel.last")
        except tk.TclError:
            return None

    def _selected_range(self):
        """Selection, else the word under the cursor (None if on whitespace)."""
        sel = self._selection_range()
        if sel is not None:
            return sel
        first, last = self.body.index("insert wordstart"), self.body.index("insert wordend")
        return None if first == last else (first, last)

    def _format_press(self, event, key):
        if self._edge_flags(event):
            self._maybe_start_resize(event)
            return "break"  # a border drag must not apply formatting
        self._format(key)
        return None

    def _hover_format(self, key, on):
        self._hovered_format = key if on else None
        self._refresh_format_buttons()

    def _strike_covers(self, start, end):
        return any(s <= start and e >= end for s, e in self._ranges("s"))

    def _current_format_state(self):
        """(mask, strike) shown on the buttons: the selection, else the typing mode."""
        sel = self._selection_range()
        if sel is not None:
            s, e = self._offset(sel[0]), self._offset(sel[1])
            return self._mask_at(s), self._strike_covers(s, e)
        return self._typing_mask, self._typing_strike

    def _refresh_format_buttons(self):
        if not self._format_buttons:
            return
        mask, strike = self._current_format_state()
        for key, btn in self._format_buttons.items():
            if key == "img":
                continue  # canvas, see _draw_image_icon
            on = strike if key == "s" else bool(mask & FORMAT_BITS.get(key, 0))
            bg = "#565656" if on else BAR_BG
            if self._hovered_format == key:
                bg = shade(bg, 0.18)  # ghost effect on hover, over the pressed state
            btn.configure(bg=bg, fg="#FFFFFF" if on else "#DDDDDD", activebackground=shade(bg, 0.1))
        self._draw_image_icon()

    def _draw_image_icon(self):
        """Crisp image icon: frame, mountain and sun, centred."""
        canvas = self._format_buttons.get("img")
        if canvas is None:
            return
        hovered = self._hovered_format == "img"
        fg = "#FFFFFF" if hovered else "#DDDDDD"
        canvas.configure(bg=shade(BAR_BG, 0.18) if hovered else BAR_BG)
        canvas.delete("all")
        canvas.update_idletasks()
        w, h = max(canvas.winfo_width(), 1), max(canvas.winfo_height(), 1)
        x0, y0 = (w - IMG_ICON_W) / 2, (h - IMG_ICON_H) / 2
        x1, y1 = x0 + IMG_ICON_W, y0 + IMG_ICON_H
        canvas.create_rectangle(x0, y0, x1, y1, outline=fg, width=1.2)
        canvas.create_oval(x0 + 2, y0 + 1.5, x0 + 5.5, y0 + 5, fill=fg, outline="")
        canvas.create_polygon(x0 + 1, y1 - 1, x0 + 5, y0 + 6, x0 + 8, y0 + 9,
                              x0 + 10, y0 + 7, x1 - 1, y1 - 1, fill=fg, outline="")

    def _sync_typing_from_cursor(self):
        """The typing mode follows the attributes at the cursor."""
        try:
            probe = max(self._offset(self.body.index("insert")) - 1, 0)
            self._typing_mask = self._mask_at(probe)
            self._typing_strike = any(s <= probe < e for s, e in self._ranges("s"))
        except tk.TclError:
            pass
        self._refresh_format_buttons()

    def _on_keypress(self, event):
        if len(event.char) == 1 and event.char.isprintable():
            sel = self._selection_range()
            # Before insertion; with a selection, typing replaces from its start
            self._type_start = sel[0] if sel is not None else self.body.index("insert")
            self.win.after_idle(self._apply_typing_style)
        else:
            self.win.after_idle(self._sync_typing_from_cursor)

    def _apply_typing_style(self):
        if self._type_start is None:
            return
        start, self._type_start = self._type_start, None
        try:
            s, e = self._offset(start), self._offset(self.body.index("insert"))
        except tk.TclError:
            return
        if e <= s:
            return
        first, last = self._index_at(s), self._index_at(e)
        for tag in FMT_TAGS + ("s",):
            self.body.tag_remove(tag, first, last)
        if self._typing_mask:
            self.body.tag_add("fmt%d" % self._typing_mask, first, last)
        if self._typing_strike:
            self.body.tag_add("s", first, last)

    def _format(self, key):
        self.body.focus_set()
        if key == "img":
            self._insert_image()
            return
        if key == "list":
            rng = self._selected_range()
            if rng is None:
                rng = (self.body.index("insert linestart"), self.body.index("insert lineend"))
            self._toggle_bullets(*rng)
            return
        sel = self._selection_range()
        if sel is None:  # no selection: lock the mode for upcoming typing
            if key == "s":
                self._typing_strike = not self._typing_strike
            else:
                self._typing_mask ^= FORMAT_BITS[key]
            self._refresh_format_buttons()
            return
        first, last = sel
        if key == "s":
            if self._strike_covers(self._offset(first), self._offset(last)):
                self.body.tag_remove("s", first, last)
            else:
                self.body.tag_add("s", first, last)
        else:
            bit = FORMAT_BITS[key]
            mask = self._mask_at(self._offset(first))
            new_mask = mask & ~bit if mask & bit else mask | bit
            for tag in FMT_TAGS:
                self.body.tag_remove(tag, first, last)
            if new_mask:
                self.body.tag_add("fmt%d" % new_mask, first, last)
        self._sync_typing_from_cursor()
        self.app.request_save()

    def _mask_at(self, offset):
        for mask in range(1, 8):
            if any(s <= offset < e for s, e in self._ranges("fmt%d" % mask)):
                return mask
        return 0

    def _insert_image(self):
        exts = "*.png *.jpg *.jpeg *.gif *.bmp *.webp" if PILImage else "*.png *.gif"
        path = filedialog.askopenfilename(
            title=tr("image_title"), parent=self.win,
            filetypes=[(tr("image_filter"), exts), (tr("all_files"), "*.*")])
        if not path:
            return
        try:
            if PILImage is not None:
                im = PILImage.open(path)
                im.thumbnail(IMAGE_MAX_SIZE)
                buf = io.BytesIO()
                im.convert("RGBA").save(buf, format="PNG")
                data = buf.getvalue()
            else:
                with open(path, "rb") as f:
                    data = f.read()
            self._embed_image(data)
        except Exception as exc:  # unreadable or unsupported file: tell the user
            messagebox.showerror(tr("image_error_title"), tr("image_error") % exc, parent=self.win)
            return
        self.app.request_save()

    def _toggle_bullets(self, first, last):
        start_line = int(first.split(".")[0])
        end_line = int(last.split(".")[0])
        for n in range(end_line, start_line - 1, -1):
            line = self.body.get("%d.0" % n, "%d.end" % n)
            if line.startswith("• "):
                self.body.delete("%d.0" % n, "%d.2" % n)
            elif line.strip():
                self.body.insert("%d.0" % n, "• ")
        self.app.request_save()

    # ------------------------------------------------------------ links
    def _refresh_links(self):
        self._links_job = None
        self.body.tag_remove("link", "1.0", "end")
        for s, e, _url in find_links(self.body.get("1.0", "end-1c")):
            self.body.tag_add("link", self._index_at(s), self._index_at(e))

    def _link_at(self, event):
        offset = self._offset(self.body.index("@%d,%d" % (event.x, event.y)))
        return link_range_at(self._ranges("link"), offset)

    def _open_url_range(self, s, e):
        webbrowser.open(normalize_url(self.body.get(self._index_at(s), self._index_at(e))))

    def _open_link(self, event):
        # Ctrl+click: open at once on press, without moving the cursor
        hit = self._link_at(event)
        if hit is not None:
            self._open_url_range(*hit)
            return "break"
        return None

    def _link_release(self, event):
        # Plain click wins over editing: pressed and released on the same link
        # without dragging opens it. Dragging from a link selects text instead.
        press, self._link_press = self._link_press, None
        if press is None or (event.state & CTRL):
            return None
        (s, e), px, py = press
        if abs(event.x - px) + abs(event.y - py) > 6 or self._selection_range() is not None:
            return None
        if self._link_at(event) == (s, e):
            self._open_url_range(s, e)
            return "break"
        return None
