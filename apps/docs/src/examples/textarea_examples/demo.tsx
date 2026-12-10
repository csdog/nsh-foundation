import { View } from "nsh";
import { Textarea } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="w-full max-w-80">
      <Textarea accessibilityLabel="Message" placeholder="Type your message here." />
    </View>
  );
}
