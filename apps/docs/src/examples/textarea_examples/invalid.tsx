import { Text, View, signal } from "nsh";
import { Textarea } from "nsh-foundation/native";

export function Example() {
  const value = signal("");
  const invalid = () => value().trim() === "";
  const error = "Please enter a valid message.";

  return (
    <View class="w-full max-w-80 gap-2">
      <Text>Message</Text>
      <Textarea
        accessibilityLabel="Message"
        accessibilityDescription={invalid() ? error : ""}
        placeholder="Type your message here."
        value={value()}
        invalid={invalid()}
        onChange={({ value: next }) => value.set(next)}
      />
      {invalid() && <Text class="text-destructive">{error}</Text>}
    </View>
  );
}
