import { View, Text, signal } from "nsh";
import { Calendar } from "nsh-foundation/native";
export function Example() {
  const date = signal("");
  return (
    <View class="gap-2 items-center">
      <Calendar
        defaultValue="2026-01-12"
        onChange={({ value }) => date.set(value)}
      />
      <Text>{date() ? "Local date: " + date() : ""}</Text>
    </View>
  );
}
