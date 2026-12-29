import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Popover } from "nsh/base";

export function Example() {
  const selected = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-1">
        <Button onPress={() => selected.set("Save")}>
          <Text>Save</Text>
        </Button>
        <Popover
          trigger={
            <Button>
              <Text>Details</Text>
            </Button>
          }
        >
          <View class="gap-3 rounded-xl border border-border p-4 bg-card">
            <Button onPress={() => selected.set("Confirm")}>
              <Text>Confirm</Text>
            </Button>
          </View>
        </Popover>
      </View>
      <Text>{selected()}</Text>
    </View>
  );
}
