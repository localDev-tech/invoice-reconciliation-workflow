"""Offline invoice workflow with a simulated payment provider. No real payments."""
import hashlib
import json
import sqlite3


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript("""
        PRAGMA foreign_keys = ON;
        CREATE TABLE IF NOT EXISTS invoices (
            id TEXT PRIMARY KEY, currency TEXT NOT NULL,
            amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
            state TEXT NOT NULL CHECK(state IN ('issued','paid'))
        );
        CREATE TABLE IF NOT EXISTS receipts (
            event_id TEXT PRIMARY KEY, payload_hash TEXT NOT NULL,
            invoice_id TEXT NOT NULL REFERENCES invoices(id),
            outcome TEXT NOT NULL
        );
    """)
    return db


def issue_invoice(db, invoice_id, amount_minor, currency="USD"):
    if not invoice_id or type(amount_minor) is not int or amount_minor <= 0:
        raise ValueError("Invoice ID and positive integer minor units required")
    if currency not in ("USD", "GBP", "EUR"):
        raise ValueError("Unsupported currency")
    with db:
        db.execute("INSERT INTO invoices VALUES (?, ?, ?, 'issued')",
                   (invoice_id, currency, amount_minor))


def reconcile(db, event):
    """Apply a simulated successful payment once, atomically."""
    required = ("event_id", "invoice_id", "amount_minor", "currency", "status")
    if any(key not in event for key in required):
        raise ValueError("Incomplete event")
    if not all(isinstance(event[k], str) and event[k] for k in
               ("event_id", "invoice_id", "currency", "status")):
        raise ValueError("Invalid event identifiers")
    if type(event["amount_minor"]) is not int or event["amount_minor"] <= 0:
        raise ValueError("Amount must use positive integer minor units")
    payload = json.dumps({k: event[k] for k in required}, sort_keys=True)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    with db:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT * FROM receipts WHERE event_id=?",
                           (event["event_id"],)).fetchone()
        if prior:
            if prior["payload_hash"] != digest:
                raise ValueError("Event ID reused with different payload")
            return "duplicate:" + prior["outcome"]
        invoice = db.execute("SELECT * FROM invoices WHERE id=?",
                             (event["invoice_id"],)).fetchone()
        if not invoice:
            raise ValueError("Unknown invoice")
        if (event["amount_minor"], event["currency"]) != (invoice["amount_minor"], invoice["currency"]):
            outcome = "review_amount_or_currency"
        elif event["status"] != "succeeded":
            outcome = "review_provider_status"
        elif invoice["state"] == "paid":
            outcome = "review_additional_payment"
        else:
            db.execute("UPDATE invoices SET state='paid' WHERE id=?", (event["invoice_id"],))
            outcome = "paid"
        db.execute("INSERT INTO receipts VALUES (?, ?, ?, ?)",
                   (event["event_id"], digest, event["invoice_id"], outcome))
        return outcome


def fetch_with_retry(provider, reference, attempts=3):
    """Retry read-only status lookup on timeout; never retry a payment write."""
    if attempts < 1:
        raise ValueError("At least one attempt required")
    for attempt in range(attempts):
        try:
            return provider.lookup(reference)
        except TimeoutError:
            if attempt + 1 == attempts:
                raise


class DemoProvider:
    def __init__(self):
        self.calls = 0

    def lookup(self, reference):
        self.calls += 1
        if self.calls < 3:
            raise TimeoutError("Simulated provider timeout")
        return {"event_id": "evt-001", "invoice_id": reference,
                "amount_minor": 12500, "currency": "USD", "status": "succeeded"}
