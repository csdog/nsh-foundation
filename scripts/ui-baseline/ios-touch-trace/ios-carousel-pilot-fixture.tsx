import { mount, setColorScheme, View } from "nsh";
import { CarouselExample } from "nsh-foundation/native";

function CarouselHomePilot() {
  return (
    <View class="flex-1 items-center justify-center bg-background px-8 text-foreground" testID="ios-carousel-pilot-viewport">
      <CarouselExample />
    </View>
  );
}

setColorScheme("light");
mount(CarouselHomePilot);
