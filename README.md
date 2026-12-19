<!-- MIT License. Copyright (c) 2026 Online Tech Support LLC. -->

# Meuler Stream Server

**Keep your TikTok LIVE awake and your state in the fight, even when the room is quiet.**

Meuler is your quiet backstage helper for TikTok LIVE. It opens a real Chromium browser, lets you sign in once, and remembers you. From there it taps a few hearts and types your state name with natural pauses, so TikTok sees activity and your Territory Wars state gets the boost it deserves.

No more worrying that a quiet moment will get your LIVE cut short, and no more tapping the screen yourself while you try to host. Meuler keeps a steady heartbeat going in the background while you focus on your viewers.

## Why you will love it

Meuler looks natural because it uses a real browser, real clicks, real typing, little pauses, and slightly different timing every time. Nothing fires all at once. It is calm by design too, spreading activity out and waiting between rounds so it feels like a viewer happily playing along instead of a machine racing through a checklist.

You only have to sign in once. Your login is saved, so the next stream is ready to roll without doing it all again. It was made for Territory Wars, where every chat message can join your state and count as 50 hearts worth of troops, and Meuler can drop a few likes for extra shine. Once it is running, you can set it and forget it, leave it alone, and get back to your stream.

## How to Use

**Windows 11 (and 10)**

1. Right-click the downloaded zip, choose Properties, tick **Unblock**, then extract it. (If you already extracted it, setup unblocks the files for you.)
2. If you have `chrome-win.zip`, leave it in this folder or in your Downloads folder. If you do not, setup downloads Chromium for you.
3. Double-click **setup.bat**. It builds the Python environment, installs everything, unzips Chromium and clears the Windows "downloaded from the internet" mark, so Windows stops asking before it runs.
4. Double-click **start.bat**. The first time it asks for your TikTok handle, then a Chromium window opens and you sign in to TikTok by hand. Your login saves automatically, so leave the window running while you stream.

**PowerShell quick start (copy and paste)**

The `.\` at the start of each command is required in PowerShell.

Open PowerShell, go to the Meuler folder (change the path to wherever you extracted it), and run setup once:

```
cd "$HOME\Downloads\meuler"
Get-ChildItem -Recurse -File | Unblock-File
.\setup.bat
```

Sign in to TikTok once (it opens Chromium, saves your login, then closes):

```
.\meuler.bat login --user YOUR_HANDLE
```

Then start Meuler whenever you stream:

```
.\meuler.bat serve --user YOUR_HANDLE
```

Check that it is running (from a second PowerShell window):

```
Invoke-RestMethod http://127.0.0.1:4195/status
```

The `.\` at the start is required in PowerShell. In Command Prompt you can leave it off. Press Ctrl+C to stop. If Windows asks "Terminate batch job (Y/N)?", answer Y.

**macOS / Linux**

```
./meuler serve --user YOUR_HANDLE
```

If you use Territory Wars, add these lines to the host settings file in the bridge folder:

```
# bridge/host.env
MEULER_URL=http://127.0.0.1:4195
TW_HOST_STATE=Texas
TW_HOST_EVERY=45
```

Meuler then keeps your LIVE active and your state moving every 45 seconds. That is it. Keep the data folder private, since it holds your saved TikTok login.

## The Details

Meuler needs Python 3.10 or newer (3.12 recommended). On Windows, `setup.bat` finds it for you. If it cannot, install Python from python.org and tick "Add python.exe to PATH". To rebuild the environment, delete the `.venv` folder and run `setup.bat` again.

To rebuild by hand in PowerShell, from the Meuler folder:

```
Remove-Item -Recurse -Force .venv -ErrorAction SilentlyContinue
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If you do not have `chrome-win.zip`, download Chromium with:

```
.\.venv\Scripts\scrapling.exe install
```

If you have `chrome-win.zip` and want to unzip it yourself:

```
Unblock-File .\chrome-win.zip
Expand-Archive .\chrome-win.zip -DestinationPath .\chromium -Force
Get-ChildItem .\chromium -Recurse -File -Include *.exe,*.dll | Unblock-File
```

By hand, on macOS or Linux:

```
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/scrapling install
```

To see every option (use `./meuler` instead of `.\meuler.bat` on macOS or Linux):

```
.\meuler.bat --help
```

If you only want to sign in and save your login, run:

```
.\meuler.bat login --user YOUR_TIKTOK_HANDLE
```

