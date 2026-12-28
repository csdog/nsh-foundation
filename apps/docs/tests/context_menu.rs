use docs::App;
use std::time::Duration;

use components::context_menu::{ContextMenu, ContextMenuItem};
use nsh_core::{
    Checked, Size,
    element::Root,
    platform::{Idiom, Os},
    prelude::*,
};
use nsh_engine::EngineConfig;
use nsh_testing::Headless;

fn start(root: Root, width: f32) -> Headless {
    let mut config = EngineConfig::new(root);
    config.viewport = Size::new(px(width), px(900.0));
    config.environment.os = Os::Web;
    config.environment.idiom = Idiom::Desktop;
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/#context-menu").unwrap();
    app.first_render().unwrap();
    app
}

#[component]
fn KeyboardExample() -> impl IntoElement {
    let choice = signal("No selection");
    view()
        .child(
            ContextMenu::new(view().w(px(240.0)).h(px(100.0)).child(text("Document")))
                .child(ContextMenuItem::new("Forward").disabled(true))
                .child(ContextMenuItem::new("Back").on_select(move || choice.set("Went back"))),
        )
        .child(text(move || choice.get()))
}

#[test]
fn keyboard_opens_at_the_first_enabled_item_and_escape_restores_focus() {
    let mut app = start(Root::of::<KeyboardExample>(), 920.0);
    app.press_key("tab").unwrap();
    app.press_key("shift+f10").unwrap();
    app.wait_for("role:menuitem[Back]").unwrap();
    app.press_key("escape").unwrap();
    app.wait_for_gone("role:menuitem[Back]", Duration::from_secs(2))
        .unwrap();
    app.press_key("shift+f10").unwrap();
    app.wait_for("role:menuitem[Back]").unwrap();
    app.press_key("enter").unwrap();
    app.wait_for("Went back").unwrap();
}

#[test]
fn submenu_tabs_only_show_and_run_their_own_source() {
    let mut app = start(Root::of::<App>(), 1280.);
    for tab in ["Rust", "RSX"] {
        let region = "role:region[Submenu]";
        app.press(&format!("{region} >> {tab}")).unwrap();
        app.press(&format!("{region} >> Copy")).unwrap();
        let source = app.screen().clipboard().unwrap();
        assert!(source.contains("More Tools") && source.contains("pub fn example()"));
        assert_eq!(source.contains("<ContextMenuTrigger"), tab == "RSX");
        assert!(!source.contains("fn shortcuts(") && !source.contains("mod sample"));
        app.press(&format!("{region} >> Run example")).unwrap();
        app.right_click("id:context-menu-submenu").unwrap();
        app.press("role:menuitem[More Tools]").unwrap();
        app.press("role:menuitem[Save Page...]").unwrap();
        app.wait_for("Selected in this preview: Save Page...")
            .unwrap();
        app.press(&format!("{region} >> Hide example")).unwrap();
    }
}

#[test]
fn gallery_right_clicks_open_the_submenu_and_keep_the_selected_state() {
    let mut app = start(Root::of::<App>(), 1280.0);
    app.wait_for("id:context-menu-docs-scroll").unwrap();
    for name in [
        "Context Menu demo",
        "Basic",
        "Submenu",
        "Shortcuts",
        "Groups",
        "Icons",
        "Checkboxes",
        "Radio",
        "Destructive",
        "Sides",
        "RTL",
    ] {
        assert_eq!(app.screen().count(&format!("role:region[{name}]")), Ok(1));
    }

    let trigger = "id:context-menu-demo";
    app.right_click(trigger).unwrap();
    app.wait_for("role:menuitem[More Tools]").unwrap();
    assert_eq!(app.screen().enabled("role:menuitem[Forward]"), Ok(false));
    app.press("role:menuitem[More Tools]").unwrap();
    app.wait_for("role:menuitem[Save Page...]").unwrap();
    app.press("role:menuitem[Save Page...]").unwrap();
    app.wait_for("Selected in this preview: Save Page...")
        .unwrap();

    app.right_click(trigger).unwrap();
    let urls = "role:menuitemcheckbox[Show Full URLs]";
    assert_eq!(
        app.screen().accessibility_state(urls).unwrap().checked,
        Some(Checked::False)
    );
    app.press(urls).unwrap();
    app.right_click(trigger).unwrap();
    assert_eq!(
        app.screen().accessibility_state(urls).unwrap().checked,
        Some(Checked::True)
    );
    let person = "role:menuitemradio[Colm Tuite]";
    app.press(person).unwrap();
    app.right_click(trigger).unwrap();
    assert_eq!(
        app.screen().accessibility_state(person).unwrap().checked,
        Some(Checked::True)
    );
}

