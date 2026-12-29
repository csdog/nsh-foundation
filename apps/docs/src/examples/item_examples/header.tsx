import { View, Image, windowSize } from "nsh";
import { Item } from "nsh-foundation/native";

export function Example() {
  const models = [
    {
      name: "v0-1.5-sm",
      description: "Everyday tasks and UI generation.",
      image: "item-model-small.jpg",
    },
    {
      name: "v0-1.5-lg",
      description: "Advanced thinking or reasoning.",
      image: "item-model-large.jpg",
    },
    {
      name: "v0-2.0-mini",
      description: "Open Source model for everyone.",
      image: "item-model-mini.jpg",
    },
  ];
  const wide = () => windowSize().width >= 650;
  return (
    <View class={"w-full max-w-xl gap-4 " + (wide() ? "flex-row" : "flex-col")}>
      {models.map(({ name, description, image }) => (
        <View class={wide() ? "flex-1" : "w-full"}>
          <Item
            variant="outline"
            title={name}
            description={description}
            header={
              <Image
                src={"asset:/@docs/" + image}
                accessibilityLabel={name}
                class="aspect-square w-full rounded-md object-cover"
              />
            }
          />
        </View>
      ))}
    </View>
  );
}
