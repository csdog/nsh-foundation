import { View, Text, signal } from "nsh";
import { Button, MessageScroller } from "nsh-foundation/native";
export function Example() {
  const initial = Array.from({ length: 18 }, (_, i) => ({
    id: String(i),
    body: (i % 2 ? "Reply " : "Question ") + (i + 1),
    outgoing: i % 2 === 0,
    anchor: i % 2 === 0,
  }));
  const messages = signal(initial);
  const status = signal("");
  const request = signal(0);
  const target = signal("start");
  return (
    <View class="w-full max-w-96 gap-3">
      <MessageScroller
        messages={messages()}
        opening="start"
        target={target()}
        request={request()}
        onScrollState={({ anchor, visible, canScrollStart, canScrollEnd }) =>
          status.set(
            "Current turn: " +
              (anchor ?? "—") +
              " · Visible: " +
              visible.join(", ") +
              (canScrollStart ? "" : " · Start") +
              (canScrollEnd ? "" : " · End"),
          )
        }
      />
      <View class="gap-2">
        <Text>{status()}</Text>
        <View class="flex-row">
          {["start", "8", "end"].map((id) => (
            <Button
              variant="outline"
              onPress={() => {
                target.set(id);
                request.set(request() + 1);
              }}
            >
              <Text>Go to {id}</Text>
            </Button>
          ))}
        </View>
      </View>
    </View>
  );
}
