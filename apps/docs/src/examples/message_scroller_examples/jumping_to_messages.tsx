import { View, Text, Scroll } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  let scroll: import("nsh").ScrollRef | undefined;
  const messages = Array.from({ length: 30 }, (_, i) => "Message " + (i + 1));
  return (
    <View class="gap-3 w-full max-w-96">
      <Scroll ref={(node) => (scroll = node)} class="h-44 w-full">
        {messages.map((message, i) => (
          <View
            class={
              i % 2 ? "p-3 bg-muted rounded-lg self-end" : "p-3 self-start"
            }
          >
            <Text>{message}</Text>
          </View>
        ))}
      </Scroll>
      <Button onPress={() => scroll?.scrollToEnd({ animated: true })}>
        <Text>Latest</Text>
      </Button>
    </View>
  );
}
