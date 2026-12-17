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

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!/^\/(examples\/)?[\w.~-]+\.wasm$/.test(url.pathname)) {
      return env.ASSETS.fetch(request);
    }
    if (!["HEAD","GET"].includes(request.method)) {
      return new Response(null, {status: 405, headers: {Allow: "GET, HEAD"}});
    }
    const encoding = chooseEncoding(request.cf?.clientAcceptEncoding ??
      request.headers.get("Accept-Encoding") ?? "");
    const headers = new Headers({"Vary": "Accept-Encoding", "Content-Type": "application/wasm"});
    if (!encoding) return new Response(null, {status: 406, headers});
    url.pathname += "." + encoding + ".bin";
    const asset = await env.ASSETS.fetch(new Request(url, {method: request.method, redirect: "manual"}));
    if (asset.status !== 200) return new Response(null, {status: asset.status === 404 ? 404 : 502});
    if (encoding !== "identity") headers.set("Content-Encoding", encoding);
    return new Response(asset.body, {headers, encodeBody: "manual"});
  }
};
