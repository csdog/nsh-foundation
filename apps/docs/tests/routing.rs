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

#[test]
fn packaged_assets_exclude_embedded_sources_and_keep_offline_fonts() {
    use nsh_core::platform::Os;
    use std::path::Path;

    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("assets");
    let font_count = root
        .join("create-fonts")
        .read_dir()
        .unwrap()
        .flatten()
        .filter(|file| file.path().extension().is_some_and(|ext| ext == "woff2"))
        .count();
    assert!(font_count > 2);
    let registry = docs::registry();
    for os in [Os::Linux, Os::Windows, Os::Android, Os::Ios, Os::Web] {
        let mut bytes = 0;
        let mut fonts = Vec::new();
        let mut tray = false;
        for (targets, asset) in registry.scoped_asset_files() {
            if !targets.is_empty() && !targets.contains(&os) {
                continue;
            }
            let Some(name) = asset.uri.strip_prefix("asset:/@docs/") else {
                continue;
            };
            tray |= name == "tray.png";
            assert_ne!(name, "favicon.png");
            assert!(!name.ends_with(".uri"));
            assert!(
                !(name.starts_with("lucide/") && name.ends_with(".svg")),
                "{name}"
            );
            if name.ends_with(".woff2") {
                fonts.push(name);
            }
            bytes += root.join(name).metadata().unwrap().len();
        }
        assert_eq!(tray, matches!(os, Os::Linux | Os::Windows));
        assert!(fonts.contains(&"create-fonts/geist.woff2"));
        assert!(fonts.contains(&"create-fonts/geist-mono.woff2"));
        assert_eq!(fonts.len(), if os == Os::Web { 2 } else { font_count });
        eprintln!("{os:?} registry_asset_bytes={bytes} fonts={}", fonts.len());
    }
}

#[cfg(any(target_os = "linux", target_os = "windows"))]
#[test]
fn tray_follows_platform_and_controls_the_gallery_window() {
    use nsh_core::{
        Command, EventKind, EventPayload, PayloadValue, ROOT_ID,
        desktop::{DesktopCommand, MenuItem, WindowRequest},
        platform::Os,
    };
    for os in [Os::Linux, Os::Windows, Os::Android, Os::Ios, Os::Web] {
        let mut config = EngineConfig::new(nsh_testing::windowed_root::<App>());
        config.environment.os = os;
        config.clock = nsh_engine::Clock::manual(std::time::UNIX_EPOCH);
        let mut app = Headless::start(config).unwrap();
        app.first_render().unwrap();
        app.wait_for("id:drawer-docs-scroll").unwrap();
        let tray = app.screen().commands().iter().find_map(|(_, cmd)| {
            if let Command::Desktop(command) = cmd
                && let DesktopCommand::SetTray(Some(tray)) = command.as_ref()
            {
                Some(tray.clone())
            } else {
                None
            }
        });
        if !matches!(os, Os::Linux | Os::Windows) {
            assert!(tray.is_none());
            continue;
        }
        let tray = tray.unwrap();
        assert_eq!(tray.tooltip, "NSH Foundation");
        assert_eq!(
            tray.icon.as_ref().unwrap().uri.as_ref(),
            "asset:/@docs/tray.png"
        );
        let action = |label| {
            tray.menu
                .iter()
                .find_map(|item| match item {
                    MenuItem::Action(a) if a.label == label => Some(a.id),
                    _ => None,
                })
                .unwrap()
        };
        let select = |app: &mut Headless, id: u32| {
            assert_ne!(id, 0);
            app.clear_commands();
            app.engine().control().dispatch_event(
                ROOT_ID,
                EventKind::Menu,
                EventPayload::Map(vec![("id", PayloadValue::Number(id as f64))]),
            );
            app.run_for(std::time::Duration::from_millis(80)).unwrap();
        };
        let assert_raised = |app: &Headless| {
            for request in [WindowRequest::Show, WindowRequest::Focus] {
                assert!(app.screen().commands().iter().any(|(_, cmd)| {
                    matches!(cmd, Command::Desktop(c) if matches!(
                        c.as_ref(), DesktopCommand::Request(sent) if *sent == request
                    ))
                }));
            }
        };
        app.clear_commands();
        app.reopen().unwrap();
        assert_raised(&app);
        for id in [tray.click, action("Show NSH Foundation")] {
            select(&mut app, id);
            assert_raised(&app);
        }
        select(&mut app, action("Create"));
        app.wait_for("id:create-theme-preview").unwrap();
        select(&mut app, action("Components"));
        app.wait_for("id:drawer-docs-scroll").unwrap();
        select(&mut app, action("Quit"));
        assert!(app.screen().commands().iter().any(|(_, cmd)| matches!(cmd,
            Command::Desktop(c) if matches!(c.as_ref(), DesktopCommand::Quit))));
    }
}
