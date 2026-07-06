# Job / Internship Tracker — MCP Server

A single [FastMCP](https://gofastmcp.com) server with **three tools** that an AI agent
chains together, ending in an interactive [Prefab](https://github.com/PrefectHQ/prefab)
dashboard rendered right inside your MCP host.

| # | Tool | Requirement it satisfies |
|---|------|--------------------------|
| 1 | `search_jobs(query, limit)` | **Internet** — fetches live remote jobs from the [Remotive public API](https://github.com/remotive-com/remote-jobs-api) (no API key). |
| 2 | `manage_applications(action, ...)` | **Local file CRUD** — add / list / update_status / delete against `applications.json`. |
| 3 | `applications_dashboard()` | **UI** — returns a Prefab MCP App: KPI metrics, a bar chart, and a searchable table. |

## How the UI works

There is **no LLM inside this server** and **no client to write**. Your MCP host
(VS Code, Claude Desktop, …) already contains the agent (Claude) *and* the Prefab
renderer. `applications_dashboard` is decorated `@mcp.tool(app=True)`, so instead of
plain text it returns Prefab components → FastMCP serializes them to a JSON tree →
the host paints them in a sandboxed iframe. That host-rendered UI is the "web/desktop
app" surface.

## Setup

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Requires Python 3.10+ (developed on 3.12).

## Run in VS Code (recommended — renders the Prefab UI)

1. `.vscode/mcp.json` is already configured to launch the server with the project venv.
2. Open this folder in VS Code, open **Copilot Chat** in Agent mode, and make sure the
   `job-tracker` MCP server is started (VS Code shows a **Start** action on `mcp.json`).
3. Pick a capable model (Claude works best for reliable multi-tool chaining).
4. Paste the **demo prompt** below.

> Note: **Claude Desktop** is an equally-supported host — add the same `command`/`args`
> under `mcpServers` in `claude_desktop_config.json`. Cursor will run the tools but may
> not render the Prefab UI iframe (it falls back to the structured result).

## The demo prompt (forces all 3 tools + the UI)

> **Find remote Python jobs, save the top 5 to my tracker, then show me my applications dashboard.**

This drives: `search_jobs` (internet) → `manage_applications(action="add", …)` ×5
(file CRUD) → `applications_dashboard()` (Prefab UI).

Follow-ups you can try:
- *"Mark the Senior AI Engineer role as applied."* → `update_status`
- *"Remove the copywriter job."* → `delete`
- *"Show my dashboard again."* → re-renders with updated statuses.

## Run the server directly (for debugging)

```bash
.venv/bin/python server.py   # starts on stdio; a host connects to it
```

Data is stored in `applications.json` next to `server.py` (git-ignored).
