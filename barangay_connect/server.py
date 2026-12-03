import json
import secrets
import hashlib
import hmac
from pathlib import Path
from datetime import date
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs

from models import Appointment, ServiceRequest
from manager import RecordManager
from exceptions import (
    RecordNotFoundError,
    InvalidRecordError,
    DuplicateRecordError,
    FileOperationError
)
BASE_DIR = Path(__file__).resolve().parent
manager = RecordManager(str(BASE_DIR / "data.json"))
sessions = {}


def hash_password(password, salt=None):
    """Hash passwords with PBKDF2-HMAC-SHA256."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200000).hex()
    return salt + "$" + digest


def verify_password(password, stored_password):
    """Safely verify a password against its saved hash."""
    try:
        salt, original = stored_password.split("$", 1)
        candidate = hash_password(password, salt).split("$", 1)[1]
        return hmac.compare_digest(original, candidate)
    except (ValueError, AttributeError):
        return False


def ensure_staff_account():
    """Ensure the default staff account exists and its demo credentials work."""
    email = "staff@barangay.gov.ph"
    account = next(
        (a for a in manager.accounts
         if str(a.get("email", "")).strip().lower() == email),
        None
    )

    if account is None:
        account = {
            "name": "Barangay Staff",
            "email": email,
            "address": "Barangay Hall",
            "password": hash_password("Staff123!"),
            "role": "staff"
        }
        manager.accounts.append(account)
    else:
        # Normalize the email and guarantee the documented demo password.
        account["email"] = email
        account["role"] = "staff"
        account["password"] = hash_password("Staff123!")
        account.setdefault("name", "Barangay Staff")
        account.setdefault("address", "Barangay Hall")

    manager.save_records()


ensure_staff_account()


class BarangayHandler(SimpleHTTPRequestHandler):
    """Serve the existing website and its authenticated JSON API."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR.parent), **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "http://127.0.0.1:5501")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0 or length > 100000:
            raise ValueError("Invalid or oversized request.")
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid request data.")
        return data

    def get_user(self):
        token = self.headers.get("Authorization", "")
        if token.startswith("Bearer "):
            token = token[7:]
        return sessions.get(token)

    def require_user(self):
        user = self.get_user()
        if not user:
            self.send_json(401, {"error": "Please log in first."})
        return user

    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/records":
                user = self.require_user()
                if not user: return
                search = parse_qs(urlparse(self.path).query).get("search", [""])[0]
                owner = None if user["role"] == "staff" else user["email"]
                rows = manager.search_records(search, owner)
                return self.send_json(200, {"records": [r.to_dict() for r in rows]})
            if path == "/":
                self.path = "/static/index.html"
            return super().do_GET()
        
        except (FileOperationError, ValueError) as error:
            self.send_json(500, {"error": str(error)})

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            data = self.read_json()
            if path == "/api/register":
                name = str(data.get("name", "")).strip()
                email = str(data.get("email", "")).strip().lower()
                address = str(data.get("address", "")).strip()
                password = data.get("password", "")
                if not all((name, email, address, password)):
                    return self.send_json(400, {"error": "All fields are required."})
                if len(password) < 6:
                    return self.send_json(400, {"error": "Password must have at least 6 characters."})
                if "@" not in email or "." not in email.split("@")[-1]:
                    return self.send_json(400, {"error": "Invalid email address."})
                if any(str(a.get("email", "")).strip().lower() == email
                       for a in manager.accounts):
                    return self.send_json(409, {"error": "Email already registered."})
                manager.accounts.append({"name": name, "email": email, "address": address,
                                         "password": hash_password(password), "role": "resident"})
                manager.save_records()
                return self.send_json(201, {"message": "Account created successfully."})

            if path == "/api/login":
                email = str(data.get("email", "")).strip().lower()
                password = data.get("password", "")
                account = next((a for a in manager.accounts
                                if str(a.get("email", "")).strip().lower() == email), None)
                if not account or not verify_password(password, account.get("password", "")):
                    return self.send_json(401, {"error": "Incorrect email or password."})
                token = secrets.token_urlsafe(32)
                user = {"name": account["name"], "email": email,
                        "address": account["address"], "role": account.get("role", "resident")}
                sessions[token] = user
                return self.send_json(200, {"message": "Login successful.", "token": token, "user": user})

            if path == "/api/logout":
                token = self.headers.get("Authorization", "").removeprefix("Bearer ")
                sessions.pop(token, None)
                return self.send_json(200, {"message": "Logged out successfully."})

            if path == "/api/records":
                user = self.require_user()
                if not user: return
                if user["role"] != "resident":
                    return self.send_json(403, {"error": "Only residents can submit requests."})
                kind = data.get("type")
                cls = {"Appointment": Appointment, "Service": ServiceRequest}.get(kind)
                if cls is None:
                    return self.send_json(400, {"error": "Invalid record type."})
                requested_date = date.fromisoformat(str(data.get("date", "")).strip())
                if requested_date < date.today():
                    return self.send_json(400, {"error": "Appointment date must be today or a future date."})
                record = cls(str(data.get("id", "")).strip(), user["name"],
                             str(data.get("item", "")).strip(), requested_date.isoformat(),
                             "Pending", str(data.get("notes", "")).strip(), user["email"])
                manager.add_record(record)
                return self.send_json(201, {"message": "Request submitted successfully.", "record": record.to_dict()})
            return self.send_json(404, {"error": "Endpoint not found."})
        except DuplicateRecordError as error:
            self.send_json(409, {"error": str(error)})
        except (ValueError, InvalidRecordError, TypeError, KeyError) as error:
            self.send_json(400, {"error": str(error)})
        except FileOperationError as error:
            self.send_json(500, {"error": str(error)})

    def do_PUT(self):
        path = urlparse(self.path).path
        if not path.startswith("/api/records/"):
            return self.send_json(404, {"error": "Endpoint not found."})
        user = self.require_user()
        if not user: return
        try:
            record_id = unquote(path.split("/")[-1])
            data = self.read_json()
            if user["role"] == "staff":
                record = manager.update_status(record_id, data.get("status", ""))
            else:
                existing = manager.find_record(record_id)
                if existing is None or existing.owner_email != user["email"]:
                    raise RecordNotFoundError("Record not found.")
                if existing.status != "Pending":
                    return self.send_json(403, {"error": "Only pending requests can be edited by residents."})
                # Residents may edit request details, but cannot change the staff-controlled status.
                record = manager.update_record(record_id, data.get("name", existing.name),
                    data.get("item", existing.item), data.get("date", existing.date),
                    existing.status, data.get("notes", existing.notes), user["email"])
            self.send_json(200, {"message": "Record updated successfully.", "record": record.to_dict()})
        except RecordNotFoundError as error:
            self.send_json(404, {"error": str(error)})
        except (ValueError, InvalidRecordError, TypeError) as error:
            self.send_json(400, {"error": str(error)})
        except FileOperationError as error:
            self.send_json(500, {"error": str(error)})

    def do_DELETE(self):
        path = urlparse(self.path).path
        if not path.startswith("/api/records/"):
            return self.send_json(404, {"error": "Endpoint not found."})
        user = self.require_user()
        if not user: return
        try:
            record_id = unquote(path.split("/")[-1])
            owner = None if user["role"] == "staff" else user["email"]
            manager.delete_record(record_id, owner)
            self.send_json(200, {"message": "Record deleted successfully."})
        except RecordNotFoundError as error:
            self.send_json(404, {"error": str(error)})
        except FileOperationError as error:
            self.send_json(500, {"error": str(error)})


if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", 8000), BarangayHandler)
    print("====================================")
    print("       BARANGAY CONNECT")
    print("====================================")
    print("Server running at http://127.0.0.1:8000")
    print("Staff login: staff@barangay.gov.ph / Staff123!")
    print("Press CTRL + C to stop the server.")
    try: server.serve_forever()
    except KeyboardInterrupt: print("\nServer stopped.")
    finally: server.server_close()