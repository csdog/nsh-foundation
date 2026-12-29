import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Calendar } from "nsh/base";

export function Example() {
  const date = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Button onPress={() => date.set(new Date().toISOString().slice(0, 10))}>
        <Text>Today</Text>
      </Button>
      <Calendar
        value={date() || null}
        onChange={({ value }) => date.set(String(value ?? ""))}
      />
      <Text>{date()}</Text>
    </View>
  );
}
