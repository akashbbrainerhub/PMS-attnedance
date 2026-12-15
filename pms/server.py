#!/usr/bin/env python3
"""
Local server for PMS Attendance Dashboard.
Proxies Brainerhub PMS API to avoid CORS.
Includes the PMS sign-in endpoint so the dashboard can
authenticate directly with the user's credentials.
"""

import os
import json
import datetime
import urllib.request
import urllib.error
from urllib.parse import urlparse, parse_qs
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

PMS_API_BASE        = "https://api.brainerhub.com/api"
PMS_ATTENDANCE_URL  = f"{PMS_API_BASE}/Attendance/GetEmployeeMonthlyAttendance"
PMS_PROFILE_URL     = f"{PMS_API_BASE}/Employee/GetLoggedInEmployeeDetails"
PMS_PUNCH_DETAIL_URL= f"{PMS_API_BASE}/Attendance/GetAttendanceEntries"

PMS_LOGIN_URL = f"{PMS_API_BASE}/SignIn/Login"

# PORT = 8002
PORT = int(os.environ.get("PORT", 8002))

class PMSProxyHandler(SimpleHTTPRequestHandler):

    def end_headers(self):
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
        super().end_headers()

    # ── CORS pre-flight ────────────────────────────────────────
    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    # ── GET ────────────────────────────────────────────────────
    def do_GET(self):
        if self.path.startswith("/api/profile"):
            self.proxy_request(PMS_PROFILE_URL)
            return

        if self.path.startswith("/api/attendance"):
            parsed = urlparse(self.path)
            qs     = parse_qs(parsed.query)
            emp_id = qs.get("employeeId", [None])[0]
            month  = qs.get("month",  [datetime.datetime.now().month])[0]
            year   = qs.get("year",   [datetime.datetime.now().year])[0]
            if not emp_id:
                self.send_error(400, "Missing employeeId")
                return
            body = json.dumps({"employeeId": emp_id, "month": int(month), "year": int(year)}).encode()
            self.proxy_request(PMS_ATTENDANCE_URL, method="POST", body=body)
            return

        if self.path.startswith("/api/punches"):
            parsed     = urlparse(self.path)
            qs         = parse_qs(parsed.query)
            numeric_id = qs.get("id",          [None])[0]
            emp_id     = qs.get("employeeId",  [None])[0]
            date_str   = qs.get("date",        [datetime.datetime.now().strftime("%Y-%m-%d")])[0]
            code       = numeric_id if numeric_id else (emp_id if emp_id else "0")
            body       = json.dumps({"EmployeeCode": code, "SelectedDate": date_str}).encode()
            self.proxy_request(PMS_PUNCH_DETAIL_URL, method="POST", body=body)
            return

        if self.path in ("/favicon.ico",) or ".well-known/" in self.path:
            self.send_response(204)
            self.end_headers()
            return

        super().do_GET()

    # ── POST ───────────────────────────────────────────────────
    def do_POST(self):
        if self.path.startswith("/api/login"):
            self._handle_login()
            return
        self.send_error(404, "Not found")

    # ── Login handler ──────────────────────────────────────────
    def _handle_login(self):
        try:
            length  = int(self.headers.get("Content-Length", 0))
            raw     = self.rfile.read(length)
            payload = json.loads(raw)
        except Exception as e:
            self._json_response(400, {"success": False, "message": f"Bad request body: {e}"})
            return

        email    = (payload.get("username") or payload.get("email") or "").strip()
        password = payload.get("password", "")
        if not email or not password:
            self._json_response(400, {"success": False, "message": "email and password are required"})
            return

        # Match the successful PMS browser request: the SignInDto properties
        # are sent at the JSON root, not wrapped in another object.
        login_body = json.dumps({"emailAddress": email, "password": password}).encode()
        headers = {
            "Content-Type": "application/json",
            "Accept":       "application/json, text/plain, */*",
            "Origin":       "https://pms.brainerhub.com",
            "Referer":      "https://pms.brainerhub.com/login",
        }

        try:
            req = urllib.request.Request(PMS_LOGIN_URL, headers=headers, method="POST", data=login_body)
            with urllib.request.urlopen(req, timeout=20) as resp:
                try:
                    data = json.loads(resp.read())
                except (ValueError, UnicodeDecodeError):
                    data = {}
                self._json_response(resp.status, data)
                print(f"  LOGIN  {email}  ->  {resp.status}")
        except urllib.error.HTTPError as e:
            response_text = e.read().decode("utf-8", errors="replace")
            try:
                err_body = json.loads(response_text)
            except Exception:
                err_body = {}
            message = self._login_error_message(err_body, response_text, e.code)
            # Do not log the response body or credentials. Return PMS's
            # validation message to the browser so the user can diagnose 400s.
            print(f"  LOGIN rejected  HTTP {e.code}")
            self._json_response(e.code, {"success": False, "message": message})
        except Exception as e:
            self._json_response(502, {"success": False, "message": f"Could not reach PMS login API: {e}"})

    @staticmethod
    def _login_error_message(body, response_text, status):
        if isinstance(body, dict):
            # ASP.NET validation responses contain a generic title plus useful
            # field errors. Prefer those errors so the UI doesn't hide the cause.
            errors = body.get("errors") or body.get("Errors")
            if isinstance(errors, dict):
                details = []
                for field, values in errors.items():
                    if isinstance(values, list):
                        values = "; ".join(str(v) for v in values)
                    elif isinstance(values, dict):
                        values = "; ".join(str(v) for v in values.values())
                    details.append(f"{field}: {values}")
                if details:
                    return " ".join(details)[:500]
            for key in ("message", "Message", "error_description", "error", "detail", "title"):
                value = body.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()[:500]
        # Some deployments return plain text instead of JSON. Avoid surfacing
        # HTML error pages or arbitrary response data in the UI.
        text = response_text.strip()
        if text and not text.startswith("<") and len(text) < 500:
            return text
        return f"PMS rejected the sign-in request (HTTP {status}); its response had no readable error message."

    # ── Helpers ────────────────────────────────────────────────
    def _cors(self):
        origin = self.headers.get("Origin", "")
        if origin in (f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")

    def _json_response(self, status, data):
        body = json.dumps(data).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.end_headers()
            self.wfile.write(body)
        except Exception:
            pass

    def get_token(self):
        auth = self.headers.get("Authorization")
        if auth and auth.startswith("Bearer "):
            return auth[7:].strip()
        return os.environ.get("PMS_TOKEN", "").strip()

    def proxy_request(self, url, method="GET", body=None):
        token = self.get_token()
        if not token:
            self._json_response(401, {"success": False, "message": "No token"})
            return

        headers = {
            "Authorization": f"Bearer {token}",
            "Accept":        "application/json, text/plain, */*",
            "Content-Type":  "application/json",
            "Origin":        "https://pms.brainerhub.com",
            "Referer":       "https://pms.brainerhub.com/my-attendance",
        }
        req = urllib.request.Request(url, headers=headers, method=method, data=body)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                resp_body = resp.read()
                self.send_response(resp.status)
                self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
                self._cors()
                self.end_headers()
                self.wfile.write(resp_body)
        except urllib.error.HTTPError as e:
            try:
                err_body = e.read().decode()
                self.send_response(e.code)
                self.send_header("Content-Type", "application/json")
                self._cors()
                self.end_headers()
                self.wfile.write(err_body.encode())
            except Exception:
                pass
        except Exception as e:
            if "Broken pipe" not in str(e) and getattr(e, "errno", None) != 32:
                print(f"Proxy Error: {e}")
            self._json_response(502, {"success": False, "error": str(e)})

    def log_message(self, fmt, *args):
        if self.path.startswith("/api/"):
            parts  = args[0].split()
            method = parts[0] if parts else "?"
            path   = self.path.split("?")[0]
            print(f"  {method}  {path}  ->  {args[1]}")


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    print(f"PMS Dashboard  ->  http://localhost:{PORT}")
    try:
        httpd = ThreadingHTTPServer(("", PORT), PMSProxyHandler)
        httpd.daemon_threads = True
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
    except OSError as e:
        print(f"Port {PORT} in use? {e}")


if __name__ == "__main__":
    main()
