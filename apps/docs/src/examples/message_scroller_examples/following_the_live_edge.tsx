import { View, Text, List, signal } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const messages = signal([
    "Hello",
    "Are the notes ready?",
    "Yes, just sent them.",
  ]);
  return (
    <View class="gap-3 w-full max-w-96">
      <List
        each={messages()}
        keyExtractor={(item) => item}
        maintainVisibleContentPosition={{
          autoscrollToBottomThreshold: 60,
          animated: true,
        }}
        class="h-44 w-full"
      >
        {(message, i) => (
          <View
            class={
              i() % 2 ? "p-3 bg-muted rounded-lg self-end" : "p-3 self-start"
            }
          >
            <Text>{message()}</Text>
          </View>
        )}
      </List>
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
