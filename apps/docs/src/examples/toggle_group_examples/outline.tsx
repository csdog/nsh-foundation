import { View, Text, signal } from "nsh";
import { Toggle, ToggleGroup } from "nsh/base";

export function Example() {
  const selected = signal("All");
  return (
    <View class="gap-3 w-full max-w-96">
      <ToggleGroup class="flex-row" accessibilityLabel="Call filter">
        {["All", "Missed"].map((label) => (
          <Toggle
            pressed={selected() === label}
            onChange={({ pressed }) => selected.set(pressed ? label : "")}
            class="rounded-md border border-border p-2"
          >
            <Text>
              {selected() === label ? "✓ " : ""}
              {label}
            </Text>
          </Toggle>
        ))}
      </ToggleGroup>
    </View>
  );
}
