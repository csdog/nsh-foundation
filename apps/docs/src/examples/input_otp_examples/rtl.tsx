import { View, signal } from "nsh";
import { InputOtp } from "nsh-foundation/native";

export function Example() {
  const code = signal("");
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <InputOtp
        accessibilityLabel="Verification code"
        length={6}
        value={code()}
        onChange={({ value }) => code.set(value)}
      />
    </View>
  );
}
