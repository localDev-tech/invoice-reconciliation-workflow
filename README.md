# Python invoice reconciliation workflow

An original offline Python example of a multi-state invoice workflow. It uses a simulated payment provider and SQLite. No accounts, credentials or real payments are involved.

## Run

Use Python 3.10 or later from this folder.

```powershell
python -m unittest -v
python demo.py
python http_demo.py
```

## Behavior

An issued invoice stores currency and integer minor units. A successful matching provider event marks it paid in a transaction. Repeated identical events return the recorded result. Reuse of an event ID with different data is rejected. Mismatched amounts, currencies, failed statuses and additional payments are flagged for review. Unknown invoices raise an error so an upstream worker can retry after the invoice arrives.

The demo retries a simulated read-only provider lookup after timeouts, with a fixed attempt limit. It never sends a payment. Production use would require authenticated provider callbacks, durable retry scheduling, observability, access controls and a reviewed reconciliation policy.

## HTTP provider adapter

`http_provider.py` implements a read-only GET contract at
`/invoices/{reference}/payment`. It validates the returned invoice reference,
amount, currency and status. Transient HTTP responses and connection failures
receive bounded retries. Permanent errors and invalid responses stop immediately.
The tests start a synthetic loopback HTTP server and exercise retries, invalid
responses and reconciliation of duplicate results. This adapter has no real
provider credentials or production integration.

The HTTP demo starts a local provider, simulates one temporary failure, then
reconciles the same payment twice. Expected outcomes are `paid`,
`duplicate:paid`, and three HTTP requests. The server shuts down after the demo.

## Use the example

For an integration prototype, instantiate `HttpProvider` with the base URL of
your own test provider and pass the returned event to `reconcile`. The adapter
only performs GET requests. The contract and supported currencies are defined
in `http_provider.py` and `workflow.py`. Adapt authentication and the provider
schema before connecting a real service. Never treat this sample as a payment
processor.

## Verification

Unit tests cover duplicate events, conflicting IDs, amount mismatch, failure status, additional payments, unknown invoices, retry limits and persistence after reopening the database. The provider and all records are synthetic.
