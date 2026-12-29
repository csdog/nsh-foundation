import { View, Text, Scroll, signal } from "nsh";
import { Button, Avatar } from "nsh-foundation/native";

export function Example() {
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
            <Avatar
              name="Sofia"
              src="asset:/@docs/avatar-shadcn.jpg"
              fallback="SF"
            />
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
