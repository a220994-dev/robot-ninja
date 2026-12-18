import asyncio
import importlib
import os
import threading
from datetime import datetime


from flask import Flask, jsonify, render_template, request

from ai_agent import (
    DeepSeekConfigurationError,
    DeepSeekError,
    interpret_robot_command,
)

try:
    _bleak = importlib.import_module("bleak")
    BleakClient = _bleak.BleakClient
    BleakScanner = _bleak.BleakScanner
except ImportError:
    BleakClient = None
    BleakScanner = None

app = Flask(__name__, template_folder=".")
GITHUB_PAGES_ORIGIN = os.environ.get(
    "GITHUB_PAGES_ORIGIN",
    "https://a220994-dev.github.io",
).rstrip("/")


@app.before_request
def enforce_write_origin():
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return None

    origin = request.headers.get("Origin")
    local_origin = request.host_url.rstrip("/")
    if origin and origin not in {GITHUB_PAGES_ORIGIN, local_origin}:
        return jsonify({"success": False, "error": "Origin not allowed."}), 403
    return None


@app.after_request
def add_github_pages_cors_headers(response):
    if request.headers.get("Origin") == GITHUB_PAGES_ORIGIN:
        response.headers["Access-Control-Allow-Origin"] = GITHUB_PAGES_ORIGIN
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers.add("Vary", "Origin")
    return response

# BBC micro:bit Bluetooth UART Service UUID
UART_SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"

robot_command = "S"
robot_message = ""
last_update = ""


class MicrobitBLE:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.client = None
        self.write_char = None
        self.write_with_response = False

        self.connected = False
        self.device_name = ""
        self.status = "Scanning for BBC micro:bit..."
        self.last_reply = ""
        self._rx_buffer = ""
        self._want_connected = True
        self._wake_event = None
        self._disconnect_event = None

        if BleakClient is None or BleakScanner is None:
            self.status = "Bluetooth unavailable: install the 'bleak' package"
            return

        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()

    def _run_loop(self):
        asyncio.set_event_loop(self.loop)
        self._wake_event = asyncio.Event()
        self.loop.run_until_complete(self._connection_manager())

    def _on_disconnect(self, _client):
        print("[Bluetooth] micro:bit disconnected.")
        self.connected = False
        self.client = None
        self.write_char = None
        self.status = "Disconnected"
        if self._disconnect_event:
            self.loop.call_soon_threadsafe(self._disconnect_event.set)

    def _on_rx(self, _characteristic, data: bytearray):
        text = data.decode("utf-8", errors="ignore")
        self._rx_buffer += text
        while "\n" in self._rx_buffer or "\r" in self._rx_buffer:
            line, sep, rest = self._rx_buffer.partition("\n")
            if not sep:
                line, _, rest = self._rx_buffer.partition("\r")
            self._rx_buffer = rest
            line = line.strip()
            if line:
                self.last_reply = line
                print(f"[micro:bit -> Python] {line}")

    async def _find_microbit(self):
        devices = await BleakScanner.discover(timeout=5.0, return_adv=True)
        for device, adv in devices.values():
            name = (device.name or adv.local_name or "").strip()
            uuids = [u.lower() for u in (adv.service_uuids or [])]
            if "micro:bit" in name.lower() or UART_SERVICE_UUID in uuids:
                return device, name or "BBC micro:bit"
        return None, ""

    async def _connection_manager(self):
        while True:
            if not self._want_connected:
                self.status = "Disconnected (click Connect)"
                self._wake_event.clear()
                await self._wake_event.wait()
                continue

            self.status = "Scanning for BBC micro:bit..."
            try:
                device, name = await self._find_microbit()
            except Exception as exc:
                self.status = f"Bluetooth error: {exc}"
                print(f"[Bluetooth] Scan error: {exc}")
                await asyncio.sleep(3)
                continue

            if not device:
                self.status = "micro:bit not found — retrying..."
                await asyncio.sleep(2)
                continue

            self.status = f"Connecting to {name}..."
            print(f"[Bluetooth] Found {name} ({device.address}), connecting...")
            self._disconnect_event = asyncio.Event()

            try:
                async with BleakClient(
                    device,
                    disconnected_callback=self._on_disconnect,
                    timeout=15.0,
                ) as client:
                    service = client.services.get_service(UART_SERVICE_UUID)
                    if not service:
                        raise RuntimeError(
                            "UART service not found. Add Bluetooth extension and call bluetooth.start_uart_service()."
                        )

                    notify_char = None
                    write_char = None
                    write_with_response = False

                    for char in service.characteristics:
                        props = set(char.properties)
                        if "indicate" in props or "notify" in props:
                            notify_char = char.uuid
                        if "write-without-response" in props:
                            write_char = char.uuid
                            write_with_response = False
                        elif "write" in props and write_char is None:
                            write_char = char.uuid
                            write_with_response = True

                    if not write_char or not notify_char:
                        raise RuntimeError("UART TX/RX characteristics not found.")

                    self.client = client
                    self.write_char = write_char
                    self.write_with_response = write_with_response
                    self.device_name = name
                    self._rx_buffer = ""

                    await client.start_notify(notify_char, self._on_rx)
                    self.connected = True
                    self.status = f"Connected to {name}"
                    print(f"[Bluetooth] Connected to {name}!")

                    # Ask micro:bit to confirm the UART link is ready
                    await self._write_line("PING")

                    # Stay connected until disconnect or manual stop
                    while self._want_connected and not self._disconnect_event.is_set():
                        await asyncio.sleep(0.2)

            except Exception as exc:
                self.status = f"Connection failed: {exc}"
                print(f"[Bluetooth] Error: {exc}")
            finally:
                self.connected = False
                self.client = None
                self.write_char = None

            if self._want_connected:
                await asyncio.sleep(2)

    async def _write_line(self, text: str) -> bool:
        if not self.client or not self.connected or not self.write_char:
            return False
        payload = (text + "\n").encode("utf-8")
        # BLE UART packets on micro:bit are max 20 bytes per write
        for i in range(0, len(payload), 20):
            chunk = payload[i : i + 20]
            await self.client.write_gatt_char(
                self.write_char,
                chunk,
                response=self.write_with_response,
            )
        return True

    def send_line(self, text: str) -> bool:
        if not self.connected:
            return False
        future = asyncio.run_coroutine_threadsafe(self._write_line(text), self.loop)
        try:
            return future.result(timeout=2.0)
        except Exception as exc:
            print(f"[Bluetooth] Send error: {exc}")
            return False

    def request_connect(self):
        self._want_connected = True
        if self._wake_event:
            self.loop.call_soon_threadsafe(self._wake_event.set)

    def request_disconnect(self):
        self._want_connected = False
        if self._disconnect_event:
            self.loop.call_soon_threadsafe(self._disconnect_event.set)


