# Shift Notes App

This is a local Windows desktop-style app for saving end-of-shift notes and pulling them back up later.

## What it does

- Saves shift wrap-up notes into a local SQLite file
- Lets you search by text, shift, person, and date range
- Lets you reuse an older note as a new template
- Opens in its own app-style window through Edge or Chrome

## Files that matter

- `app.py`: FastAPI routes and launcher health endpoints
- `db.py`: local SQLite storage helpers
- `templates/home.html`: main screen
- `static/style.css`: app styling
- `launch_shift_notes_desktop_app.ps1`: opens the desktop window
- `install_windows_app.ps1`: creates the clickable desktop shortcut

## Run it

Double-click `INSTALL.bat` to install the full app for this Windows account. It copies the app to `%LOCALAPPDATA%\Shift Notes App`, sets up Python packages, and creates the Desktop/Start Menu shortcuts.

From PowerShell in this folder:

```powershell
.\launch_shift_notes_desktop_app.ps1
```

To create the desktop shortcut:

```powershell
.\install_windows_app.ps1
```
