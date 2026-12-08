"""Parse the headers observed from the instructor's updated macOS client."""
import json
import uuid
from datetime import datetime, timezone
from urllib.parse import unquote, urlsplit

from web_server import COUNTRIES

def extract_headers(headers, peer_ip, method, path, body, bucket):
    # HTTPMessage is case-insensitive; normalize too for plain dictionaries/tests.
    values = {key.lower(): value for key, value in headers.items()}

    def value(name, length):
        raw = values.get(name)
        return raw.strip()[:length] if raw is not None else None

    effective_path = path
    country = value("x-country", 128)
    raw_time = value("x-time", 64)
    time_of_day = None
    if raw_time:
        try:
            time_of_day = datetime.strptime(raw_time, "%Y-%m-%d %H:%M:%S").strftime("%H:%M:%S")
        except ValueError:
            pass  # Preserve the raw value; do not invent a client time.
    requested_file = effective_path
    try:
        requested_file = unquote(urlsplit(effective_path).path).lstrip("/")
    except ValueError:
        pass
    if method == "POST":
        try:
            payload = json.loads(body)
            if isinstance(payload, dict) and isinstance(payload.get("filename"), str):
                requested_file = payload["filename"].lstrip("/")
        except (ValueError, UnicodeError):
            pass
    if requested_file.startswith(bucket + "/"):
        requested_file = requested_file[len(bucket) + 1:]
    return {
        "request_id": str(uuid.uuid4()), "request_time": datetime.now(timezone.utc).replace(tzinfo=None),
        "method": method[:32],
        "requested_file": requested_file[:1024], "country": country,
        "client_ip": value("x-client-ip", 45) or peer_ip[:45],
        "peer_ip": peer_ip[:45], "gender": value("x-gender", 32),
        "age": value("x-age", 32), "income": value("x-income", 32),
        "client_time": raw_time, "time_of_day": time_of_day,
        "is_banned": " ".join((country or "").split()).casefold() in COUNTRIES,
    }
