import { View, Text, signal } from "nsh";
import { Input } from "nsh/base";
import { Calendar } from "nsh-foundation/native";

export function Example() {
  const now = new Date();
  const day = signal(
    now.getFullYear() +
      "-" +
      String(now.getMonth() + 1).padStart(2, "0") +
      "-12",
  );
  const start = signal("10:30:00");
  const end = signal("12:30:00");
  function summary() {
    const valid = /^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$/;
    if (!valid.test(start()) || !valid.test(end()))
      return "Enter times as HH:MM or HH:MM:SS.";
    const normalize = (s: string) => (s.length === 5 ? s + ":00" : s);
    const a = normalize(start()),
      b = normalize(end());
    return b < a
      ? "End Time must be after Start Time."
      : day() + " · " + a + "–" + b;
  }
  return (
    <View class="gap-3 items-center">
      <Calendar defaultValue={day()} onChange={({ value }) => day.set(value)} />
      <View class="flex-row gap-2 flex-wrap">
        <View>
          <Text>Start Time</Text>
          <Input
            class="border border-input p-2 rounded-md w-32"
            accessibilityLabel="Start Time"
            value={start()}
            onChange={({ value }) => start.set(value)}
          />
        </View>
        <View>
          <Text>End Time</Text>
          <Input
            class="border border-input p-2 rounded-md w-32"
            accessibilityLabel="End Time"
            value={end()}
            onChange={({ value }) => end.set(value)}
          />
        </View>
      </View>
      <Text class="text-xs">{summary()}</Text>
    </View>
  );
}
