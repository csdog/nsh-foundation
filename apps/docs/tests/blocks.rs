use std::time::Duration;

use docs::App;
use nsh_core::{
    EventKind, EventPayload, Size,
    element::Root,
    platform::{Idiom, Os},
    prelude::*,
};
use nsh_engine::EngineConfig;
use nsh_testing::{Headless, TouchAction, TouchPointer};

#[test]
fn component_search_can_navigate_out_of_blocks() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1000.0));
    let mut app = Headless::start_at_page(config, "https://foundation.test/blocks/signup").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:blocks-gallery").unwrap();
    app.press("role:button[Search components]").unwrap();
    app.type_text(
        "role:dialog[Command Palette] >> label:Search components",
        "switch",
    )
    .unwrap();
    app.press_key("enter").unwrap();
    app.wait_for("id:switch-docs-scroll").unwrap();
    assert_eq!(
        app.browser().url(),
        Some("https://foundation.test/docs/components/switch")
    );
}

#[test]
fn blocks_refresh_resets_example_and_preserves_preview_size() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1000.0));
    let mut app = Headless::start_at_page(config, "https://foundation.test/blocks/signup").unwrap();
    app.first_render().unwrap();
    let toolbar = "id:signup-01 >> id:blocks-example-toolbar";
    let preview = "id:signup-01 >> id:blocks-preview-surface";
    let phone = format!("{toolbar} >> role:button[Phone]");
    let preview_width = |app: &Headless| {
        app.screen()
            .layout_nodes()
            .into_iter()
            .find(|node| node.test_id.as_deref() == Some("blocks-preview-surface"))
            .unwrap()
            .bounds
            .size
            .width
    };
    app.press(&phone).unwrap();
    assert_eq!(preview_width(&app), px(390.0));
    app.press(&format!("{preview} >> role:button[Sign up with Google]"))
        .unwrap();
    app.wait_for("This preview does not connect to Google.")
        .unwrap();

    app.press(&format!("{toolbar} >> role:button[Refresh Preview]"))
        .unwrap();
    app.wait_for(&format!("{preview} >> role:button[Sign up with Google]"))
        .unwrap();
    assert!(!app.shows("This preview does not connect to Google."));
    assert_eq!(preview_width(&app), px(390.0));
    app.press(&format!("{toolbar} >> role:link[Open in New Tab]"))
        .unwrap();
    app.press(&format!("{toolbar} >> role:link[Open in v0]"))
        .unwrap();
    assert_eq!(
        app.screen().opened_urls(),
        &[
            "https://ui.shadcn.com/view/new-york-v4/signup-01",
            "https://v0.dev/chat/api/open?url=https://ui.shadcn.com/r/styles/new-york-v4/signup-01.json",
        ]
    );
}

#[test]
fn dashboard_block_opens_in_a_standalone_preview() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1700.0));
    let url = "https://foundation.test/blocks?preview=dashboard-01";
    let mut app = Headless::start_at_page(config, url).unwrap();
    app.first_render().unwrap();
    app.wait_for("id:blocks-native-dashboard").unwrap();
    assert!(!app.shows("id:blocks-gallery"));
    app.press("role:button[Toggle dashboard sidebar]").unwrap();
    assert!(!app.shows("role:navigation[Dashboard sidebar]"));
    app.press("role:button[Toggle dashboard sidebar]").unwrap();
    app.wait_for("role:navigation[Dashboard sidebar]").unwrap();
    app.press("role:button[Last 7 days]").unwrap();
    app.wait_for("Page 1 of 7").unwrap();
    app.press("role:button[Go to last page]").unwrap();
    app.wait_for("Page 7 of 7").unwrap();
    app.press("role:button[Go to first page]").unwrap();
    app.wait_for("Page 1 of 7").unwrap();
    app.press("role:button[Open menu] >> nth=0").unwrap();
    app.wait_for("role:menuitem[Make a copy]").unwrap();
    app.press("role:menuitem[Make a copy]").unwrap();
    app.wait_for_gone("role:menu", Duration::from_secs(2))
        .unwrap();
    assert!(app.shows("Cover page"));
    assert_eq!(app.browser().url(), Some(url));
}

