import { View, Text, signal } from "nsh";
import { Calendar, Input } from "nsh/base";

export function Example() {
  const date = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Calendar onChange={({ value }) => date.set(String(value ?? ""))} />
      <Input placeholder="09:30" defaultValue="09:30" />
      <Text>{date()}</Text>
    </View>
  );
}
