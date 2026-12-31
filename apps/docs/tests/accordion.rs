use components::accordion::{Accordion, AccordionContent, AccordionItem, AccordionTrigger};
use docs::App;
use nsh_core::{Size, element::Root, platform::Os, prelude::*};
use nsh_engine::EngineConfig;
use nsh_testing::Headless;

#[component]
fn KeyboardExample() -> impl IntoElement {
    let entry = |id, disabled| {
        AccordionItem::new(
            id,
            AccordionTrigger::new(id),
            AccordionContent::new(text(format!("{id} details"))),
        )
        .disabled(disabled)
    };
    Accordion::new(&["First"])
        .child(entry("First", false))
        .child(entry("Unavailable", true))
        .child(entry("Last", false))
}

#[test]
fn keyboard_navigation_skips_disabled_items_and_activates_focused_trigger() {
    let mut config = EngineConfig::new(nsh_testing::windowed_root::<KeyboardExample>());
    config.environment.os = Os::Linux;
    config.environment.reduce_motion = true;
    let mut app = Headless::start(config).unwrap();
    app.first_render().unwrap();
    assert!(app.shows("First details"));
    app.press_key("tab").unwrap();
    app.press_key("down").unwrap();
    app.press_key("enter").unwrap();
    assert!(app.shows("Last details"));
    assert!(!app.shows("First details"));
    app.press_key("home").unwrap();
    app.press_key("space").unwrap();
    assert!(app.shows("First details"));
    assert!(!app.shows("Last details"));
    assert!(!app.shows("Unavailable details"));
}

#[test]
fn basic_variant_copies_its_rsx_implementation_and_runs_it() {
    let mut app = Headless::start_at_page(
        EngineConfig::new(Root::of::<App>()),
        "https://foundation.test/docs/components/accordion",
    )
    .unwrap();
    app.first_render().unwrap();
    let card = "role:region[Basic]";
    let panel = "role:region[Basic] >> role:region[RSX]";
    app.press(&format!("{card} >> RSX")).unwrap();
    app.press(&format!("{panel} >> Copy")).unwrap();
    let code = app.screen().clipboard().unwrap();
    assert!(code.contains("rsx!"));
    assert!(code.contains("Can I change my subscription plan?"));
    assert!(code.contains("Accordion::new("));
    assert!(!code.contains("mod sample") && !code.contains("sample::"));
    app.press(&format!("{panel} >> Run example")).unwrap();
    app.press(&format!("{panel} >> Can I change my subscription plan?"))
        .unwrap();
    app.wait_for(&format!("{panel} >> Yes, you can upgrade or downgrade your plan at any time from your account settings. Changes will be reflected in your next billing cycle."))
        .unwrap();
}

#[test]
fn mobile_docs_link_to_accordion_and_back_to_drawer() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(390.0), px(844.0));
    config.environment.reduce_motion = true;
    let mut app = Headless::start(config).unwrap();
    app.first_render().unwrap();
    app.press("id:docs-menu-trigger").unwrap();
    assert_eq!(app.screen().count("id:docs-menu-panel"), Ok(1));
    app.press("role:dialog[Menu] >> Accordion").unwrap();
    assert_eq!(app.screen().count("id:docs-menu-panel"), Ok(0));
    assert!(app.shows("What are your shipping options?"));
    app.press("role:region[Multiple] >> Privacy & Security")
        .unwrap();
    let notifications = app
        .screen()
        .accessibility_state("role:button[Notification Settings]")
        .unwrap();
    let privacy = app
        .screen()
        .accessibility_state("role:button[Privacy & Security]")
        .unwrap();
    assert_eq!(notifications.expanded, Some(true));
    assert_eq!(privacy.expanded, Some(true));
    assert_eq!(
        app.screen()
            .count("role:region[Basic] >> role:tab[shadcn/ui]"),
        Ok(0)
    );
    app.press("id:docs-menu-trigger").unwrap();
    app.scroll("id:docs-menu-panel", px(940.0)).unwrap();
    app.press("role:dialog[Menu] >> Drawer").unwrap();
    assert!(app.shows("Drawer"));
    assert_eq!(app.screen().count("id:drawer-docs-scroll"), Ok(1));
}

#[test]
fn accordion_deep_link_and_history_restore_the_correct_page() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1280.0), px(900.0));
    let mut app = Headless::start_at_page(config, "https://foundation.test/#accordion").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:accordion-docs-scroll").unwrap();
    app.press("role:button[Components]").unwrap();
    assert_eq!(
        app.browser().url(),
        Some("https://foundation.test/docs/components/drawer")
    );
    app.browser().back().unwrap();
    assert_eq!(app.screen().count("id:accordion-docs-scroll"), Ok(1));
}

