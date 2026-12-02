import { colorScheme, host, mount, setColorScheme, View } from "nsh";
import { DropdownMenuExample } from "nsh-foundation/native";

function DropdownMenuFixture() {
  return (
    <View
      class="flex-1 items-center justify-center bg-background text-foreground"
      testID={`visual-fixture-viewport-${colorScheme()}`}
    >
      <View class="shrink-0 items-start p-6" style={{ width: 384, height: 480 }} testID="visual-fixture-canvas">
        <DropdownMenuExample />
      </View>
    </View>
  );
}

const theme = host.params.theme;
setColorScheme(theme === "light" || theme === "dark" ? theme : "system");
mount(DropdownMenuFixture);
