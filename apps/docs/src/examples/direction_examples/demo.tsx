import { View, Text } from "nsh";

export function Example() {
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <View style={{ direction: "ltr" }}>
        <Text>Left to right</Text>
      </View>
      <Text>من اليمين إلى اليسار</Text>
    </View>
  );
}