#[test]
fn dashboard_visitor_period_stays_selected_across_viewport_changes() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(760.0), px(1000.0));
    config.environment.os = Os::Web;
    let mut app = Headless::start_at_page(
        config,
        "https://foundation.test/blocks?preview=dashboard-01",
    )
    .unwrap();
    app.first_render().unwrap();
    let trigger = "role:combobox[Visitor period]";
    let three_months = "role:option[Last 3 months]";
    let thirty_days = "role:option[Last 30 days]";
    let seven_days = "role:option[Last 7 days]";

    app.press(trigger).unwrap();
    app.wait_for(seven_days).unwrap();
    assert_eq!(app.screen().selected(seven_days), Ok(true));
    app.press_key("escape").unwrap();

    app.set_viewport(Size::new(px(805.0), px(1000.0))).unwrap();
    app.press(trigger).unwrap();
    app.wait_for(three_months).unwrap();
    assert_eq!(app.screen().selected(three_months), Ok(true));
    assert_eq!(app.screen().selected(seven_days), Ok(false));
    app.press(thirty_days).unwrap();

    app.set_viewport(Size::new(px(760.0), px(1000.0))).unwrap();
    app.press(trigger).unwrap();
    app.wait_for(thirty_days).unwrap();
    assert_eq!(app.screen().selected(thirty_days), Ok(true));
}

#[test]
fn dashboard_phone_web_row_menu_stays_anchored_to_the_button() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(390.0), px(2050.0));
    config.environment.os = Os::Web;
    config.environment.idiom = Idiom::Phone;
    let mut app = Headless::start_at_page(
        config,
        "https://foundation.test/blocks?preview=dashboard-01",
    )
    .unwrap();
    app.first_render().unwrap();
    let viewport = "id:data-table-viewport";
    let trigger = "role:button[Open menu] >> nth=0";
    let panel = "id:blocks-dashboard-row-menu";
    app.wait_for(viewport).unwrap();
    app.wheel(viewport, Point::new(px(660.0), px(0.0))).unwrap();
    app.press(trigger).unwrap();
    app.wait_for(panel).unwrap();
    let screen = app.screen();
    let trigger = screen.press_target(trigger).unwrap().unwrap();
    let layout = screen.layout_nodes();
    let menu = layout
        .iter()
        .find(|node| node.test_id.as_deref() == Some("blocks-dashboard-row-menu"))
        .unwrap()
        .bounds;
    let anchor = layout
        .iter()
        .find(|node| node.id == trigger)
        .unwrap()
        .bounds;
    assert_eq!(menu.size.width, px(128.0));
    assert_eq!(
        menu.origin.y,
        anchor.origin.y + anchor.size.height + px(4.0)
    );
    assert_eq!(
        menu.origin.x + menu.size.width,
        anchor.origin.x + anchor.size.width
    );
    app.press_key("escape").unwrap();
    app.wait_for_gone(panel, Duration::from_secs(2)).unwrap();
    app.press_key("enter").unwrap();
    app.wait_for(panel).unwrap();

    let outside = TouchAction::Down {
        target: "id:blocks-native-dashboard".into(),
        position: Some(point(px(2.0), px(2.0))),
    };
    app.touch(&[TouchPointer::new(1, vec![outside, TouchAction::Up])])
        .unwrap();
    app.wait_for_gone(panel, Duration::from_secs(2)).unwrap();
    app.press_key("enter").unwrap();
    app.wait_for(panel).unwrap();
}

#[test]
fn dashboard_drag_moves_the_selected_document_with_its_selection() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1700.0));
    config.environment.os = Os::Web;
    config.environment.idiom = Idiom::Desktop;
    let mut app = Headless::start_at_page(
        config,
        "https://foundation.test/blocks?preview=dashboard-01",
    )
    .unwrap();
    app.first_render().unwrap();
    let first = "role:table[Dashboard documents] >> role:row >> nth=1";
    let second = "role:table[Dashboard documents] >> role:row >> nth=2";
    let select = "role:checkbox[Select row]";
    let handle = format!("{first} >> role:button[Drag to reorder]");
    app.wait_for(&format!("{first} >> text:Cover page"))
        .unwrap();
    app.press(&format!("{first} >> {select}")).unwrap();
    app.drag(&handle, point(px(0.0), px(53.0)), Default::default())
        .unwrap();
    app.wait_for(&format!("{second} >> text:Cover page"))
        .unwrap();
    assert_eq!(
        app.screen()
            .accessibility_state(&format!("{second} >> {select}"))
            .unwrap()
            .checked,
        Some(nsh_core::Checked::True)
    );
}

