import { View, signal } from "nsh";
import { Progress } from "nsh/base";
import { Slider } from "nsh-foundation/native";

export function Example() {
  const progress = signal(42);
  return (
    <View class="gap-3 w-full max-w-96">
      <Progress
        trackClass="h-2 w-full rounded-full bg-muted"
        indicatorClass="h-full rounded-full bg-primary"
        value={progress()}
      />
      <Slider
        values={[progress()]}
        onChange={({ values }) => progress.set(values[0])}
      />
    </View>
  );
}
