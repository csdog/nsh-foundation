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
  const opening = signal("end");
  return (
    <View class="w-full max-w-96 gap-3">
      <View class="flex-row">
        {["start", "anchor", "end"].map((name) => (
          <Button variant="outline" onPress={() => opening.set(name)}>
            <Text>{name}</Text>
          </Button>
        ))}
      </View>
      {opening() === "start" ? (
        <MessageScroller messages={messages()} opening="start" />
      ) : opening() === "anchor" ? (
        <MessageScroller messages={messages()} opening="anchor" />
      ) : (
        <MessageScroller messages={messages()} opening="end" />
      )}
      <View class="gap-2"></View>
    </View>
  );
}
