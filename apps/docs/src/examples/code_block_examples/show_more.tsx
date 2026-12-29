import { View, Text, signal } from "nsh";
import { Button, CodeBlock } from "nsh-foundation/native";

export function Example() {
  const source =
    "let item_0 = 0;\nlet item_1 = 1;\nlet item_2 = 2;\nlet item_3 = 3;\nlet item_4 = 4;\nlet item_5 = 5;\nlet item_6 = 6;\nlet item_7 = 7;\nlet item_8 = 8;\nlet item_9 = 9;\nlet item_10 = 10;\nlet item_11 = 11;";
  const expanded = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <CodeBlock source={source} limit={expanded() ? null : 2} />
      <Button onPress={() => expanded.set(!expanded())}>
        <Text>{expanded() ? "Show less" : "Show more"}</Text>
      </Button>
    </View>
  );
}
