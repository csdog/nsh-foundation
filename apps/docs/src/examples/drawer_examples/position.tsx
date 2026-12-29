import { View, Text } from "nsh";
import {
  DrawerRoot,
  DrawerTrigger,
  DrawerContent,
  DrawerClose,
} from "nsh-foundation/native";
export function Example() {
  return (
    <View class="gap-2">
      {(["left", "top", "right", "bottom"] as const).map((side) => (
        <DrawerRoot>
          <DrawerTrigger>
            <Text>{side}</Text>
          </DrawerTrigger>
          <DrawerContent accessibilityLabel="Choose side" side={side}>
            <View class="p-4 gap-3">
              <Text class="font-semibold">Choose side</Text>
              <DrawerClose>
                <Text class="text-primary-foreground">Close</Text>
              </DrawerClose>
            </View>
          </DrawerContent>
        </DrawerRoot>
      ))}
    </View>
  );
}
