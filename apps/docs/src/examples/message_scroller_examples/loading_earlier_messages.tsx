import { View, Text, signal } from "nsh";
import { Button, MessageScroller } from "nsh-foundation/native";
export function Example() {
  const initial = Array.from({ length: 18 }, (_, i) => ({
    id: String(i),
    body: (i % 2 ? "Reply " : "Question ") + (i + 1),
    outgoing: i % 2 === 0,
    anchor: i % 2 === 0,
  }));
  const messages = signal(initial);
  return (
    <View class="w-full max-w-96 gap-3">
      <MessageScroller messages={messages()} preserveHistory opening="start" />
      <View class="gap-2">
        <Button
          onPress={() => {
            const n = messages().length;
            messages.set([
              ...Array.from({ length: 5 }, (_, i) => ({
                id: "history-" + (n + i),
                outgoing: false,
                body: "Earlier message " + (n + i),
                anchor: false,
              })),
              ...messages(),
            ]);
          }}
        >
          <Text>Load earlier messages</Text>
        </Button>
      </View>
    </View>
  );
}
