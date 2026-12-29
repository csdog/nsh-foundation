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
  const assistant = signal(false);
  return (
    <View class="w-full max-w-96 gap-3">
      <MessageScroller messages={messages()} disableFollow />
      <View class="gap-2">
        <Button
          variant={assistant() ? "outline" : "default"}
          onPress={() => assistant.set(false)}
        >
          <Text>Anchor user messages</Text>
        </Button>
        <Button
          variant={assistant() ? "default" : "outline"}
          onPress={() => assistant.set(true)}
        >
          <Text>Anchor assistant messages</Text>
        </Button>
        <Button
          onPress={() => {
            const id = String(messages().length);
            messages.set([
              ...messages(),
              {
                id,
                body: "User question " + id,
                outgoing: true,
                anchor: !assistant(),
              },
              {
                id: id + "-reply",
                body: "Assistant reply " + id,
                outgoing: false,
                anchor: assistant(),
              },
            ]);
          }}
        >
          <Text>Send Message</Text>
        </Button>
        <Button onPress={() => messages.set(initial)}>
          <Text>Reset</Text>
        </Button>
      </View>
    </View>
  );
}
