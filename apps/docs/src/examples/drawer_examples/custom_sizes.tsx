import { View, Text, Scroll } from "nsh";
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
        <DrawerContent accessibilityLabel="Notification history" height={320}>
          <View class="p-4 gap-3">
            <Text class="font-semibold">Notification history</Text>
            <Scroll class="h-40">
              {Array.from({ length: 12 }, (_, i) => (
                <Text class="p-2">Notification {i + 1}</Text>
              ))}
            </Scroll>
            <DrawerClose>
              <Text class="text-primary-foreground">Close</Text>
            </DrawerClose>
          </View>
        </DrawerContent>
      </DrawerRoot>
    </View>
  );
}
