import { View, Text } from "nsh";
import { Button } from "nsh-foundation/native";
import { Popover } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 bg-muted self-start">
        <Popover
          trigger={
            <Button>
              <Text>More</Text>
            </Button>
          }
        >
          <View class="gap-3 rounded-xl border border-border p-4 bg-card">
            <Text class="font-medium">Can we meet on Tuesday?</Text>
          </View>
        </Popover>
      </View>
    </View>
  );
}
