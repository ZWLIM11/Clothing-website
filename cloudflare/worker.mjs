const djangoOrigin = "https://cy-memoire-pilot.onrender.com";
const safeMethods = new Set(["GET", "HEAD", "OPTIONS", "TRACE"]);
const forwardingHeaders = [
  "host",
  "forwarded",
  "x-forwarded-for",
  "x-forwarded-host",
  "x-forwarded-port",
  "x-forwarded-proto",
];

function parseUrl(value, base) {
  try {
    return new URL(value, base);
  } catch {
    return null;
  }
}

export default {
  async fetch(request) {
    const publicUrl = new URL(request.url);
    const upstreamUrl = new URL(djangoOrigin);
    upstreamUrl.pathname = publicUrl.pathname;
    upstreamUrl.search = publicUrl.search;

    const headers = new Headers(request.headers);
    const origin = headers.get("origin");
    const referer = parseUrl(headers.get("referer") || "");

    // Translate the browser's own origin so Django can keep enforcing its CSRF token.
    if (!safeMethods.has(request.method)) {
      const sender = origin ?? referer?.origin;
      if (sender !== publicUrl.origin) {
        return new Response("Submit the form from the pilot site.", {
          status: 403,
          headers: { "Cache-Control": "no-store" },
        });
      }
    }
    if (origin === publicUrl.origin) headers.set("origin", djangoOrigin);
    if (referer?.origin === publicUrl.origin) {
      headers.set("referer", djangoOrigin + referer.pathname + referer.search);
    }
    for (const header of forwardingHeaders) headers.delete(header);

    const upstream = new Request(upstreamUrl, request);
    const response = await fetch(upstream, {
      headers,
      redirect: "manual",
      cache: "no-store",
    });
    const responseHeaders = new Headers(response.headers);
    const location = responseHeaders.get("location");
    if (/^(?:https?:)?\/\//i.test(location ?? "")) {
      const redirectUrl = parseUrl(location, upstreamUrl);
      if (redirectUrl?.origin === djangoOrigin) {
        responseHeaders.set(
          "location",
          publicUrl.origin + redirectUrl.pathname + redirectUrl.search + redirectUrl.hash,
        );
      }
    }
    if (!publicUrl.pathname.startsWith("/static/") || responseHeaders.has("set-cookie")) {
      responseHeaders.set("cache-control", "private, no-store");
    }
    return new Response(response.body, {
      status: response.status,
      statusText: response.statusText,
      headers: responseHeaders,
    });
  },
};
