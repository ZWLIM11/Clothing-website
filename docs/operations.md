# Operating the application

## Production configuration

Use a dedicated host with Docker Compose, HTTPS reverse proxy and private PostgreSQL storage. The application listens behind the proxy. Never route public traffic to Django's development server. Review Django's [deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/).

1. Copy `.env.example` to `.env`. Set a unique high-entropy SECRET_KEY, database password, seller-facing hostname, SMTP credentials and FROM_EMAIL. Set PRODUCTION=1. Production mode requires PostgreSQL, an HTTPS SITE_URL and SMTP configuration. Restrict database and file storage access.
2. Build and initialise the services:

```sh
docker compose build
docker compose up -d db
docker compose run --rm web python manage.py migrate --noinput
docker compose run --rm web python manage.py createsuperuser
docker compose run --rm web python manage.py check --deploy
```

3. Create the two seller records in administration, or run `python manage.py seed` **only if** you want the sample catalogue. Replace all sample content before opening the store. Enter the selling entity, support and payment instructions, deposit percentage, optional margin floor and WhatsApp number with country code. No gateway or bank account is preconfigured.
4. Configure proxy trust before serving HTTPS. The proxy must overwrite forwarded headers, reject unrecognised hosts and forward the original Host. Waitress normally clears untrusted proxy headers. Set its trusted proxy IP to the actual immediate proxy peer and allow `x-forwarded-proto` so it sets the WSGI scheme. If using Django's TRUST_PROXY option, enable it only behind a verified, sanitising proxy configuration. Test the complete HTTPS path for redirect loops, secure cookies and working CSRF checks. Compose exposes only a loopback web port and does not publish the database.
5. Start `docker compose up -d web mail`. The mail worker sends queued public order updates every minute. Activation and reset emails are sent synchronously. Check actual delivery to a test mailbox. Outbox rows show attempts and success. Investigate failed rows after eight attempts, correct the cause and retry through an authorised maintenance process. Email delivery is at least once if the process stops after SMTP accepts a message.
6. Create staff users with strong unique passwords. Grant individual seller-role combinations. A grant holder does not need Django admin access. Restrict superuser accounts to system owners. Staff enrol a TOTP authenticator at first sign-in in production. Verify staff identity before removing a lost user's device in administration. Disable the user immediately for offboarding, then remove grants. Test in separate buyer, warehouse and finance sessions.
7. Populate actual stock by variant. The warehouse view shows the exact keys used for each order. For an instant-order product, pre-load all keys (product SKU / colour / size, kit component or unit). Set applicable all-inclusive prices, Plain finish, minimum quantity and stock before enabling direct ordering. In this version the configured base price is a *per-piece* MYR amount in sen. Tax is entered explicitly on customised quotations.
8. Run one small uniform and gift order end to end with the authorised teams. Check invoice identity, numbering, inventory, proof print size, actual payment reconciliation, dispatch, notifications, backup restore and privacy disclosures.

## Storage and recovery

PostgreSQL stores accounts, sessions, seller grants, order lines, pricing snapshots, stock movements, approvals, shipments and logs. The private volume holds normalised PNG artwork and product photos. Public catalogue images use a separate endpoint. Order files require a session and order-level permission. Uploaded artwork accepts only decoded PNG/JPEG within size and pixel limits and is re-encoded before storage. Vector/PDF uploads, a malware scanning service and object-store signed URLs are not included.

Back up the database, private volume and deployment secrets as one recovery set. Keep encrypted off-host copies and routinely restore into an isolated environment. Verify an approved proof opens for the right seller, invoice totals agree and stock balances reconcile. A DB-only backup cannot restore artwork. Do not commit local credentials, DB dumps, order exports, media, SMTP configuration or backups.

Review abandoned accounts and enquiries against an approved retention schedule. Approvals and financial evidence may require separate retention periods. There is no automatic deletion policy or legal compliance certification. Protect database backups because MFA secrets are stored in the protected database. Use encrypted storage, limited maintenance access and managed secret storage in production. Add rate limiting at the reverse proxy. The built-in local limiter is process-local, and cannot replace a shared limiter across workers.

## Deliberate operating limits

- Receipts and refunds record verified external transactions. No charge, payout or refund is initiated. The invoice PDF is a commercial document. There is no statutory e-invoice submission, automatic tax calculation or accounting reconciliation API.
- Carrier and tracking references are entered by dispatch. No live label purchase or courier callback is configured.
- Slots and sample decisions are recorded by the planner. The app does not optimise capacity, detect station overlaps or schedule shifts.
- Seller scope is enforced. Branch-specific or individual-rep access policies and organisation-wide buyer delegation require further configuration or development. A related project is a grouping key and grants no extra account access.
- Each product belongs to one seller. A gift kit has one unit of each listed component. Multiple warehouses, inter-branch transfers, multi-address delivery on one order, lot traceability, automatic supplier email, purchase invoice matching and automated credit notes are outside this version.
- The public and operational interfaces are English. Multilingual content, a bespoke ERP migration and digital signature integrations need separate implementation.
- Estimated margin uses the cost entered when quoting and excludes the tax component. Financial statements, realised profitability and historical inventory valuation belong in the accounting system.
- Test backups, production PostgreSQL concurrency, SMTP, hosting, proxy behaviour, performance on your expected data volume and each integration in staging before public launch.

## Local verification and CI

Use `python manage.py test` for repeatable integration checks. GitHub Actions provisions a disposable PostgreSQL service and runs both database configurations. The Docker deployment and live external services require environment-specific verification. The local browser walkthrough uses separate buyer and operator accounts. Seed and pilot records never need to be committed.
