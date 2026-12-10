import { Text, View } from "nsh";
import { Textarea } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="w-full max-w-80 gap-2">
      <Text>Message</Text>
      <Text class="text-muted-foreground">Enter your message below.</Text>
      <Textarea
        accessibilityLabel="Message"
        accessibilityDescription="Enter your message below."
        placeholder="Type your message here."
      />
    </View>
  );
}
