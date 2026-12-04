import { mount, Text, View } from "nsh";

mount(() => (
  <View style={{ flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: "#193958" }}>
    <View style={{ width: 200, height: 120, alignItems: "center", justifyContent: "center", backgroundColor: "#e42da4" }}>
      <Text style={{ color: "#ffffff" }}>Native Simulator capability</Text>
    </View>
  </View>
));
