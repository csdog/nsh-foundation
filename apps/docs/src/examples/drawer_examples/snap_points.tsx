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
      <DrawerRoot>
        <DrawerTrigger>
          <Text>Open drawer</Text>
        </DrawerTrigger>
        <DrawerContent
          accessibilityLabel="Snap between heights"
          swipeHandle
          snapToFull
        >
          <View class="p-4 gap-3">
            <Text class="font-semibold">Snap between heights</Text>
            <View class="h-96 bg-muted rounded-lg" />
            <DrawerClose>
              <Text class="text-primary-foreground">Close</Text>
            </DrawerClose>
          </View>
        </DrawerContent>
      </DrawerRoot>
    </View>
  );
}
