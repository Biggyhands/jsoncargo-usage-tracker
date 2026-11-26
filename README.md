# JSON Cargo Usage Tracker

Records JSON Cargo API usage once per day at Windows startup using the `America/Bogota` time zone. It exports the history and emails a quota alert when the recorded usage reaches 100%.

## Setup

Use Python 3.10 or newer. From PowerShell in the project folder:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `JSONCARGO_API_KEY` in `.env`. For email, set `SMTP_USER` to the sending Google account, `SMTP_APP_PASSWORD` to its [Google App Password](https://support.google.com/mail/answer/185833), and `ALERT_RECIPIENTS` to a comma-separated list. Google App Passwords require 2-Step Verification and account support. The default server is `smtp.gmail.com:587` with STARTTLS.

Run a manual check:

```powershell
.\.venv\Scripts\python.exe .\track_usage.py
```

## Windows startup

From an administrator PowerShell window, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install_task.ps1
```

Enter the Windows account password when prompted. The task runs before sign-in and retries failures up to three times at five-minute intervals. If the computer stays on overnight, the next capture happens at startup or on a manual run.

## Reports and alerts

- `usage_history.xlsx` has filterable columns, a frozen header, and highlights for exhausted quotas.
- `usage_history.csv` uses UTF-8 with semicolon-separated columns. The tracker upgrades the previous comma-separated history automatically.
- `usage_tracker.log` records captures, skips and errors.

The percentage is cumulative requests used divided by the request limit. Each recipient can receive one alert per observed date at or above 100%. If SMTP fails, a retry uses the saved snapshot and skips recipients already accepted by Google. Keep `alert_state.json` alongside the reports to retain the delivery record.

If upgrading in place, keep your existing `.env` and CSV, add the new SMTP settings and rerun the dependency install. The entry point and scheduled task name are the same.
