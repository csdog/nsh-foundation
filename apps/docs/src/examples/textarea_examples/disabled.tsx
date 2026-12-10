import { Text, View } from "nsh";
import { Textarea } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="w-full max-w-80 gap-2">
      <Text class="opacity-50">Message</Text>
      <Textarea accessibilityLabel="Message" placeholder="Type your message here." disabled />
    </View>
  );
}
