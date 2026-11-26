# PMS Attendance Dashboard

A local dashboard for viewing BrainerHub PMS attendance, punch sessions, work targets, and break durations.

## Run locally

From this directory, run:

```bash
cd pms
python3 server.py
```

Then open <http://localhost:8002> in your browser. The server proxies requests to PMS so the dashboard can use the PMS API without browser CORS issues.

The dashboard supports password login and token login, saved account profiles, 12-hour and 24-hour display, light and dark themes, custom work targets, and week/month/all history views.
