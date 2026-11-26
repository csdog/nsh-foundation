use docs::App;
use nsh_core::element::Root;
use nsh_engine::EngineConfig;
use nsh_testing::Headless;

#[test]
fn a_component_path_loads_directly_and_uses_browser_history() {
    let textarea = "https://foundation.test/docs/components/textarea";
    let mut app = Headless::start_at_page(EngineConfig::new(Root::of::<App>()), textarea).unwrap();
    app.first_render().unwrap();
    app.wait_for("id:textarea-docs-scroll").unwrap();
    assert_eq!(app.browser().url(), Some(textarea));

    app.press("role:button[Search components]").unwrap();
    app.type_text(
        "role:dialog[Command Palette] >> label:Search components",
        "Switch",
    )
    .unwrap();
    app.press("role:option[Switch]").unwrap();
    assert_eq!(
        app.browser().url(),
        Some("https://foundation.test/docs/components/switch")
    );

    app.browser().back().unwrap();
    app.wait_for("id:textarea-docs-scroll").unwrap();
    assert_eq!(app.browser().url(), Some(textarea));
    app.browser().forward().unwrap();
    app.wait_for("id:switch-docs-scroll").unwrap();
}

#[test]
fn a_legacy_hash_replaces_the_address_and_preserves_its_query() {
    let mut app = Headless::start_at_page(
        EngineConfig::new(Root::of::<App>()),
        "https://foundation.test/?example=field#textarea",
    )
    .unwrap();
    app.first_render().unwrap();
    app.wait_for("id:textarea-docs-scroll").unwrap();
    assert_eq!(
        app.browser().url(),
        Some("https://foundation.test/docs/components/textarea?example=field")
    );
}
