use std::time::Duration;

use docs::App;
use nsh_core::{
    Size,
    element::Root,
    platform::{Idiom, Os},
    prelude::*,
};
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
fn create_follows_typeset_in_the_header_and_mobile_menu() {
    for width in [320.0, 939.0, 940.0, 1100.0, 1280.0] {
        let mut app = docs(width);
        let container = if width < 940.0 {
            app.press("id:docs-menu-trigger").unwrap();
            "role:dialog[Menu]"
        } else {
            "id:docs-header"
        };
        let button = |name| format!("{container} >> role:button[{name}]");
        let bounds = |name| app.screen().layout(&button(name)).unwrap().unwrap().bounds;
        let typeset = bounds("Typeset");
        let create = bounds("Create");
        if width < 940.0 {
            assert!(typeset.bottom() <= create.origin.y);
        } else {
            assert!(typeset.right() <= create.origin.x);
            assert!(
                create.right() <= bounds("Search components").origin.x,
                "overlap at {width}"
            );
        }
        app.press(&button("Create")).unwrap();
        app.wait_for("id:create-scroll").unwrap();
        assert_eq!(app.browser().url(), Some("https://foundation.test/create"));
    }
}

#[test]
fn phone_gallery_keeps_navigation_and_create_controls_in_the_safe_area() {
    for (os, width, height, top, bottom) in [
        (Os::Ios, 440., 956., 62., 34.),
        (Os::Android, 412., 914., 48., 24.),
    ] {
        let mut config = EngineConfig::new(Root::of::<App>());
        config.viewport = Size::new(px(width), px(height));
        config.environment.os = os;
        config.environment.idiom = Idiom::Phone;
        config.environment.safe_area.top = px(top);
        config.environment.safe_area.bottom = px(bottom);
        config.environment.reduce_motion = true;
        let mut app = Headless::start(config).unwrap();
        app.first_render().unwrap();
        app.wait_for("id:docs-header").unwrap();
        let header = app
            .screen()
            .layout("id:docs-header")
            .unwrap()
            .unwrap()
            .bounds;
        assert_eq!(header.origin.y, px(top), "{os:?}");
        app.press("id:docs-menu-trigger").unwrap();
        app.wait_for("id:docs-menu-panel").unwrap();
        let menu = app
            .screen()
            .layout("id:docs-menu-panel")
            .unwrap()
            .unwrap()
            .bounds;
        assert!(
            menu.origin.y >= header.bottom() && menu.bottom() <= px(height - bottom),
            "{os:?} menu {menu:?}, header {header:?}"
        );
        app.press("role:dialog[Menu] >> role:button[Create]")
            .unwrap();
        app.wait_for("id:create-dock").unwrap();
        let dock = app
            .screen()
            .layout("id:create-dock")
            .unwrap()
            .unwrap()
            .bounds;
        assert!(dock.bottom() <= px(height - bottom), "{os:?} dock {dock:?}");
    }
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
fn labeled_charts_header_keeps_mobile_navigation_available() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(390.0), px(844.0));
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/charts/area").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:charts-page").unwrap();

    app.press("id:docs-menu-trigger").unwrap();
    app.wait_for("role:dialog[Menu]").unwrap();
    app.press("role:button[Typeset]").unwrap();
    assert_eq!(app.browser().url(), Some("https://foundation.test/typeset"));
    app.browser().back().unwrap();
    app.wait_for("id:charts-page").unwrap();

    app.press("id:docs-header >> role:link[GitHub]").unwrap();
    app.press("id:docs-header >> role:link[NSH Shell]").unwrap();
    assert_eq!(
        app.screen().opened_urls(),
        [
            "https://github.com/csdog/nsh-foundation",
            "https://nsh.dev/"
        ]
    );
    app.press("role:button[Search components]").unwrap();
    app.wait_for(SEARCH_INPUT).unwrap();
    app.press_key("escape").unwrap();
    app.press("role:button[New]").unwrap();
    app.wait_for("id:create-scroll").unwrap();
    assert_eq!(app.browser().url(), Some("https://foundation.test/create"));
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
fn desktop_create_exports_the_selected_preset_and_native_configuration() {
    let mut app = docs(1280.0);
    app.press("role:button[New]").unwrap();
    app.wait_for("id:create-scroll").unwrap();
    app.press("role:button[Create menu]").unwrap();
    app.press("role:dialog[Create menu] >> label:Appearance")
        .unwrap();
    app.press("role:option[Dark]").unwrap();
    app.press("role:dialog[Create menu] >> role:button[Close]")
        .unwrap();
    app.press("role:button[Copy preset]").unwrap();
    assert_eq!(app.screen().clipboard().as_deref(), Some("b0"));

    app.press("role:button[Get code]").unwrap();
    app.wait_for("role:dialog[Get code]").unwrap();
    app.press("role:button[Copy create command]").unwrap();
    assert_eq!(
        app.screen().clipboard().as_deref(),
        Some("pnpm dlx shadcn@latest init --preset b0 --base base --template next")
    );
    app.press("role:link[Open shadcn registry item]").unwrap();
    assert_eq!(
        app.screen().opened_urls(),
        ["https://ui.shadcn.com/init?base=base&preset=b0&rtl=false&pointer=false"]
    );
    app.press("role:button[Copy nsh.json]").unwrap();
    let config: serde_json::Value =
        serde_json::from_str(&app.screen().clipboard().unwrap()).unwrap();
    assert_eq!(config["appearance"], "dark");
    assert_eq!(
        config["theme"]["cssVars"]["dark"]["background"],
        "oklch(0.145 0 0)"
    );
    app.press("role:button[Copy Native Shell registry preset]")
        .unwrap();
    let item: serde_json::Value = serde_json::from_str(&app.screen().clipboard().unwrap()).unwrap();
    assert_eq!(item["type"], "registry:item");
    assert_eq!(
        item["files"][0]["target"],
        "~/nsh-foundation-button/nsh.json"
    );
    let contents = item["files"][0]["content"].as_str().unwrap();
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(contents).unwrap(),
        config
    );
}

