"""Package an existing NSH Web release for ChatGPT Sites without changing the Caddy build."""
from pathlib import Path
import json
import re
import shutil

root = Path(__file__).resolve().parents[1]
site = root / "dist/nsh-foundation"
manifest = root / ".openai/hosting.json"
if "static" in json.loads(manifest.read_text()):
    raise ValueError("Sites Worker builds require a non-static manifest")
if not (site / "index.html").is_file() or len(list(site.glob("nsh.*.wasm"))) != 1:
    raise ValueError(f"Missing or ambiguous web build at {site}")
if (site / "examples/index.html").exists():
    raise ValueError("Stale standalone TSX player. Rebuild with scripts/docs-web.sh --release.")
client = root / "dist/client"
server = root / "dist/server"
server.mkdir(exist_ok=True)
shutil.copyfile(root / "deploy/sites-worker.mjs", server / "index.js")
if client.exists():
    if not (client / "index.html").is_file() or not list(client.glob("nsh.*.wasm.br.bin")):
        raise ValueError(f"Refusing to replace unrecognized output at {client}")
    shutil.rmtree(client)
# Keep .wasm paths out of the asset router so the Worker always negotiates.
shutil.copytree(site, client)
modules = list(client.rglob("*.wasm"))
for path in modules:
    for suffix, encoding in [("", "identity"), (".br", "br"), (".gz", "gzip")]:
        path.with_name(path.name + suffix).rename(path.with_name(f"{path.name}.{encoding}.bin"))
print(f"Packaged {len(modules)} Wasm modules for Sites")

# Sites resolves existing files before invoking the Worker. Keep the original
# extensions under an internal prefix so ASSETS still supplies MIME and ETag.
fingerprint = re.compile(r"\.[a-f0-9]{10}\.(?:m?js|css|woff2?|ttf|otf)$")
for path in list(client.rglob("*")):
    if fingerprint.search(path.name) and path.is_file():
        target = client / "_versioned" / path.relative_to(client)
        target.parent.mkdir(parents=True, exist_ok=True)
        path.rename(target)