#[component]
fn NotePreview() -> impl IntoElement {
    view()
        .p_4()
        .items_center()
        .child(docs::native_examples::context_menu_preview_example())
}

#[test]
fn preview_is_hidden_until_open_and_has_an_independent_action() {
    let mut app = start(Root::of::<NotePreview>(), 920.0);
    let trigger = "id:note-trigger";
    let item = "role:menuitem[Pin note]";
    assert!(!app.shows("Design review"));
    app.right_click(trigger).unwrap();
    app.wait_for("Design review").unwrap();
    app.wait_for(item).unwrap();
    app.press("role:button[Open note]").unwrap();
    app.wait_for("Opened note").unwrap();
    app.wait_for_gone(item, Duration::from_secs(2)).unwrap();
    app.right_click(trigger).unwrap();
    app.press(item).unwrap();
    app.wait_for("Pinned note").unwrap();
    app.wait_for_gone("Design review", Duration::from_secs(2))
        .unwrap();
}

#[test]
fn keyboard_navigation_skips_preview_and_dismisses_both_surfaces() {
    let mut app = start(Root::of::<NotePreview>(), 920.0);
    app.press_key("tab").unwrap();
    app.press_key("shift+f10").unwrap();
    app.wait_for("Design review").unwrap();
    app.press_key("escape").unwrap();
    app.wait_for_gone("Design review", Duration::from_secs(2))
        .unwrap();
    app.press_key("shift+f10").unwrap();
    app.wait_for("role:menuitem[Pin note]").unwrap();
    app.press_key("enter").unwrap();
    app.wait_for("Pinned note").unwrap();
}

#[test]
fn pointer_preview_starts_without_an_action_and_arrows_enter_from_either_end() {
    let mut app = start(Root::of::<NotePreview>(), 920.);
    for (key, result) in [("up", "Archived note"), ("down", "Pinned note")] {
        app.right_click("id:note-trigger").unwrap();
        app.wait_for("role:menuitem[Pin note]").unwrap();
        app.press_key("enter").unwrap();
        app.press_key(key).unwrap();
        app.press_key("enter").unwrap();
        app.wait_for(result).unwrap();
        app.wait_for_gone("Design review", Duration::from_secs(2))
            .unwrap();
    }
}

#[test]
fn touch_scrolling_cancels_preview_and_a_hold_opens_it() {
    use nsh_testing::{TouchAction, TouchPointer};
    let mut app = start(Root::of::<NotePreview>(), 390.0);
    let down = TouchAction::Down {
        target: "id:note-trigger".into(),
        position: Some(point(px(20.0), px(16.0))),
    };
    let hold = TouchAction::Pause {
        duration: Some(Duration::from_millis(550)),
    };
    app.touch(&[TouchPointer::new(
        1,
        vec![
            down.clone(),
            TouchAction::Move {
                position: point(px(20.0), px(55.0)),
            },
            hold.clone(),
            TouchAction::Up,
        ],
    )])
    .unwrap();
    assert!(!app.shows("Design review"));
    app.touch(&[TouchPointer::new(2, vec![down, hold, TouchAction::Up])])
        .unwrap();
    app.wait_for("Design review").unwrap();
    app.press("role:menuitem[Archive note]").unwrap();
    app.wait_for("Archived note").unwrap();
}

