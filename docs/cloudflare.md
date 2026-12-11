# Cloudflare entry point

Cloudflare Workers Builds deploys the `clothing-website` Worker from this repository's `main` branch. The Worker forwards requests to the HTTPS Render service. Render runs Django from `render-free` and connects to Neon and Brevo. Application updates belong on the Render deployment branch. Worker routing updates belong on `main`.

- Public entry point: [Cloudflare pilot](https://clothing-website.limziwei2004.workers.dev/)
- Django origin: [Render pilot](https://cy-memoire-pilot.onrender.com/)

The sites share the same catalogue and accounts. Each hostname keeps its own browser session. Account emails use the Render URL. A cold start on Render can delay the first response at either address.

Run `node --test cloudflare/worker.test.mjs` for the forwarding checks. The connected Cloudflare build runs `npx wrangler deploy` and reads `wrangler.jsonc`.
