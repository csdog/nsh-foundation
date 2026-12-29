import { View, Text } from "nsh";
import { Plot, Bar } from "nsh/base/plot";

export function Example() {
  const visits = [120, 230, 175, 320, 210, 280].map((count, index) => ({
    index,
    count,
  }));
  return (
    <View class="gap-3 w-full max-w-96">
      <Plot class="w-full h-56" data={visits} x="index">
        <Bar value="count" class="bg-primary" />
      </Plot>
      <View class="flex-row items-center gap-2">
        <View class="size-3 bg-primary rounded"></View>
        <Text>Visits</Text>
      </View>
    </View>
  );
}
