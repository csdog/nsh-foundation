use components::{
    item::{ItemSize, ItemVariant},
    rsx,
};
use nsh_core::{element::Root, prelude::*};
use nsh_engine::EngineConfig;
use nsh_testing::Headless;

#[component]
fn ItemSlots() -> impl IntoElement {
    let opened = signal(false);
    rsx! {
        <ItemGroup>
            <Item variant={ItemVariant::Outline} size={ItemSize::Small}>
                <ItemHeader><Text>Actions</Text></ItemHeader>
                <ItemMedia><Text>1</Text></ItemMedia>
                <ItemContent>
                    <ItemTitle>Inbox</ItemTitle>
                    <ItemDescription>Unread messages</ItemDescription>
                    <Text>Today</Text>
                </ItemContent>
                <ItemActions>
                    <Button onPress={move || opened.set(true)}><Text>Open</Text></Button>
                </ItemActions>
                <ItemFooter>{text(move || if opened.get() { "Opened" } else { "Closed" })}</ItemFooter>
            </Item>
            <ItemSeparator />
            <Item><ItemContent><ItemTitle>Archive</ItemTitle></ItemContent></Item>
        </ItemGroup>
    }
}

#[test]
fn item_rsx_routes_slots_and_preserves_actions() {
    let mut app = Headless::start(EngineConfig::new(Root::of::<ItemSlots>())).unwrap();
    app.first_render().unwrap();
    for label in [
        "Actions",
        "1",
        "Inbox",
        "Unread messages",
        "Today",
        "Closed",
        "Archive",
    ] {
        assert!(app.shows(label), "missing {label}");
    }
    app.press("Open").unwrap();
    assert!(app.shows("Opened"));
}
