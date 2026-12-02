import { colorScheme, host, mount, setColorScheme, signal, Text, View } from "nsh";
import { Button } from "nsh-foundation/native";

function ButtonHeldFixture() {
  const activations = signal(0);
  const activate = () => activations.update((count) => count + 1);
  return (
    <View class="flex-1 items-center justify-center bg-background text-foreground"
      testID={`button-held-viewport-${colorScheme()}`}>
      <View class="flex-row gap-3">
        <Button accessibilityLabel="Available" onPress={activate}><Text>Available</Text></Button>
        <Button accessibilityLabel="Unavailable" disabled onPress={activate}><Text>Unavailable</Text></Button>
      </View>
      <View class="mt-3 h-6">
        <Text>{`Activations ${activations()}`}</Text>
      </View>
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(ButtonHeldFixture);
