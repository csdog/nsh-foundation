import { View, Text } from "nsh";
import { Button } from "nsh-foundation/native";
import { Popover } from "nsh/base";

export function Example() {
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Popover
        placement="bottom"
        trigger={
          <Button variant="outline">
            <Text>Open popover</Text>
          </Button>
        }
      >
        <View class="gap-3 rounded-xl border border-border p-4 bg-card">
          <Text class="font-semibold">Dimensions</Text>
          <Text>Set the dimensions for the layer.</Text>
        </View>
      </Popover>
    </View>
  );
}
