import { colorScheme, host, mount, setColorScheme, View } from "nsh";
import { AccordionExample, GalleryVariant } from "nsh-foundation/native";

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(() => (
  <View class="flex-1 items-center justify-center bg-background p-4 text-foreground"
    testID={`accordion-fixture-viewport-${colorScheme()}`}>
    <View class="w-full" style={{ maxWidth: 384 }} testID="accordion-fixture">
      {host.params.state === "accordion" ? <AccordionExample /> : <GalleryVariant variant="variant_accordion_disabled" />}
    </View>
  </View>
));
