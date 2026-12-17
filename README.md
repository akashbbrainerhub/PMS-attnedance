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

It also has:

- A day ring showing each session, break and overtime, with details on hover.
- A live countdown in the browser tab title.
- A calendar view of any month, with the day ring for each date. Weekends open only if there was work on that day.

New punches are picked up every two minutes and whenever you return to the page. The font and background images are in `pms/assets/`; keep that folder next to `index.html`.