#[test]
fn dashboard_document_edits_follow_records_across_pages_and_reordering() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1700.0));
    config.environment.os = Os::Web;
    config.environment.idiom = Idiom::Desktop;
    let mut app = Headless::start_at_page(
        config,
        "https://foundation.test/blocks?preview=dashboard-01",
    )
    .unwrap();
    app.first_render().unwrap();
    let rows = "role:table[Dashboard documents] >> role:row";
    let target = format!("{rows} >> nth=1 >> label:Target");
    let reviewer = format!("{rows} >> nth=8 >> role:combobox[Reviewer]");
    app.type_text(&target, "0").unwrap();
    app.press(&reviewer).unwrap();
    app.press("role:option[Jamik Tashpulatov]").unwrap();
    app.press("role:button[Go to next page]").unwrap();
    app.press("role:button[Go to previous page]").unwrap();
    assert_eq!(app.screen().input_text(&target).unwrap(), Some("180"));
    app.wait_for(&format!("{rows} >> nth=8 >> text:Jamik Tashpulatov"))
        .unwrap();
    app.drag(
        &format!("{rows} >> nth=1 >> role:button[Drag to reorder]"),
        point(px(0.0), px(53.0)),
        Default::default(),
    )
    .unwrap();
    let moved = format!("{rows} >> nth=2");
    app.wait_for(&format!("{moved} >> text:Cover page"))
        .unwrap();
    assert_eq!(
        app.screen()
            .input_text(&format!("{moved} >> label:Target"))
            .unwrap(),
        Some("180")
    );
}

#[test]
fn dashboard_reviewer_tab_moves_focus_out_of_the_open_list() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1700.0));
    config.environment.os = Os::Web;
    config.environment.idiom = Idiom::Desktop;
    let mut app = Headless::start_at_page(
        config,
        "https://foundation.test/blocks?preview=dashboard-01",
    )
    .unwrap();
    app.first_render().unwrap();
    let reviewer = "role:row >> nth=8 >> role:combobox[Reviewer]";
    let list = "id:blocks-dashboard-reviewer-popup";
    let target = app.screen().press_target(reviewer).unwrap().unwrap();
    for shift in [false, true] {
        app.press(reviewer).unwrap();
        app.wait_for(list).unwrap();
        // The headless Web adapter advances Tab but doesn't emit raw key events.
        let mut event = KeyEvent::default();
        event.key = "Tab".into();
        event.modifiers.shift = shift;
        app.engine()
            .control()
            .dispatch_event(target, EventKind::KeyDown, EventPayload::Key(event));
        app.press_key(if shift { "shift+tab" } else { "tab" })
            .unwrap();
        app.wait_for_gone(list, Duration::from_secs(2)).unwrap();
        app.press_key("enter").unwrap();
        assert!(!app.shows(list));
    }
}

#[test]
fn blocks_code_copies_the_selected_registry_file() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1000.0));
    let mut app = Headless::start_at_page(config, "https://foundation.test/blocks/signup").unwrap();
    app.first_render().unwrap();
    let toolbar = "id:signup-01 >> id:blocks-example-toolbar";
    app.press(&format!("{toolbar} >> role:button[Code]"))
        .unwrap();
    app.wait_for("app/signup/page.tsx").unwrap();
    app.press("id:blocks-code-files >> role:button[signup-form.tsx]")
        .unwrap();
    app.wait_for("components/signup-form.tsx").unwrap();
    app.press("id:blocks-code-editor >> role:button[Copy]")
        .unwrap();
    let copied = app.screen().clipboard().unwrap();
    assert!(copied.contains("export function SignupForm("));
    assert!(copied.starts_with("import { Button }"));
}

