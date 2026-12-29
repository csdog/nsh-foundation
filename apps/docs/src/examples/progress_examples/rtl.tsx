import { View, signal } from "nsh";
import { Progress } from "nsh/base";

export function Example() {
  const progress = signal(42);
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Progress
        trackClass="h-2 w-full rounded-full bg-muted"
        indicatorClass="h-full rounded-full bg-primary"
        value={progress()}
      />
    </View>
  );
}
