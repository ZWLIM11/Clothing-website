import assert from "node:assert/strict";
import test from "node:test";
import worker from "./worker.mjs";

const pilot = "https://clothing-website.limziwei2004.workers.dev";
const origin = "https://cy-memoire-pilot.onrender.com";

test("forwards a storefront request to the fixed upstream and preserves its path and query", async (t) => {
  t.mock.method(globalThis, "fetch", async (request, options) => {
    assert.equal(request.url, origin + "/shop/mg/?page=2");
    assert.equal(options.redirect, "manual");
    assert.equal(options.cache, "no-store");
    return new Response("Memoire Gift");
  });
  const response = await worker.fetch(new Request(pilot + "/shop/mg/?page=2"));
  assert.equal(await response.text(), "Memoire Gift");
  assert.equal(response.headers.get("cache-control"), "private, no-store");
});

test("preserves CSRF and sessions when forwarding a same-origin login", async (t) => {
  t.mock.method(globalThis, "fetch", async (request, options) => {
    assert.equal(request.method, "POST");
    assert.equal(await request.text(), "csrfmiddlewaretoken=token");
    assert.equal(options.headers.get("origin"), origin);
    assert.equal(options.headers.get("referer"), origin + "/login/");
    assert.equal(options.headers.get("cookie"), "csrftoken=token");
    assert.equal(options.headers.get("x-forwarded-host"), null);
    return new Response(null, {
      status: 302,
      headers: [
        ["location", origin + "/staff/"],
        ["set-cookie", "sessionid=test; Secure; HttpOnly"],
        ["set-cookie", "csrftoken=new; Secure"],
      ],
    });
  });
  const response = await worker.fetch(new Request(pilot + "/login/", {
    method: "POST",
    headers: {
      origin: pilot,
      referer: pilot + "/login/",
      cookie: "csrftoken=token",
      "x-forwarded-host": "other.example",
    },
    body: "csrfmiddlewaretoken=token",
  }));
  assert.equal(response.headers.get("location"), pilot + "/staff/");
  assert.equal(response.headers.getSetCookie().length, 2);
});

test("does not send a cross-origin form submission to Django", async (t) => {
  const fetchMock = t.mock.method(globalThis, "fetch", () => {
    throw new Error("Cross-origin form reached the upstream");
  });
  const response = await worker.fetch(new Request(pilot + "/login/", {
    method: "POST",
    headers: { origin: "https://example.org", referer: pilot + "/login/" },
  }));
  assert.equal(response.status, 403);
  assert.equal(fetchMock.mock.callCount(), 0);
});
