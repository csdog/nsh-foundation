import { View, Text, signal } from "nsh";
import { Checkbox } from "nsh/base";

export function Example() {
  const checked = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Checkbox
          class="flex-row items-center gap-2 disabled:opacity-50"
          indicatorClass="size-4 rounded border border-input items-center justify-center checked:bg-primary indeterminate:bg-primary"
          indicator={
            <View>
              <Text class="text-xs text-primary-foreground">
                {checked() ? "✓" : ""}
              </Text>
            </View>
          }
          accessibilityLabel="Accept terms and conditions"
          checked={checked()}
          onChange={({ checked: value }) => checked.set(value)}
        >
          <Text class="text-sm font-medium">Accept terms and conditions</Text>
        </Checkbox>
      </View>
      <Text class="text-sm text-muted-foreground">
        You can change this later.
      </Text>
    </View>
  );
}
