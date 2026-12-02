import { colorScheme, horizontalSizeClass, host, mount, platform, setColorScheme, View } from "nsh";
import { DropdownMenuExample } from "nsh-foundation/native";

function DropdownMenuFixture() {
  // Keep this in step with nsh-base's menu presentation and use the live UIKit size class.
  const regularIPad =
    platform.os === "ios" && platform.idiom === "pad" && !platform.catalyst && horizontalSizeClass() === "regular";
  const presentation = platform.desktop || regularIPad ? "anchored" : "touch-sheet";
  const viewport = `visual-fixture-viewport-${colorScheme()}`;
  return (
    <View
      class="flex-1 items-center justify-center bg-background text-foreground"
      testID={platform.os === "web" ? viewport : `${viewport}-${presentation}`}
    >
      <View class="relative shrink-0 items-start p-6" style={{ width: 384, height: 480 }} testID="visual-fixture-canvas">
        <DropdownMenuExample />
        {platform.desktop && platform.os !== "web" && (
          <View class="absolute bottom-0 right-0" style={{ width: 4, height: 4 }} testID="visual-fixture-pointer-corner" />
        )}
      </View>
    </View>
  );
}

const theme = host.params.theme;
setColorScheme(theme === "light" || theme === "dark" ? theme : "system");
mount(DropdownMenuFixture);
