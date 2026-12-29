import { View, Text, signal } from "nsh";
import { Button, MessageScroller } from "nsh-foundation/native";
import { Input } from "nsh/base";
export function Example() {
  const initial = Array.from({ length: 18 }, (_, i) => ({
    id: String(i),
    body: (i % 2 ? "Reply " : "Question ") + (i + 1),
    outgoing: i % 2 === 0,
    anchor: i % 2 === 0,
  }));
  const messages = signal(initial);
  const peek = signal(32);
  const draft = signal("");
  return (
    <View class="w-full max-w-96 gap-3">
      <View class="flex-row">
        {[0, 32, 80].map((n) => (
          <Button variant="outline" onPress={() => peek.set(n)}>
            <Text>Peek {n}</Text>
          </Button>
        ))}
      </View>
      <MessageScroller messages={messages()} peek={peek()} disableFollow />
      <View class="gap-2">
        <Input
          class="border border-border p-2 rounded-md"
          placeholder="Write a message"
          value={draft()}
          onChange={({ value }) => draft.set(value)}
        />
        <Button
          disabled={!draft().trim()}
          onPress={() => {
            const id = String(messages().length);
            messages.set([
              ...messages(),
              { id, outgoing: true, anchor: true, body: draft() },
              {
                id: id + "-reply",
                outgoing: false,
                anchor: false,
                body: "Thanks for the update.",
              },
            ]);
            draft.set("");
          }}
        >
          <Text>Send</Text>
        </Button>
      </View>
    </View>
  );
}
