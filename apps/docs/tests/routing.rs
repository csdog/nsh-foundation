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

#[test]
fn accordion_installation_copies_the_matching_cli_and_cargo_commands() {
    let mut app = Headless::start_at_page(
        EngineConfig::new(Root::of::<App>()),
        "https://foundation.test/docs/components/accordion",
    )
    .unwrap();
    app.first_render().unwrap();
    app.press("role:region[CLI] >> role:button[Copy]").unwrap();
    assert_eq!(
        app.screen().clipboard(),
        Some(
            "npx shadcn@latest add ./registry/foundation.json ./registry/components/accordion.json"
        )
    );
    app.press("role:link[Component JSON]").unwrap();
    assert_eq!(
        app.screen().opened_urls(),
        ["https://foundation.test/r/components/accordion.json"]
    );
    app.press("role:tab[Manual]").unwrap();
    app.press("role:region[Manual] >> role:button[Copy]")
        .unwrap();
    assert_eq!(
        app.screen().clipboard(),
        Some("cargo check --manifest-path nsh-foundation/Cargo.toml --example accordion")
    );
}