#[test]
fn gallery_caption_reflows_without_shortening_the_link_label() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(390.0), px(1000.0));
    let mut app = Headless::start_at_page(config, "https://foundation.test/blocks/signup").unwrap();
    app.first_render().unwrap();
    let link = "id:signup-02 >> role:link[A two column signup page with a cover image]";
    app.wait_for(link).unwrap();
    let caption = |app: &Headless| {
        app.screen()
            .layout_nodes()
            .iter()
            .filter_map(|node| node.text.as_ref())
            .find(|label| label.text.text.starts_with("A two column"))
            .unwrap()
            .text
            .text
            .clone()
    };
    let shortened = caption(&app);
    let full = "A two column signup page with a cover image.";
    assert!(full.starts_with(&format!("{} ", shortened.strip_suffix('…').unwrap())));
    app.set_viewport(Size::new(px(760.0), px(1000.0))).unwrap();
    app.wait_for(&format!("text:{full}")).unwrap();
    assert_eq!(caption(&app), full);
    assert_eq!(app.screen().count(link), Ok(1));
}

#[test]
fn blocks_gallery_uses_thumbnail_links_below_desktop_breakpoint() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1023.0), px(1000.0));
    let mut app = Headless::start_at_page(config, "https://foundation.test/blocks/signup").unwrap();
    app.first_render().unwrap();
    let thumbnail = "id:signup-01 >> role:link[A simple signup form]";
    app.wait_for(thumbnail).unwrap();
    assert!(!app.shows("id:blocks-example-toolbar"));
    app.press(thumbnail).unwrap();
    assert_eq!(
        app.screen().opened_urls(),
        &["https://ui.shadcn.com/view/new-york-v4/signup-01"]
    );
}

#[test]
fn blocks_preview_toolbar_fits_at_desktop_breakpoint() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1024.0), px(1000.0));
    let mut app = Headless::start_at_page(config, "https://foundation.test/blocks/signup").unwrap();
    app.first_render().unwrap();
    let toolbar = "id:signup-01 >> id:blocks-example-toolbar";
    let link = format!("{toolbar} >> role:link[Open in v0]");
    app.wait_for(&link).unwrap();
    let screen = app.screen();
    let link_id = screen.press_target(&link).unwrap().unwrap();
    let layout = screen.layout_nodes();
    let link = layout.iter().find(|node| node.id == link_id).unwrap();
    let toolbar = layout
        .iter()
        .find(|node| node.test_id.as_deref() == Some("blocks-example-toolbar"))
        .unwrap();
    assert!(
        link.bounds.origin.x + link.bounds.size.width
            <= toolbar.bounds.origin.x + toolbar.bounds.size.width
    );
}

#[test]
fn project_sidebar_expands_workspaces_and_calendars_independently() {
    let address = "https://foundation.test/blocks/sidebar?preview=sidebar-15";
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1000.0));
    let mut app = Headless::start_at_page(config, address).unwrap();
    app.first_render().unwrap();
    app.wait_for("id:blocks-projects-calendar").unwrap();
    app.press("role:button[Personal Life Management]").unwrap();
    app.wait_for("Daily Journal & Reflection").unwrap();
    app.press("role:button[Daily Journal & Reflection]")
        .unwrap();
    app.press("role:checkbox[Personal]").unwrap();
    app.press("role:button[New Calendar]").unwrap();
    app.wait_for("Untitled calendar").unwrap();
    app.press("role:button[Toggle sidebar]").unwrap();
    assert_eq!(app.screen().count("id:blocks-projects-navigation"), Ok(0));
    app.wait_for("id:blocks-projects-calendar").unwrap();
    assert_eq!(app.browser().url(), Some(address));
    assert!(app.screen().opened_urls().is_empty());
}

#[test]
fn workspace_sidebar_content_fills_the_viewport_above_the_bottom_inset() {
    let address = "https://foundation.test/blocks/sidebar?preview=sidebar-07";
    for viewport_height in [900.0, 1000.0] {
        let mut config = EngineConfig::new(Root::of::<App>());
        config.viewport = Size::new(px(1440.0), px(viewport_height));
        let mut app = Headless::start_at_page(config, address).unwrap();
        app.first_render().unwrap();
        app.wait_for("id:blocks-sidebar-content").unwrap();

        let content_height = |app: &Headless| {
            app.screen()
                .layout_nodes()
                .iter()
                .find(|node| node.test_id.as_deref() == Some("blocks-sidebar-content"))
                .unwrap()
                .bounds
                .size
                .height
        };
        assert_eq!(content_height(&app), px(viewport_height - 64.0));
        app.press("role:button[Toggle sidebar]").unwrap();
        assert_eq!(content_height(&app), px(viewport_height - 48.0));
    }
}

