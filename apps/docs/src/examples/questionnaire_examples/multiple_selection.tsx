import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Checkbox } from "nsh/base";

export function Example() {
  const step = signal(0);
  const answer = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      {step() === 0 ? (
        <View class="gap-3 w-full max-w-96">
          <Text class="font-semibold">How will you use this workspace?</Text>
          {["Work", "Personal"].map((option) => (
            <Checkbox
              class="flex-row items-center gap-2 disabled:opacity-50"
              indicatorClass="size-4 rounded border border-input items-center justify-center checked:bg-primary indeterminate:bg-primary"
              indicator={
                <View>
                  <Text class="text-xs text-primary-foreground">
                    {answer().includes(option) ? "✓" : ""}
                  </Text>
                </View>
              }
              checked={answer().includes(option)}
              onChange={({ checked }) =>
                answer.set(
                  checked ? answer() + option : answer().replace(option, ""),
                )
              }
            >
              <Text>{option}</Text>
            </Checkbox>
          ))}
          <Button disabled={answer().length < 1} onPress={() => step.set(1)}>
            <Text>Next</Text>
          </Button>
        </View>
      ) : (
        <View class="gap-3 w-full max-w-96">
          <Text>Answer: {answer()}</Text>
          <Button onPress={() => step.set(0)}>
            <Text>Back</Text>
          </Button>
        </View>
      )}
    </View>
  );
}
