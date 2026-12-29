import { View, Text, Image } from "nsh";
import { Link } from "nsh/base";
import { Item } from "nsh-foundation/native";

export function Example() {
  const songs = [
    {
      title: "Midnight City Lights",
      artist: "Neon Dreams",
      album: "Electric Nights",
      duration: "3:45",
      image: "item-midnight.png",
    },
    {
      title: "Coffee Shop Conversations",
      artist: "The Morning Brew",
      album: "Urban Stories",
      duration: "4:05",
      image: "item-coffee.png",
    },
    {
      title: "Digital Rain",
      artist: "Cyber Symphony",
      album: "Binary Beats",
      duration: "3:30",
      image: "item-rain.png",
    },
  ];
  return (
    <View class="w-full max-w-md gap-4">
      {songs.map(({ title, artist, album, duration, image }) => (
        <Link
          href="https://ui.shadcn.com/docs/components/base/item"
          class="w-full"
        >
          <Item
            variant="outline"
            title={title + " - " + album}
            description={artist}
            mediaVariant="image"
            media={
              <Image
                class="w-full h-full grayscale object-cover"
                src={"asset:/@docs/" + image}
                accessibilityLabel={title}
              />
            }
            actions={
              <Text class="text-sm text-muted-foreground">{duration}</Text>
            }
          />
        </Link>
      ))}
    </View>
  );
}