#[test]
fn inbox_sidebar_filters_samples_and_folders_without_navigating() {
    let address = "https://foundation.test/blocks/sidebar?preview=sidebar-09";
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1000.0));
    let mut app = Headless::start_at_page(config, address).unwrap();
    app.first_render().unwrap();
    app.wait_for("id:blocks-inbox-fixture").unwrap();
    app.wait_for("Meeting Tomorrow").unwrap();
    app.type_text("label:Search messages", "budget").unwrap();
    app.wait_for("Re: Question about Budget").unwrap();
    assert!(!app.shows("Meeting Tomorrow"));
    app.press("role:button[Toggle sidebar]").unwrap();
    assert_eq!(app.screen().count("id:blocks-inbox-message-list"), Ok(0));
    app.press("role:button[Sent]").unwrap();
    app.wait_for("Re: Question about Budget").unwrap();
    assert_eq!(app.browser().url(), Some(address));
    assert!(app.screen().opened_urls().is_empty());
}

#[test]
fn settings_dialog_preview_uses_local_navigation_and_can_be_reopened() {
    let address = "https://foundation.test/blocks/sidebar?preview=sidebar-13";
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1000.0));
    let mut app = Headless::start_at_page(config, address).unwrap();
    app.first_render().unwrap();
    let dialog = "role:dialog[Settings]";
    app.wait_for(dialog).unwrap();
    assert_eq!(app.screen().count("id:blocks-gallery"), Ok(0));
    app.press("role:button[Notifications]").unwrap();
    assert_eq!(
        app.screen()
            .texts()
            .into_iter()
            .filter(|text| *text == "Notifications")
            .count(),
        2
    );
    app.press("role:button[Close]").unwrap();
    assert_eq!(app.screen().count(dialog), Ok(0));
    app.press("role:button[Open Dialog]").unwrap();
    app.wait_for(dialog).unwrap();
    assert_eq!(app.browser().url(), Some(address));
    assert!(app.screen().opened_urls().is_empty());
}

#[test]
fn auth_preview_opens_without_gallery_chrome_and_submits_locally() {
    for (id, provider) in [
        ("signup-01", Some("Google")),
        ("signup-02", Some("GitHub")),
        ("signup-03", None),
        ("signup-04", Some("Meta")),
    ] {
        let address = format!("https://foundation.test/blocks/signup?preview={id}");
        let mut config = EngineConfig::new(Root::of::<App>());
        config.viewport = Size::new(px(390.0), px(844.0));
        let mut app = Headless::start_at_page(config, &address).unwrap();
        app.first_render().unwrap();
        app.wait_for("id:blocks-auth-fixture").unwrap();
        assert_eq!(app.screen().count("id:blocks-gallery"), Ok(0));

        if id != "signup-04" {
            app.type_text("label:Full Name", "Preview Name").unwrap();
        }
        app.type_text("label:Email", "preview@example.test")
            .unwrap();
        app.type_text("label:Password", "example only").unwrap();
        app.type_text("label:Confirm Password", "example only")
            .unwrap();
        app.press("role:button[Create Account]").unwrap();
        app.wait_for("Demo complete. No credentials were sent.")
            .unwrap();
        if let Some(provider) = provider {
            app.press(&format!("role:button[Sign up with {provider}]"))
                .unwrap();
            app.wait_for(&format!("This preview does not connect to {provider}."))
                .unwrap();
        }
        if id == "signup-03" {
            app.press("text:Terms of Service").unwrap();
            app.wait_for("Terms of Service is unavailable in this preview.")
                .unwrap();
            app.press("role:button[Sign in]").unwrap();
            app.wait_for("Account navigation is unavailable in this preview.")
                .unwrap();
            app.press("text:Privacy Policy").unwrap();
            app.wait_for("Privacy Policy is unavailable in this preview.")
                .unwrap();
        }
        assert_eq!(app.browser().url(), Some(address.as_str()));
        assert!(app.screen().opened_urls().is_empty());
    }
}

