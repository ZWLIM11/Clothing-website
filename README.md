# CY Uniform and Memoire Gift

Two seller-specific storefronts and one authenticated operations application, built with Django 5.2. The browser submits forms to a persistent database. Buyers approve their own quotes and artwork. Staff receive seller-specific permissions and work on the same order records.

## Run locally

Use Python 3.12. On Windows, run `.\start-local.ps1` in PowerShell. The script installs the locked dependencies into a virtual environment, applies migrations, adds an eight-product sample catalogue and creates local buyer and operator accounts with random passwords. It prints new passwords only once. Open [the storefront](http://127.0.0.1:8765/) and [the staff desk](http://127.0.0.1:8765/staff/).

On macOS or Linux:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed
python manage.py local_accounts
python manage.py sample_orders
SITE_URL=http://127.0.0.1:8765 python -m uvicorn studio.asgi:application --port 8765 --no-access-log --lifespan off
```

Use separate browser profiles for the buyer and operator. To reset a local password run `python manage.py changepassword operator` inside the virtual environment. In local mode registration and password-reset links go to the server console. Set SITE_URL to the server origin if using a port other than 8000. Local accounts are unavailable in production. Use only fictional data during evaluation.

## Live staff desks

Open Production and Quality control in separate browser windows. Record a batch in Production. QC receives an alert and its queue changes. Returning part of a batch sends the failed quantity back to Production and the passed quantity to Dispatch. Open the bell to see handoffs across your authorised teams for the current seller. Read status is personal. Alerts start with new workflow actions after migration 0006.

The single ASGI process sends a change signal after commit. The browser retrieves the updated view using its own session, filters and permissions. Open order forms retain their drafts and continue to check the saved version on submission. A visible dashboard checks for missed changes every 30 seconds, or every five seconds in Auto mode when streaming is unavailable. Hidden tabs reconnect when displayed. Multiple web processes would need a shared event bus for immediate cross-process delivery. Only the Render start script uses the TLS-terminating Render adapter.

### Staff push notifications

On an iPhone or iPad with version 16.4 or newer, open the staff desk in Safari and choose **Share → Add to Home Screen**. Launch **CM Operations** from its icon and sign in. On other supported browsers, open the staff desk over HTTPS. Use **Bell → Notification settings → Enable notifications** on each device. Allow notifications, then choose **Send test alert**. The provider accepting the alert does not guarantee the device displayed it. Check the device notification, sound and Focus settings. Quiet requests silence where the browser supports it.

Managers set **Team defaults** per seller. Staff can override each of their departments under **My alerts**. Choose all handoffs or exceptions with sound or quiet delivery, or turn off push for the department. Each device receives one alert for a change affecting several teams. If any matching team requests sound, the device can play its system tone. The staff inbox still records each handoff. Signing out disconnects this installation. Use **Connected devices → Disconnect all my devices** if a device is lost.

Migration 0007 stores browser subscriptions, preferences and a transactional delivery queue. Treat subscription endpoints and encryption keys as private. The VAPID key is derived from the persistent Django secret using a dedicated HKDF context. Rotating that secret requires devices to reconnect. The Render adapter resumes pending deliveries at startup. Transient failures retry up to three times and alerts expire after an hour. This pilot runs one process and uses no separate paid worker. Test with `python manage.py test shop.test_push`. These tests intercept the push provider and verify the encrypted payload locally.

## What works

| Area | Implemented workflow |
|---|---|
| Storefronts | Two branded catalogues, responsive product pages, filters, budget search, colours, size allocations, kit components, quantity pricing, size guides, lead-time copy and separate editable quote lists |
| Order intake | Buyer registration via emailed activation link, delivery address and deadline, private PNG/JPEG upload, customer brief, assisted phone and walk-in entry for a registered buyer, optional project grouping with consent, duplicate submission protection |
| Direct orders | Sellers can enable an all-inclusive fixed price for plain products. Checkout verifies current price and reserves every component in one transaction. Payment collection remains external. |
| Buyer portal | Quote revisions, printable quote and invoice PDFs, acceptance, per-line artwork sign-off, change requests, delivery documents, order tracking, service cases and reorder using current options and prices |
| Sales | Seller-scoped company directory, rep assignment, follow-up date and private notes, line prices, setup, freight, tax, discounts, expiry and configurable margin review |
| Design | Private artwork, versioned proof images and production specifications, feedback and buyer decision history |
| Finance | Receipts, refunds, credit clearance, unique per-order transaction references, deposit and balance calculations, invoice PDF and CSV export |
| Purchasing and stores | Per-variant and kit-component shortages, supplier POs, expected dates, partial receipts, PO balance withdrawals, inventory ledger, atomic reservations, cancellation and workshop issue |
| Planning | Named workstation and slot, confirmed delivery date, sample approval reference or waiver, five release checks, hold and re-release |
| Production and QC | Released job sheet PDF, approved proof, completed batches by line, inspection counts, defect reasons and reinspection of repaired units |
| Dispatch and care | Partial shipments limited to passed units, tracking or collection reference, delivery order PDF, signed-receipt reference, buyer issues, resolution and balance-aware closure |
| Management | Seller-specific queues, late orders, confirmed amounts and balances, cross-seller comparison for authorised managers, estimated gross profit for costed quotes, rework counts |
| Catalogue and admin | Product editor, photos, volume tiers, publication control, Django user administration, seller-role grants, MFA, event history and queued buyer notifications |

## Walk through one order

1. Sign in as the buyer. Choose a gift, add ten units to the quote list and submit the delivery details.
2. In the operator browser, open **Staff desk → Memoire Gift → Sales & CRM**. Open the enquiry, assign a rep and issue the quotation. If a configured margin floor triggers a hold, a different authorised manager must approve it.
3. Accept the quote in **My projects**. Design can upload a proof while Finance records the verified deposit and Purchasing sources any shortages. The buyer approves the exact proof version.
4. Warehouse posts supplier receipts and reserves the required variants. Planning records the slot, promised date and sample decision. Release issues the stock and opens the workshop job.
5. Production submits ten completed units. QC inspects ten, passes eight and returns two with a reason. Dispatch can ship eight immediately. Repair and reinspect the remaining two before dispatch.
6. Customer care confirms each delivery and resolves open issues. Finance reconciles the balance. Close the order. The buyer can download the invoice and start a reorder.

## Roles and data

The seller is the access boundary in this version. Within a granted role, a team sees its seller’s orders. The sales owner assigns work but does not restrict visibility within that seller. Use separate grants for staff serving both brands. Buyers see orders they own. Related projects keep separate quotes, balances, customer authorisations and attachments. Django superusers are system owners with full access. Use scoped grants for operational accounts.

Operational stock is tracked in one store per seller. Job quantities are tracked per order line. Each accepted quote freezes commercial snapshots, including terms and addresses. Each approval records actor, time and proof version. A change after release requires a hold and fresh approval. Re-release submits previously passed, unshipped units for inspection again. Shipped lines need a service case. Updating the catalogue does not change accepted totals.

The transition service checks roles and current state, takes database locks in a consistent order, rejects stale forms and appends events. Monetary values are integers in sen. PostgreSQL is required for production. SQLite uses immediate transactions for local evaluation. See [deployment and operating notes](docs/operations.md).

## Verification

```sh
python manage.py test
python manage.py makemigrations --check --dry-run
python manage.py check
```

The test suite covers the order lifecycle, buyer and seller isolation, staff MFA, expiry and version gates, margin approval, project consent, duplicate submission, fixed-price stock allocation, proof revisions, ledger balances and partial delivery. GitHub Actions is configured to run the suite against SQLite and PostgreSQL.

## Deployment boundary

This is a working pilot application. No public hosting, domain, SMTP provider, payment gateway, courier account, accounting system or real brand data is provisioned by this repository. Sample catalogue photos are generated illustrations. Before taking real orders, replace sample products, review selling entities, payment instructions, prices and taxes, configure production services and complete the launch checks. Advanced integrations and limits are described in [operations](docs/operations.md).
