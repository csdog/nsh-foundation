import { View, Text, signal } from "nsh";
import { Progress } from "nsh/base";

export function Example() {
  const progress = signal(42);
  return (
    <View class="gap-3 w-full max-w-96">
      <Text>Uploading {progress()}%</Text>
      <Progress
        trackClass="h-2 w-full rounded-full bg-muted"
        indicatorClass="h-full rounded-full bg-primary"
        value={progress()}
      />
    </View>
  );
}
