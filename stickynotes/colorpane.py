"""The free colour picker panel opened from the rainbow cell of the menu."""
import tkinter as tk
from tkinter import colorchooser

from .colors import hex_to_rgb, normalize_hex, rgb_to_hex
from .constants import FLAT_BUTTON, HOVER_BG, PALETTE, PANE_BG
from .i18n import tr
from .platform_utils import ui_font


class ColorPane:
    """Palette + RGB sliders + hex field. Every change is applied live."""

    def __init__(self, note_window):
        self.note = note_window
        self.top = None
        self.sliders = {}
        self.hex_var = tk.StringVar()
        self._syncing = False

    @property
    def is_open(self):
        return self.top is not None

    def toggle(self):
        if self.is_open:
            self.close()
        else:
            self.open()

    def close(self):
        if self.top is not None:
            self.top.destroy()
            self.top = None
            self.sliders = {}
            self.note.body.focus_set()

    def sync(self, color):
        """Reflect an externally applied colour in the sliders and hex field."""
        if not self.is_open:
            return
        self._syncing = True
        try:
            for name, val in zip("RGB", hex_to_rgb(color)):
                self.sliders[name][0].set(val)
                self.sliders[name][1].configure(text="%3d" % val)
            self.hex_var.set(color)
        finally:
            self._syncing = False

    @property
    def syncing(self):
        return self._syncing

    def open(self):
        note = self.note
        top = tk.Toplevel(note.win, bg=PANE_BG)
        top.title(tr("color_title"))
        top.resizable(False, False)
        top.transient(note.win)
        self.top = top

        head = tk.Frame(top, bg=PANE_BG)
        head.pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(head, text=tr("color_live"), bg=PANE_BG, fg="#EEEEEE",
                 font=ui_font(10, "bold"), anchor="w").pack(side="left", fill="x", expand=True)
        tk.Button(head, text="✕", bg=PANE_BG, fg="#CCCCCC", **FLAT_BUTTON,
                  activebackground=HOVER_BG, activeforeground="#FFFFFF", cursor="hand2",
                  font=ui_font(10), command=self.close).pack(side="right")

        grid = tk.Frame(top, bg=PANE_BG)
        grid.pack(padx=10, pady=4)
        for i, col in enumerate(PALETTE):
            tk.Button(grid, bg=col, width=3, height=1, relief="flat", bd=1,
                      highlightbackground="#555555", cursor="hand2", activebackground=col,
                      command=lambda c=col: note.apply_color(c, from_custom=True)
                      ).grid(row=i // 8, column=i % 8, padx=1, pady=1)

        for name in "RGB":
            row = tk.Frame(top, bg=PANE_BG)
            row.pack(fill="x", padx=10, pady=1)
            tk.Label(row, text=name, bg=PANE_BG, fg="#DDDDDD", width=2,
                     font=ui_font(10, "bold")).pack(side="left")
            scale = tk.Scale(row, from_=0, to=255, orient="horizontal", showvalue=False,
                             bg=PANE_BG, fg="#DDDDDD", troughcolor="#555555",
                             highlightthickness=0, bd=0, length=170,
                             command=self._slider_changed)
            scale.pack(side="left", fill="x", expand=True)
            value = tk.Label(row, text="  0", bg=PANE_BG, fg="#DDDDDD", width=3, font=ui_font(10))
            value.pack(side="right")
            self.sliders[name] = (scale, value)

        bottom = tk.Frame(top, bg=PANE_BG)
        bottom.pack(fill="x", padx=10, pady=(4, 10))
        tk.Label(bottom, text=tr("hex_label"), bg=PANE_BG, fg="#DDDDDD",
                 font=ui_font(10)).pack(side="left")
        entry = tk.Entry(bottom, textvariable=self.hex_var, width=9, font=ui_font(10),
                         justify="center")
        entry.pack(side="left", padx=4)
        entry.bind("<Return>", self._hex_apply)
        entry.bind("<FocusOut>", self._hex_apply)
        tk.Button(bottom, text=tr("system_picker"), bg=HOVER_BG, fg="#EEEEEE", relief="flat",
                  bd=0, padx=8, pady=3, cursor="hand2", activebackground="#555555",
                  activeforeground="#FFFFFF", font=ui_font(10),
                  command=self._system_picker).pack(side="right")

        note.win.update_idletasks()
        x = note.win.winfo_rootx()
        y = note.custom_cell.winfo_rooty() + note.custom_cell.winfo_height()
        top.geometry("+%d+%d" % (max(x, 0), y))
        top.bind("<Escape>", lambda _e: self.close())
        note.apply_color(note.data["color"],
                         from_custom=note.data["color"] == note.app.custom_color)

    def _slider_changed(self, _value=None):
        if self._syncing or not self.is_open:
            return
        r, g, b = (int(self.sliders[k][0].get()) for k in "RGB")
        for name, val in zip("RGB", (r, g, b)):
            self.sliders[name][1].configure(text="%3d" % val)
        self.note.apply_color(rgb_to_hex(r, g, b), from_custom=True)

    def _hex_apply(self, _event=None):
        try:
            color = normalize_hex(self.hex_var.get())
        except ValueError:
            self.hex_var.set(self.note.data["color"])
            return
        self.note.apply_color(color, from_custom=True)

    def _system_picker(self):
        _rgb, chosen = colorchooser.askcolor(color=self.note.data["color"],
                                             title=tr("color_title"), parent=self.top)
        if chosen:
            self.note.apply_color(chosen, from_custom=True)
