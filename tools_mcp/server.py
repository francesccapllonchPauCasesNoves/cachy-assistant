#!/usr/bin/env python3
"""Servidor MCP de solo lectura por stdio para Cachy Assistant."""
import json
import sys
from pathlib import Path

# Añadir core/ al path para reutilizar la política y la auditoría
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "core"))

from cachy_core import AuditLogger, SecurityError, SecurityPolicy

POLICY = SecurityPolicy()
AUDIT = AuditLogger()

TOOLS = [
    {
        "name": "list_safe_files",
        "description": "Lista archivos y carpetas dentro de la carpeta segura permitida.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subpath": {"type": "string", "description": "Subcarpeta relativa (opcional)", "default": "."}
            },
        },
    },
    {
        "name": "read_safe_file",
        "description": "Lee el contenido de texto de un archivo dentro de la carpeta segura.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Ruta relativa o absoluta dentro de safe_work"}
            },
            "required": ["path"],
        },
    },
]


def handle_tool_call(name: str, args: dict) -> dict:
    if name == "list_safe_files":
        subpath = args.get("subpath", ".")
        try:
            target = POLICY.validate_path(subpath)
            if not target.exists():
                return {"content": [{"type": "text", "text": f"No existe: {target}"}], "isError": True}
            if not target.is_dir():
                return {"content": [{"type": "text", "text": f"No es una carpeta: {target}"}], "isError": True}
            items = sorted(p.name + ("/" if p.is_dir() else "") for p in target.iterdir())
            AUDIT.log("mcp_readonly", name, "allowed", str(target), {"count": len(items)})
            text = "\n".join(items) if items else "(carpeta vacía)"
            return {"content": [{"type": "text", "text": text}]}
        except SecurityError as e:
            AUDIT.log("mcp_readonly", name, "denied", str(subpath), {"reason": str(e)})
            return {"content": [{"type": "text", "text": str(e)}], "isError": True}

    if name == "read_safe_file":
        raw_path = args.get("path", "")
        try:
            target = POLICY.validate_path(raw_path)
            if not target.exists() or not target.is_file():
                return {"content": [{"type": "text", "text": f"Archivo no encontrado: {target}"}], "isError": True}
            content = target.read_text(encoding="utf-8", errors="replace")[:32000]
            AUDIT.log("mcp_readonly", name, "allowed", str(target), {"bytes": len(content)})
            return {"content": [{"type": "text", "text": content}]}
        except SecurityError as e:
            AUDIT.log("mcp_readonly", name, "denied", str(raw_path), {"reason": str(e)})
            return {"content": [{"type": "text", "text": str(e)}], "isError": True}

    return {"content": [{"type": "text", "text": f"Herramienta desconocida: {name}"}], "isError": True}


def handle_request(req: dict) -> dict | None:
    method = req.get("method")
    req_id = req.get("id")

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "cachy-assistant-readonly", "version": "0.1.0"},
            },
        }

    if method == "notifications/initialized":
        return None

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        params = req.get("params") or {}
        res = handle_tool_call(params.get("name", ""), params.get("arguments") or {})
        return {"jsonrpc": "2.0", "id": req_id, "result": res}

    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Método no soportado: {method}"},
    }


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
