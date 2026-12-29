import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Input } from "nsh/base";

export function Example() {
  const step = signal(0);
  const answer = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      {step() === 0 ? (
        <View class="gap-3 w-full max-w-96">
          <Text class="font-semibold">How will you use this workspace?</Text>
          <Input
            placeholder="Your answer"
            value={answer()}
            onChange={({ value }) => answer.set(value)}
          />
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
