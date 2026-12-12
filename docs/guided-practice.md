# Practising a project

Sign in to a seller's staff desk and choose **Practise an order**. The authenticated page is read-only on the server. The simulation runs in the current tab. Switching a practice role has no effect on account permissions.

## CY Uniform

1. Open /staff/cy/training/. The Lembah Mutiara Hotel order has 72 front-desk shirts at RM52 each. Issue the RM3,744 quotation.
2. In Buyer, check the RM1,872 deposit and accept the quotation.
3. Send the artwork from Artwork. Try requesting a larger mark, then issue and approve v2.
4. Match the deposit receipt. Purchasing needs 12 shirts in addition to the 60 units on hand. Receive them, reserve 72 and choose a shift.
5. Record 72 units. In QC, choose **Return 2 for uneven branding**. Repair two and pass them on reinspection. A clean pass skips these two extra steps.
6. Dispatch 72, check the signed receipt and settle the remaining balance. Select **Restart** to repeat.

## Memoire Gift

Open /staff/mg/training/ to practise Studio Ranting's 35 welcome kits. The sample quotation is RM2,730 at RM78 each. Five more kits are needed. The same checks apply through delivery.

## Live tools

Only Guided practice simulates staff changes. Other staff screens update the pilot records.

- Open the department assistant for a rule-based explanation of risks, priorities and handoffs. Capacity assumes one shared line. Clear search, stage and source filters for a seller-wide estimate. Dispatch groups by postcode and does not book a courier.
- In Planning, drop an eligible project onto a date or tap Schedule. Check the workstation, delivery date and sample decision before saving. Release remains a separate action.
- Time & leave stores the signed-in user's shift and leave dates. Managers see their team's entries. A different manager must approve or decline a request. The timer keeps running when the page is closed.
- Finance and Management can record expenses and exchange UTF-8 CSVs with Excel. Expense tracking is separate from quoted cost and invoices. An import accepts up to 100 entries. A duplicate reference rejects the batch.
- Catalogue staff can preview and publish English storefront text and a preset accent, and review listing quality. Search checks are local. Search Console and Analytics remain optional.
- Compare designs keeps up to three labelled snapshots per seller in this tab. Images can include a logo. Remove them before sharing a device. Attach the original file separately for a quote. The illustrative garment widths are hidden when a product has its own size guide.

## Access and recovery

Signed-in users can change a known password at /account/change-password/ without email. Forgotten passwords need an authorised administrator while delivery is disabled. Verify the user's identity independently. An administrator connected to the correct database can use Django's interactive command `python manage.py changepassword USERNAME` on a trusted host. Keep credentials out of command arguments and support messages. Authenticator enrolment remains separate.

## Backup and restore rehearsal

Use a trusted PostgreSQL client, a private password file and named service profiles. Store archives on encrypted storage outside the project. They can contain customer records, account secrets and private artwork.

1. Run `pg_dump --format=custom --no-owner --no-privileges --file=pilot.dump "service=pilot"` in the backup directory. If database file storage is disabled, copy the private media directory as well. Record the deployed Git revision separately.
2. Check the archive with `pg_restore --list pilot.dump`. Restrict access to authorised operators.
3. Create a separate, empty test database. Confirm the test profile, disable outbound email and push in the isolated app, and restrict network access. Run `pg_restore --exit-on-error --no-owner --no-privileges --dbname="service=restore_test" pilot.dump` against that empty target only.
4. Using the recorded app revision and isolated settings, run `python manage.py migrate --check` and compare record counts. Verify a sample invoice and private image through an authorised account. Record the test result and retire the test copy according to your retention policy.

These are instructions for the operator. The app does not schedule backups or send archives.
