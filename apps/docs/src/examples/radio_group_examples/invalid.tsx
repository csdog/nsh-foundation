import { View, Text, signal } from "nsh";
import { Radio, RadioGroup } from "nsh/base";

export function Example() {
  const choices = ["Email only", "SMS only", "Both Email & SMS"];
  const choice = signal(choices[0]);
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="font-medium">Notification Preferences</Text>
      <Text>Choose how you want to receive notifications.</Text>
      <RadioGroup
        accessibilityLabel="Notification Preferences"
        accessibilityState={{ invalid: true }}
      >
        {choices.map((label) => (
          <Radio
            class="group flex-row items-center gap-2 py-2"
            accessibilityLabel={label + ", invalid"}
            accessibilityState={{ invalid: true }}
            checked={choice() === label}
            onChange={() => choice.set(label)}
          >
            <View class="size-4 rounded-full border border-destructive items-center justify-center">
              <View class="size-2 rounded-full group-checked:bg-primary" />
            </View>
            <Text>{label}</Text>
          </Radio>
        ))}
      </RadioGroup>
    </View>
  );
}