#[test]
fn ios_makes_the_preview_on_demand_and_routes_system_events() {
    use nsh_core::{EventKind, EventPayload, ViewKind};
    use nsh_testing::{TouchAction, TouchPointer};
    let mut config = EngineConfig::new(Root::of::<NotePreview>());
    config.viewport = Size::new(px(390.0), px(844.0));
    config.environment.os = Os::Ios;
    config.environment.idiom = Idiom::Phone;
    let mut app = Headless::start(config).unwrap();
    app.first_render().unwrap();
    let native = app
        .screen()
        .layout_nodes()
        .into_iter()
        .find(|node| node.kind == ViewKind::Native)
        .unwrap()
        .id;
    let preview = |app: &Headless| {
        app.screen()
            .layout_nodes()
            .into_iter()
            .find(|node| node.test_id.as_deref() == Some("note-preview"))
    };
    assert!(preview(&app).is_none());
    app.touch(&[TouchPointer::new(
        1,
        vec![TouchAction::Down {
            target: "id:note-trigger".into(),
            position: None,
        }],
    )])
    .unwrap();
    let bounds = preview(&app).unwrap().bounds;
    assert!(bounds.size.width.0 > 0.0 && bounds.size.height.0 > 0.0);
    let event = |app: &mut Headless, name: &'static str, data| {
        app.engine().control().dispatch_event(
            native,
            EventKind::NativeEvent,
            EventPayload::Native {
                name: name.into(),
                data,
            },
        );
        app.settle();
    };
    event(&mut app, "open", serde_json::json!("touch"));
    app.touch(&[TouchPointer::new(1, vec![TouchAction::Cancel])])
        .unwrap();
    assert!(preview(&app).is_some());
    assert_eq!(app.screen().count("role:menuitem[Pin note]"), Ok(0));
    event(&mut app, "previewPress", serde_json::Value::Null);
    event(&mut app, "close", serde_json::Value::Null);
    app.wait_for("Opened note").unwrap();
    event(&mut app, "open", serde_json::json!("touch"));
    event(&mut app, "select", serde_json::json!("1"));
    app.wait_for("Archived note").unwrap();
}

#[component]
fn PositionedPreview() -> impl IntoElement {
    components::rsx! {
        <ContextMenu placement={Placement::Bottom}>
            <ContextMenuPreview>
                <Text>Note contents</Text>
            </ContextMenuPreview>
            <ContextMenuTrigger testID="positioned-trigger" class="p-4">
                <Text>Note</Text>
            </ContextMenuTrigger>
            <ContextMenuItem>Archive</ContextMenuItem>
        </ContextMenu>
    }
}

#[test]
fn positioned_preview_supports_sibling_slots_in_either_order() {
    let mut app = start(Root::of::<PositionedPreview>(), 920.0);
    app.right_click("id:positioned-trigger").unwrap();
    app.wait_for("Note contents").unwrap();
    app.press("role:menuitem[Archive]").unwrap();
    app.wait_for_gone("Note contents", Duration::from_secs(2))
        .unwrap();
}

#[test]
fn phone_sheet_keeps_the_preview_above_the_actions() {
    use nsh_testing::{TouchAction, TouchPointer};
    let mut config = EngineConfig::new(Root::of::<NotePreview>());
    config.viewport = Size::new(px(390.0), px(844.0));
    config.environment.os = Os::Android;
    config.environment.idiom = Idiom::Phone;
    config.environment.reduce_motion = true;
    let mut app = Headless::start(config).unwrap();
    app.first_render().unwrap();
    app.touch(&[TouchPointer::new(
        1,
        vec![
            TouchAction::Down {
                target: "id:note-trigger".into(),
                position: None,
            },
            TouchAction::Pause {
                duration: Some(Duration::from_millis(550)),
            },
            TouchAction::Up,
        ],
    )])
    .unwrap();
    app.wait_for("role:menuitem[Pin note]").unwrap();
    let bounds = app
        .screen()
        .layout_nodes()
        .into_iter()
        .find(|node| node.test_id.as_deref() == Some("note-preview"))
        .unwrap()
        .bounds;
    assert!(
        (bounds.origin.x.0 + bounds.size.width.0 / 2.0 - 195.0).abs() <= 1.0,
        "{bounds:?}"
    );
    let trigger = app
        .screen()
        .layout_nodes()
        .into_iter()
        .find(|node| node.test_id.as_deref() == Some("note-trigger"))
        .unwrap()
        .bounds;
    let menu = app
        .screen()
        .layout_nodes()
        .into_iter()
        .find(|node| node.test_id.as_deref() == Some("context-menu-actions"))
        .unwrap()
        .bounds;
    app.press("role:menuitem[Pin note]").unwrap();
    app.wait_for("Pinned note").unwrap();
    app.touch(&[TouchPointer::new(
        2,
        vec![
            TouchAction::Down {
                target: "id:note-trigger".into(),
                position: None,
            },
            TouchAction::Pause {
                duration: Some(Duration::from_millis(550)),
            },
            TouchAction::Move {
                position: point(
                    menu.origin.x - trigger.origin.x + px(50.),
                    menu.origin.y - trigger.origin.y + px(54.),
                ),
            },
            TouchAction::Up,
        ],
    )])
    .unwrap();
    app.wait_for("Archived note").unwrap();
}

