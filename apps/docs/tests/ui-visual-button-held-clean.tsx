import { colorScheme, host, mount, setColorScheme, Text, View } from "nsh";
import type { GestureResponderEvent } from "nsh";
import { Button } from "nsh-foundation/native";

type ButtonTarget = "enabled" | "disabled";

function ButtonHeldFixture() {
  let contact: { button: ButtonTarget; identifier: number; pointerType: string; target: number } | undefined;
  let step: "enable" | "enable-release" | "activate" | "disable" | "disable-release" | "done" | "invalid" = "enable";

  function emitInput(data: Record<string, unknown>) {
    console.log(`NSH_BUTTON_INPUT ${JSON.stringify({ theme: colorScheme(), ...data })}`);
  }

  function invalid(reason: string) {
    step = "invalid";
    emitInput({ invalid: reason });
  }

  function record(action: "start" | "end" | "cancel", button: ButtonTarget, event: GestureResponderEvent) {
    const point = event.changedTouches[0];
    if (!point || event.changedTouches.length !== 1 || action === "cancel") {
      invalid(`Unexpected ${action} for ${button}`);
      return;
    }
    const { identifier, pointerType, pageX, pageY, target, timestamp } = point;
    emitInput({ action, button, identifier, pointerType, pageX, pageY, target, timestamp });
    if (action === "start" && !contact && step === (button === "enabled" ? "enable" : "disable")) {
      contact = { button, identifier, pointerType, target };
      step = button === "enabled" ? "enable-release" : "disable-release";
    } else if (action === "end" && contact?.button === button && contact.identifier === identifier
      && contact.pointerType === pointerType && contact.target === target
      && step === (button === "enabled" ? "enable-release" : "disable-release")) {
      contact = undefined;
      step = button === "enabled" ? "activate" : "done";
    } else {
      invalid(`Out-of-order ${action} for ${button}`);
    }
  }

  function activate(button: ButtonTarget) {
    if (button !== "enabled" || step !== "activate") {
      invalid(`Unexpected ${button} activation`);
      return;
    }
    step = "disable";
    emitInput({ action: "activate", button });
  }
  return (
    <View class="flex-1 items-center justify-center bg-background text-foreground"
      testID={`button-held-viewport-${colorScheme()}`}>
      <View class="flex-row gap-3">
        {(["enabled", "disabled"] as const).map((button) => {
          const disabled = button === "disabled";
          const label = disabled ? "Unavailable" : "Available";
          const element = <Button accessibilityLabel={label} disabled={disabled}
            onPress={() => activate(button)}><Text>{label}</Text></Button>;
          return (
            <View
              testID={disabled ? "button-held-disabled-contact" : undefined}
              onTouchStartCapture={(event) => record("start", button, event)}
              onTouchEndCapture={(event) => record("end", button, event)}
              onTouchCancelCapture={(event) => record("cancel", button, event)}
            >
              {element}
            </View>
          );
        })}
      </View>
      <View class="mt-3 h-6" />
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(ButtonHeldFixture);
