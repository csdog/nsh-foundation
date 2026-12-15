import { mount, signal, Text, View, type JSX } from "nsh";
import { WebGallery } from "nsh-foundation/native";

import { article, loadFont } from "./.nsh/loaders.generated";

function App() {
  const content = signal<() => JSX.Element>(() => null);
  const example = signal<() => JSX.Element>(() => null);
  const exportOpen = signal(false);
  const updateExport = ({ open }: { open: boolean }) => exportOpen.set(open);
  let route = 0;
  let run = 0;
  const loadPage = async ({ kind, path }: { kind: string; path: string }) => {
    const current = ++route;
    exportOpen.set(false);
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
              exportOpen={exportOpen()}
              onExportChange={(event) => {
                if (current === route) updateExport(event);
              }}
            />
          ));
        }
      } else if (kind === "typeset") {
        const { Content } = await import("./apps/docs/web/typeset");
        if (current === route) content.set(() => <Content />);
      }
    } catch {
      if (current === route) content.set(() => <Text>Could not load page. Reload to retry.</Text>);
    }
  };
  const runTsx = async ({ id }: { id: string }) => {
    const current = ++run;
    example.set(() => null);
    if (!id) return;
    try {
      const { loadExample } = await import("./.nsh/examples.generated");
      if (current !== run) return;
      const Example = await loadExample(id);
      if (current === run && Example) example.set(() => <Example />);
    } catch {
      if (current === run) example.set(() => <Text>Could not load example. Try again.</Text>);
    }
  };
  return (
    <WebGallery
      onLoadPage={loadPage}
      exportOpen={exportOpen()}
      onExportChange={updateExport}
      content={<View style={{ flex: 1 }}>{content()()}</View>}
      onRunTsx={runTsx}
      example={<View>{example()()}</View>}
    />
  );
}

mount(App);
