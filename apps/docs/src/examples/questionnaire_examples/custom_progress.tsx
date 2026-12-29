import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Progress, Radio } from "nsh/base";

export function Example() {
  const step = signal(0);
  const answer = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Progress
        trackClass="h-2 w-full rounded-full bg-muted"
        indicatorClass="h-full rounded-full bg-primary"
        value={(step() + 1) * 50}
      />
      {step() === 0 ? (
        <View class="gap-3 w-full max-w-96">
          <Text class="font-semibold">How will you use this workspace?</Text>
          {["Work", "Personal"].map((option) => (
            <Radio
              class="group flex-row items-center gap-2 disabled:opacity-50"
              checked={answer() === option}
              onChange={() => answer.set(option)}
            >
              <View class="size-4 rounded-full border border-input items-center justify-center">
                <View class="size-2 rounded-full group-checked:bg-primary" />
              </View>
              <Text>{option}</Text>
            </Radio>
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
