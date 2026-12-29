import { View, Text } from "nsh";
import { Button } from "nsh-foundation/native";
import { Input, Popover } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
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
          <Input
            class="border border-border rounded-md px-3 py-2"
            placeholder="Email address"
            keyboardType="email-address"
          />
        </View>
      </Popover>
    </View>
  );
}