#[test]
fn create_theme_changes_update_the_shareable_address() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1440.0), px(1000.0));
    config.environment.idiom = Idiom::Desktop;
    config.environment.reduce_motion = true;
    let address = "https://foundation.test/create?campaign=docs#design";
    let mut app = Headless::start_at_page(config, address).unwrap();
    app.first_render().unwrap();
    let theme = "id:create-customizer >> label:Theme";
    app.wait_for(theme).unwrap();
    app.press(theme).unwrap();
    app.press("role:option[Blue]").unwrap();
    app.press("role:button[Copy preset]").unwrap();

    let updated = url::Url::parse(app.browser().url().unwrap()).unwrap();
    let params: std::collections::HashMap<_, _> = updated.query_pairs().collect();
    let preset = app.screen().clipboard().unwrap();
    assert_eq!(params.get("preset").map(|s| s.as_ref()), Some(preset));
    assert_eq!(params.get("campaign").map(|s| s.as_ref()), Some("docs"));
    assert_eq!(updated.fragment(), Some("design"));

    app.press(theme).unwrap();
    app.press("role:option[Neutral]").unwrap();
    assert_eq!(app.browser().url(), Some(address));

    app.press("role:button[Get code]").unwrap();
    app.press("role:dialog[Get code] >> label:Framework")
        .unwrap();
    app.press("role:option[Vite]").unwrap();
    app.press_key("escape").unwrap();
    app.wait_for_gone("role:dialog[Get code]", Duration::from_secs(2))
        .unwrap();
    app.wait(Duration::from_millis(900)).unwrap();
    assert_eq!(
        app.browser().url(),
        Some("https://foundation.test/create?campaign=docs&template=vite#design")
    );
}

#[test]
fn create_export_follows_the_available_space_and_keeps_one_trigger() {
    let mut app = docs(390.0);
    app.press("role:button[New]").unwrap();
    app.wait_for("id:create-dock").unwrap();
    for (width, container) in [
        (390.0, "docs-header"),
        (320.0, "create-dock"),
        (768.0, "create-dock"),
        (360.0, "docs-header"),
    ] {
        app.set_viewport(Size::new(px(width), px(844.0))).unwrap();
        let trigger = format!("id:{container} >> role:button[Get code]");
        app.wait_for(&trigger).unwrap();
        assert_eq!(app.screen().count("role:button[Get code]"), Ok(1));
        app.press(&trigger).unwrap();
        app.wait_for("role:dialog[Get code]").unwrap();
        app.press("role:dialog[Get code] >> role:button[Close]")
            .unwrap();
        app.wait_for_gone("role:dialog[Get code]", Duration::from_secs(2))
            .unwrap();
    }
}

#[test]
fn touch_create_preview_selection_updates_the_shareable_address() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(390.0), px(844.0));
    config.environment.idiom = Idiom::Phone;
    let mut app = Headless::start_at_page(
        config,
        "https://foundation.test/create?campaign=docs#design",
    )
    .unwrap();
    app.first_render().unwrap();
    app.wait_for("role:button[Create menu]").unwrap();
    app.press("role:button[Create menu]").unwrap();
    let preview = "role:dialog[Create menu] >> label:Preview";
    app.wait_for(preview).unwrap();
    app.press(preview).unwrap();
    app.press("role:option[Charts]").unwrap();
    app.press("role:dialog[Create menu] >> role:button[Close]")
        .unwrap();
    app.wait(Duration::from_millis(900)).unwrap();
    assert_eq!(
        app.browser().url(),
        Some("https://foundation.test/create?campaign=docs&item=charts#design")
    );
}

