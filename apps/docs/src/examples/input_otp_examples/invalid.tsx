import { View, Text, signal } from "nsh";
import { InputOtp } from "nsh-foundation/native";

export function Example() {
  const code = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <InputOtp
        invalid
        accessibilityLabel="Verification code"
        length={6}
        value={code()}
        onChange={({ value }) => code.set(value)}
      />
      <Text class="text-destructive">Incorrect code. Try again.</Text>
    </View>
  );
}
