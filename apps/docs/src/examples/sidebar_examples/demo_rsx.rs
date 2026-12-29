use components::{rsx, sidebar::*};
use nsh_core::prelude::*;
use nsh_icon_lucide::{Lucide, icon};

pub fn example() -> impl IntoElement {
    let sidebar = SidebarProvider::new(|state: SidebarState| {
        let selected = signal("Playground");
        let main = rsx! {
            <SidebarInset class="p-3 gap-2">
                {SidebarTrigger::new(state)}
                {text(move || selected.get())}
            </SidebarInset>
        };
        Sidebar::new(state, move |parts| {
            let sections = [
                ("Playground", Lucide::SquareTerminal),
                ("Models", Lucide::Bot),
                ("Documentation", Lucide::BookOpen),
                ("Settings", Lucide::Settings2),
            ];
            let menu = sidebar_menu().children(sections.map(|(label, symbol)| {
                SidebarMenuButton::new(parts, label)
                    .icon(icon(symbol))
                    .active(move || selected.get() == label)
                    .surface()
                    .on_press(move || selected.set(label))
            }));
            rsx! {
                <Div class="w-full h-full">
                    <SidebarHeader>
                        <Div class="flex-row items-center gap-2 p-2">
                            {icon(Lucide::GalleryVerticalEnd)}
                            {parts.expanded_only(text("Acme Inc"))}
                        </Div>
                    </SidebarHeader>
                    <SidebarGroup>
                        {sidebar_group_label(parts, "Platform")}
                        {menu}
                    </SidebarGroup>
                </Div>
            }
        })
        .label("Workspace sidebar")
        .collapsible(SidebarCollapsible::Icon)
        .layout(main)
    });

    rsx! {
        <Div class="w-full h-80 overflow-hidden rounded-xl border border-border">
            {sidebar}
        </Div>
    }
}
