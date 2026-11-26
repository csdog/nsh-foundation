use docs::App;
use nsh_core::{Size, element::Root, platform::Os, prelude::*};
use nsh_engine::EngineConfig;
use nsh_testing::Headless;

const SEARCH_INPUT: &str = "role:dialog[Command Palette] >> label:Search components";

fn docs(width: f32) -> Headless {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(width), px(844.0));
    config.environment.os = Os::MacOs;
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/#avatar").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:avatar-docs-scroll").unwrap();
    app
}

#[test]
fn desktop_search_shortcut_navigates_to_components() {
    let mut app = docs(1280.0);
    app.press_key("mod+k").unwrap();
    app.wait_for("role:dialog[Command Palette]").unwrap();
    app.type_text(SEARCH_INPUT, "switch").unwrap();
    app.press_key("enter").unwrap();
    app.wait_for("id:switch-docs-scroll").unwrap();
}

#[test]
fn narrow_header_keeps_search_and_external_actions_available() {
    let mut app = docs(320.0);
    app.press("role:link[GitHub]").unwrap();
    app.press("role:link[NSH Shell]").unwrap();
    assert_eq!(
        app.screen().opened_urls(),
        [
            "https://github.com/csdog/nsh-foundation",
            "https://nsh.dev/"
        ]
    );
    app.press("role:button[New]").unwrap();
    app.wait_for("id:create-scroll").unwrap();
    assert_eq!(app.browser().url(), Some("https://foundation.test/create"));
    app.browser().back().unwrap();
    app.wait_for("id:avatar-docs-scroll").unwrap();
    app.press("id:docs-menu-trigger").unwrap();
    app.press("role:button[Installation]").unwrap();
    app.wait_for("id:installation-scroll").unwrap();
    assert_eq!(
        app.browser().url(),
        Some("https://foundation.test/docs/installation")
    );
    app.press("role:button[Search components]").unwrap();
    app.type_text(SEARCH_INPUT, "drawer").unwrap();
    app.wait_for("role:option[Drawer]").unwrap();
}

#[test]
fn desktop_docs_installation_keeps_the_starter_examples() {
    let mut app = docs(1280.0);
    app.press("role:navigation[Getting Started] >> role:button[Installation]")
        .unwrap();
    app.wait_for("id:installation-scroll").unwrap();
    app.press("role:tab[Textarea]").unwrap();
    app.press("role:link[Download starter]").unwrap();
    app.press("role:link[Registry item]").unwrap();
    assert_eq!(
        app.screen().opened_urls(),
        [
            "https://foundation.test/starters/textarea.zip",
            "https://foundation.test/r/textarea.json",
        ]
    );
}

#[test]
fn desktop_new_exports_the_selected_theme_and_appearance() {
    let mut app = docs(1280.0);
    app.press("role:button[New]").unwrap();
    app.wait_for("id:create-scroll").unwrap();
    app.press("role:button[Blue]").unwrap();
    app.press("role:button[Dark]").unwrap();
    app.press("role:link[Download project]").unwrap();
    assert_eq!(app.browser().url(), Some("https://foundation.test/create"));
    assert_eq!(
        app.screen().opened_urls(),
        ["https://foundation.test/starters/blue/dark/button.zip"]
    );
}
