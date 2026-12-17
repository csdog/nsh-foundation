import { mount, setColorScheme, View } from "nsh";
import { ContextMenuPreviewExample } from "nsh-foundation/native";

setColorScheme("light");
mount(() => (
  <View class="flex-1 items-center justify-center bg-background p-4 text-foreground">
    <ContextMenuPreviewExample />
  </View>
));
