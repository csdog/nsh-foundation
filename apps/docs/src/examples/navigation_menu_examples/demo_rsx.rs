use components::{navigation_menu::*, rsx};
use nsh_core::prelude::*;
use nsh_icon_lucide::{Icon, Lucide, icon};

pub fn example() -> impl IntoElement {
    let status = |label: &'static str, symbol: Icon| {
        NavigationMenuLink::new(label, "#navigation-menu").icon_element(move || icon(symbol))
    };
    let statuses = NavigationMenuContent::new()
        .width(180.0)
        .link(status("Backlog", Lucide::CircleAlert))
        .link(status("To Do", Lucide::CircleDashed))
        .link(status("Done", Lucide::CircleCheck));
    let links = NavigationMenuList::new()
        .item(NavigationMenuItem::new(
            NavigationMenuTrigger::new("With Icon"),
            statuses,
        ))
        .item(NavigationMenuItem::link(NavigationMenuLink::new(
            "Docs",
            "https://ui.shadcn.com/docs",
        )));

    rsx! {
        <Div class="w-full items-center pt-6">
            {NavigationMenu::new("Example navigation", links)}
        </Div>
    }
}
