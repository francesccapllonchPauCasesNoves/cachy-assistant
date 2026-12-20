#!/usr/bin/env python3
"""Aplicación nativa GTK4/libadwaita para Cachy Assistant (Fase 4B: Notas + Router Multi-Agente)."""
import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "core"))
MCP_SERVER = ROOT_DIR / "tools_mcp" / "server.py"
ENV_FILE = ROOT_DIR / ".env"

from cachy_core import AuditLogger, SecurityError, SecurityPolicy

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen2.5-coder:7b"

OLLAMA_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_safe_files",
            "description": "Lista archivos y carpetas dentro de la carpeta segura safe_work.",
            "parameters": {
                "type": "object",
                "properties": {
                    "subpath": {"type": "string", "description": "Subcarpeta relativa (opcional)", "default": "."}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_safe_file",
            "description": "Lee el contenido de texto de un archivo dentro de safe_work.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Nombre o ruta relativa dentro de safe_work"}
                },
                "required": ["path"],
            },
        },
    },
]


def load_env_vars() -> dict:
    """Carga claves desde ~/cachy-assistant/.env sin dependencias externas."""
    data = dict(os.environ)
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            data.setdefault(k.strip(), v.strip().strip("\"\x27"))
    return data


def call_mcp_tool(name: str, arguments: dict) -> str:
    """Invoca una herramienta de solo lectura a través de tools_mcp/server.py por stdio."""
    req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments or {}},
    }
    proc = subprocess.run(
        [sys.executable, str(MCP_SERVER)],
        input=json.dumps(req) + "\n",
        capture_output=True,
        text=True,
        timeout=15,
    )
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            resp = json.loads(line)
            content = (resp.get("result") or {}).get("content") or []
            if content:
                return content[0].get("text", "")
        except json.JSONDecodeError:
            continue
    return proc.stderr.strip() or "(Sin respuesta del servidor MCP)"


