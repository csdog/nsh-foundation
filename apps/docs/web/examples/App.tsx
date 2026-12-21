import { host, mount, signal, Text, View, type JSX } from "nsh";
import { Button } from "nsh-foundation/native";

// This isolated runner is opened only by the TSX tab's Run example button.
function App() {
  const example = signal<() => JSX.Element>(() => null);
  async function run() {
    example.set(() => <Text>Loading example…</Text>);
    try {
      const { loadExample } = await import("../../../../.nsh/examples.generated");
      const id = await host.call("exampleId");
      const Example = typeof id === "string" && await loadExample(id);
      if (Example) {
        example.set(() => <Example />);
        return;
      }
    } catch {
      // The module loader can cache a failed import for the life of this frame.
    }
    example.set(() => (
      <View class="items-center gap-2">
        <Text>Could not load this example</Text>
        <Button onPress={() => { void host.call("retryExample"); }}><Text>Try again</Text></Button>
      </View>
    ));
  }
  void run();
  return <View class="flex-1 items-center p-4">{example()()}</View>;
}

mount(App);
