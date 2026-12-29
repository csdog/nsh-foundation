import { Text, View, signal } from "nsh";
import {
  Button,
  MessageScroller,
  type TranscriptMessage,
} from "nsh-foundation/native";

export function Example() {
  const messages = signal<TranscriptMessage[]>([
    {
      id: "0",
      body: "Select an entrance, then send a message.",
      outgoing: false,
    },
  ]);
  const entrance = signal("rise");
  function send() {
    const id = String(messages().length);
    messages.set([
      ...messages(),
      { id, body: "Message " + id, outgoing: true, entrance: entrance() },
    ]);
  }
  return (
    <View class="gap-3 w-full max-w-96">
      <MessageScroller messages={messages()} />
      <View class="flex-row gap-1">
        {["fade", "rise", "spring"].map((mode) => (
          <Button
            variant={mode === entrance() ? "default" : "outline"}
            onPress={() => entrance.set(mode)}
          >
            <Text>{mode}</Text>
          </Button>
        ))}
      </View>
      <Button onPress={send}>
        <Text>Send Message</Text>
      </Button>
    </View>
  );
}
