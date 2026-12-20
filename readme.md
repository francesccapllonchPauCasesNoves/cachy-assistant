# Cachy Assistant

A native **GTK4 / libadwaita** desktop AI assistant built for **CachyOS / GNOME** with a security-first architecture. It combines a sandboxed file explorer, a live SQLite audit log, a multi-agent AI chat router (**Ollama** local + **OpenRouter** cloud fallback), and read-only **MCP (Model Context Protocol)** tool execution over `stdio`.

## Features

- **Native GTK4 / libadwaita UI** with a custom SVG icon and desktop launcher integration (`~/.local/share/applications/cachy-assistant.desktop`).
- **Safe File Explorer (`Files` tab):** Browse and read files strictly inside `safe_work/`, enforced by `SecurityPolicy`.
- **Manual Approval Workflow:** Creating new files requires explicit user approval via a native `Adw.AlertDialog` where you can choose the filename and content. Actions show non-intrusive feedback using `Adw.ToastOverlay`.
- **Live Audit Log (`Audit` tab):** Every allowed or denied action from the UI, chat, and MCP server is recorded in SQLite (`AuditLogger`).
- **Multi-Agent Chat Router (`Chat` tab):**
  - Switch between **Auto (Cloud → Local)**, **Local Only (Ollama)**, and **Cloud Only (OpenRouter)** modes.
  - Automatic fallback to local **Ollama** (`qwen2.5-coder:7b`) if the cloud API fails or hits rate limits.
  - Connected to a read-only **MCP server** (`tools_mcp/server.py`) over `stdio` supporting `list_safe_files` and `read_safe_file`.
  - Includes a plain-text JSON tool-call fallback parser for local models that emit JSON instead of native `tool_calls`.

## Project Structure

```text
cachy-assistant/
├── app_gtk/
│   ├── cachy_assistant/
│   │   └── main.py              # GTK4/libadwaita desktop app & multi-agent router
│   └── data/
│       └── cachy-assistant.svg  # Application icon
├── config/
│   └── hermes/
│       └── config.restrictions.yaml
├── core/
│   └── cachy_core.py            # SecurityPolicy & SQLite AuditLogger
├── safe_work/                   # Sandboxed workspace directory
├── tools_mcp/
│   └── server.py                # Read-only MCP server (stdio)
└── .gitignore
```

## Prerequisites

- **Linux (tested on CachyOS / Arch Linux)** with **GTK4**, **libadwaita**, and **PyGObject** (`python-gobject`)
- **Python 3.10+**
- **[Ollama](https://ollama.com/)** running locally with a tool-capable model (default: `qwen2.5-coder:7b`)
- *(Optional)* An **[OpenRouter](https://openrouter.ai/)** API key for cloud fallback

## Installation & Configuration Guide

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/cachy-assistant.git
cd cachy-assistant
```

### 2. Install system dependencies (CachyOS / Arch Linux)

Make sure GTK4, libadwaita, Python bindings, and Ollama are installed:

```bash
sudo pacman -S gtk4 libadwaita python-gobject ollama
sudo systemctl enable --now ollama
```

### 3. Pull the default local model

```bash
ollama pull qwen2.5-coder:7b
```

*(You can verify that the model is installed with `ollama list` and that the service is running with `systemctl is-active ollama`.)*

### 4. (Optional) Configure OpenRouter for Cloud Fallback

Create a `.env` file in the root of the project (`~/cachy-assistant/.env`). This file is already ignored by `.gitignore` so your keys stay private:

```env
OPENROUTER_API_KEY="your_openrouter_api_key"
OPENROUTER_MODEL="openrouter/free"
```

- If you don't add a `.env` file, the app will work 100% locally in **Local Only (Ollama)** mode.
- When you select **Auto (Cloud → Local)** in the **Chat** tab, the app tries OpenRouter first and automatically falls back to local Ollama if there is a network error, missing key, or rate limit.

### 5. Launch the application

```bash
python3 app_gtk/cachy_assistant/main.py
```

### 6. Add to your GNOME / CachyOS Application Menu (Optional)

Create `~/.local/share/applications/cachy-assistant.desktop` (replace `/path/to/cachy-assistant` with your actual project path):

```ini
[Desktop Entry]
Name=Cachy Assistant
Comment=Secure local AI assistant (GTK4 + Ollama + MCP)
Exec=python3 /path/to/cachy-assistant/app_gtk/cachy_assistant/main.py
Icon=/path/to/cachy-assistant/app_gtk/data/cachy-assistant.svg
Terminal=false
Type=Application
Categories=Utility;Development;
StartupWMClass=org.cachyassistant.App
```

Refresh the desktop database:

```bash
update-desktop-database ~/.local/share/applications
```

You can now launch **Cachy Assistant** directly from your application menu.

## Security Model

- **Path sandboxing:** All file reads and writes are validated against `safe_work/` via `SecurityPolicy`.
- **Read-only MCP tools:** The chat assistant can only list and read files through `tools_mcp/server.py`.
- **Human-in-the-loop writes:** Writing new files always requires manual confirmation through `Adw.AlertDialog`.
- **Secret protection:** `.env`, local databases (`*.db`), and temporary files are excluded via `.gitignore`.
- **Audit trail:** All events are logged in SQLite with source, action, status (`allowed`/`denied`), and timestamp.

## Ask Your AI to Explain This Project

Copy and paste the prompt below into your favorite AI assistant (ChatGPT, Gemini, Claude, etc.) to get a beginner-friendly walkthrough of the project:

> I found a GitHub project called **Cachy Assistant**, a native GTK4/libadwaita desktop AI assistant for CachyOS/Linux. It includes:
> - `app_gtk/cachy_assistant/main.py`: the GTK4/libadwaita GUI with 3 tabs (**Files**, **Audit**, **Chat**), a multi-agent router (**Auto: Cloud → Local**, **Local Only: Ollama**, **Cloud Only: OpenRouter**), and a manual approval dialog (`Adw.AlertDialog`) to create files safely.
> - `core/cachy_core.py`: `SecurityPolicy` (restricts file access to `safe_work/`) and `AuditLogger` (logs every allowed/denied action in SQLite).
> - `tools_mcp/server.py`: a read-only MCP (Model Context Protocol) server over `stdio` exposing `list_safe_files` and `read_safe_file`.
> - `config/hermes/config.restrictions.yaml`: restricted configuration rules.
>
> Please explain to me in simple terms:
> 1. How the GTK4 app, the MCP server, Ollama, OpenRouter, and the SQLite audit log work together.
> 2. Why this architecture is safer than giving an AI unrestricted terminal access.
> 3. Step-by-step how to install, configure (including the optional `.env` file), and test the app on my Linux machine.

## License

This project is open source. Feel free to add a `LICENSE` file (e.g., MIT) to specify terms of use.
