import { View, Text, Scroll, signal } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const messages = signal([
    "Hello",
    "Are the notes ready?",
    "Yes, just sent them.",
  ]);
  const loaded = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <Button
        disabled={loaded()}
        onPress={() => {
          messages.set([
            "Saved conversation",
            "Can you send the agenda?",
            "Sent!",
          ]);
          loaded.set(true);
        }}
      >
        <Text>Open saved thread</Text>
      </Button>
      <Scroll class="h-44 w-full">
        {messages().map((message, i) => (
          <View
            class={
              i % 2 ? "p-3 bg-muted rounded-lg self-end" : "p-3 self-start"
            }
          >
            <Text>{message}</Text>
          </View>
        ))}
      </Scroll>
      <Button
        onPress={() =>
          messages.set([...messages(), "Update " + messages().length])
        }
      >
        <Text>Send message</Text>
      </Button>
    </View>
  );
}
