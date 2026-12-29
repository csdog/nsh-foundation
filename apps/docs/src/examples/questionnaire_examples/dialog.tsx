import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Dialog, Radio } from "nsh/base";

export function Example() {
  const step = signal(0);
  const answer = signal("");
  const open = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <Button onPress={() => open.set(true)}>
        <Text>Start</Text>
      </Button>
      <Dialog open={open()} onCancel={() => open.set(false)}>
        <View class="gap-3 rounded-xl border border-border p-4 bg-card">
          {step() === 0 ? (
            <View class="gap-3 w-full max-w-96">
              <Text class="font-semibold">
                How will you use this workspace?
              </Text>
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
              <Button
                disabled={answer().length < 1}
                onPress={() => step.set(1)}
              >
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
      </Dialog>
    </View>
  );
}