#[component]
fn BottomPreview() -> impl IntoElement {
    view()
        .pt(px(730.))
        .items_center()
        .child(docs::native_examples::context_menu_preview_example())
}

#[test]
fn phone_preview_shifts_up_only_enough_to_fit_its_actions() {
    let mut config = EngineConfig::new(Root::of::<BottomPreview>());
    config.viewport = Size::new(px(390.), px(844.));
    config.environment.os = Os::Android;
    config.environment.idiom = Idiom::Phone;
    config.environment.reduce_motion = true;
    config.clock = nsh_engine::Clock::manual(std::time::UNIX_EPOCH);
    let mut app = Headless::start(config).unwrap();
    app.first_render().unwrap();
    app.pause_clock().unwrap();
    app.long_press("id:note-trigger").unwrap();
    app.wait_for("role:menuitem[Pin note]").unwrap();
    app.run_for(Duration::from_millis(100)).unwrap();
    let menu = app
        .screen()
        .layout_nodes()
        .into_iter()
        .find(|n| n.test_id.as_deref() == Some("context-menu-actions"))
        .unwrap()
        .bounds;
    assert!(
        (menu.origin.y.0 + menu.size.height.0 - (844. - 24.)).abs() <= 1.,
        "{menu:?}"
    );
}

#[test]
fn preview_respects_asymmetric_side_insets() {
    for (left, right) in [(52., 12.), (12., 52.)] {
        let mut config = EngineConfig::new(Root::of::<NotePreview>());
        config.viewport = Size::new(px(390.), px(844.));
        config.environment.os = Os::Android;
        config.environment.idiom = Idiom::Phone;
        config.environment.safe_area.left = px(left);
        config.environment.safe_area.right = px(right);
        config.environment.reduce_motion = true;
        config.clock = nsh_engine::Clock::manual(std::time::UNIX_EPOCH);
        let mut app = Headless::start(config).unwrap();
        app.first_render().unwrap();
        app.pause_clock().unwrap();
        app.long_press("id:note-trigger").unwrap();
        app.wait_for("role:menuitem[Pin note]").unwrap();
        app.run_for(Duration::from_millis(100)).unwrap();
        for id in ["note-preview", "context-menu-actions"] {
            let rect = app
                .screen()
                .layout_nodes()
                .into_iter()
                .find(|node| node.test_id.as_deref() == Some(id))
                .unwrap()
                .bounds;
            assert!((rect.origin.x.0 - left - 24.).abs() <= 1., "{id}: {rect:?}");
            assert!(
                (rect.origin.x.0 + rect.size.width.0 + right + 24. - 390.).abs() <= 1.,
                "{id}: {rect:?}"
            );
        }
    }
}

#[test]
fn preview_geometry_expands_and_returns_to_the_trigger() {
    for os in [Os::Web, Os::Windows, Os::Linux] {
        check_preview_geometry(os, Idiom::Desktop, 920.);
    }
}

