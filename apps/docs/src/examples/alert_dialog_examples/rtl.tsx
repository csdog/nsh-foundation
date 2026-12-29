import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Dialog } from "nsh/base";

export function Example() {
  const open = signal(false);
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Button onPress={() => open.set(true)}>
        <Text>Open AlertDialog</Text>
      </Button>
      <Dialog
        role="alertdialog"
        closeOnBackdropPress={false}
        open={open()}
        onOpenChange={({ open: next }) => open.set(next)}
      >
        <View class="p-5 gap-3 bg-card rounded-xl w-80">
          <Text class="text-xl font-semibold">Are you absolutely sure?</Text>
          <Text>This action cannot be undone.</Text>
          <Button variant="outline" onPress={() => open.set(false)}>
            <Text>Cancel</Text>
          </Button>
          <Button onPress={() => open.set(false)}>
            <Text>Done</Text>
          </Button>
        </View>
      </Dialog>
    </View>
  );
}
