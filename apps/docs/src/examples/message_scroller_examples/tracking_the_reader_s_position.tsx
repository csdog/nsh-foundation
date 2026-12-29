import { View, Text, Scroll, signal } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const messages = signal([
    "Hello",
    "Are the notes ready?",
    "Yes, just sent them.",
  ]);
  const position = signal(0);
  return (
    <View class="gap-3 w-full max-w-96">
      <Scroll
        class="h-44 w-full"
        onScroll={({ offset }) => position.set(offset.y)}
      >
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
      <Text>
        {position() > 0 ? "Reading the conversation" : "At the beginning"}
      </Text>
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