That opens Chromium, waits while you sign in by hand, saves the session, and closes. When you run the server without a saved login, it also opens the login page automatically.

To run the local server:

```
.\meuler.bat serve --user YOUR_TIKTOK_HANDLE
```

It listens only on your own machine at these defaults:

```
Port: 4195
Minimum gap: 15 seconds
Profile folder: data/profile/
Session file: data/session.json
```

The available options are:

```
--live-url
--min-gap
--headless
--profile-dir
--state-file
--port
--browser     path to chrome.exe
--timezone    for example America/Phoenix
```

The sign-in flow still needs a visible window when using the headless option. You can also override the defaults with these environment variables:

```
MEULER_DATA
MEULER_TIKTOK_USER
MEULER_LIVE_URL
MEULER_PORT
MEULER_MIN_GAP
MEULER_BROWSER     path to chrome.exe
MEULER_TIMEZONE
```

To set one for the current PowerShell window (change the path to your own `chrome.exe`):

```
$env:MEULER_BROWSER = "C:\Tools\chrome-win\chrome.exe"
$env:MEULER_TIMEZONE = "America/Phoenix"
.\meuler.bat serve --user YOUR_HANDLE
```

Meuler looks for Chromium in this order: `--browser`, `MEULER_BROWSER`, a `chromium` or `chrome-win` folder next to `meuler.py`, then the Chromium that `scrapling install` downloaded. The browser uses your PC's own time zone unless you set one.

The local API is small and friendly:

```
GET /status
GET /health
POST /login
POST /activity   {"text":"Texas","likes":3}
POST /chat       {"text":"Texas"}
POST /like       {"likes":3}
POST /like       {"count":3}
```

The same call from PowerShell:

```
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:4195/activity `
  -ContentType 'application/json' `
  -Body '{"text":"Texas","likes":3}'
```

The status and health calls return the login state, browser state, live URL, last error, activity count and session path. The login call reopens the login page. The activity call waits for the throttle gap, then likes and sends the chat message in a random order. For example:

```
curl -s -X POST http://127.0.0.1:4195/activity \
  -H 'Content-Type: application/json' \
  -d '{"text":"Texas","likes":3}'
```

The browser behavior is built to look human. It uses Scrapling stealth Chromium with a persistent profile, visible browser, locale, timezone and WebGL. Likes use mouse movement, randomized click positions and 0.28 to 0.95 second gaps. Chat is typed in short chunks at 65 to 190 milliseconds per character, then sent with Enter and a visible Send-button fallback. The activity call enforces the server-side minimum gap plus jitter and runs one browser action at a time.

## Troubleshooting on Windows

- **Windows asks before running Chromium or the scripts every time.** The files still carry the "blocked" mark from the download. Run this in PowerShell from the Meuler folder, then run `.\setup.bat` again:

  ```
  Get-ChildItem -Recurse -File | Unblock-File
  ```

  You can also right-click the zip, choose Properties and tick Unblock before extracting. If Windows says "Smart App Control blocked this app", turn Smart App Control off in Windows Security, or let setup download Chromium instead of using `chrome-win.zip` (delete the `chromium` folder first).
- **"Python was not found".** Install Python from python.org and tick "Add python.exe to PATH", then run `setup.bat`. The Microsoft Store shortcut named python.exe does not count.
- **"Could not use port 4195".** Meuler is already running in another window. Close it, or use `--port`.
- **Chromium will not start, or says the profile is in use.** A leftover Chromium is still running. Close it in Task Manager, or run this in PowerShell, then start Meuler again:

  ```
  Get-Process chrome -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "*\chromium\*" -or $_.Path -like "*\chrome-win*" } | Stop-Process -Force
  ```
- **Moved Chromium somewhere else?** Set `MEULER_BROWSER` to the full path of its `chrome.exe`.

## Territory Wars settings

For Territory Wars, these are the settings to place in the bridge host file, and Meuler should stay running while you stream:

```
TW_HOST_STATE=Texas
TW_HOST_EVERY=45
MEULER_URL=http://127.0.0.1:4195
```

The chat comes back through the normal TikTok event feed, joins your state and earns the 50-heart rally. If the Meuler URL is left out, the bridge falls back to the standard TikTok connector, which uses these settings instead:

```
tiktok-live-connector sendMessage
TIKTOK_SESSION_ID
TIKTOK_TARGET_IDC
EULER_SIGN_API_KEY
```
