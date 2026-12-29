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
  const draft = signal("");
  return (
    <View class="w-full max-w-96 gap-3">
      <MessageScroller messages={messages()} />
      <View class="gap-2">
        <Button
          variant="outline"
          onPress={() =>
            messages.set([
              ...messages(),
              {
                id: String(messages().length),
                outgoing: false,
                anchor: false,
                body: "Marcus: Checking the results now.",
              },
            ])
          }
        >
          <Text>Add teammate reply</Text>
        </Button>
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
