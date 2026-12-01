import { mount, setColorScheme } from "nsh";
import { GalleryVariant } from "nsh-foundation/native";

function NestedCarousel() {
  return <GalleryVariant variant="baseline_carousel_nested" />;
}

setColorScheme("light");
mount(NestedCarousel);
