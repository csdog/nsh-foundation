import { mount, setColorScheme, View } from "nsh";
import { CarouselExample } from "nsh-foundation/native";

function CarouselLastEdge() {
  return (
    <View class="flex-1 items-center justify-center bg-background px-8 text-foreground">
      <CarouselExample />
    </View>
  );
}

setColorScheme("light");
mount(CarouselLastEdge);
