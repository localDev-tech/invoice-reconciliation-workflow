from pathlib import Path
import tempfile

from workflow import connect, issue_invoice, reconcile, fetch_with_retry, DemoProvider

with tempfile.TemporaryDirectory() as directory:
    db = connect(Path(directory) / "demo.db")
    try:
        issue_invoice(db, "invoice-001", 12500)
        provider = DemoProvider()
        event = fetch_with_retry(provider, "invoice-001")
        print("Read-only provider lookup attempts:", provider.calls)
        print("First event:", reconcile(db, event))
        print("Repeated event:", reconcile(db, event))
        print("Mismatched amount:", reconcile(db, dict(event, event_id="evt-002", amount_minor=12000)))
        print("Invoice state:", db.execute("SELECT state FROM invoices").fetchone()[0])
    finally:
        db.close()
