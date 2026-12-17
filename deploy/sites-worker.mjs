// Cloudflare can normalize Accept-Encoding before dispatch. The outer
// gateway must remain free to transcode for the original browser.
export function chooseEncoding(header) {
  const prefs = new Map();
  for (const item of header.toLowerCase().split(",")) {
    const [name, value = "1"] = item.trim().split(/\s*;\s*q\s*=\s*/);
    const weight = Number(value);
    prefs.set(name, weight >= 0 && weight <= 1 ? weight : 0);
  }
  const weight = name => prefs.get(name) ?? prefs.get("*") ?? 0;
  const best = weight("br") >= weight("gzip") ? "br" : "gzip";
  const identity = prefs.get("identity") ?? (prefs.get("*") === 0 ? 0 : null);
  if (weight(best) > 0 && weight(best) >= (identity ?? 0)) return best;
  return identity === 0 ? null : "identity";
}

// Only fingerprinted URLs can outlive a deploy. Keep the cache local to
// the browser because the gallery can be restricted to signed-in viewers.
function fingerprinted(path) {
  return /\.[a-f0-9]{10}\.(?:wasm|m?js|css|woff2?|ttf|otf)$/.test(path);
}

function cachePolicy(path) {
  return fingerprinted(path)
    ? "private, max-age=31536000, immutable"
    : "no-cache";
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!/^\/(examples\/)?[\w.~-]+\.wasm$/.test(url.pathname)) {
      const path = url.pathname;
      if (fingerprinted(path)) url.pathname = "/_versioned" + path.replaceAll("@", "%40");
      const asset = await env.ASSETS.fetch(new Request(url, request));
      if (!["GET", "HEAD"].includes(request.method) || ![200, 206, 304].includes(asset.status)) return asset;
      const response = new Response(asset.body, asset);
      const html = asset.headers.get("Content-Type")?.startsWith("text/html");
      response.headers.set("Cache-Control", html ? "no-cache" : cachePolicy(path));
      return response;
    }
    if (!["HEAD","GET"].includes(request.method)) {
      return new Response(null, {status: 405, headers: {Allow: "GET, HEAD"}});
    }
    const encoding = chooseEncoding(request.cf?.clientAcceptEncoding ??
      request.headers.get("Accept-Encoding") ?? "");
    const headers = new Headers({"Vary": "Accept-Encoding", "Content-Type": "application/wasm"});
    if (!encoding) return new Response(null, {status: 406, headers});
    const policy = cachePolicy(url.pathname);
    url.pathname += "." + encoding + ".bin";
    const conditional = new Headers();
    const validator = request.headers.get("If-None-Match");
    if (validator) conditional.set("If-None-Match", validator);
    const asset = await env.ASSETS.fetch(new Request(url, {
      method: request.method, redirect: "manual", headers: conditional
    }));
    if (asset.status !== 200 && asset.status !== 304) return new Response(null, {status: asset.status === 404 ? 404 : 502});
    headers.set("Cache-Control", policy);
    const etag = asset.headers.get("ETag");
    if (etag) headers.set("ETag", etag);
    if (asset.status === 304) return new Response(null, {status: 304, headers});
    if (encoding !== "identity") headers.set("Content-Encoding", encoding);
    return new Response(asset.body, {headers, encodeBody: "manual"});
  }
};
