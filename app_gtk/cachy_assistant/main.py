#!/usr/bin/env python3
"""Aplicación nativa base GTK4/libadwaita para Cachy Assistant."""
import sys
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "core"))

from cachy_core import AuditLogger, SecurityError, SecurityPolicy


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Cachy Assistant")
        self.set_default_size(860, 560)

        self.policy = SecurityPolicy()
        self.audit = AuditLogger()

        # Layout principal con ToolbarView (libadwaita)
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        btn_refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Recargar safe_work")
        btn_refresh.connect("clicked", lambda *_: self.load_files())
        header.pack_start(btn_refresh)
        toolbar.add_top_bar(header)

        # Panel dividido: izquierda archivos, derecha vista previa
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_position(260)

        self.file_list = Gtk.ListBox()
        self.file_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.file_list.connect("row-selected", self.on_file_selected)
        scrolled_left = Gtk.ScrolledWindow(vexpand=True, hexpand=False)
        scrolled_left.set_child(self.file_list)
        paned.set_start_child(scrolled_left)

        self.text_view = Gtk.TextView(editable=False, monospace=True)
        self.text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.text_view.set_margin_top(12)
        self.text_view.set_margin_bottom(12)
        self.text_view.set_margin_start(12)
        self.text_view.set_margin_end(12)
        scrolled_right = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        scrolled_right.set_child(self.text_view)
        paned.set_end_child(scrolled_right)

        toolbar.set_content(paned)
        self.set_content(toolbar)
        self.load_files()

    def load_files(self) -> None:
        while (child := self.file_list.get_first_child()) is not None:
            self.file_list.remove(child)
        safe_dir = self.policy.allowed_roots[0]
        safe_dir.mkdir(parents=True, exist_ok=True)
        for item in sorted(safe_dir.iterdir()):
            if item.is_file():
                row = Gtk.ListBoxRow()
                lbl = Gtk.Label(label=item.name, xalign=0)
                lbl.set_margin_top(8)
                lbl.set_margin_bottom(8)
                lbl.set_margin_start(12)
                lbl.set_margin_end(12)
                row.set_child(lbl)
                row.file_path = item
                self.file_list.append(row)

    def on_file_selected(self, _listbox, row) -> None:
        if row is None:
            return
        target = row.file_path
        buf = self.text_view.get_buffer()
        try:
            validated = self.policy.validate_path(target)
            content = validated.read_text(encoding="utf-8", errors="replace")[:32000]
            buf.set_text(content)
            self.audit.log("gtk_app", "read_file", "allowed", str(validated), {"bytes": len(content)})
        except SecurityError as e:
            buf.set_text(f"Bloqueado: {e}")
            self.audit.log("gtk_app", "read_file", "denied", str(target), {"reason": str(e)})


class CachyAssistantApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="org.cachyassistant.App")

    def do_activate(self):
        win = self.props.active_window
        if not win:
            win = MainWindow(self)
        win.present()


if __name__ == "__main__":
    app = CachyAssistantApp()
    raise SystemExit(app.run(sys.argv))
