"""Desktop-style FastAPI app for capturing and reviewing shift notes."""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from db import (
    create_shift_entry,
    get_dashboard_stats,
    get_shift_entry,
    init_db,
    list_areas,
    list_shift_entries,
    list_shift_names,
)

app = FastAPI(title="Shift Notes Desktop App")

APP_NAME = "Shift Notes Desktop App"
APP_ID = "shift-notes-desktop-app"

BASE_DIR = Path(__file__).resolve().parent
RUNTIME_DIR = BASE_DIR / "runtime"
RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

BOARD_FIELD_LABELS = {
    "safety_topic": "Safety Topic",
    "crew_name": "Crew",
    "silo_actual": "Silo Actual",
    "loads_chipped_actual": "Loads Chipped",
    "loads_chipped_box": "Loads Chipped #",
    "pms_complete": "PMs Complete",
    "pms_type": "PM Type",
    "cleaning": "Cleaning",
    "cleaning_frequency": "Cleaning Frequency",
    "training": "Training",
    "manning_actual": "Manning",
    "manning_type": "Manning Type",
    "downtime_reason": "Downtime",
    "downtime_duration": "Duration",
    "chip_load": "Chip Load #",
    "back_load": "Back #",
    "log_trucks": "Log Trucks #",
    "boiler_monitoring": "Boiler Monitoring",
    "boiler_alarms": "Boiler Alarms",
    "boiler_ncr": "Boiler NCR",
    "in_plant_operations_actual": "In-Plant Operations",
    "operations_support": "Operations Support",
    "quarter_tracker": "Quarter Tracker",
}

BOARD_FIELDS = tuple(BOARD_FIELD_LABELS)
BOARD_GOALS = {
    "silo_actual": "60%",
    "loads_chipped_actual": "90",
    "manning_actual": "1:16",
    "in_plant_operations_actual": "100% uptime",
}

BOARD_HISTORY_FIELDS = (
    ("Safety Topic", "safety_topic"),
    ("Silo", "silo_actual"),
    ("Loads Chipped", "loads_chipped_actual"),
    ("Loads #", "loads_chipped_box"),
    ("PMs", "pms_complete"),
    ("PM Type", "pms_type"),
    ("Cleaning", "cleaning"),
    ("Cleaning Freq", "cleaning_frequency"),
    ("Training", "training"),
    ("Manning", "manning_actual"),
    ("Manning Type", "manning_type"),
    ("Downtime", "downtime_reason"),
    ("Duration", "downtime_duration"),
    ("Chip Load", "chip_load"),
    ("Back", "back_load"),
    ("Log Trucks", "log_trucks"),
    ("Boiler Monitoring", "boiler_monitoring"),
    ("Boiler Alarms", "boiler_alarms"),
    ("Boiler NCR", "boiler_ncr"),
    ("In-Plant Operations", "in_plant_operations_actual"),
    ("Ops Support", "operations_support"),
    ("Quarter Tracker", "quarter_tracker"),
)


def current_app_build() -> dict[str, str]:
    """Return the newest tracked file on disk for stale-launch detection."""
    candidate_paths = [
        BASE_DIR / "app.py",
        BASE_DIR / "db.py",
        BASE_DIR / "static" / "style.css",
        BASE_DIR / "static" / "app.js",
    ]
    candidate_paths.extend(sorted(TEMPLATES_DIR.glob("*.html")))

    latest_stamp = 0
    latest_path = BASE_DIR / "app.py"

    for path in candidate_paths:
        try:
            modified = path.stat().st_mtime_ns
        except OSError:
            continue
        if modified >= latest_stamp:
            latest_stamp = modified
            latest_path = path

    if not latest_stamp:
        latest_stamp = int(datetime.now().timestamp() * 1_000_000_000)

    return {
        "version": str(latest_stamp),
        "build_label": datetime.fromtimestamp(latest_stamp / 1_000_000_000).strftime("%Y-%m-%d %I:%M:%S %p"),
        "changed_file": latest_path.name,
    }


LOADED_APP_BUILD = current_app_build()


def asset_version() -> str:
    """Return a cache-busting version string for static assets."""
    return current_app_build()["version"]


def configured_host() -> str:
    """Return the bind host used by the Windows launcher."""
    return os.getenv("SHIFT_NOTES_APP_HOST", "0.0.0.0").strip() or "0.0.0.0"


def configured_port() -> int:
    """Return the bind port used by the Windows launcher."""
    raw_value = os.getenv("SHIFT_NOTES_APP_PORT", "8015")
    try:
        port = int(raw_value)
    except (TypeError, ValueError):
        return 8015
    return port if 1 <= port <= 65535 else 8015


def normalize_text(value: str) -> str:
    """Clean multiline text while preserving the user's line breaks."""
    normalized = (value or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines).strip()


def display_date(value: str) -> str:
    """Format ISO date strings for the dashboard."""
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return value or ""
    return parsed.strftime("%b %d, %Y")


def display_timestamp(value: str) -> str:
    """Format ISO timestamps for the dashboard."""
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value or ""
    return parsed.strftime("%b %d, %Y at %I:%M %p")