def extract_tool_call(text: str):
    """Rescata llamadas JSON en texto plano cuando Ollama no rellena tool_calls."""
    text = (text or "").strip()
    if not text.startswith("{"):
        return None
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(obj, dict) and "name" in obj and isinstance(obj.get("arguments"), dict):
        return obj["name"], obj["arguments"]
    return None


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Cachy Assistant")
        self.set_default_size(980, 620)

        self.policy = SecurityPolicy()
        self.audit = AuditLogger()
        self.chat_history = []
        self.env = load_env_vars()

        self.toast_overlay = Adw.ToastOverlay()
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()

        self.stack = Adw.ViewStack()
        switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(switcher)

        btn_refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Recargar")
        btn_refresh.connect("clicked", self.on_refresh)
        header.pack_start(btn_refresh)

        btn_clear_chat = Gtk.Button(icon_name="edit-clear-symbolic", tooltip_text="Limpiar chat")
        btn_clear_chat.connect("clicked", self.on_clear_chat)
        header.pack_end(btn_clear_chat)

        btn_new = Gtk.Button(icon_name="document-new-symbolic", tooltip_text="Crear nota (requiere aprobación)")
        btn_new.connect("clicked", self.on_request_create_note)
        header.pack_end(btn_new)
        toolbar.add_top_bar(header)

        # --- Pestaña 1: Archivos (safe_work) ---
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

        page_files = self.stack.add_titled(paned, "files", "Archivos")
        page_files.set_icon_name("folder-symbolic")

        # --- Pestaña 2: Auditoría en vivo ---
        self.audit_list = Gtk.ListBox()
        self.audit_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.audit_list.add_css_class("boxed-list")
        audit_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        audit_box.set_margin_top(12)
        audit_box.set_margin_bottom(12)
        audit_box.set_margin_start(12)
        audit_box.set_margin_end(12)
        audit_box.append(self.audit_list)
        scrolled_audit = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        scrolled_audit.set_child(audit_box)

        page_audit = self.stack.add_titled(scrolled_audit, "audit", "Auditoría")
        page_audit.set_icon_name("security-high-symbolic")

        # --- Pestaña 3: Chat (Router multi-agente + MCP solo lectura) ---
        chat_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        chat_box.set_margin_top(12)
        chat_box.set_margin_bottom(12)
        chat_box.set_margin_start(12)
        chat_box.set_margin_end(12)

        router_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        router_lbl = Gtk.Label(label="Motor IA:", xalign=0)
        self.model_dropdown = Gtk.DropDown.new_from_strings([
            "Automático (Nube → Local)",
            "Solo Local (Ollama)",
            "Solo Nube (OpenRouter)",
        ])
        self.model_dropdown.set_selected(1)  # Por defecto Solo Local
        router_row.append(router_lbl)
        router_row.append(self.model_dropdown)
        chat_box.append(router_row)

        self.chat_view = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.chat_view.set_margin_top(8)
        self.chat_view.set_margin_bottom(8)
        self.chat_view.set_margin_start(8)
        self.chat_view.set_margin_end(8)
        self.chat_scroll = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        self.chat_scroll.set_child(self.chat_view)
        chat_box.append(self.chat_scroll)

        input_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.chat_entry = Gtk.Entry(hexpand=True, placeholder_text="Pregunta por tus archivos en safe_work...")
        self.chat_entry.connect("activate", self.on_chat_send)
        self.btn_send = Gtk.Button(label="Enviar")
        self.btn_send.add_css_class("suggested-action")
        self.btn_send.connect("clicked", self.on_chat_send)
        input_row.append(self.chat_entry)
        input_row.append(self.btn_send)
        chat_box.append(input_row)

        page_chat = self.stack.add_titled(chat_box, "chat", "Chat")
        page_chat.set_icon_name("chat-message-new-symbolic")

        toolbar.set_content(self.stack)
        self.toast_overlay.set_child(toolbar)
        self.set_content(self.toast_overlay)

        self.load_files()
        self.load_audit()
        self._append_chat("Sistema", f"Listo. Router configurado (Local: {OLLAMA_MODEL} + MCP solo lectura).")

    def show_toast(self, message: str) -> None:
        self.toast_overlay.add_toast(Adw.Toast(title=message, timeout=3))

    def on_refresh(self, _btn) -> None:
        self.load_files()
        self.load_audit()

    def on_clear_chat(self, _btn) -> None:
        self.chat_history.clear()
        self.chat_view.get_buffer().set_text("")
        self._append_chat("Sistema", "Chat reiniciado.")
        self.show_toast("Chat limpio")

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
        self.load_audit()

    def load_audit(self) -> None:
        while (child := self.audit_list.get_first_child()) is not None:
            self.audit_list.remove(child)
        for ev in self.audit.recent(100):
            ts = ev["ts"][:19].replace("T", " ")
            status = ev["status"]
            badge = "PERMITIDO" if status == "allowed" else "BLOQUEADO"
            src = ev["source"]
            act = ev["action"]
            tgt = ev["target"]
            row = Adw.ActionRow(
                title=f"[{badge}] {src} · {act}",
                subtitle=f"{ts}  —  {tgt}",
            )
            icon_name = "emblem-ok-symbolic" if status == "allowed" else "dialog-error-symbolic"
            row.add_prefix(Gtk.Image.new_from_icon_name(icon_name))
            self.audit_list.append(row)

    def _append_chat(self, sender: str, text: str) -> None:
        buf = self.chat_view.get_buffer()
        end = buf.get_end_iter()
        prefix = "\n" if buf.get_char_count() > 0 else ""
        buf.insert(end, f"{prefix}{sender}: {text}\n")
        adj = self.chat_scroll.get_vadjustment()
        adj.set_value(adj.get_upper())

    def _post_ollama(self, messages: list) -> dict:
        body = {"model": OLLAMA_MODEL, "messages": messages, "stream": False, "tools": OLLAMA_TOOLS}
        req = urllib.request.Request(
            OLLAMA_URL,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _post_openrouter(self, messages: list) -> str:
        api_key = self.env.get("OPENROUTER_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("Falta OPENROUTER_API_KEY en ~/cachy-assistant/.env")
        model = self.env.get("OPENROUTER_MODEL", "openrouter/free").strip()
        body = {"model": model, "messages": messages}
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return (data.get("choices") or [{}])[0].get("message", {}).get("content", "(Sin respuesta)")

    def on_chat_send(self, _widget) -> None:
        prompt = self.chat_entry.get_text().strip()
        if not prompt:
            return
        mode_idx = self.model_dropdown.get_selected()
        self.chat_entry.set_text("")
        self.chat_entry.set_sensitive(False)
        self.btn_send.set_sensitive(False)
        self._append_chat("Tú", prompt)
        self.chat_history.append({"role": "user", "content": prompt})
        self.audit.log("gtk_chat", "prompt", "allowed", f"mode_{mode_idx}", {"chars": len(prompt)})
        self.load_audit()

        sys_msg = {
            "role": "system",
            "content": "Eres Cachy Assistant en modo seguro de solo lectura. Usa list_safe_files y read_safe_file cuando el usuario pregunte por sus archivos en safe_work. Responde breve y en español.",
        }
        messages = [sys_msg] + list(self.chat_history[-10:])

        def run_local():
            for _ in range(4):
                data = self._post_ollama(messages)
                msg = data.get("message") or {}
                tool_calls = msg.get("tool_calls") or []
                if not tool_calls:
                    raw_text = msg.get("content") or ""
                    rescued = extract_tool_call(raw_text)
                    if rescued:
                        fn_name, fn_args = rescued
                        GLib.idle_add(self._append_chat, "MCP", f"Ejecutando {fn_name}({fn_args})...")
                        result = call_mcp_tool(fn_name, fn_args)
                        messages.append({"role": "assistant", "content": raw_text})
                        messages.append({"role": "tool", "content": result})
                        continue
                    return raw_text or "(Sin respuesta)"
                messages.append(msg)
                for call in tool_calls:
                    fn = call.get("function") or {}
                    fn_name = fn.get("name", "")
                    fn_args = fn.get("arguments") or {}
                    if isinstance(fn_args, str):
                        fn_args = json.loads(fn_args)
                    GLib.idle_add(self._append_chat, "MCP", f"Ejecutando {fn_name}({fn_args})...")
                    result = call_mcp_tool(fn_name, fn_args)
                    messages.append({"role": "tool", "content": result})
            return "Se alcanzó el límite de llamadas MCP en este turno."

        def worker():
            try:
                if mode_idx == 2:  # Solo Nube
                    reply = self._post_openrouter(messages)
                elif mode_idx == 0:  # Automático (Nube -> Local)
                    try:
                        reply = self._post_openrouter(messages)
                    except Exception as cloud_err:
                        GLib.idle_add(self._append_chat, "Router", f"Nube no disponible ({cloud_err}), usando Ollama local...")
                        reply = run_local()
                else:  # Solo Local
                    reply = run_local()
                GLib.idle_add(self._on_chat_reply, reply, True)
            except Exception as e:
                GLib.idle_add(self._on_chat_reply, f"Error conectando con el motor IA: {e}", False)

        threading.Thread(target=worker, daemon=True).start()

    def _on_chat_reply(self, text: str, ok: bool) -> bool:
        if ok:
            self.chat_history.append({"role": "assistant", "content": text})
            self._append_chat("Cachy Assistant", text)
        else:
            self._append_chat("Error", text)
        self.load_audit()
        self.chat_entry.set_sensitive(True)
        self.btn_send.set_sensitive(True)
        self.chat_entry.grab_focus()
        return False

    def on_request_create_note(self, _btn) -> None:
        dialog = Adw.AlertDialog(
            heading="Crear nota en safe_work",
            body="Indica el nombre del archivo y su contenido. Requiere tu aprobación manual.",
        )
        form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        name_entry = Gtk.Entry(placeholder_text="Nombre (ej: ideas.txt)", text="nota.txt")
        content_view = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
        content_view.set_size_request(-1, 90)
        content_view.get_buffer().set_text("Nueva nota creada desde Cachy Assistant.")
        sc = Gtk.ScrolledWindow()
        sc.set_child(content_view)
        sc.set_size_request(-1, 90)
        form.append(name_entry)
        form.append(sc)
        dialog.set_extra_child(form)

        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("approve", "Aprobar y guardar")
        dialog.set_response_appearance("approve", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def on_resp(_dlg, response: str):
            fname = name_entry.get_text().strip() or "nota.txt"
            buf = content_view.get_buffer()
            body = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
            self._on_create_note_response(response, fname, body)

        dialog.connect("response", on_resp)
        dialog.present(self)

    def _on_create_note_response(self, response: str, fname: str, body: str) -> None:
        if response != "approve":
            self.audit.log("gtk_app", "create_note", "denied", fname, {"reason": "Rechazado por el usuario"})
            self.load_audit()
            self.show_toast("Acción cancelada y registrada en Auditoría")
            return
        try:
            target = self.policy.validate_path(fname)
            target.write_text(body + "\n", encoding="utf-8")
            self.audit.log("gtk_app", "create_note", "allowed", str(target), {"approved": True})
            self.load_files()
            self.show_toast(f"{target.name} guardado en safe_work")
        except SecurityError as e:
            self.audit.log("gtk_app", "create_note", "denied", fname, {"reason": str(e)})
            self.show_toast(f"Bloqueado: {e}")
        self.load_audit()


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
