# Arquitectura y seguridad — Cachy Assistant

## Arquitectura
- UI: Python + GTK4/libadwaita (PyGObject), sin servidor HTTP intermedio en el MVP.
- Motor: Hermes Agent (sin fork) con modelo local (Ollama) o en la nube configurable.
- Herramientas: núcleo único `core/cachy_core/` reutilizado por la app GTK4 y expuesto vía `tools_mcp/`.

## Seguridad no negociable
1. Sin `sudo` jamás.
2. Lista blanca de carpetas (sin acceso libre a todo el home).
3. Exclusiones duras: `~/.ssh`, `~/.gnupg`, navegadores, gestores de contraseñas, `.env`, claves y tokens.
4. Bloqueo de enlaces simbólicos que escapen fuera de la lista blanca (`Path.resolve()`).
5. Herramientas cerradas y de solo lectura primero.
6. Borrar = mover a la papelera + confirmación manual.
7. Registro de auditoría en SQLite y secretos siempre fuera del repo.
