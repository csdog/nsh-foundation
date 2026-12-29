import { View, Text, signal } from "nsh";
import { Radio, RadioGroup } from "nsh/base";

export function Example() {
  const choice = signal("Comfortable");
  return (
    <View class="gap-3 w-full max-w-96">
      <RadioGroup>
        <Radio
          class="group flex-row items-center gap-2 disabled:opacity-50"
          checked={choice() === "Default"}
          onChange={() => choice.set("Default")}
        >
          <View class="size-4 rounded-full border border-input items-center justify-center">
            <View class="size-2 rounded-full group-checked:bg-primary" />
          </View>
          <View class="py-2">
            <Text>Default</Text>
            <Text class="text-xs">Adjust row spacing</Text>
          </View>
        </Radio>
        <Radio
          class="group flex-row items-center gap-2 disabled:opacity-50"
          checked={choice() === "Comfortable"}
          onChange={() => choice.set("Comfortable")}
        >
          <View class="size-4 rounded-full border border-input items-center justify-center">
            <View class="size-2 rounded-full group-checked:bg-primary" />
          </View>
          <View class="py-2">
            <Text>Comfortable</Text>
            <Text class="text-xs">Adjust row spacing</Text>
          </View>
        </Radio>
        <Radio
          class="group flex-row items-center gap-2 disabled:opacity-50"
          checked={choice() === "Compact"}
          onChange={() => choice.set("Compact")}
        >
          <View class="size-4 rounded-full border border-input items-center justify-center">
            <View class="size-2 rounded-full group-checked:bg-primary" />
          </View>
          <View class="py-2">
            <Text>Compact</Text>
            <Text class="text-xs">Adjust row spacing</Text>
          </View>
        </Radio>
      </RadioGroup>
    </View>
  );
}