#[test]
fn auth_policy_links_are_keyboard_accessible() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(390.0), px(844.0));
    let mut app = Headless::start_at_page(
        config,
        "https://foundation.test/blocks/login?preview=login-03",
    )
    .unwrap();
    app.first_render().unwrap();
    app.wait_for("id:blocks-auth-fixture").unwrap();
    for expected in [
        "Privacy Policy is unavailable in this preview.",
        "Terms of Service is unavailable in this preview.",
        "Account navigation is unavailable in this preview.",
    ] {
        app.press_key("shift+tab").unwrap();
        app.press_key("enter").unwrap();
        app.wait_for(expected).unwrap();
    }
    assert!(app.screen().opened_urls().is_empty());
}

#[test]
fn email_only_auth_preview_requires_just_an_email() {
    for (id, action) in [("login-05", "Login"), ("signup-05", "Create Account")] {
        let address = format!("https://foundation.test/blocks?preview={id}");
        let mut app =
            Headless::start_at_page(EngineConfig::new(Root::of::<App>()), &address).unwrap();
        app.first_render().unwrap();
        app.wait_for("id:blocks-auth-fixture").unwrap();
        assert_eq!(app.screen().count("label:Password"), Ok(0));
        let submit = format!("role:button[{action}]");
        app.press(&submit).unwrap();
        app.wait_for("Enter a valid email address.").unwrap();
        app.type_text("label:Email", "preview@example.test")
            .unwrap();
        app.press(&submit).unwrap();
        app.wait_for("Demo complete. No credentials were sent.")
            .unwrap();
        assert_eq!(app.browser().url(), Some(address.as_str()));
        assert!(app.screen().opened_urls().is_empty());
    }
}

#[test]
fn split_auth_preview_keeps_its_cover_in_the_right_half() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1000.0));
    let mut app = Headless::start_at_page(
        config,
        "https://foundation.test/blocks/login?preview=login-02",
    )
    .unwrap();
    app.first_render().unwrap();
    app.wait_for("id:blocks-auth-cover").unwrap();
    let cover = app
        .screen()
        .layout_nodes()
        .into_iter()
        .find(|node| node.test_id.as_deref() == Some("blocks-auth-cover"))
        .unwrap()
        .bounds;
    assert_eq!(cover.origin.x, px(720.0));
    assert_eq!(cover.size.width, px(720.0));
}

#[test]
fn mobile_blocks_chat_keeps_drafts_and_messages_in_their_own_threads() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(320.0), px(620.0));
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/#blocks").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:blocks-chat").unwrap();

    app.press("id:chat-new").unwrap();
    app.wait_for("id:relay-welcome").unwrap();
    app.type_text("label:Message", "First thread").unwrap();
    app.press("role:button[Send]").unwrap();
    app.wait_for("id:chat-reply").unwrap();
    app.type_text("label:Message", "Original draft").unwrap();
    app.press("role:button[History]").unwrap();
    app.wait_for("id:chat-history-underlay").unwrap();
    app.press("role:button[New chat]").unwrap();
    app.wait_for("id:relay-welcome").unwrap();
    app.type_text("label:Message", "Second thread").unwrap();
    app.press("role:button[Send]").unwrap();

    app.press("role:button[History]").unwrap();
    app.press("role:button[Search history]").unwrap();
    app.type_text("label:Search chats", "first").unwrap();
    let history = "role:navigation[Chat history]";
    assert_eq!(
        app.screen().count(&format!("{history} >> Second thread")),
        Ok(0)
    );
    app.press(&format!("{history} >> First thread")).unwrap();
    assert!(app.shows("First thread"));
    assert!(!app.shows("Second thread"));
    app.press("role:button[Send]").unwrap();
    app.wait_for("Original draft").unwrap();
}

#[test]
fn desktop_composer_moves_below_the_transcript_and_preserves_the_editor() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1280.0), px(900.0));
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/#blocks").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:chat-composer").unwrap();

    let composer_top = |app: &Headless| {
        app.screen()
            .layout_nodes()
            .into_iter()
            .find(|node| node.test_id.as_deref() == Some("chat-composer"))
            .unwrap()
            .bounds
            .origin
            .y
            .0
    };
    app.press("id:chat-new").unwrap();
    app.wait_for("id:relay-welcome").unwrap();
    let initial = composer_top(&app);
    assert!((260.0..580.0).contains(&initial));
    app.type_text("label:Message", "First message").unwrap();
    app.press("role:button[Send]").unwrap();
    app.wait_for("id:chat-reply").unwrap();
    assert!(composer_top(&app) > 720.0);
    app.press("role:button[Copy reply]").unwrap();
    assert_eq!(
        app.screen().clipboard().as_deref(),
        Some("Message received. This is a local chat demo.")
    );
    app.press("id:chat-new").unwrap();
    app.wait_for("id:relay-welcome").unwrap();
    assert_eq!(composer_top(&app), initial);
}

