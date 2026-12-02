import { mount, setColorScheme, View } from "nsh";
import { GalleryVariant } from "nsh-foundation/native";

function DrawerCancellationFixture() {
  return (
    <View class="flex-1 items-center justify-center bg-background text-foreground" testID="drawer-cancel-standalone">
      <GalleryVariant variant="variant_drawer_swipe_handle" />
    </View>
  );
}

// The physical gesture verifier uses the light Drawer handle and panel colors.
setColorScheme("light");
mount(DrawerCancellationFixture);
