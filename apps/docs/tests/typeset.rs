use docs::App;
use nsh_core::{Size, element::Root, prelude::*};
use nsh_engine::EngineConfig;
use nsh_testing::Headless;

#[test]
fn typeset_formulas_have_accessible_names_and_preserve_text_rhythm() {
    fn preview(scale: u32) -> Headless {
        let mut config = EngineConfig::new(Root::of::<App>());
        config.viewport = Size::new(px(358.0), px(12000.0));
        let url =
            format!("https://foundation.test/typeset?item=docs&display=preview&scale={scale}");
        let mut app = Headless::start_at_page(config, &url).unwrap();
        app.first_render().unwrap();
        app.wait_for("id:typeset-block-45-math").unwrap();
        for name in [
            "e to the power of i pi plus one equals zero",
            "x equals negative b plus or minus the square root of b squared minus four a c, all divided by two a",
            "a plus b to the fourth power equals a to the fourth plus four a cubed b plus six a squared b squared plus four a b cubed plus b to the fourth",
        ] {
            assert_eq!(app.screen().count(&format!("role:image[{name}]")), Ok(1));
        }
        app
    }

    let default = preview(15);
    let large = preview(18);
    let height = |app: &Headless, id: &str| {
        app.screen()
            .layout_nodes()
            .iter()
            .find(|node| node.test_id.as_deref() == Some(id))
            .unwrap()
            .bounds
            .size
            .height
            .0
    };
    assert!(height(&default, "typeset-block-41-math") > height(&default, "typeset-block-45-math"));
    assert!((height(&default, "typeset-block-38-p") - 119.0).abs() < 2.0);
    for id in ["typeset-block-41-math", "typeset-block-45-math"] {
        assert!((height(&large, id) - height(&default, id) * 1.2).abs() < 2.0);
    }
}
