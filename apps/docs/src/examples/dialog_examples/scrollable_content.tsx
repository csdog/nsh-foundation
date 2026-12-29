import { View, Text, Scroll, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Dialog } from "nsh/base";

export function Example() {
  const open = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <Button onPress={() => open.set(true)}>
        <Text>Open Dialog</Text>
      </Button>
      <Dialog open={open()} onOpenChange={({ open: next }) => open.set(next)}>
        <View class="p-5 gap-3 bg-card rounded-xl w-80">
          <Scroll class="h-60">
            {Array.from({ length: 25 }, (_, i) => (
              <Text class="p-3">Section {i + 1}</Text>
            ))}
            <Button onPress={() => open.set(false)}>
              <Text>Done</Text>
            </Button>
          </Scroll>
        </View>
      </Dialog>
    </View>
  );
}
