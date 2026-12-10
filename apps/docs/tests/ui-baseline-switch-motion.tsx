import { mount, setColorScheme, View } from "nsh";
import { SwitchExample } from "../src/examples/switch_examples/composition";

function SwitchMotion() {
  return (
    <View class="flex-1 items-center justify-center bg-background text-foreground" testID="switch-motion-viewport">
      <SwitchExample />
    </View>
  );
}

// The recorder measures the light thumb against the track in the light theme.
setColorScheme("light");
mount(SwitchMotion);