#[test]
fn phone_preview_expands_and_returns_to_the_trigger() {
    for os in [Os::Android, Os::Ios] {
        check_preview_geometry(os, Idiom::Phone, 390.);
    }
}

// Simple iOS actions use UIKit. Include a custom row to exercise the overlay.
#[component]
fn CustomAnchoredPreview() -> impl IntoElement {
    use components::context_menu::ContextMenuPreview;
    let status = signal("Hold to preview");
    view()
        .pt(px(400.))
        .items_center()
        .child(
            ContextMenu::new(view().test_id("note-trigger").p_2().child(text("Notes")))
                .preview(
                    ContextMenuPreview::new()
                        .test_id("note-preview")
                        .on_press(move || status.set("Opened note"))
                        .child(|| view().h(px(140.)).child(text("Design review"))),
                )
                .child(view().child(text("Actions")))
                .item(ContextMenuItem::new("Pin note")),
        )
        .child(text(move || status.get()))
}

fn check_preview_geometry(os: Os, idiom: Idiom, width: f32) {
    let root = match os {
        Os::Windows | Os::Linux => nsh_testing::windowed_root::<CustomAnchoredPreview>(),
        Os::Ios | Os::Web => Root::of::<CustomAnchoredPreview>(),
        _ => Root::of::<NotePreview>(),
    };
    let mut config = EngineConfig::new(root);
    config.viewport = Size::new(px(width), px(900.0));
    config.environment.os = os;
    config.environment.idiom = idiom;
    config.environment.reduce_motion = false;
    config.clock = nsh_engine::Clock::manual(std::time::UNIX_EPOCH);
    let mut app = Headless::start(config).unwrap();
    app.first_render().unwrap();
    app.pause_clock().unwrap();
    let (send, transitions) = std::sync::mpsc::channel();
    app.observe(move |_, batch| {
        use nsh_core::{
            MountItem,
            animation::{AnimationOp, Driver},
        };
        for op in &batch.items {
            match op {
                MountItem::AnimationBindings { id, bindings } => {
                    for (_, node) in bindings {
                        let _ = send.send((Some(*id), *node, None, 0.));
                    }
                }
                MountItem::Animation(AnimationOp::Start {
                    node,
                    driver: Driver::Spring { to, .. },
                    ..
                }) => {
                    let _ = send.send((None, *node, None, *to));
                }
                MountItem::Animation(AnimationOp::Start {
                    node,
                    driver:
                        Driver::Timing {
                            duration_ms, to, ..
                        },
                    ..
                }) => {
                    let _ = send.send((None, *node, Some(*duration_ms), *to));
                }
                _ => (),
            }
        }
    });
    let bounds = |app: &mut Headless, id: &str| {
        app.screen()
            .layout_nodes()
            .into_iter()
            .find(|node| node.test_id.as_deref() == Some(id))
            .map(|node| node.bounds)
    };
    let advance = |app: &mut Headless, frames| {
        for _ in 0..frames {
            app.run_for(Duration::from_millis(17)).unwrap();
        }
    };
    let id = |app: &mut Headless| {
        app.screen()
            .layout_nodes()
            .into_iter()
            .find(|n| n.test_id.as_deref() == Some("note-preview"))
            .unwrap()
            .id
    };
    let trigger =
        bounds(&mut app, "note-trigger").unwrap_or_else(|| panic!("{os:?} missing trigger"));
    if idiom == Idiom::Phone {
        app.long_press("id:note-trigger").unwrap();
    } else {
        app.right_click("id:note-trigger").unwrap();
    }
    advance(&mut app, 8);
    let card = id(&mut app);
    let moves: Vec<_> = transitions.try_iter().collect();
    let detail = app
        .screen()
        .layout_nodes()
        .into_iter()
        .find(|n| n.test_id.as_deref() == Some("context-menu-preview-detail"))
        .unwrap()
        .id;
    assert!(bounds(&mut app, "context-menu-preview-face").is_some());
    let nodes: Vec<_> = moves
        .iter()
        .filter(|m| {
            m.0 == Some(detail)
                || (m.0 == Some(card)
                    && moves
                        .iter()
                        .any(|v| v.0.is_none() && v.1 == m.1 && v.2.is_none()))
        })
        .map(|m| m.1)
        .collect();
    assert_eq!(nodes.len(), 5, "{moves:?}");
    let targets = |moves: &Vec<_>| {
        nodes
            .iter()
            .map(|node| {
                moves
                    .iter()
                    .find_map(|&(id, n, ms, to)| {
                        (matches!(id, None) && n == *node).then_some((ms, to))
                    })
                    .unwrap()
            })
            .collect::<Vec<_>>()
    };
    let opening = targets(&moves);
    assert_eq!(opening.iter().filter(|m| m.0.is_none()).count(), 4);
    assert!(opening.contains(&(Some(280.), 1.)));
    advance(&mut app, 23);
    assert_eq!(id(&mut app), card);
    let destination = bounds(&mut app, "note-preview").unwrap();
    assert_ne!(trigger.origin, destination.origin);
    if os != Os::Android {
        let actions = bounds(&mut app, "context-menu-actions").unwrap();
        let center = trigger.origin.y.0 + trigger.size.height.0 / 2.;
        let bottom = actions.origin.y.0 + actions.size.height.0;
        let x = trigger.origin.x.0 + trigger.size.width.0 / 2.;
        assert!((destination.origin.x.0 + destination.size.width.0 / 2. - x).abs() <= 1.);
        assert!((center - (destination.origin.y.0 + bottom) / 2.).abs() <= 1.);
        assert!(destination.origin.y.0 + destination.size.height.0 / 2. < center);
    }
    if idiom == Idiom::Phone {
        app.press_at("id:context-menu-preview-backdrop", point(px(12.), px(120.)))
            .unwrap();
    } else {
        app.press_key("escape").unwrap();
    }
    advance(&mut app, 6);
    assert_eq!(id(&mut app), card);
    // The trigger may have been resized during the interaction.
    let trigger =
        bounds(&mut app, "note-trigger").unwrap_or_else(|| panic!("{os:?} missing trigger"));
    let closing = targets(&transitions.try_iter().collect());
    assert!(closing.iter().all(|m| m.0 == Some(220.)));
    for ratio in [
        trigger.size.width.0 / destination.size.width.0,
        trigger.size.height.0 / destination.size.height.0,
    ] {
        assert!(
            closing.iter().any(|m| (m.1 - ratio).abs() < 0.001),
            "{trigger:?} {destination:?} {closing:?}"
        );
    }
    advance(&mut app, 22);
    assert!(bounds(&mut app, "note-preview").is_none());
    if idiom == Idiom::Phone {
        app.long_press("id:note-trigger").unwrap();
        advance(&mut app, 32);
        app.press("id:note-preview").unwrap();
        advance(&mut app, 4);
        assert!(!app.shows("Opened note"));
        assert!(bounds(&mut app, "note-preview").is_some());
        advance(&mut app, 20);
        assert!(app.shows("Opened note"));
        assert!(bounds(&mut app, "note-preview").is_none());
    }
}

