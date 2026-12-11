import { Text, View, signal } from "nsh";
import { Button, Textarea } from "nsh-foundation/native";

export function Example() {
  const draft = signal("");
  const status = signal("");

  function send() {
    if (draft().trim() === "") {
      status.set("Enter a message first.");
      return;
    }
    draft.set("");
    status.set("Message sent in this preview.");
  }

  return (
    <View class="w-full max-w-80 gap-2">
      <Textarea
        accessibilityLabel="Message"
        placeholder="Type your message here."
        value={draft()}
        onChange={({ value }) => {
          draft.set(value);
          status.set("");
        }}
      />
      <Button onPress={send}><Text>Send message</Text></Button>
      {status() && <Text class="text-muted-foreground">{status()}</Text>}
    </View>
  );
}
