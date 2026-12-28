# Invoice reconciliation workflow

An original offline Python example of a multi-state invoice workflow. It uses a simulated payment provider and SQLite. No accounts, credentials or real payments are involved.

## Run

Use Python 3.10 or later from this folder.

```powershell
python -m unittest -v
python demo.py
```

## Behavior

An issued invoice stores currency and integer minor units. A successful matching provider event marks it paid in a transaction. Repeated identical events return the recorded result. Reuse of an event ID with different data is rejected. Mismatched amounts, currencies, failed statuses and additional payments are flagged for review. Unknown invoices raise an error so an upstream worker can retry after the invoice arrives.

The demo retries a simulated read-only provider lookup after timeouts, with a fixed attempt limit. It never sends a payment. Production use would require authenticated provider callbacks, durable retry scheduling, observability, access controls and a reviewed reconciliation policy.

## Verification

Unit tests cover duplicate events, conflicting IDs, amount mismatch, failure status, additional payments, unknown invoices, retry limits and persistence after reopening the database. The provider and all records are synthetic.