#[test]
fn closing_mid_lift_cancels_the_opening_animation() {
    let mut config = EngineConfig::new(Root::of::<NotePreview>());
    config.viewport = Size::new(px(920.0), px(900.0));
    config.environment.os = Os::Web;
    config.environment.idiom = Idiom::Desktop;
    config.environment.reduce_motion = false;
    config.clock = nsh_engine::Clock::manual(std::time::UNIX_EPOCH);
    let mut app = Headless::start(config).unwrap();
    app.first_render().unwrap();
    app.pause_clock().unwrap();
    app.right_click("id:note-trigger").unwrap();
    for _ in 0..8 {
        app.run_for(Duration::from_millis(17)).unwrap();
    }
    assert!(
        app.screen()
            .layout_nodes()
            .iter()
            .any(|n| n.test_id.as_deref() == Some("note-preview"))
    );
    app.press_key("escape").unwrap();
    for _ in 0..30 {
        app.run_for(Duration::from_millis(17)).unwrap();
    }
    assert!(
        !app.screen()
            .layout_nodes()
            .iter()
            .any(|n| n.test_id.as_deref() == Some("note-preview"))
    );
    assert!(!app.shows("Design review"));
    app.right_click("id:note-trigger").unwrap();
    for _ in 0..30 {
        app.run_for(Duration::from_millis(17)).unwrap();
    }
    assert!(app.shows("Design review"));
    assert_eq!(app.screen().count("id:note-preview"), Ok(1));
    assert_eq!(app.screen().count("id:context-menu-preview-layer"), Ok(1));

    // Reopening may interrupt the transition but must not discard a press.
    app.press("id:note-preview").unwrap();
    app.run_for(Duration::from_millis(68)).unwrap();
    assert!(!app.shows("Opened note"));
    app.right_click("id:note-trigger").unwrap();
    for _ in 0..30 {
        app.run_for(Duration::from_millis(17)).unwrap();
    }
    assert!(app.shows("Opened note"));
    assert_eq!(app.screen().count("id:note-preview"), Ok(1));
}

