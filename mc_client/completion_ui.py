"""Keyboard-accessible suggestions over the console, without stealing focus."""

import tkinter as tk
from tkinter import ttk

from .completion import suggestions


class CompletionPopup:
    def __init__(self, entry, commands, request_catalog):
        self.entry = entry
        self.commands = commands
        self.request_catalog = request_catalog
        self.options = ()
        self.armed = False

        style = ttk.Style(entry)
        self.panel = ttk.Frame(entry.master.master, padding=1, style="Panel.TFrame")
        self.listbox = tk.Listbox(
            self.panel, takefocus=False, exportselection=False,
            activestyle="none", borderwidth=0, highlightthickness=1,
            background=style.lookup("TEntry", "fieldbackground"),
            foreground=style.lookup("TEntry", "foreground"),
            highlightbackground=style.lookup("TEntry", "bordercolor"),
            selectbackground=style.lookup("TEntry", "selectbackground"),
            selectforeground=style.lookup("TEntry", "selectforeground"),
            font="TkFixedFont",
        )
        self.listbox.pack(fill="both", expand=True)
        ttk.Label(
            self.panel, text="↑ ↓ выбрать    Tab вставить    Esc закрыть",
            style="Panel.TLabel", padding=(8, 4),
        ).pack(fill="x")
        self.listbox.bind("<Button-1>", self._choose)
        entry.bind("<KeyRelease>", self._on_edit)
        entry.bind("<ButtonRelease-1>", self._on_edit, add="+")
        entry.bind("<<ComboboxSelected>>", self.dismiss, add="+")
        entry.bind("<FocusOut>", self.dismiss, add="+")
        entry.bind("<Escape>", self.dismiss)
        entry.bind("<Tab>", self._accept)
        entry.bind("<Shift-Tab>", self.dismiss)
        entry.bind("<Alt-Down>", self.dismiss)
        entry.bind("<Up>", lambda event: self._move(-1))
        entry.bind("<Down>", lambda event: self._move(1))

    def _on_edit(self, event):
        if event.keysym in {"Tab", "ISO_Left_Tab", "Up", "Down", "Escape", "Return",
                           "KP_Enter", "Shift_L", "Shift_R", "Control_L", "Control_R",
                           "Alt_L", "Alt_R"}:
            return
        self.armed = bool(self.entry.get().strip())
        if self.armed:
            self.request_catalog()
        self.refresh()

    def refresh(self):
        if not self.armed or self.entry.focus_get() is not self.entry:
            self._hide()
            return
        options = suggestions(self.commands(), self.entry.get(), self.entry.index("insert"))
        if not options:
            self._hide()
            return
        if options != self.options:
            self.options = options
            self.listbox.delete(0, "end")
            self.listbox.insert("end", *(item.text for item in options))
            self.listbox.configure(height=min(len(options), 6))
            self.listbox.selection_set(0)
            self.listbox.activate(0)
        self.panel.place(in_=self.entry, relwidth=1, y=-6, anchor="sw")
        self.panel.lift()

    def _hide(self):
        self.panel.place_forget()
        self.options = ()

    def dismiss(self, event=None):
        visible = bool(self.options)
        self.armed = False
        self._hide()
        if event is not None and getattr(event, "keysym", None) == "Escape" and visible:
            return "break"

    def _move(self, direction):
        if self.options:
            current, = self.listbox.curselection()
            index = (current + direction) % len(self.options)
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(index)
            self.listbox.activate(index)
            self.listbox.see(index)
            return "break"

    def _insert(self, index):
        value, cursor = self.options[index].apply(self.entry.get())
        self.entry.set(value)
        self.entry.icursor(cursor)
        self.entry.selection_clear()
        self.dismiss()
        return "break"

    def _accept(self, event=None):
        if self.options:
            return self._insert(self.listbox.curselection()[0])

    def _choose(self, event):
        if self.options:
            return self._insert(self.listbox.nearest(event.y))
