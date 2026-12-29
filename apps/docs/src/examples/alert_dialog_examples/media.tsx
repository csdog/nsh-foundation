import { View, Text, signal, Image } from "nsh";
import { Button } from "nsh-foundation/native";
import { Dialog } from "nsh/base";

export function Example() {
  const open = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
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
          <Image
            src="asset:/@docs/avatar-shadcn.jpg"
            class="size-12 rounded-lg"
          />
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