#[component]
fn LongPreview() -> impl IntoElement {
    use components::context_menu::ContextMenuPreview;
    (0..40).fold(
        ContextMenu::new(view().test_id("long-trigger").child(text("Notes")))
            .preview(
                ContextMenuPreview::new()
                    .test_id("long-preview")
                    .child(|| text("Preview")),
            )
            .child(view().test_id("first-row").child(text("Actions"))),
        |menu, _| menu.item(ContextMenuItem::new("Item")),
    )
}

#[test]
fn only_actions_scroll() {
    let mut app = start(Root::of::<LongPreview>(), 640.);
    app.right_click("id:long-trigger").unwrap();
    app.wait_for("id:long-preview").unwrap();
    let bounds = |app: &mut Headless, id: &str| {
        app.screen()
            .layout_nodes()
            .into_iter()
            .find(|n| n.test_id.as_deref() == Some(id))
            .unwrap()
            .bounds
    };
    let before = bounds(&mut app, "long-preview");
    let viewport = bounds(&mut app, "context-menu-scroll");
    assert!(viewport.origin.y >= before.origin.y + before.size.height);
    assert!(viewport.origin.y + viewport.size.height <= px(900.));
    let row = bounds(&mut app, "first-row");
    app.scroll("id:context-menu-scroll", px(240.)).unwrap();
    assert!(bounds(&mut app, "first-row").origin.y < row.origin.y);
    assert_eq!(bounds(&mut app, "long-preview"), before);
}

#[component]
fn ChildPreview() -> impl IntoElement {
    use components::context_menu::ContextMenuPreview;
    ContextMenu::new(view().test_id("child-trigger").child(text("Notes")))
        .child(ContextMenuItem::new("Keep").close_on_select(false))
        .children([
            ContextMenuItem::new("Disabled").disabled(true),
            ContextMenuItem::new("Stay").close_on_select(false),
            ContextMenuItem::new("Close"),
        ])
        .preview(
            ContextMenuPreview::new()
                .test_id("child-preview")
                .child(|| text("Preview")),
        )
}

#[test]
fn preview_children_respect_selection_and_keyboard_navigation() {
    let mut app = start(Root::of::<ChildPreview>(), 900.);
    app.right_click("id:child-trigger").unwrap();
    app.wait_for("role:menuitem[Keep]").unwrap();
    // From the neutral menu, Down enters Keep, Tab skips Disabled to Stay.
    app.press_key("down").unwrap();
    app.press_key("enter").unwrap();
    app.wait_for("id:child-preview").unwrap();
    app.press_key("tab").unwrap();
    app.press_key("down").unwrap();
    app.press_key("enter").unwrap();
    app.wait_for_gone("id:child-preview", Duration::from_secs(2))
        .unwrap();
    app.right_click("id:child-trigger").unwrap();
    app.wait_for("role:menuitem[Close]").unwrap();
    app.press("role:menuitem[Close]").unwrap();
    app.wait_for_gone("id:child-preview", Duration::from_secs(2))
        .unwrap();
}