#[test]
fn stopping_a_local_reply_keeps_the_message_and_allows_another_send() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/#blocks").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:blocks-chat").unwrap();

    app.press("id:chat-new").unwrap();
    app.wait_for("id:relay-welcome").unwrap();
    app.type_text("label:Message", "Keep this message").unwrap();
    app.press("role:button[Send]").unwrap();
    app.wait_for("id:chat-pending").unwrap();
    app.press("role:button[Stop reply]").unwrap();
    app.wait(Duration::from_millis(700)).unwrap();
    assert!(app.shows("Keep this message"));
    assert_eq!(app.screen().count("id:chat-pending"), Ok(0));
    assert_eq!(app.screen().count("id:chat-reply"), Ok(0));

    app.type_text("label:Message", "Try again").unwrap();
    app.press("role:button[Send]").unwrap();
    app.wait_for("id:chat-reply").unwrap();
    assert_eq!(app.screen().count("id:chat-message"), Ok(2));
    assert_eq!(app.screen().count("id:chat-reply"), Ok(1));
}

#[test]
fn mobile_history_returns_to_the_same_chat_surface() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(390.0), px(844.0));
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/#blocks").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:chat-main-surface").unwrap();
    let position = |app: &Headless, id| {
        app.screen()
            .layout_nodes()
            .into_iter()
            .find(|node| node.test_id.as_deref() == Some(id))
            .unwrap()
            .bounds
    };
    app.type_text("label:Message", "Keep this draft").unwrap();
    app.press("role:button[History]").unwrap();
    app.wait_for("id:chat-history-underlay").unwrap();
    let panel = position(&app, "chat-history-underlay");
    let surface = position(&app, "chat-main-surface");
    assert_eq!(panel.origin.x, px(0.0));
    assert_eq!(surface.origin.x, panel.size.width);
    assert_eq!(surface.size.width, px(390.0));
    app.press("id:chat-history-return").unwrap();
    assert_eq!(app.screen().count("id:chat-history-underlay"), Ok(0));

    app.press("role:button[History]").unwrap();
    app.press_key("escape").unwrap();
    assert_eq!(app.screen().count("id:chat-history-underlay"), Ok(0));
    assert_eq!(app.screen().count("id:chat-main-surface"), Ok(1));
    app.press("role:button[Send]").unwrap();
    app.wait_for("Keep this draft").unwrap();
}

#[test]
fn mobile_history_swipes_commit_or_return_to_their_start() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(390.0), px(844.0));
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/#blocks").unwrap();
    app.first_render().unwrap();
    let edge = "id:chat-history-edge";
    let panel = "id:chat-history-underlay";
    let close = "id:chat-history-return";
    app.wait_for(edge).unwrap();

    app.drag(edge, point(px(14.0), px(0.0)), Default::default())
        .unwrap();
    assert_eq!(app.screen().count(panel), Ok(0));

    app.drag(edge, point(px(150.0), px(0.0)), Default::default())
        .unwrap();
    app.wait_for(panel).unwrap();
    assert_eq!(app.screen().count(close), Ok(1));

    app.drag(close, point(px(-14.0), px(0.0)), Default::default())
        .unwrap();
    assert_eq!(app.screen().count(panel), Ok(1));

    app.drag(close, point(px(-150.0), px(0.0)), Default::default())
        .unwrap();
    assert_eq!(app.screen().count(panel), Ok(0));
    assert_eq!(app.screen().count(edge), Ok(1));
}