ble = MicrobitBLE()


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/set-command/", methods=["POST"], strict_slashes=False)
def set_command():
    global robot_command, last_update

    command = request.args.get("command", "S").upper()
    robot_command = command
    last_update = datetime.now().isoformat()

    sent = ble.send_line(robot_command)
    return jsonify(
        {
            "success": True,
            "command": robot_command,
            "sent": sent,
            "bt_connected": ble.connected,
        }
    )


@app.route("/api/set-message", methods=["POST"], strict_slashes=False)
def set_message():
    global robot_command, robot_message, last_update

    message = request.args.get("message", "")
    message = message[:20]

    try:
        command = interpret_robot_command(message)
    except DeepSeekConfigurationError as exc:
        return jsonify({"success": False, "error": str(exc)}), 503
    except DeepSeekError as exc:
        return jsonify({"success": False, "error": str(exc)}), 502

    last_update = datetime.now().isoformat()

    if command:
        robot_command = command
        sent = ble.send_line(robot_command)
        return jsonify(
            {
                "success": True,
                "action": "command",
                "command": robot_command,
                "message": message,
                "sent": sent,
                "bt_connected": ble.connected,
            }
        )

    robot_message = message
    sent = ble.send_line(f"MSG:{robot_message}")
    return jsonify(
        {
            "success": True,
            "action": "message",
            "message": robot_message,
            "sent": sent,
            "bt_connected": ble.connected,
        }
    )


@app.route("/api/bt/connect", methods=["POST"])
def bt_connect():
    ble.request_connect()
    return jsonify({"success": True, "status": ble.status})


@app.route("/api/bt/disconnect", methods=["POST"])
def bt_disconnect():
    ble.request_disconnect()
    return jsonify({"success": True, "status": ble.status})


@app.route("/api/robot")
def get_robot_data():
    return jsonify(
        {
            "command": robot_command,
            "message": robot_message,
            "updated": last_update,
            "bt_connected": ble.connected,
            "bt_device": ble.device_name,
            "bt_status": ble.status,
            "microbit_reply": ble.last_reply,
        }
    )


if __name__ == "__main__":
    # use_reloader=False prevents Flask from opening two Bluetooth connections
    app.run(host="127.0.0.1", port=5002, debug=True, use_reloader=False)
