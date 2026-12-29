use components::rsx;
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div class="w-full max-w-sm gap-4">
            <Div class="gap-1.5">
                <Text class="text-sm font-medium">shadcn/ui</Text>
                <Text class="text-sm text-muted-foreground">The Foundation for your Design System</Text>
            </Div>
            <Separator />
            <Text class="text-sm">A set of beautifully designed components that you can customize, extend, and build on.</Text>
        </Div>
    }
}
