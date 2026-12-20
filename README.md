# Cachy Assistant

Aplicación nativa de escritorio (Python + GTK4/libadwaita) para consultar especificaciones, GPU, espacio en disco y archivos grandes o antiguos en CachyOS, proponiendo acciones con aprobación manual.

## Estructura
- `core/`: núcleo Python compartido (configuración, auditoría SQLite, adaptador de Hermes, guardián de rutas y consultas de sistema/archivos).
- `tools_mcp/`: servidor MCP de solo lectura que expone `core/` a Hermes.
- `app_gtk/`: interfaz nativa GNOME (GTK4/libadwaita).
- `config/`: plantillas y configuración sin secretos.
- `docs/`: arquitectura y modelo de seguridad.

## Estado
- Fase 0: Preparación.
