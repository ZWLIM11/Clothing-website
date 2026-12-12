# Deploy the pilot on free plans

This branch runs Django on a Render Free web service and keeps business records and uploaded files in a dedicated Neon Free PostgreSQL database. The public Cloudflare Worker in the main branch forwards to Render.

1. Create a dedicated [Neon Free PostgreSQL project](https://neon.com/pricing) for the pilot. Keep its direct PostgreSQL connection URL private and require SSL.
2. Open [Deploy to Render](https://render.com/deploy?repo=https%3A%2F%2Fgithub.com%2FZWLIM11%2FClothing-website%2Ftree%2Frender-free). Confirm that the Blueprint loads the render-free branch and shows a single Free web service.
3. Set DATABASE_URL to the Neon URL and BOOTSTRAP_ADMIN_EMAIL to a private operator address. Render generates the Django secret. Apply the Blueprint. The start command runs migrations and creates the sample catalogue and first operator.

## Account and email setup

Production email defaults to off. During the current pilot email pause, existing users can sign in with their password and staff authenticator. Registration and password reset require active email delivery. Order alerts are recorded in the database while dispatch is paused.

To enable delivery, configure an active transactional sender with a verified From address. Set EMAIL_HOST, EMAIL_PORT, FROM_EMAIL, EMAIL_HOST_USER and EMAIL_HOST_PASSWORD in Render, following the provider's settings. [Check the Render Free port restrictions](https://render.com/docs/free). Change the Blueprint's EMAIL_DELIVERY_ENABLED to 1 and sync it after the sender is ready. Update the Blueprint's SMTP host and port if you changed providers.

Once email is available, the first operator can set a password using /reset/, sign in at /staff/ and enrol an authenticator. Register a sample buyer in a separate browser profile and check its verification link. Review queued notices for relevance before retrying delivery. Run python manage.py notify_buyers with production settings to send pending notices.

## Pilot checks

Expect a delay on the first request when Render sleeps. Place a sample order, upload a proof, and confirm the file still opens after a restart. Orders and proofs persist in Neon. Finish a sample order before accepting customer data.
