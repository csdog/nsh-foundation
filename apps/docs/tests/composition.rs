use docs::App;
use nsh_core::{element::Root, prelude::*};
use nsh_engine::EngineConfig;
use nsh_testing::Headless;

#[path = "../src/examples/badge_examples/composition_rust.rs"]
mod badge_rust;
#[path = "../src/examples/button_examples/composition_rust.rs"]
mod button_rust;
#[path = "../src/examples/card_examples/composition_rust.rs"]
mod card_rust;
#[path = "../src/examples/carousel_examples/composition_rust.rs"]
mod carousel_rust;

#[component]
fn RustExamples() -> impl IntoElement {
    view()
        .child(button_rust::example())
        .child(badge_rust::example())
        .child(card_rust::example())
        .child(carousel_rust::example())
}

#[test]
fn the_documented_rust_builders_render() {
    let mut app = Headless::start(EngineConfig::new(Root::of::<RustExamples>())).unwrap();
    app.first_render().unwrap();
    app.press("role:button[Save]").unwrap();
    assert!(app.shows("Saved."));
    assert!(app.shows("In progress"));
    assert!(app.shows("Project settings"));
    assert_eq!(app.screen().count("role:region[Featured places]"), Ok(1));
}

#[test]
fn a_registered_gallery_demo_runs_the_rust_source_shown_in_its_tab() {
    let mut app = Headless::start_at_page(
        EngineConfig::new(Root::of::<App>()),
        "https://foundation.test/#accordion",
    )
    .unwrap();
    app.first_render().unwrap();
    let region = "role:region[Accordion demo]";
    app.press(&format!("{region} >> Rust")).unwrap();
    app.press(&format!("{region} >> Copy")).unwrap();
    assert_eq!(
        app.screen().clipboard().unwrap(),
        include_str!("../src/examples/accordion_examples/demo_rust.rs"),
    );
    app.press(&format!("{region} >> Run example")).unwrap();
    app.press(&format!("{region} >> What is your return policy?"))
        .unwrap();
    assert!(app.shows("Returns accepted within 30 days. Items must be unused and in original packaging. Refunds processed within 5-7 business days."));
}

#[test]
fn composition_tabs_copy_the_rsx_and_native_tsx_sources() {
    for (page, title, rsx) in [
        (
            "button",
            "Button",
            include_str!("../src/examples/button_examples/composition_rsx.rs"),
        ),
        (
            "badge",
            "Badge",
            include_str!("../src/examples/badge_examples/composition_rsx.rs"),
        ),
        (
            "card",
            "Card",
            include_str!("../src/examples/card_examples/composition_rsx.rs"),
        ),
        (
            "carousel",
            "Carousel",
            include_str!("../src/examples/carousel_examples/composition_rsx.rs"),
        ),
    ] {
        let mut app = Headless::start_at_page(
            EngineConfig::new(Root::of::<App>()),
            &format!("https://foundation.test/#{page}"),
        )
        .unwrap();
        app.first_render().unwrap();
        let region = format!("role:region[{title} composition]");
        if page == "button" {
            app.press(&format!("{region} >> role:button[Save]"))
                .unwrap();
            assert!(app.shows("Saved."));
        }
        let tsx = match page {
            "button" => Some(include_str!(
                "../src/examples/button_examples/composition.tsx"
            )),
            "badge" => Some(include_str!(
                "../src/examples/badge_examples/composition.tsx"
            )),
            _ => None,
        };
        if let Some(tsx) = tsx {
            app.press(&format!("{region} >> TSX")).unwrap();
            app.press(&format!("{region} >> Copy")).unwrap();
            assert_eq!(app.screen().clipboard().unwrap(), tsx);
        }
        app.press(&format!("{region} >> RSX")).unwrap();
        app.press(&format!("{region} >> Copy")).unwrap();
        assert_eq!(app.screen().clipboard().unwrap(), rsx);
    }
}

#[test]
fn gallery_variant_tabs_copy_the_standalone_implementation() {
    for (page, title, content, unrelated) in [
        (
            "switch",
            "Description",
            "Share across devices",
            "fn choice_card(",
        ),
        (
            "carousel",
            "Orientation",
            "Vertical carousel",
            "fn spacing(",
        ),
        ("chart", "Basic", "Monthly visitors", "fn interactive_card("),
        ("item", "Size", "Lucide::Inbox", "fn overview("),
        ("input", "Form", "form_preview(true)", "fn invalid("),
    ] {
        let mut app = Headless::start_at_page(
            EngineConfig::new(Root::of::<App>()),
            &format!("https://foundation.test/docs/components/{page}"),
        )
        .unwrap();
        app.first_render().unwrap();
        let region = format!("role:region[{title}]");

        for tab in ["Rust", "RSX"] {
            app.press(&format!("{region} >> {tab}")).unwrap();
            app.press(&format!("{region} >> Copy")).unwrap();
            let code = app.screen().clipboard().unwrap();
            assert!(code.contains("pub fn example()"), "{page} {tab}");
            assert!(code.contains(content), "{page} {tab}");
            for stale in ["mod sample", "sample::", "fn rtl(", unrelated] {
                assert!(!code.contains(stale), "{page} {tab} includes {stale}");
            }
            if tab == "RSX" {
                assert!(code.contains("rsx! {") && code.contains("<Div"), "{page}");
                assert!(!code.contains("< Div >"), "{page}");
                if page == "item" {
                    assert_eq!(code.matches("<ItemMedia ").count(), 3);
                    assert_eq!(code.matches("Lucide::Inbox").count(), 3);
                }
            }
        }
    }
}
