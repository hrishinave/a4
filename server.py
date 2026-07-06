"""
Job / Internship Tracker — a FastMCP server with three tools:

  1. search_jobs           -> INTERNET: fetch live remote jobs from the Remotive public API
  2. manage_applications   -> LOCAL FILE CRUD on applications.json
  3. applications_dashboard-> UI: return an interactive Prefab dashboard (MCP App)

Demo prompt (run this in an MCP host such as VS Code or Claude Desktop):
  "Find remote Python jobs, save the top 5 to my tracker, then show me my applications dashboard."
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx
from fastmcp import FastMCP


from prefab_ui import PrefabApp
from prefab_ui.components import (
    Badge,
    Column,
    DataTable,
    DataTableColumn,
    Heading,
    Metric,
    Row,
    Text,
)
from prefab_ui.components.charts import BarChart, ChartSeries

mcp = FastMCP("Job Tracker")

DATA_FILE = Path(__file__).parent / "applications.json"
REMOTIVE_URL = "https://remotive.com/api/remote-jobs"

# Application status lifecycle. Order matters for the dashboard.
STATUSES = ["saved", "applied", "interview", "offer", "rejected"]
# Map each status to a Prefab Badge variant for color-coding.
STATUS_VARIANT = {
    "saved": "secondary",
    "applied": "info",
    "interview": "warning",
    "offer": "success",
    "rejected": "destructive",
}


# --------------------------------------------------------------------------- #
# Local file helpers (the persistence layer behind manage_applications)
# --------------------------------------------------------------------------- #
def _load() -> list[dict]:
    """Read all saved applications, tolerating a missing/empty/corrupt file."""
    if not DATA_FILE.exists():
        return []
    try:
        text = DATA_FILE.read_text(encoding="utf-8").strip()
        return json.loads(text) if text else []
    except (json.JSONDecodeError, OSError):
        return []


def _save(records: list[dict]) -> None:
    DATA_FILE.write_text(json.dumps(records, indent=2), encoding="utf-8")


# --------------------------------------------------------------------------- #
# Tool 1 — INTERNET
# --------------------------------------------------------------------------- #
@mcp.tool
def search_jobs(query: str, limit: int = 5) -> str:
    """Search live remote job listings from the Remotive public API (no API key).

    Args:
        query: keywords to search for, e.g. "python", "react intern".
        limit: max number of jobs to return (default 5).

    Returns a numbered list of jobs. Each job includes an `id`, `title`,
    `company`, `location` and `url`. To save a job, pass its object to
    `manage_applications(action="add", job=...)`.
    """
    try:
        resp = httpx.get(
            REMOTIVE_URL,
            params={"search": query, "limit": limit},
            timeout=20.0,
        )
        resp.raise_for_status()
        raw_jobs = resp.json().get("jobs", [])[:limit]
    except (httpx.HTTPError, json.JSONDecodeError) as exc:
        return f"Could not fetch jobs from Remotive: {exc}"

    if not raw_jobs:
        return f"No remote jobs found for '{query}'."

    jobs = [
        {
            "id": f"remotive-{j.get('id')}",
            "title": j.get("title", "").strip(),
            "company": j.get("company_name", "").strip(),
            "location": j.get("candidate_required_location", "").strip() or "Remote",
            "category": j.get("category", "").strip(),
            "url": j.get("url", ""),
        }
        for j in raw_jobs
    ]

    lines = [f"Found {len(jobs)} remote jobs for '{query}':\n"]
    for i, job in enumerate(jobs, 1):
        lines.append(
            f"{i}. {job['title']} — {job['company']} ({job['location']})\n"
            f"   id: {job['id']} | {job['url']}"
        )
    lines.append(
        "\nTo save these, call manage_applications(action='add', job=<job object>) "
        "for each. Job objects (JSON):\n" + json.dumps(jobs, indent=2)
    )
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Tool 2 — LOCAL FILE CRUD
# --------------------------------------------------------------------------- #
@mcp.tool
def manage_applications(
    action: str,
    job: dict | None = None,
    id: str | None = None,
    status: str | None = None,
) -> str:
    """Create, read, update, or delete saved job applications in applications.json.

    Args:
        action: one of "add", "list", "update_status", "delete".
        job: (add) a job object from search_jobs, e.g.
             {"id","title","company","location","category","url"}.
        id: (update_status/delete) the id of the application to act on.
        status: (update_status) new status; one of
                saved | applied | interview | offer | rejected.
    """
    action = (action or "").lower().strip()
    records = _load()

    if action == "add":
        if not job or not job.get("id"):
            return "add requires a `job` object containing at least an `id`."
        if any(r["id"] == job["id"] for r in records):
            return f"'{job.get('title', job['id'])}' is already in your tracker."
        record = {
            "id": job["id"],
            "title": job.get("title", ""),
            "company": job.get("company", ""),
            "location": job.get("location", "Remote"),
            "category": job.get("category", ""),
            "url": job.get("url", ""),
            "status": "saved",
            "date_added": date.today().isoformat(),
        }
        records.append(record)
        _save(records)
        return f"Added '{record['title']}' at {record['company']} (status: saved)."

    if action == "list":
        if not records:
            return "Your tracker is empty. Use search_jobs, then add jobs."
        lines = [f"You have {len(records)} saved application(s):"]
        for r in records:
            lines.append(
                f"- [{r['status']}] {r['title']} @ {r['company']} "
                f"({r['location']}) — added {r['date_added']} — id: {r['id']}"
            )
        return "\n".join(lines)

    if action == "update_status":
        if not id or not status:
            return "update_status requires both `id` and `status`."
        if status not in STATUSES:
            return f"Invalid status '{status}'. Choose from: {', '.join(STATUSES)}."
        for r in records:
            if r["id"] == id:
                r["status"] = status
                _save(records)
                return f"Updated '{r['title']}' to status '{status}'."
        return f"No application found with id '{id}'."

    if action == "delete":
        if not id:
            return "delete requires an `id`."
        kept = [r for r in records if r["id"] != id]
        if len(kept) == len(records):
            return f"No application found with id '{id}'."
        _save(kept)
        return f"Deleted application '{id}'."

    return "Unknown action. Use one of: add, list, update_status, delete."


# --------------------------------------------------------------------------- #
# Tool 3 — UI (Prefab MCP App)
# --------------------------------------------------------------------------- #
@mcp.tool(app=True)
def applications_dashboard() -> PrefabApp:
    """Show an interactive dashboard of all saved job applications."""
    records = _load()

    # Counts per status for the KPI tiles and bar chart.
    counts = {s: 0 for s in STATUSES}
    for r in records:
        counts[r.get("status", "saved")] = counts.get(r.get("status", "saved"), 0) + 1

    with PrefabApp(title="Job Application Tracker", css_class="p-6") as app:
        with Column(gap=6):
            Heading("Job Application Tracker", level=1)

            if not records:
                Text(
                    content="No applications yet. Use search_jobs to find roles, "
                    "then manage_applications(action='add', job=...) to save them."
                )
                return app

            # KPI row
            with Row(gap=4):
                Metric(label="Total", value=len(records))
                for s in STATUSES:
                    Metric(label=s.capitalize(), value=counts[s])

            # Status badge legend
            with Row(gap=2):
                for s in STATUSES:
                    Badge(f"{s}: {counts[s]}", variant=STATUS_VARIANT[s])

            # Applications by status — bar chart
            Heading("Applications by status", level=3)
            BarChart(
                data=[{"status": s, "count": counts[s]} for s in STATUSES],
                series=[ChartSeries(dataKey="count", label="Applications")],
                xAxis="status",
                height=260,
            )

            # Full table
            Heading("All applications", level=3)
            DataTable(
                columns=[
                    DataTableColumn(key="title", header="Role", sortable=True),
                    DataTableColumn(key="company", header="Company", sortable=True),
                    DataTableColumn(key="location", header="Location", sortable=True),
                    DataTableColumn(key="status", header="Status", sortable=True),
                    DataTableColumn(key="date_added", header="Added", sortable=True),
                ],
                rows=[
                    {
                        "title": r["title"],
                        "company": r["company"],
                        "location": r["location"],
                        "status": r["status"],
                        "date_added": r["date_added"],
                    }
                    for r in records
                ],
                search=True,
                paginated=len(records) > 10,
                pageSize=10,
            )

    return app


if __name__ == "__main__":
    mcp.run()  # stdio transport
