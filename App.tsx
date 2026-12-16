import { mount, signal, View, type JSX } from "nsh";
import { WebGallery } from "nsh-foundation/native";

import { article, loadFont } from "./.nsh/loaders.generated";

function App() {
  const content = signal<() => JSX.Element>(() => null);
  const example = signal<() => JSX.Element>(() => null);
  // Forward Rust events between independently loaded Web modules.
  const request = signal({ id: 0 });
  const designer = signal<{ open: boolean } | null>(null);
  const pageFailed = signal(false);
  const exampleFailed = signal(false);
  let route = 0;
  let run = 0;
  const loadPage = async ({ kind, path }: { kind: string; path: string }) => {
    const current = ++route;
    pageFailed.set(false);
    exampleFailed.set(false);
    designer.set(null);
    ++run;
    example.set(() => null);
    content.set(() => null);
    if (!kind) return;
    try {
      if (kind === "article") {
        const { Content } = await article(path);
        if (current === route) {
          content.set(() => <Content example={<View>{example()()}</View>} />);
        }
      } else if (kind === "create") {
        const { Content } = await import("./apps/docs/web/designer");
        if (current === route) {
          content.set(() => (
            <Content
              onLoadFont={loadFont}
              exportRequest={request().id}
              onDesignerStatus={(event) => {
                if (current === route) designer.set(event);
              }}
            />
          ));
        }
      } else if (kind === "typeset") {
        const { Content } = await import("./apps/docs/web/typeset");
        if (current === route) content.set(() => <Content />);
      }
    } catch {
      if (current !== route) return;
      // In NSH 0.9 a failed import can leave an empty slot without a render
      // pass. Commit a real slot change alongside the Rust error state.
      pageFailed.set(true);
      content.set(() => <View />);
    }
  };
  const runTsx = async ({ id }: { id: string }) => {
    const current = ++run;
    exampleFailed.set(false);
    example.set(() => null);
    if (!id) return;
    try {
      const { loadExample } = await import("./.nsh/examples.generated");
      if (current !== run) return;
      const Example = await loadExample(id);
      if (current !== run) return;
      if (Example) {
        example.set(() => <Example />);
        return;
      }
    } catch {
      // Use the same recovery UI for missing and unavailable examples.
    }
    if (current !== run) return;
    exampleFailed.set(true);
    example.set(() => <View />);
  };
  return (
    <WebGallery
      onLoadPage={loadPage}
      pageFailed={pageFailed()}
      exampleFailed={exampleFailed()}
      designerReady={designer() !== null}
      exportOpen={designer()?.open ?? false}
      onRequestExport={(event) => request.set(event)}
      content={<View style={{ flex: 1 }}>{content()()}</View>}
      onRunTsx={runTsx}
      example={<View>{example()()}</View>}
    />
  );
}

mount(App);
