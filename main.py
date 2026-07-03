import pystray
from pystray import Menu, MenuItem
from PIL import Image, ImageDraw, ImageFont
import threading
import time
import asyncio
import os
import json
from winsdk.windows.devices.enumeration import DeviceInformation, DeviceInformationKind
from winsdk.windows.foundation import IPropertyValue

# Windows property keys used to query Bluetooth device connection state and battery level
AEP_IS_CONNECTED = "System.Devices.Aep.IsConnected"
BATTERY_PROPERTY = "{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2"
CACHE_FILE = "bt_battery_cache.json"

# Global state shared between the async scanner thread and the tray icon thread
battery_level = 0
is_connected = False
is_scanning = False
device_name = "Loading..."

# Cached device identifiers (Association Endpoint + Device) so we can skip scanning on next launch
target_aep_id = None
target_dev_id = None


# Load the cached device from disk so the app remembers it between runs
if os.path.exists(CACHE_FILE):
    try:
        with open(CACHE_FILE, 'r') as f:
            data = json.load(f)
            target_aep_id = data.get("aep_id")
            target_dev_id = data.get("dev_id")
            device_name = data.get("name", "Connecting...")
    except:
        pass

def get_boolean_val(obj):
    """Extract a boolean from a WinRT IPropertyValue, falling back to False on any error."""
    if isinstance(obj, bool): return obj
    if obj is not None:
        try: return IPropertyValue._from(obj).get_boolean()
        except: pass
    return False


def create_image(percentage, connected, scanning):
    """Render the 128x128 tray icon showing battery %, connection state, or a scanning indicator."""
    W, H = 128, 128
    image = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Color palette for each tray state
    BG_COLOR_CONNECTED = (40, 40, 40, 255)
    BG_COLOR_DISCONNECTED = (200, 50, 50, 255)
    BG_COLOR_SCANNING = (100, 100, 100, 255)

    TEXT_COLOR = (255, 255, 255, 255)

    # Choose label and background based on current state
    if scanning:
        text = "..."
        bg_color = BG_COLOR_SCANNING
    elif connected:
        text = f"{percentage}%"
        bg_color = BG_COLOR_CONNECTED
    else:
        text = "X"
        bg_color = BG_COLOR_DISCONNECTED

    draw.rounded_rectangle((0, 0, W, H), radius=15, fill=bg_color)

    # Pick a font size that fits the text comfortably in the icon
    if text == "...":
        font_size = 80
    elif len(text) >= 4:
        font_size = 65
    elif len(text) == 3:
        font_size = 75
    else:
        font_size = 100

    # Try preferred fonts in order, then fall back to PIL's bundled default
    try:
        font = ImageFont.truetype("impact.ttf", font_size)
    except:
        try:
            font = ImageFont.truetype("arialbd.ttf", font_size)
        except:
            font = ImageFont.load_default()

    # Center the text horizontally and vertically inside the rounded square
    bbox = draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]

    x = (W - text_width) / 2
    y = ((H - text_height) / 2) - bbox[1] - 5

    if text == "...":
        y = y - 15

    draw.text((x, y), text, fill=TEXT_COLOR, font=font)
    return image


async def fetch_battery_from_windows():
    """Background coroutine: discovers the device (if needed) and polls battery + connection state every 2s."""
    global battery_level, is_connected, is_scanning, device_name, target_aep_id, target_dev_id

    while True:
        try:

            # Phase 1: deep scan to find a device that exposes a battery property
            if target_aep_id is None:
                is_scanning = True

                # Query Association Endpoints (AEP - the Bluetooth radio side) and Hardware Devices
                aep_devices = await DeviceInformation.find_all_async("", [AEP_IS_CONNECTED], DeviceInformationKind.ASSOCIATION_ENDPOINT)
                hw_devices = await DeviceInformation.find_all_async("", [BATTERY_PROPERTY], DeviceInformationKind.DEVICE)

                # Match hardware devices that report a battery with their Bluetooth endpoint counterpart by name
                for dev in hw_devices:
                    if dev.properties.get(BATTERY_PROPERTY) is not None and dev.name:
                        for aep in aep_devices:
                            if aep.name and (aep.name.lower() in dev.name.lower() or dev.name.lower() in aep.name.lower()):

                                target_aep_id = aep.id
                                target_dev_id = dev.id
                                device_name = dev.name


                                # Persist the discovered device so we can reconnect quickly next launch
                                try:
                                    with open(CACHE_FILE, 'w') as f:
                                        json.dump({"aep_id": target_aep_id, "dev_id": target_dev_id, "name": device_name}, f)
                                except:
                                    pass
                                break
                    if target_aep_id:
                        break

                is_scanning = False

                # No device found yet - wait 30s before retrying to avoid hammering the Bluetooth stack
                if target_aep_id is None:
                    await asyncio.sleep(30)
                    continue


            # Phase 2: poll the cached device for connection state and battery percentage
            if target_aep_id is not None:
                is_scanning = False

                aep_info = await DeviceInformation.create_from_id_async(target_aep_id, [AEP_IS_CONNECTED], DeviceInformationKind.ASSOCIATION_ENDPOINT)
                is_connected = get_boolean_val(aep_info.properties.get(AEP_IS_CONNECTED))

                if is_connected:
                    dev_info = await DeviceInformation.create_from_id_async(target_dev_id, [BATTERY_PROPERTY], DeviceInformationKind.DEVICE)
                    bat_obj = dev_info.properties.get(BATTERY_PROPERTY)

                    if bat_obj is not None:
                        prop = IPropertyValue._from(bat_obj)
                        try: battery_level = int(prop.get_uint8())
                        except: battery_level = int(prop.get_int32())

        except Exception as e:
            # On any unexpected error, drop the cached device and force a fresh deep scan next loop
            target_aep_id = None
            target_dev_id = None
            if os.path.exists(CACHE_FILE):
                try: os.remove(CACHE_FILE)
                except: pass

        await asyncio.sleep(2)


def start_async_loop():
    """Run the asyncio battery-polling coroutine on a dedicated background thread."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(fetch_battery_from_windows())


def update_icon(icon):
    """Refresh the tray icon and tooltip every 2 seconds to reflect the latest global state."""
    while True:
        icon.icon = create_image(battery_level, is_connected, is_scanning)

        if is_scanning:
            icon.title = "First Time Setup (Deep Scanning)..."
        elif is_connected:
            icon.title = f"{device_name}\nBattery: {battery_level}%"
        else:
            icon.title = f"{device_name} (Disconnected)"

        time.sleep(2)

if __name__ == "__main__":
    # Bootstrap the tray icon, kicking off both background threads (scanner + icon refresher)
    icon = pystray.Icon("BluetoothBattery")
    icon.icon = create_image(0, False, True if target_aep_id is None else False)
    icon.title = "Starting..."

    # Right-click menu: only action exposed is "Close" which stops the tray event loop and exits the app
    icon.menu = Menu(MenuItem("Close", icon.stop))

    threading.Thread(target=start_async_loop, daemon=True).start()
    threading.Thread(target=update_icon, args=(icon,), daemon=True).start()

    icon.run()