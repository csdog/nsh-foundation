import { host, mount, signal, Text, View, type JSX } from "nsh";
import { WebGallery } from "nsh-foundation/native";

function App() {
  const example = signal<() => JSX.Element>(() => null);
  let run = 0;
  async function runTsx({ id }: { id: string }) {
    const current = ++run;
    if (!id) {
      example.set(() => null);
      return;
    }
    example.set(() => <Text>Loading example…</Text>);
    try {
      const { loadExample } = await import("../../../.nsh/examples.generated");
      if (current !== run) return;
      const Example = await loadExample(id);
      if (current !== run) return;
      if (Example) {
        example.set(() => <Example />);
        return;
      }
    } catch (error) {
      console.error("Example load failed", id, error);
    }
    if (current !== run) return;
    example.set(() => (
      <View class="items-center gap-2">
        <Text>Could not load this example</Text>
        <View role="button" accessibilityLabel="Try again" onPress={() => void runTsx({ id })}>
          <Text>Try again</Text>
        </View>
        <View role="button" accessibilityLabel="Reload page" onPress={() => host.post("reloadPage")}>
          <Text>Reload page</Text>
        </View>
      </View>
    ));
  }
  return <WebGallery onRunTsx={runTsx} example={<View class="w-full p-4 items-center">{example()()}</View>} />;
}

mount(App);
