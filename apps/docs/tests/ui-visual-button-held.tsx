import { batch, colorScheme, host, mount, setColorScheme, signal, Text, View } from "nsh";
import type { GestureResponderEvent } from "nsh";
import { Button } from "nsh-foundation/native";

type ButtonTarget = "enabled" | "disabled";
type PressPhase = "rest" | "enabled-held" | "enabled-released" | "disabled-held" | "disabled-released" | "invalid";

const phaseColors: Record<PressPhase, string> = {
  rest: "#3f48cc",
  "enabled-held": "#07c96d",
  "enabled-released": "#16b9dc",
  "disabled-held": "#df7b13",
  "disabled-released": "#a44ed4",
  invalid: "#df1542",
};

function ButtonHeldFixture() {
  const activations = signal(0);
  const observeInput = host.params.observeInput === true;
  const cleanEvidence = host.params.cleanButtonEvidence === true;
  const phase = signal<PressPhase>("rest");
  let contact: { button: ButtonTarget; identifier: number; pointerType: string; target: number } | undefined;
  let step: "enable" | "enable-release" | "activate" | "disable" | "disable-release" | "done" | "invalid" = "enable";

  function emitInput(data: Record<string, unknown>) {
    console.log(`NSH_BUTTON_INPUT ${JSON.stringify({ theme: colorScheme(), ...data })}`);
  }

  function invalid(reason: string) {
    step = "invalid";
    phase.set("invalid");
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
      phase.set(button === "enabled" ? "enabled-held" : "disabled-held");
    } else if (action === "end" && contact?.button === button && contact.identifier === identifier
      && contact.pointerType === pointerType && contact.target === target
      && step === (button === "enabled" ? "enable-release" : "disable-release")) {
      contact = undefined;
      step = button === "enabled" ? "activate" : "done";
      if (button === "disabled") phase.set("disabled-released");
    } else {
      invalid(`Out-of-order ${action} for ${button}`);
    }
  }

  function activate(button: ButtonTarget) {
    batch(() => {
      activations.update((count) => count + 1);
      if (!observeInput) return;
      if (button !== "enabled" || step !== "activate") {
        invalid(`Unexpected ${button} activation`);
        return;
      }
      step = "disable";
      phase.set("enabled-released");
      emitInput({ action: "activate", button });
    });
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
          return observeInput ? (
            <View
              testID={disabled ? "button-held-disabled-contact" : undefined}
              onTouchStartCapture={(event) => record("start", button, event)}
              onTouchEndCapture={(event) => record("end", button, event)}
              onTouchCancelCapture={(event) => record("cancel", button, event)}
            >
              {element}
            </View>
          ) : element;
        })}
      </View>
      {observeInput && !cleanEvidence && (
        <>
          <View
            testID="button-held-input-phase"
            style={{ position: "absolute", top: "50%", left: 12, width: 16, height: 16,
              pointerEvents: "none", backgroundColor: phaseColors[phase()] }}
          />
          <View
            testID="button-held-activation-counter"
            style={{ position: "absolute", top: "50%", left: 32, width: 16, height: 16, pointerEvents: "none",
              backgroundColor: ["#333333", "#eeeeee"][activations()] ?? "#df1542" }}
          />
        </>
      )}
      <View class="mt-3 h-6">
        {!cleanEvidence && <Text>{`Activations ${activations()}`}</Text>}
      </View>
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(ButtonHeldFixture);
