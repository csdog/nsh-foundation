// The generated NSH bootstrap starts the entry once. Reuse its player and
// chunk map when the gallery moves this frame to a different example slot.
export function createHost(player) {
  const frame = window.frameElement;
  if (frame?.dataset.example) {
    const app = JSON.parse(document.getElementById("nsh-app").textContent);
    const url = path => new URL(path, document.baseURI).href;
    const options = {
      appId: app.id,
      capabilities: app.capabilities,
      chunks: Object.fromEntries(Object.entries(app.chunks).map(([key, path]) => [key, url(path)])),
      nativeExports: app.nativeExports,
      linked: app.linked,
    };
    let run = 0;
    window.addEventListener("example-stop", () => {
      ++run;
      player.reset();
    });
    window.addEventListener("example-run", async () => {
      const current = ++run;
      try {
        await player.runModule(url(app.code), options);
      } catch {
        // A new run cancels its predecessor. Only recover the active one.
        if (current === run) {
          delete frame.dataset.ready;
          location.reload();
        }
      }
    });
  }
  return {
    call(name) {
      if (name === "exampleId") {
        if (frame) frame.dataset.ready = "true";
        return frame?.dataset.example ?? new URL(location.href).searchParams.get("id");
      }
      throw new Error("Unknown example host request");
    },
  };
}
