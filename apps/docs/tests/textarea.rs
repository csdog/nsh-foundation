use docs::App;
use nsh_core::{Size, element::Root, prelude::*};
use nsh_engine::EngineConfig;
use nsh_testing::Headless;

fn page() -> Headless {
    let mut config = EngineConfig::new(Root::of::<App>());
    config.viewport = Size::new(px(390.0), px(844.0));
    config.environment.reduce_motion = true;
    let mut app = Headless::start_at_page(config, "https://foundation.test/#textarea").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:textarea-docs-scroll").unwrap();
    app
}

#[test]
fn every_textarea_card_copies_its_own_rsx_and_tsx() {
    macro_rules! sources {
        ($name:literal, $file:literal) => {
            (
                $name,
                include_str!(concat!(
                    "../src/examples/textarea_examples/rsx/",
                    $file,
                    ".rs"
                )),
                include_str!(concat!(
                    "../src/examples/textarea_examples/tsx/",
                    $file,
                    ".tsx"
                )),
            )
        };
    }

    let mut app = page();
    for (name, rsx, tsx) in [
        (
            "Textarea demo",
            include_str!("../src/examples/rsx/textarea.rs"),
            include_str!("../src/examples/textarea_examples/tsx/demo.tsx"),
        ),
        sources!("Field", "field"),
        sources!("Disabled", "disabled"),
        sources!("Invalid", "invalid"),
        sources!("Button", "button"),
        sources!("RTL", "rtl"),
    ] {
        let card = format!("role:region[{name}]");
        for (tab, source) in [("RSX", rsx), ("TSX", tsx)] {
            app.press(&format!("{card} >> {tab}")).unwrap();
            app.press(&format!("{card} >> Copy")).unwrap();
            assert_eq!(app.screen().clipboard().unwrap(), source, "{name} {tab}");
        }
    }
}

#[test]
fn runnable_rsx_handles_validation_submission_and_direction() {
    let mut app = page();
    for name in ["Disabled", "Invalid", "Button", "RTL"] {
        let card = format!("role:region[{name}]");
        app.press(&format!("{card} >> RSX")).unwrap();
        app.press(&format!("{card} >> Run example")).unwrap();
        let panel = format!("{card} >> role:region[RSX]");
        match name {
            "Disabled" => assert_eq!(
                app.screen().enabled(&format!("{panel} >> label:Message")),
                Ok(false)
            ),
            "Invalid" => {
                app.wait_for(&format!("{panel} >> Please enter a valid message."))
                    .unwrap();
                app.type_text(&format!("{panel} >> label:Message"), "Hello")
                    .unwrap();
                assert!(!app.shows(&format!("{panel} >> Please enter a valid message.")));
            }
            "Button" => {
                app.press(&format!("{panel} >> Send message")).unwrap();
                app.wait_for(&format!("{panel} >> Enter a message first."))
                    .unwrap();
                app.type_text(&format!("{panel} >> label:Message"), "Hello")
                    .unwrap();
                app.press(&format!("{panel} >> Send message")).unwrap();
                app.wait_for(&format!("{panel} >> Message sent in this preview."))
                    .unwrap();
            }
            "RTL" => {
                app.wait_for(&format!("{panel} >> label:التعليقات"))
                    .unwrap();
                app.press(&format!("{panel} >> English")).unwrap();
                app.wait_for(&format!("{panel} >> label:Feedback")).unwrap();
            }
            _ => unreachable!(),
        }
    }
}
