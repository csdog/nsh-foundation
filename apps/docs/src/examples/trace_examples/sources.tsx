import { View, Text, openUrl } from "nsh";
import { Trace, TraceLine, Button } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="w-full max-w-96">
      <Trace>
        <TraceLine title="Used 2 sources" collapsible defaultOpen>
          <Button
            variant="link"
            onPress={() => {
              void openUrl("https://docs.astro.build/en/install-and-setup/");
            }}
          >
            <Text>Install Astro</Text>
          </Button>
          <Button
            variant="link"
            onPress={() => {
              void openUrl("https://pnpm.io/cli/install");
            }}
          >
            <Text>pnpm install</Text>
          </Button>
        </TraceLine>
      </Trace>
    </View>
  );
}
