import { View, Text, Scroll, signal } from "nsh";
import { Collapsible } from "nsh/base";
import { Button } from "nsh-foundation/native";

export function Example() {
  const show = signal(false);
  const messages = signal([
    "Hello",
    "Are the notes ready?",
    "Yes, just sent them.",
  ]);
  return (
    <View class="gap-3 w-full max-w-96">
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
        <Collapsible open={show()}>
          <Text>New message</Text>
        </Collapsible>
      </Scroll>
      <Button onPress={() => show.set(!show())}>
        <Text>Send message</Text>
      </Button>
    </View>
  );
}
