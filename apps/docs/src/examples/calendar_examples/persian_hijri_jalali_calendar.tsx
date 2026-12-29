import { View, Text, signal } from "nsh";
import { Calendar } from "nsh-foundation/native";
export function Example() {
  const date = signal("");
  return (
    <View class="gap-2 items-center">
      <Calendar
        persian
        defaultValue="2025-06-12"
        onChange={({ value }) => date.set(value)}
      />
      <Text>{date() ? "Local date: " + date() : ""}</Text>
    </View>
  );
}
