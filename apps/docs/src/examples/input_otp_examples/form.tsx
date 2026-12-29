import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { InputOtp } from "nsh-foundation/native";

export function Example() {
  const code = signal("");
  const sent = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <InputOtp
        accessibilityLabel="Verification code"
        length={6}
        value={code()}
        onChange={({ value }) => code.set(value)}
      />
      <Button disabled={code().length !== 6} onPress={() => sent.set(true)}>
        <Text>Verify</Text>
      </Button>
      <Text>{sent() ? "Verified" : ""}</Text>
    </View>
  );
}
