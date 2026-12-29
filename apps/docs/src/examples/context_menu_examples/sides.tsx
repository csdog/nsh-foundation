import { View, Text, signal } from "nsh";
import { PositionedContextMenu } from "nsh-foundation/native";

export function Example() {
  const status = signal("");
  const actions = ["Back", "Forward", "Reload"];
  const tile = (side: string) => (
    <View class="flex-1">
      <PositionedContextMenu
        side={side}
        actions={actions}
        disabledIndices={[1]}
        onSelect={({ index }) => status.set(actions[index])}
      >
        <View class="border border-dashed border-border rounded-lg p-4 items-center">
          <Text>Open ({side})</Text>
        </View>
      </PositionedContextMenu>
    </View>
  );
  return (
    <View class="gap-4 w-full max-w-96">
      <View class="flex-row gap-4">
        {tile("top")}
        {tile("right")}
      </View>
      <View class="flex-row gap-4">
        {tile("left")}
        {tile("bottom")}
      </View>
      <Text>{status()}</Text>
    </View>
  );
}
