import { host, mount, setColorScheme } from "nsh";
import { MobileSheetDiagnostic } from "nsh-foundation/native";

function Diagnostic() {
  const mode = host.params.mode;
  if (mode !== "ordinary" && mode !== "reverse" && mode !== "reduced") {
    throw new Error("An explicit Sheet diagnostic mode is required");
  }
  return <MobileSheetDiagnostic reverse={mode === "reverse"} />;
}

setColorScheme("light");
mount(Diagnostic);