def build_summary(entry: dict) -> str:
    """Create a copy-ready plain text summary for a saved note."""
    title_parts = [entry.get("entry_date", ""), entry.get("shift_name", "")]
    if entry.get("employee_name"):
        title_parts.append(entry["employee_name"])

    summary_lines = [" | ".join(part for part in title_parts if part)]

    board_values = {
        field_name: normalize_text(entry.get(field_name, ""))
        for field_name in BOARD_FIELDS
    }
    is_board_entry = any(board_values.values())
    if is_board_entry:
        if board_values["crew_name"]:
            summary_lines.append(f"Crew: {board_values['crew_name']}")

        for label, field_name in BOARD_HISTORY_FIELDS:
            value = board_values.get(field_name, "")
            if not value:
                continue
            goal_value = BOARD_GOALS.get(field_name, "")
            if goal_value:
                summary_lines.append(f"{label}: {value} (Goal {goal_value})")
            else:
                summary_lines.append(f"{label}: {value}")
        return "\n".join(summary_lines)

    if entry.get("area"):
        summary_lines.append(f"Area: {entry['area']}")

    sections = (
        ("Completed", entry.get("completed_work", "")),
        ("Needs Follow-Up", entry.get("follow_up", "")),
        ("Issues", entry.get("issues", "")),
        ("Handoff Notes", entry.get("handoff_notes", "")),
    )

    for label, raw_value in sections:
        clean_value = normalize_text(raw_value)
        if not clean_value:
            continue
        summary_lines.append(f"{label}:")
        summary_lines.extend(f"- {line}" for line in clean_value.split("\n") if line.strip())

    tags = normalize_text(entry.get("tags", ""))
    if tags:
        summary_lines.append(f"Tags: {tags}")

    return "\n".join(summary_lines)


def decorate_entry(entry: dict | None) -> dict | None:
    """Add display-only fields used by the UI."""
    if not entry:
        return None

    prepared = dict(entry)
    for field_name in (
        "completed_work",
        "follow_up",
        "issues",
        "handoff_notes",
        "tags",
        *BOARD_FIELDS,
    ):
        prepared[field_name] = normalize_text(prepared.get(field_name, ""))

    prepared["entry_date_display"] = display_date(prepared.get("entry_date", ""))
    prepared["created_at_display"] = display_timestamp(prepared.get("created_at", ""))
    prepared["is_board_entry"] = any(prepared.get(field_name) for field_name in BOARD_FIELDS)
    prepared["board_history_rows"] = [
        {
            "label": label,
            "value": prepared.get(field_name, ""),
            "goal": BOARD_GOALS.get(field_name, ""),
        }
        for label, field_name in BOARD_HISTORY_FIELDS
        if prepared.get(field_name)
    ]
    prepared["summary"] = build_summary(prepared)
    return prepared


def default_form_data() -> dict[str, str]:
    """Return the default values for the entry form."""
    return {
        "entry_date": date.today().isoformat(),
        "shift_name": "",
        "employee_name": "",
        "crew_name": "Wood Processing Crew",
        "safety_topic": "",
        "silo_actual": "",
        "loads_chipped_actual": "",
        "loads_chipped_box": "",
        "pms_complete": "",
        "pms_type": "",
        "cleaning": "",
        "cleaning_frequency": "",
        "training": "",
        "manning_actual": "",
        "manning_type": "",
        "downtime_reason": "",
        "downtime_duration": "",
        "chip_load": "",
        "back_load": "",
        "log_trucks": "",
        "boiler_monitoring": "",
        "boiler_alarms": "",
        "boiler_ncr": "",
        "in_plant_operations_actual": "",
        "operations_support": "",
        "quarter_tracker": "",
    }


def shared_page_context() -> dict[str, object]:
    """Return shared dropdown and dashboard values used across pages."""
    stats = get_dashboard_stats()
    stats["latest_saved_at_display"] = display_timestamp(str(stats.get("latest_saved_at", "")))

    shift_options = ["Day Shift", "Night Shift", "Swing Shift", "Overtime"]
    for saved_shift in list_shift_names():
        if saved_shift not in shift_options:
            shift_options.append(saved_shift)

    return {
        "stats": stats,
        "shift_options": shift_options,
        "area_options": list_areas(),
        "board_goals": BOARD_GOALS,
    }


init_db()


@app.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    reuse: int | None = None,
    saved: int | None = None,
) -> HTMLResponse:
    """Render the board capture screen."""
    saved_entry = decorate_entry(get_shift_entry(saved)) if saved else None

    reuse_entry = decorate_entry(get_shift_entry(reuse)) if reuse else None
    form_data = default_form_data()
    if reuse_entry:
        for key in form_data:
            if key in reuse_entry and reuse_entry[key] is not None:
                form_data[key] = reuse_entry[key]

    context = {
        "request": request,
        "asset_version": asset_version(),
        "form_data": form_data,
        "saved_entry": saved_entry,
        "reuse_entry": reuse_entry,
        "active_page": "board",
        **shared_page_context(),
    }
    return templates.TemplateResponse(request=request, name="home.html", context=context)


