import { View, Text, signal } from "nsh";
import { Trace, TraceLine, Button } from "nsh-foundation/native";
import { Dialog } from "nsh/base";

export function Example() {
  const open = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 ">
        <Button onPress={() => open.set(true)}>
          <Text>Read trace</Text>
        </Button>
        <Dialog open={open()} onCancel={() => open.set(false)}>
          <View class="gap-3 rounded-xl border border-border p-4 bg-card">
            <Trace>
              <TraceLine title="Read project files" />
              <TraceLine
                title="Ran pnpm install"
                description="Completed in 2s"
              />
            </Trace>
            <Button onPress={() => open.set(false)}>
              <Text>Done</Text>
            </Button>
          </View>
        </Dialog>
      </View>
    </View>
  );
}
