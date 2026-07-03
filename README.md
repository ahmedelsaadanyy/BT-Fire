# BT Fire - Bluetooth Battery Monitor

A lightweight Windows system tray application that displays the battery percentage of your Bluetooth device directly in the taskbar.

## Features

- **Live battery percentage** in the system tray icon
- **Auto-discovery** of Bluetooth devices reporting battery levels
- **Connection state indicator** (green when connected, red when disconnected, gray while scanning)
- **Caching** of paired device IDs so the app remembers your device between launches
- **Deep rescan** if the cached device disconnects (runs every 30 seconds until found)
- **No driver or app install** required on the device side - works through the Windows Bluetooth stack

## Requirements

- **Windows 10 / 11** (uses the Windows Runtime APIs via `winsdk`)
- **Python 3.8+**

## Installation

```bash
# 1. Clone the repository
git clone <repo-url>
cd "BT Fire"

# 2. (Optional but recommended) create a virtual environment
python -m venv .venv
.venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt
```

## Usage

```bash
python main.py
```

On first launch, the icon will show `...` while the app performs a deep scan to find a Bluetooth device that exposes a battery property. Once found, the device ID is cached in `bt_battery_cache.json` and the icon switches to the live battery percentage.

If the device disconnects, the icon turns red with an `X`. The app will periodically re-scan to try to rediscover the device.

### Tray icon legend

| Icon     | Meaning                          |
|----------|----------------------------------|
| `...`    | Scanning for a device (first run or recovery) |
| `XX%`    | Connected, showing battery %     |
| `X`      | Disconnected                     |

Hover the icon to see the device name and current battery level.

### Closing the app

Right-click the tray icon and select **Close** to exit the application.

## Running automatically at Windows startup

> **Note:** BT Fire does **not** start automatically with Windows. You need to add it manually to the Startup folder or Task Scheduler if you want it to launch on every login.

### Option A - Startup folder (simplest)

1. Build the executable first (see [Building a standalone executable](#building-a-standalone-executable)) or note the full path to `pythonw.exe` together with your `main.py`.
2. Press `Win + R`, type `shell:startup`, and hit **Enter** to open the Startup folder.
3. Create a shortcut in that folder that runs the app:
   - **If you built the `.exe`:** right-click in the Startup folder -> **New -> Shortcut** -> browse to `dist\main.exe` (or wherever PyInstaller placed it).
   - **If you want to run via Python:** right-click in the Startup folder -> **New -> Shortcut** -> target: `"<path-to-python>\pythonw.exe" "<path-to-repo>\main.py"` (use `pythonw.exe`, not `python.exe`, so no console window pops up).
4. Log out and back in - the app will now start minimized to the tray.

### Option B - Task Scheduler (more control)

1. Open **Task Scheduler** (`Win + R` -> `taskschd.msc`).
2. Click **Create Task...** (not "Create Basic Task").
3. On the **General** tab, give it a name like `BT Fire` and check **Run with highest privileges** only if needed (usually not required).
4. On the **Triggers** tab, click **New...** and set the trigger to **At log on** for your user.
5. On the **Actions** tab, click **New...**:
   - Action: **Start a program**
   - Program/script: the full path to `main.exe` (or to `pythonw.exe` if running from source)
   - Add arguments if needed: `"<path-to-repo>\main.py"`
6. On the **Conditions** tab, uncheck **Start the task only if the computer is on AC power** if you want it on laptops on battery too.
7. Click **OK** - the app will now run at every login without needing a console window.

## Files

- `main.py` - The tray application (entry point)
- `main.spec` - PyInstaller spec for packaging the app as a standalone `.exe`
- `bt_battery_cache.json` - Cached device IDs (auto-generated on first successful scan)

## Building a standalone executable

The project includes a PyInstaller spec file. To build:

```bash
pip install pyinstaller
pyinstaller main.spec
```

The resulting binary will be in `dist/`.

## Notes

- The `winsdk` package requires the Windows 10/11 SDK; this app will not run on macOS or Linux.
- Admin rights are **not** required.
- The icon font falls back through `impact.ttf` -> `arialbd.ttf` -> PIL default if the preferred fonts are missing.