@app.get("/history", response_class=HTMLResponse)
def history(
    request: Request,
    q: str = "",
    shift: str = "",
    employee: str = "",
    start_date: str = "",
    end_date: str = "",
    saved: int | None = None,
) -> HTMLResponse:
    """Render the saved board history page."""
    filters = {
        "q": q,
        "shift": shift,
        "employee": employee,
        "start_date": start_date,
        "end_date": end_date,
    }

    entries = [decorate_entry(entry) for entry in list_shift_entries(filters, limit=60)]
    saved_entry = next((entry for entry in entries if entry and entry["id"] == saved), None)
    if saved and not saved_entry:
        saved_entry = decorate_entry(get_shift_entry(saved))

    context = {
        "request": request,
        "asset_version": asset_version(),
        "entries": entries,
        "filters": filters,
        "saved_entry": saved_entry,
        "active_page": "history",
        **shared_page_context(),
    }
    return templates.TemplateResponse(request=request, name="history.html", context=context)


@app.post("/entries")
def save_entry(
    entry_date: str = Form(...),
    shift_name: str = Form(...),
    employee_name: str = Form(""),
    crew_name: str = Form(""),
    safety_topic: str = Form(""),
    silo_actual: str = Form(""),
    loads_chipped_actual: str = Form(""),
    loads_chipped_box: str = Form(""),
    pms_complete: str = Form(""),
    pms_type: str = Form(""),
    cleaning: str = Form(""),
    cleaning_frequency: str = Form(""),
    training: str = Form(""),
    manning_actual: str = Form(""),
    manning_type: str = Form(""),
    downtime_reason: str = Form(""),
    downtime_duration: str = Form(""),
    chip_load: str = Form(""),
    back_load: str = Form(""),
    log_trucks: str = Form(""),
    boiler_monitoring: str = Form(""),
    boiler_alarms: str = Form(""),
    boiler_ncr: str = Form(""),
    in_plant_operations_actual: str = Form(""),
    operations_support: str = Form(""),
    quarter_tracker: str = Form(""),
) -> RedirectResponse:
    """Save a new shift note locally and return to the dashboard."""
    new_entry_id = create_shift_entry(
        entry_date=entry_date,
        shift_name=shift_name,
        employee_name=employee_name,
        area=normalize_text(crew_name),
        safety_topic=normalize_text(safety_topic),
        crew_name=normalize_text(crew_name),
        silo_actual=normalize_text(silo_actual),
        loads_chipped_actual=normalize_text(loads_chipped_actual),
        loads_chipped_box=normalize_text(loads_chipped_box),
        pms_complete=normalize_text(pms_complete),
        pms_type=normalize_text(pms_type),
        cleaning=normalize_text(cleaning),
        cleaning_frequency=normalize_text(cleaning_frequency),
        training=normalize_text(training),
        manning_actual=normalize_text(manning_actual),
        manning_type=normalize_text(manning_type),
        downtime_reason=normalize_text(downtime_reason),
        downtime_duration=normalize_text(downtime_duration),
        chip_load=normalize_text(chip_load),
        back_load=normalize_text(back_load),
        log_trucks=normalize_text(log_trucks),
        boiler_monitoring=normalize_text(boiler_monitoring),
        boiler_alarms=normalize_text(boiler_alarms),
        boiler_ncr=normalize_text(boiler_ncr),
        in_plant_operations_actual=normalize_text(in_plant_operations_actual),
        operations_support=normalize_text(operations_support),
        quarter_tracker=normalize_text(quarter_tracker),
    )
    return RedirectResponse(url=f"/?saved={new_entry_id}", status_code=303)


@app.get("/entries/{entry_id}", response_class=JSONResponse)
def entry_detail(entry_id: int) -> JSONResponse:
    """Return one saved note as JSON for future integrations or debugging."""
    entry = decorate_entry(get_shift_entry(entry_id))
    if not entry:
        return JSONResponse(status_code=404, content={"error": "Entry not found."})
    return JSONResponse(content=entry)


@app.get("/boot")
def boot_redirect() -> RedirectResponse:
    """Redirect compatibility route used by desktop launchers."""
    return RedirectResponse(url="/", status_code=307)


@app.get("/health", response_class=JSONResponse)
def health() -> JSONResponse:
    """Return the health status used by the desktop launcher."""
    return JSONResponse(
        {
            "ok": True,
            "app_name": APP_NAME,
            "app_id": APP_ID,
            "loaded_build_label": LOADED_APP_BUILD["build_label"],
        }
    )


@app.get("/app-status", response_class=JSONResponse)
def app_status() -> JSONResponse:
    """Expose build information so the launcher can detect stale processes."""
    disk_build = current_app_build()
    return JSONResponse(
        {
            "app_name": APP_NAME,
            "app_id": APP_ID,
            "restart_required": disk_build["version"] != LOADED_APP_BUILD["version"],
            "loaded_build_label": LOADED_APP_BUILD["build_label"],
            "disk_build_label": disk_build["build_label"],
            "changed_file": disk_build["changed_file"],
        }
    )


if __name__ == "__main__":
    uvicorn.run(
        "app:app",
        host=configured_host(),
        port=configured_port(),
        reload=False,
    )
