# Robot Ninja Controller

Flask controller for a micro:bit running the MakeCode Bluetooth UART program in
`microbit_bluetooth.py`. The Python app connects to the micro:bit over Bluetooth
and serves the controller UI.

## Run locally

From PowerShell in this folder:

```powershell
py -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
& ".\.venv\Scripts\python.exe" app.py
```

Open `http://127.0.0.1:5002` and connect the micro:bit. Keep the micro:bit
firmware flashed from MakeCode and its servo board powered.

Set `DEEPSEEK_API_KEY` in the same terminal if you want DeepSeek to interpret
phrases beyond the built-in direct command phrases. Never commit API keys.

## GitHub Pages

GitHub Pages hosts only the static controller page; it cannot run Flask or
connect to Bluetooth itself. The included Pages workflow publishes only
`index.html`. To use that page, run `app.py` on the same computer connected to
the micro:bit, then set the page's Flask server address to
`http://127.0.0.1:5002`.

The Flask app allows writes from the Pages origin
`https://a220994-dev.github.io` and local same-origin requests. Override the
Pages origin with `GITHUB_PAGES_ORIGIN` if the account or site URL changes.
