import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Dialog, Input } from "nsh/base";

export function Example() {
  const open = signal(false);
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Button onPress={() => open.set(true)}>
        <Text>Open Dialog</Text>
      </Button>
      <Dialog open={open()} onOpenChange={({ open: next }) => open.set(next)}>
        <View class="p-5 gap-3 bg-card rounded-xl w-80">
          <Text class="text-xl font-semibold">Edit profile</Text>
          <Input
            class="border border-border rounded-md px-3 py-2"
            placeholder="Email address"
            keyboardType="email-address"
          />
          <Button onPress={() => open.set(false)}>
            <Text>Done</Text>
          </Button>
        </View>
      </Dialog>
    </View>
  );
}
