import { View, Text, signal } from "nsh";
import { Plot, Bar } from "nsh/base/plot";

export function Example() {
  const hover = signal<number | null>(null);
  const visits = [120, 230, 175, 320, 210, 280].map((count, index) => ({
    index,
    count,
  }));
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="font-semibold">Site visitors</Text>
      <Plot
        class="w-full h-56"
        data={visits}
        x="index"
        interactive
        onHoverChange={({ index }) => hover.set(index)}
        tooltipPlacement="top"
        tooltipContent={
          <View class="bg-popover rounded-md p-2">
            <Text class="text-foreground">
              {visits[hover() ?? 0]?.count} visits
            </Text>
          </View>
        }
      >
        <Bar value="count" class="bg-primary" />
      </Plot>
    </View>
  );
}
