"""Check HTTP negotiation and byte integrity against a matching release directory."""

import argparse
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def check(site, origin):
    opener = build_opener(NoRedirect)
    wasm, = site.glob("nsh.*.wasm")
    failures = []
    for accept, encoding, extension in [
        ("gzip, deflate, br, zstd", "br", ".br"),
        ("br", "br", ".br"),
        ("br;q=0, gzip", "gzip", ".gz"),
        ("identity", "identity", ""),
    ]:
        headers = {"Accept-Encoding": accept}
        request = Request(origin.rstrip("/") + "/" + wasm.name, headers=headers)
        with opener.open(request, timeout=45) as response:
            body = response.read()
            actual = response.headers.get("Content-Encoding", "identity").lower()
            vary = ",".join(response.headers.get_all("Vary", [])).lower()
            print(accept, "=>", actual, len(body), "bytes", "vary", vary)
            if (response.status != 200 or actual != encoding
                    or response.headers.get_content_type() != "application/wasm"
                    or "accept-encoding" not in {v.strip() for v in vary.split(",")}
                    or body != wasm.with_name(wasm.name + extension).read_bytes()):
                failures.append(accept)
    if failures:
        raise SystemExit(f"Expected precompressed files and correct response headers for {failures}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--site", type=Path, default=Path("dist/nsh-foundation"))
    args = parser.parse_args()
    check(args.site, args.origin)
