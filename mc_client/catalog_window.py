"""Searchable command reference for the active SSH session."""

import tkinter as tk
from tkinter import ttk


class CatalogWindow(tk.Toplevel):
    def __init__(self, parent, request_refresh):
        super().__init__(parent)
        self.title("Команды Minecraft")
        self.geometry("660x480")
        self.minsize(450, 350)
        self.transient(parent)
        self.commands = ()
        self.query = tk.StringVar()
        self.status = tk.StringVar()
        self.details = tk.StringVar()
        self.items = {}

        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)
        toolbar = ttk.Frame(frame)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="Поиск по названию").pack(side="left", padx=(0, 8))
        self.search = ttk.Entry(toolbar, textvariable=self.query)
        self.search.pack(side="left", fill="x", expand=True)
        self.refresh_button = ttk.Button(toolbar, text="Обновить", command=request_refresh)
        self.refresh_button.pack(side="right", padx=(8, 0))

        self.note = ttk.Label(
            frame, style="Caption.TLabel", justify="left", wraplength=600,
            text="Список может быть неполным. Показаны команды, возвращённые серверной консолью в ответ на help.",
        )
        self.note.pack(anchor="w", fill="x", pady=(9, 3))
        status = ttk.Label(frame, textvariable=self.status, style="Caption.TLabel", wraplength=600)
        status.pack(anchor="w", fill="x", pady=(0, 8))

        tree_frame = ttk.Frame(frame)
        tree_frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tree_frame, show="tree", selectmode="browse", style="Catalog.Treeview")
        self.tree.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        scroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scroll.set)
        self._configure_colors()

        detail_frame = ttk.Frame(frame, padding=(8, 6), style="Panel.TFrame")
        detail_frame.pack(fill="x", pady=(10, 0))
        style = ttk.Style(self)
        self.detail_text = tk.Text(
            detail_frame, height=4, wrap="word", borderwidth=0, highlightthickness=0,
            background=style.lookup("TEntry", "fieldbackground"),
            foreground=style.lookup("TLabel", "foreground"),
            padx=6, pady=4, font="TkFixedFont", state="disabled", takefocus=False,
        )
        self.detail_text.pack(side="left", fill="both", expand=True)
        detail_scroll = ttk.Scrollbar(detail_frame, orient="vertical", command=self.detail_text.yview)
        detail_scroll.pack(side="right", fill="y")
        self.detail_text.configure(yscrollcommand=detail_scroll.set)
        for label in (self.note, status):
            label.bind("<Configure>", lambda event: event.widget.configure(wraplength=event.width))
        self.tree.bind("<<TreeviewSelect>>", self._show_details)
        self.query.trace_add("write", self._render)
        self.details.trace_add("write", self._render_details)
        self.bind("<Escape>", lambda event: self.destroy())
        self._show_details()

    def present(self):
        self.deiconify()
        self.lift()
        self.search.focus_set()

    def _render_details(self, *_):
        self.detail_text.configure(state="normal")
        self.detail_text.delete("1.0", "end")
        self.detail_text.insert("1.0", self.details.get())
        self.detail_text.configure(state="disabled")

    def _configure_colors(self):
        style = ttk.Style(self)
        style.configure(
            "Catalog.Treeview", background=style.lookup("TEntry", "fieldbackground"),
            fieldbackground=style.lookup("TEntry", "fieldbackground"),
            foreground=style.lookup("TLabel", "foreground"), rowheight=25,
        )
        style.map("Catalog.Treeview", background=[("selected", "#375569")])

    def set_catalog(self, commands, status, refresh_enabled):
        self.refresh_button.state(["!disabled"] if refresh_enabled else ["disabled"])
        self.status.set(status)
        if commands != self.commands:
            self.commands = commands
            self._render()

    def _render(self, *_):
        self.tree.delete(*self.tree.get_children())
        self.items.clear()
        groups = {}
        query = self.query.get().strip().removeprefix("/").casefold()
        for command in self.commands:
            if query not in command.name.casefold():
                continue
            if command.group not in groups:
                label = command.group or "Без пространства имён"
                groups[command.group] = self.tree.insert("", "end", text=label, open=True)
            item = self.tree.insert(groups[command.group], "end", text="/" + command.name)
            self.items[item] = command
        if self.items:
            first = next(iter(self.items))
            self.tree.selection_set(first)
            self.tree.focus(first)
        self._show_details()

    def _show_details(self, event=None):
        selection = self.tree.selection()
        command = self.items.get(selection[0]) if selection else None
        if command is not None:
            self.details.set("\n".join(filter(None, (*command.syntax, command.description))))
        elif self.commands and not self.items:
            self.details.set("По этому названию команд нет.")
        else:
            self.details.set("Выберите команду, чтобы увидеть синтаксис.")
