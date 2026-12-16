// Browsers may cache a rejected import until the document is replaced.
// Only the explicit Reload page action requests this fallback.
export function createHost() {
  return {
    call() {
      throw new Error("No request handlers");
    },
    post(name) {
      if (name === "reloadPage") window.location.reload();
    },
  };
}
