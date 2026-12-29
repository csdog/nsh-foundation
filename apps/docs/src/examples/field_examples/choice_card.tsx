import { View, Text, signal } from "nsh";
import { Checkbox } from "nsh/base";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="text-sm font-medium">Choice Card</Text>
      <View class="gap-3 rounded-xl border border-border p-4 bg-card">
        <Checkbox
          class="flex-row items-center gap-2 disabled:opacity-50"
          indicatorClass="size-4 rounded border border-input items-center justify-center checked:bg-primary indeterminate:bg-primary"
          indicator={
            <View>
              <Text class="text-xs text-primary-foreground">
                {value() === "yes" ? "✓" : ""}
              </Text>
            </View>
          }
          checked={value() === "yes"}
          onChange={({ checked }) => value.set(checked ? "yes" : "")}
        >
          <Text>Pro plan</Text>
        </Checkbox>
      </View>
    </View>
  );
}