#[test]
fn relay_opens_blank_and_keeps_sample_chats_in_history() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(390.0), px(844.0));
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/#blocks").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:relay-welcome").unwrap();
    assert_eq!(app.screen().count("id:chat-message"), Ok(0));
    app.press("role:button[History]").unwrap();
    app.press("role:navigation[Chat history] >> Mobile layout review")
        .unwrap();
    app.wait_for("Mobile layout review").unwrap();
    assert_eq!(app.screen().count("id:chat-message"), Ok(3));
    assert_eq!(app.screen().count("id:chat-reply"), Ok(3));

    app.press("role:button[History]").unwrap();
    app.press("role:navigation[Chat history] >> Release notes")
        .unwrap();
    app.wait_for("Draft a short release note for this iteration.")
        .unwrap();
    assert_eq!(app.screen().count("id:chat-reply"), Ok(1));

    app.press("id:chat-new").unwrap();
    app.wait_for("id:relay-welcome").unwrap();
    assert_eq!(app.screen().count("id:chat-message"), Ok(0));
}

#[test]
fn relay_is_in_the_gallery_and_opens_a_centered_new_chat() {
    for (width, height, expected_width) in [(390., 844., 366.), (1440., 900., 768.)] {
        let mut config = EngineConfig::new(Root::of::<App>());
        config.viewport = Size::new(px(width), px(height));
        config.environment.reduce_motion = true;
        let mut app = Headless::start_at_page(config, "https://foundation.test/blocks").unwrap();
        app.first_render().unwrap();
        app.wait_for("id:blocks-gallery >> id:docs-header").unwrap();
        assert_eq!(
            app.screen().count("id:docs-header >> role:button[Relay]"),
            Ok(0)
        );
        app.press("id:blocks-categories >> role:button[Relay]")
            .unwrap();
        app.wait_for("id:relay-welcome").unwrap();
        assert_eq!(
            app.browser().url(),
            Some("https://foundation.test/blocks/relay")
        );
        let field = app
            .screen()
            .layout("id:relay-prompt")
            .unwrap()
            .unwrap()
            .bounds;
        assert!(
            (field.size.width.0 - expected_width).abs() <= 1.,
            "{field:?}"
        );
        assert!(
            (field.origin.y.0 + field.size.height.0 / 2. - height / 2.).abs() < 12.,
            "{field:?}"
        );
        app.press("role:button[What can you do?]").unwrap();
        app.press("role:button[Draft an outline]").unwrap();
        app.press("role:button[Send]").unwrap();
        app.wait_for("id:chat-reply").unwrap();
    }
}

#[test]
fn chatgpt_block_moves_the_whole_page_and_preserves_conversations() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(392.), px(854.));
    config.environment.os = Os::Ios;
    config.environment.idiom = Idiom::Phone;
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/blocks").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:blocks-chatgpt").unwrap();
    app.press("id:blocks-chatgpt").unwrap();
    app.wait_for("id:blocks-chatgpt-app").unwrap();
    assert_eq!(
        app.browser().url(),
        Some("https://foundation.test/blocks/chatgpt")
    );
    let drawer = "id:chat-history-underlay";
    let edge = "id:chat-history-edge";
    let close = "id:chat-history-return";
    let main = "id:chat-main-surface";
    app.wait_for(drawer).unwrap();
    let bounds = |app: &Headless, selector| app.screen().layout(selector).unwrap().unwrap().bounds;
    let width = bounds(&app, drawer).size.width.0;
    assert!((width - 302.).abs() < 1.);
    assert!((bounds(&app, main).origin.x.0 - width).abs() < 1.);
    assert_eq!(bounds(&app, main).size.width, px(392.));
    app.drag(close, point(px(-150.), px(0.)), Default::default())
        .unwrap();
    app.wait_for(edge).unwrap();
    assert_eq!(bounds(&app, main).origin.x, px(0.));
    app.drag(edge, point(px(160.), px(0.)), Default::default())
        .unwrap();
    app.wait_for(drawer).unwrap();
    app.press("role:button[搜索]").unwrap();
    app.type_text("label:搜索聊天", "阅读").unwrap();
    app.press("role:button[整理本周阅读清单和摘要]").unwrap();
    app.wait_for(edge).unwrap();
    app.press("role:button[打开导航]").unwrap();
    app.press("id:app-new-chat").unwrap();
    app.wait_for("id:relay-welcome").unwrap();
    app.press("role:button[Blocks]").unwrap();
    app.wait_for("id:blocks-gallery").unwrap();
}
