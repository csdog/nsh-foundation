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
