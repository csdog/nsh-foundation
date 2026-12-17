// Weight ranges of the packaged WOFF2 files that differ from 100–900.
const weights = {
  "dm-sans": "100 1000",
  "eb-garamond": "400 800",
  "figtree": "300 900",
  "ibm-plex-sans": "100 700",
  "instrument-sans": "400 700",
  "instrument-serif": "400",
  "jetbrains-mono": "100 800",
  "latinmodern-math": "400",
  "lora": "400 700",
  "manrope": "200 800",
  "merriweather": "300 900",
  "nunito-sans": "200 1000",
  "oxanium": "200 800",
  "playfair-display": "400 900",
  "source-sans-3": "200 900",
  "space-grotesk": "300 700",
};

async function loadFont(id, family) {
  const response = await fetch("/preview-fonts/" + id + ".woff2");
  if (!response.ok) throw new Error("Could not load font " + id);
  const face = new FontFace(family, await response.arrayBuffer(), {
    weight: weights[id] ?? "100 900",
  });
  await face.load();
  document.fonts.add(face);
}

// Keep the iframe inline so scrolling, clipping and overlays remain native.
// moveBefore preserves its browsing context. Ordinary append would reload it.
function examplePlayer() {
  let idle;
  const frames = new Map();
  const appearance = new MutationObserver(() => {
    for (const frame of frames.values()) {
      frame.contentWindow?.dispatchEvent(new Event("example-theme"));
    }
  });

  function release(id) {
    const frame = frames.get(id);
    frames.delete(id);
    if (!frames.size) appearance.disconnect();
    if (!frame?.isConnected) return;
    if (!frame.dataset.ready || !document.body.moveBefore || !frame.contentWindow) {
      frame.remove();
      return;
    }
    idle?.remove();
    frame.hidden = true;
    frame.contentWindow.dispatchEvent(new Event("example-stop"));
    document.body.moveBefore(frame, null);
    idle = frame;
  }

  function run(id) {
    if (typeof id !== "string" || !/^[A-Za-z0-9_]+$/.test(id)) return;
    const slot = document.querySelector(`[data-testid="tsx-example-${id}"]`);
    if (!slot || slot.querySelector("iframe")) return;
    const frame = idle ?? document.createElement("iframe");
    const root = slot.closest(".nsh-root");
    if (root && !frames.size) appearance.observe(root, { attributes: true, attributeFilter: ["class"] });
    frames.set(id, frame);
    frame.title = "Native Shell example " + id;
    frame.dataset.example = id;
    if (idle) {
      idle = undefined;
      slot.moveBefore(frame, null);
      frame.hidden = false;
      frame.contentWindow.dispatchEvent(new Event("example-run"));
    } else {
      frame.src = "/examples/index.html?id=" + id;
      frame.style.cssText = "width:100%;height:100%;border:none";
      slot.append(frame);
    }
  }
  return { run, release };
}

export function createHost() {
  const fonts = new Map();
  const examples = examplePlayer();
  return {
    call() {
      throw new Error("No request handlers");
    },
    post(name, data) {
      if (name === "runExample") return requestAnimationFrame(() => examples.run(data));
      if (name === "releaseExample") return examples.release(data);
      if (name === "reloadPage") window.location.reload();
      if (name !== "previewFont" || !/^\d+:[a-z0-9-]+$/.test(data)) return;
      const [index, id] = data.split(":");
      if (fonts.has(id)) return;
      const family = id === "latinmodern-math" ? "Latin Modern Math" : "Foundation Preview " + index.padStart(2, "0");
      fonts.set(id, loadFont(id, family).catch(() => fonts.delete(id)));
    },
  };
}
