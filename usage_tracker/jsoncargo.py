import http.client
import json
from dataclasses import dataclass
from datetime import date, datetime, time

API_FIELDS = ("plan", "requests_total", "requests_made", "requests_available")


@dataclass(frozen=True)
class Snapshot:
    date: date
    time: time
    plan: str
    requests_total: int
    requests_made: int
    requests_available: int

    @property
    def usage_ratio(self):
        if self.requests_total:
            return self.requests_made / self.requests_total
        return None

    @property
    def quota_reached(self):
        return self.requests_total > 0 and self.requests_made >= self.requests_total


def fetch_snapshot(api_key, captured_at: datetime):
    if not api_key or api_key == "replace_with_your_api_key":
        raise RuntimeError("Set JSONCARGO_API_KEY in .env.")
    if any(not char.isascii() or not char.isprintable() or char.isspace() for char in api_key):
        raise RuntimeError("JSONCARGO_API_KEY contains invalid characters.")

    connection = http.client.HTTPSConnection("api.jsoncargo.com", timeout=20)
    try:
        connection.request(
            "GET",
            "/api/v1/api_key/stats",
            headers={"x-api-key": api_key, "Accept": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"JSON Cargo returned HTTP {response.status}.")
        body = response.read(65_537)
    except (OSError, http.client.HTTPException) as error:
        raise RuntimeError(
            f"JSON Cargo connection failed ({type(error).__name__})."
        ) from None
    finally:
        connection.close()

    if len(body) > 65_536:
        raise RuntimeError("The JSON Cargo response exceeded the expected size.")

    try:
        data = json.loads(body)["data"]
        plan, total, used, available = (data[field] for field in API_FIELDS)
        if not isinstance(plan, str) or not plan.strip() or not plan.isprintable():
            raise ValueError
        if any(type(count) is not int or count < 0 for count in (total, used, available)):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("JSON Cargo returned an invalid usage response.") from None

    return Snapshot(captured_at.date(), captured_at.time().replace(microsecond=0),
                    plan, total, used, available)
