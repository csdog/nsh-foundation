import { colorScheme, host, mount, setColorScheme, signal, View } from "nsh";
import type { GestureResponderEvent } from "nsh";
import { SliderExample } from "nsh-foundation/native";

const theme = host.params.theme;
const nonce = host.params.nonce;
if ((theme !== "light" && theme !== "dark") || typeof nonce !== "string" || !/^[a-f0-9]{32}$/.test(nonce)) {
  throw new Error("The raw Slider fixture requires a theme and its generated contact nonce");
}

function Fixture() {
  const phase = signal<"ready" | "down" | "up" | "invalid">("ready");
  let contact: { id: number; target: number } | undefined;
  function touch(action: "start" | "end" | "cancel", event: GestureResponderEvent) {
    const point = event.changedTouches[0];
    if (!point || event.changedTouches.length !== 1 || point.pointerType !== "touch") {
      phase.set("invalid");
      return;
    }
    const { identifier, target, pageX, pageY, timestamp } = point;
    if (action === "start" && phase() === "ready") {
      contact = { id: identifier, target };
      phase.set("down");
    } else if (action === "end" && phase() === "down" && contact?.id === identifier && contact.target === target) {
      phase.set("up");
    } else {
      phase.set("invalid");
    }
    console.log(`NSH_SLIDER_INPUT ${JSON.stringify({ nonce, theme, action, phase: phase(),
      identifier, target, pageX, pageY, timestamp })}`);
  }
  return (
    <View class="flex-1 items-center justify-center bg-background p-4 text-foreground"
      testID={`slider-interior-${colorScheme()}-${phase()}`}
      onTouchStartCapture={(event) => touch("start", event)}
      onTouchEndCapture={(event) => touch("end", event)}
      onTouchCancelCapture={(event) => touch("cancel", event)}>
      <SliderExample />
    </View>
  );
}
setColorScheme(theme);
mount(Fixture);
