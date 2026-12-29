use components::{item::ItemVariant, rsx};
use nsh_base::link;
use nsh_core::prelude::IntoElement;
use nsh_icon_lucide::{Lucide, icon};

pub fn example() -> impl IntoElement {
    rsx! {
        <Div class="w-full max-w-md gap-4">
            <Link
                href="https://ui.shadcn.com/docs/components/base/item"
                accessibilityLabel="Visit our documentation"
                class="w-full rounded-2xl hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
            >
                <Item>
                    <ItemContent>
                        <ItemTitle>Visit our documentation</ItemTitle>
                        <ItemDescription>Learn how to get started with our components.</ItemDescription>
                    </ItemContent>
                    <ItemActions>{icon(Lucide::ChevronRight)}</ItemActions>
                </Item>
            </Link>
            <Link
                href="https://github.com/shadcn-ui/ui"
                accessibilityLabel="External resource"
                class="w-full rounded-2xl hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
            >
                <Item variant={ItemVariant::Outline}>
                    <ItemContent>
                        <ItemTitle>External resource</ItemTitle>
                        <ItemDescription>"Open the shadcn/ui source repository."</ItemDescription>
                    </ItemContent>
                    <ItemActions>{icon(Lucide::ExternalLink)}</ItemActions>
                </Item>
            </Link>
        </Div>
    }
}
