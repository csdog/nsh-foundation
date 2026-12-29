import { View, Text } from "nsh";
import { ResizablePanel, ResizablePanelGroup } from "nsh/base";

export function Example() {
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <ResizablePanelGroup class="h-48 w-full">
        <ResizablePanel size={120} minSize={48}>
          <View class="gap-3 rounded-xl border border-border p-4 bg-card">
            <Text>One</Text>
          </View>
        </ResizablePanel>
        <ResizablePanel minSize={48}>
          <View class="gap-3 rounded-xl border border-border p-4 bg-card">
            <Text>Two</Text>
          </View>
        </ResizablePanel>
      </ResizablePanelGroup>
    </View>
  );
}
