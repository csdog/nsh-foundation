import { View } from "nsh";
import { Link } from "nsh/base";
import { Icon } from "nsh-icon";
import { ChevronRight, ExternalLink } from "nsh-icon-lucide";
import { Item } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="w-full max-w-md gap-4">
      <Link
        href="https://ui.shadcn.com/docs/components/base/item"
        class="w-full"
      >
        <Item
          title="Visit our documentation"
          description="Learn how to get started with our components."
          actions={<Icon icon={ChevronRight} />}
        />
      </Link>
      <Link href="https://github.com/shadcn-ui/ui" class="w-full">
        <Item
          variant="outline"
          title="External resource"
          description="Open the shadcn/ui source repository."
          actions={<Icon icon={ExternalLink} />}
        />
      </Link>
    </View>
  );
}
