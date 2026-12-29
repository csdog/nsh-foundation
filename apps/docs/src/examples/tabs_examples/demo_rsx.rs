use components::{rsx, tabs::*};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let sections = [
        (
            "overview",
            "Overview",
            "You have 12 active projects and 3 pending tasks.",
        ),
        (
            "analytics",
            "Analytics",
            "Page views are up 25% compared to last month.",
        ),
        (
            "reports",
            "Reports",
            "You have 5 reports ready and available to export.",
        ),
        (
            "settings",
            "Settings",
            "Configure notifications, security, and themes.",
        ),
    ];
    let mut list = TabsList::new("Project sections");
    for (key, title, _) in sections {
        list = list.trigger(TabsTrigger::new(key, title));
    }
    let mut tabs = Tabs::new(list).default_value("overview");
    for (key, _, detail) in sections {
        tabs = tabs.content(TabsContent::new(key, move || text(detail)));
    }
    rsx! {
        <Div class="w-full max-w-md">{tabs}</Div>
    }
}
