import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Calendar } from "nsh/base";

export function Example() {
  const date = signal("");
  function selectToday() {
    const today = new Date();
    const month = String(today.getMonth() + 1).padStart(2, "0");
    const day = String(today.getDate()).padStart(2, "0");
    date.set(`${today.getFullYear()}-${month}-${day}`);
  }
  return (
    <View class="gap-3 w-full max-w-96">
      <Button onPress={selectToday}>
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
