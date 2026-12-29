"""Read-only HTTP adapter for the synthetic invoice provider contract."""
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen


class HttpProvider:
    def __init__(self, base_url, attempts=3, timeout=5, sleep=time.sleep):
        parsed = urlsplit(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.query or parsed.fragment:
            raise ValueError("An HTTP base URL without query or fragment is required")
        if not 1 <= attempts <= 5 or timeout <= 0:
            raise ValueError("Invalid retry policy")
        self.base_url = base_url.rstrip("/")
        self.attempts, self.timeout, self.sleep = attempts, timeout, sleep

    def lookup(self, reference):
        if not isinstance(reference, str) or not reference or len(reference) > 128:
            raise ValueError("A short invoice reference is required")
        url = self.base_url + "/invoices/" + quote(reference, safe="") + "/payment"
        for attempt in range(self.attempts):
            try:
                with urlopen(Request(url, headers={"Accept": "application/json"}), timeout=self.timeout) as response:
                    body = response.read(65537)
                if len(body) > 65536:
                    raise ValueError("Provider response too large")
                data = json.loads(body)
                if not isinstance(data, dict) or data.get("invoice_id") != reference:
                    raise ValueError("Provider reference mismatch")
                if (not isinstance(data.get("event_id"), str) or not data["event_id"] or
                    type(data.get("amount_minor")) is not int or data["amount_minor"] <= 0 or
                    data.get("currency") not in ("USD", "GBP", "EUR") or
                    data.get("status") not in ("succeeded", "failed", "pending")):
                    raise ValueError("Invalid provider payment")
                return data
            except HTTPError as exc:
                if exc.code not in (429, 502, 503, 504) or attempt + 1 == self.attempts:
                    raise
                exc.close()
            except (URLError, TimeoutError):
                if attempt + 1 == self.attempts:
                    raise
            self.sleep(min(0.25 * (2 ** attempt), 2))
