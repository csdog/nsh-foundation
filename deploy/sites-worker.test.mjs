import assert from "node:assert/strict";
import test from "node:test";
import worker, {chooseEncoding} from "./sites-worker.mjs";

test("negotiate supported encodings including disabled fallbacks", () => {
  for (const [header, expected] of [
    ["gzip, deflate, br, zstd", "br"],
    ["br;q=0, gzip", "gzip"],
    ["br;q=0.4, gzip;q=0.9", "gzip"],
    ["identity", "identity"],
    ["identity;q=1, br;q=0.3", "identity"],
    ["", "identity"],
    ["*;q=0", null],
  ]) assert.equal(chooseEncoding(header), expected);
});

test("serve the correct representation and pass through non-Wasm resources", async () => {
  let url;
  const env = {ASSETS: {fetch(req) {
    url = new URL(req.url);
    return new Response(req.method === "HEAD" ? null : "asset");
  }}};
  const request = (path, method = "GET") => new Request("https://example.org" + path, {
    method, headers: {"Accept-Encoding": "gzip, br"}
  });
  const req = request("/examples/nsh.abc.wasm");
  req.cf = {clientAcceptEncoding: "gzip"};
  const res = await worker.fetch(req, env);
  assert.equal(url.pathname, "/examples/nsh.abc.wasm.gzip.bin");
  assert.equal(res.headers.get("Content-Encoding"), "gzip");
  assert.equal(res.headers.get("Content-Type"), "application/wasm");
  assert.equal(res.headers.get("Vary"), "Accept-Encoding");
  const head = await worker.fetch(request("/app~shared.wasm", "HEAD"), env);
  assert.equal(url.pathname, "/app~shared.wasm.br.bin");
  assert.equal(head.body, null);
  await worker.fetch(request("/create?style=vega"), env);
  assert.equal(url.pathname + url.search, "/create?style=vega");
});

test("only successful fingerprinted assets receive a long browser lifetime", async () => {
  const immutable = "private, max-age=31536000, immutable";
  for (const [path, status, type, expected] of [
    ["/nsh.123456abcd.wasm", 200, "application/octet-stream", immutable],
    ["/examples/demo.123456abcd.js", 200, "text/javascript", immutable],
    ["/theme.123456abcd.css", 304, "text/css", immutable],
    ["/assets/font.123456abcd.woff2", 206, "font/woff2", immutable],
    ["/splash.js?v=123456abcd", 200, "text/javascript", "no-cache"],
    ["/create", 200, "text/html", "no-cache"],
    ["/missing.123456abcd.js", 200, "text/html; charset=utf-8", "no-cache"],
    ["/missing.123456abcd.wasm", 404, "text/html", null],
    ["/missing.123456abcd.js", 404, "text/html", null],
  ]) {
    const env = {ASSETS: {fetch: () => new Response(null, {status, headers: {"Content-Type": type}})}};
    const res = await worker.fetch(new Request("https://example.org" + path), env);
    assert.equal(res.status, status);
    assert.equal(res.headers.get("Cache-Control"), expected, path);
  }
});

test("revalidate unversioned Wasm against its negotiated asset", async () => {
  const etag = '"q11"';
  const env = {ASSETS: {fetch(req) {
    assert.equal(new URL(req.url).pathname, "/examples/demo.wasm.br.bin");
    assert.equal(req.headers.get("If-None-Match"), etag);
    return new Response(null, {status: 304, headers: {ETag: etag}});
  }}};
  const res = await worker.fetch(new Request("https://example.org/examples/demo.wasm", {
    headers: {"Accept-Encoding": "br", "If-None-Match": etag}
  }), env);
  assert.equal(res.status, 304);
  assert.equal(res.headers.get("Cache-Control"), "no-cache");
  assert.equal(res.headers.get("ETag"), etag);
  assert.equal(res.headers.get("Vary"), "Accept-Encoding");
});

test("route versioned static files via ASSETS and keep query and validator", async () => {
  const req = new Request("https://example.org/examples/demo.102030abcd.js?v=1", {
    headers: {"If-None-Match": '"js"'}
  });
  await worker.fetch(req, {ASSETS: {fetch(request) {
    assert.equal(request.url, "https://example.org/_versioned/examples/demo.102030abcd.js?v=1");
    assert.equal(request.headers.get("If-None-Match"), '"js"');
    return new Response(null, {status: 304});
  }}});
});
