import { View } from "nsh";
import { Plot, Grid, Bar } from "nsh/base/plot";

export function Example() {
  const visits = [120, 230, 175, 320, 210, 280].map((count, index) => ({
    index,
    count,
  }));
  return (
    <View class="gap-3 w-full max-w-96">
      <Plot class="w-full h-56" data={visits} x="index">
        <Grid />
        <Bar value="count" class="bg-primary" />
      </Plot>
    </View>
  );
}