fn sidebar_row_y(app: &Headless, label: &str) -> f32 {
    app.screen()
        .layout_nodes()
        .into_iter()
        .find(|node| {
            node.bounds.origin.x.0 < 216.0
                && node
                    .text
                    .as_ref()
                    .is_some_and(|text| &*text.text.text == label)
        })
        .unwrap()
        .bounds
        .origin
        .y
        .0
}

#[test]
fn desktop_sidebar_keeps_its_offset_and_reveals_the_current_page() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1280.0), px(900.0));
    let mut app = Headless::start_at_page(config, "https://foundation.test/#typography").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:typography-docs-scroll").unwrap();
    assert!((58.0..900.0).contains(&sidebar_row_y(&app, "Typography")));
    let sidebar_id = |app: &Headless| {
        app.screen()
            .layout_nodes()
            .into_iter()
            .find(|node| node.test_id.as_deref() == Some("docs-sidebar"))
            .unwrap()
            .id
    };
    let sidebar = sidebar_id(&app);

    app.scroll("id:docs-sidebar", px(-180.0)).unwrap();
    let switch = sidebar_row_y(&app, "Switch");
    assert!((58.0..900.0).contains(&switch));
    app.press("id:docs-sidebar >> role:button[Switch]").unwrap();
    app.wait_for("id:switch-docs-scroll").unwrap();
    assert_eq!(sidebar_id(&app), sidebar);
    assert!((sidebar_row_y(&app, "Switch") - switch).abs() < 1.0);
    let current = app
        .screen()
        .accessibility_state("id:docs-sidebar >> role:button[Switch]")
        .unwrap();
    assert!(current.selected);

    app.browser().back().unwrap();
    app.wait_for("id:typography-docs-scroll").unwrap();
    assert!((58.0..900.0).contains(&sidebar_row_y(&app, "Typography")));
    app.browser().forward().unwrap();
    app.wait_for("id:switch-docs-scroll").unwrap();
    assert_eq!(sidebar_id(&app), sidebar);
    assert!((58.0..900.0).contains(&sidebar_row_y(&app, "Switch")));
}

#[test]
fn rsx_tab_runs_the_same_file_that_is_copied() {
    let mut app = Headless::start_at_page(
        EngineConfig::new(Root::of::<App>()),
        "https://foundation.test/#accordion",
    )
    .unwrap();
    app.first_render().unwrap();

    let region = "role:region[Accordion demo]";
    app.press(&format!("{region} >> RSX")).unwrap();
    app.press(&format!("{region} >> Copy")).unwrap();
    assert_eq!(
        app.screen().clipboard().unwrap(),
        include_str!("../src/examples/accordion_examples/demo_rsx.rs"),
    );
    app.press(&format!("{region} >> Run example")).unwrap();
    app.wait_for("Orders ship on weekdays.").unwrap();
    app.press(&format!("{region} >> role:button[Shipping]"))
        .unwrap();
    app.wait_for_gone(
        "Orders ship on weekdays.",
        std::time::Duration::from_secs(1),
    )
    .unwrap();
}

#[test]
fn android_disabled_example_has_flush_rows_and_keeps_the_last_answer_open() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(411.), px(914.));
    config.environment.os = Os::Android;
    config.environment.idiom = nsh_core::platform::Idiom::Phone;
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(
        config,
        "https://foundation.test/docs/components/accordion?fixture=disabled&theme=dark",
    )
    .unwrap();
    app.first_render().unwrap();
    let first = "role:button[Can I access my account history?]";
    let middle = "role:button[Premium feature information]";
    let last = "role:button[How do I update my email address?]";
    app.wait_for(first).unwrap();
    app.press(first).unwrap();
    app.press(last).unwrap();
    assert!(app.press(middle).is_err());
    assert_eq!(
        app.screen().accessibility_state(last).unwrap().expanded,
        Some(true)
    );
    let bounds = |selector| app.screen().layout(selector).unwrap().unwrap().bounds;
    assert_eq!(bounds(first).origin.x, px(16.));
    assert_eq!(bounds(first).size.width, px(379.));
    assert_eq!(bounds(first).origin.x, bounds("role:group").origin.x);
    let answer = "text:You can update your email address in your account settings. You'll receive a verification email at your new address to confirm the change.";
    assert_eq!(bounds(last).origin.x, bounds(answer).origin.x);
    assert!(bounds(first).size.height.0 <= 44.);
    assert_eq!(bounds(first).size, bounds(middle).size);
}