#[test]
fn component_outline_follows_the_article_and_mobile_menu() {
    let mut app = docs(1440.0);
    let avatar = "id:article-toc >> role:link[Avatar Group]";
    let accordion = "id:article-toc >> role:link[Multiple]";
    app.wait_for(avatar).unwrap();
    app.press(avatar).unwrap();
    app.press("id:docs-sidebar >> role:button[Accordion]")
        .unwrap();
    app.wait_for(accordion).unwrap();
    assert_eq!(app.screen().count(avatar), Ok(0));
    for width in [1024., 390.] {
        app.set_viewport(Size::new(px(width), px(844.))).unwrap();
        app.press("id:docs-menu-trigger").unwrap();
        if width < 940. {
            app.press("On this page").unwrap();
        }
        app.wait_for(accordion).unwrap();
        app.press(accordion).unwrap();
        app.wait_for_gone("id:docs-menu-panel", Duration::from_secs(2))
            .unwrap();
        app.wait_for("id:accordion-docs-scroll").unwrap();
    }
}

#[test]
fn every_component_has_an_outline_with_installation_and_reference() {
    macro_rules! docs_routes {
        ($($name:ident = $path:literal;)* $(($page:path, $label:literal, $route:literal, $scroll:literal, $article:ident $(,)?),)*) => {
            ["/docs/components/drawer", $($route,)*]
        };
    }
    let paths = include!("../src/docs_routes.in");
    for path in paths {
        let mut config = EngineConfig::new(Root::of::<App>());
        config.viewport = Size::new(px(1440.), px(900.));
        let mut app =
            Headless::start_at_page(config, &format!("https://foundation.test{path}")).unwrap();
        app.first_render().unwrap();
        for name in ["Installation", "Reference"] {
            let link = format!("id:article-toc >> role:link[{name}]");
            // A lazy article can mount after the first frame under load.
            app.wait_for(&link)
                .unwrap_or_else(|err| panic!("{path} {name}: {err:?}"));
            assert_eq!(app.screen().count(&link), Ok(1), "{path} {name}");
        }
    }
}

#[test]
fn component_fixtures_mount_only_the_requested_example() {
    macro_rules! docs_routes {
        ($($name:ident = $path:literal;)* $(($page:path, $label:literal, $route:literal, $scroll:literal, $article:ident $(,)?),)*) => {
            ["/docs/components/drawer", $($route,)*]
        };
    }
    let paths = include!("../src/docs_routes.in");
    for path in paths {
        let mut config = EngineConfig::new(Root::of::<App>());
        config.viewport = Size::new(px(720.), px(520.));
        let mut app = Headless::start_at_page(
            config,
            &format!("https://foundation.test{path}?fixture=first"),
        )
        .unwrap();
        app.first_render().unwrap();
        for (selector, expected) in [
            ("id:component-fixture", 1),
            ("id:docs-header", 0),
            ("id:docs-sidebar", 0),
            ("role:tab[Preview]", 0),
        ] {
            assert_eq!(
                app.screen().count(selector),
                Ok(expected),
                "{path} {selector}"
            );
        }
    }
}

#[test]
fn drawer_fixtures_support_each_named_preview() {
    for label in [
        "Delivery time",
        "Custom Sizes",
        "Styling",
        "Position",
        "Swipe Handle",
        "Nested",
        "Non Modal",
        "Snap Points",
        "Responsive",
    ] {
        let name = label.to_ascii_lowercase().replace(' ', "");
        let url = format!("https://foundation.test/docs/components/drawer?fixture={name}");
        let mut app = Headless::start_at_page(EngineConfig::new(Root::of::<App>()), &url).unwrap();
        app.first_render().unwrap();
        assert_eq!(
            app.screen().count(&format!("role:region[{label}]")),
            Ok(1),
            "{url}"
        );
    }
}

#[test]
fn shared_navigation_links_home_and_keeps_the_sidebar_near_the_header() {
    for width in [390., 1440.] {
        let mut app = docs(width);
        let nav = if width < 940. {
            app.press("id:docs-menu-trigger").unwrap();
            "id:docs-menu-panel"
        } else {
            let layout = |selector| app.screen().layout(selector).unwrap().unwrap().bounds;
            let header = layout("id:docs-header");
            let title = layout("role:navigation[Getting Started] >> text:Getting Started");
            assert!(title.origin.y - header.bottom() <= px(24.));
            "id:docs-header"
        };
        app.press(&format!("{nav} >> role:button[Home]")).unwrap();
        app.wait_for("id:drawer-docs-scroll").unwrap();
        assert_eq!(app.browser().url(), Some("https://foundation.test/"));
    }
}

#[test]
fn create_export_closes_when_navigating_through_blocks() {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(1280.0), px(900.0));
    config.environment.os = Os::Web;
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/blocks/signup").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:blocks-gallery").unwrap();
    app.press("role:button[Create]").unwrap();
    app.wait_for("id:create-scroll").unwrap();
    app.press("role:button[Get code]").unwrap();
    app.wait_for("role:dialog[Get code]").unwrap();
    app.browser().go(-2).unwrap();
    app.wait_for("id:blocks-gallery").unwrap();
    app.press("role:button[Create]").unwrap();
    app.wait_for("id:create-scroll").unwrap();
    assert!(!app.shows("role:dialog[Get code]"));
}
