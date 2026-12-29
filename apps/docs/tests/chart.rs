use components::chart::{ChartConfig, ChartContainer, ChartIndicator, ChartRow, ChartSeries};
use docs::App;
use nsh_core::{
    Size,
    element::Root,
    platform::{Idiom, Os},
    prelude::*,
};
use nsh_engine::EngineConfig;
use nsh_testing::{Headless, TouchAction, TouchPointer};

fn config(root: Root, width: f32) -> EngineConfig {
    let mut config = EngineConfig::new(root);
    config.viewport = Size::new(px(width), px(900.0));
    config.environment.os = Os::MacOs;
    config.environment.idiom = Idiom::Desktop;
    config
}

#[test]
fn standalone_chart_preview_uses_the_selected_gallery_renderer() {
    let mut app = Headless::start_at_page(
        config(Root::of::<App>(), 1440.0),
        "https://foundation.test/charts/tooltip?preview=5&width=419&theme=dark",
    )
    .unwrap();
    app.first_render().unwrap();
    app.wait_for("id:chart-standalone-preview").unwrap();
    assert_eq!(
        app.screen().count("role:image[Tooltip - Label Formatter]"),
        Ok(1)
    );
    assert_eq!(app.screen().count("id:chart-examples"), Ok(0));
    let nodes = app.screen().layout_nodes();
    let frame = nodes
        .iter()
        .find(|node| node.test_id.as_deref() == Some("chart-standalone-preview"))
        .unwrap();
    assert_eq!(frame.bounds.size.width, px(419.0));
}

#[test]
fn interactive_dates_fit_the_plot_instead_of_the_window() {
    for chart in ["bar", "line"] {
        let mut tick_counts = Vec::new();
        for width in [342, 740] {
            let url = format!("https://foundation.test/charts/{chart}?preview=1&width={width}");
            let mut app = Headless::start_at_page(config(Root::of::<App>(), 1440.0), &url).unwrap();
            app.first_render().unwrap();
            app.wait_for("text:Jun 30").unwrap();
            let nodes = app.screen().layout_nodes();
            let mut dates = nodes
                .iter()
                .filter(|node| {
                    node.text.as_ref().is_some_and(|label| {
                        label.text.text.split_once(' ').is_some_and(|(month, day)| {
                            matches!(month, "Apr" | "May" | "Jun") && day.parse::<u8>().is_ok()
                        })
                    })
                })
                .collect::<Vec<_>>();
            dates.sort_by(|a, b| a.bounds.origin.x.0.total_cmp(&b.bounds.origin.x.0));
            assert!(dates.len() >= 2, "{url} missing dates");
            assert_eq!(
                dates.last().unwrap().text.as_ref().unwrap().text.text,
                "Jun 30"
            );
            for pair in dates.windows(2) {
                let gap = pair[1].bounds.origin.x.0
                    - pair[0].bounds.origin.x.0
                    - pair[0].bounds.size.width.0;
                assert!(gap >= 30.0, "{url} date gap {gap}");
            }
            tick_counts.push(dates.len());
        }
        assert!(tick_counts[1] > tick_counts[0], "{chart} {tick_counts:?}");
    }
}

#[test]
fn active_bar_outline_tracks_the_plot_and_keeps_one_accessible_chart() {
    for (viewport, width) in [(390.0, 342), (1440.0, 419)] {
        let url = format!("https://foundation.test/charts/bar?preview=9&width={width}");
        let mut app = Headless::start_at_page(config(Root::of::<App>(), viewport), &url).unwrap();
        app.first_render().unwrap();
        app.wait_for("id:chart-active-bar-outline").unwrap();
        assert_eq!(app.screen().count("role:image[Bar Chart - Active]"), Ok(1));
        let nodes = app.screen().layout_nodes();
        let outline = nodes
            .iter()
            .find(|node| node.test_id.as_deref() == Some("chart-active-bar-outline"))
            .unwrap();
        // Card padding and border account for 50 px, plot insets for 10 px.
        assert_eq!(outline.bounds.size.width, px(width as f32 - 60.0));
        let height = (width as f32 - 50.0) * 9.0 / 16.0 - 40.0;
        assert!((outline.bounds.size.height.0 - height).abs() <= 1.0);
    }
}

#[test]
fn standalone_cards_use_the_frame_size_without_page_clip_rounding() {
    for (viewport, chart, index, width, expected) in [
        (390.0, "pie", 1, 342, 430.0),
        (1440.0, "pie", 1, 419, 430.0),
        (390.0, "radial", 1, 342, 430.0),
        (1440.0, "radial", 1, 419, 430.0),
        (1440.0, "radar", 1, 419, 446.0),
        (390.0, "radar", 2, 342, 430.0),
        (390.0, "radar", 12, 342, 446.0),
        (1440.0, "tooltip", 1, 419, 325.5625),
        (1440.0, "tooltip", 1, 342, 282.25),
        (390.0, "tooltip", 1, 342, 282.25),
        (1440.0, "bar", 1, 1336, 423.0),
        (1440.0, "line", 1, 1336, 423.0),
    ] {
        let url = format!("https://foundation.test/charts/{chart}?preview={index}&width={width}");
        let mut app = Headless::start_at_page(config(Root::of::<App>(), viewport), &url).unwrap();
        app.first_render().unwrap();
        app.wait_for("id:chart-standalone-preview").unwrap();
        let nodes = app.screen().layout_nodes();
        let frame = nodes
            .iter()
            .find(|node| node.test_id.as_deref() == Some("chart-standalone-preview"))
            .unwrap();
        let height = frame.bounds.size.height.0;
        // The headless font wraps the description sooner than Geist.
        // Include all lines in the card instead of clipping the second one.
        let extra_lines = nodes
            .iter()
            .find(|node| node.test_id.as_deref() == Some("chart-detail-description"))
            .map_or(0.0, |node| node.bounds.size.height.0 - 20.0);
        assert!(
            (height - expected - extra_lines).abs() <= 0.5,
            "{url} height {height}"
        );
    }
}

#[test]
fn chart_gallery_copies_the_renderer_and_its_actual_supporting_source() {
    let mut app = Headless::start_at_page(
        config(Root::of::<App>(), 1440.0),
        "https://foundation.test/charts/area",
    )
    .unwrap();
    app.first_render().unwrap();
    app.press("role:button[Copy Rust source for Area Chart - Interactive]")
        .unwrap();
    let copied = app.screen().clipboard().unwrap();
    assert!(copied.starts_with("pub fn example() -> impl IntoElement {\n    interactive_area()"));
    assert!(copied.contains("fn interactive_area()"));
    assert!(!copied.contains("fn pie_example(") && !copied.contains("fn tooltip_example("));
    assert!(!copied.contains("GalleryExample") && !copied.contains("mod gallery;"));
}

#[test]
fn area_axes_touch_moves_between_months_and_leaves_the_selection_until_dismissal() {
    let mut app = Headless::start_at_page(
        config(Root::of::<App>(), 390.0),
        "https://foundation.test/charts/area?preview=10&width=342",
    )
    .unwrap();
    app.first_render().unwrap();
    let plot = "role:image[Area Chart - Axes]";
    app.wait_for(plot).unwrap();
    let down = TouchAction::Down {
        target: plot.into(),
        position: Some(point(px(48.0), px(56.0))),
    };
    app.touch(&[TouchPointer::new(1, vec![down, TouchAction::Up])])
        .unwrap();
    app.wait_for("text:February").unwrap();

    app.touch(&[TouchPointer::new(
        1,
        vec![
            TouchAction::Down {
                target: plot.into(),
                position: Some(point(px(48.0), px(56.0))),
            },
            TouchAction::Move {
                position: point(px(96.0), px(56.0)),
            },
            TouchAction::Up,
        ],
    )])
    .unwrap();
    app.wait_for("text:March").unwrap();
    app.touch(&[TouchPointer::new(
        1,
        vec![
            TouchAction::Down {
                target: "id:chart-standalone-preview".into(),
                position: Some(point(px(15.0), px(30.0))),
            },
            TouchAction::Up,
        ],
    )])
    .unwrap();
    assert_eq!(app.screen().count("id:chart-tooltip-content"), Ok(0));
}

#[test]
fn radar_touch_selects_a_month_by_angle_and_dismisses_outside() {
    let mut app = Headless::start_at_page(
        config(Root::of::<App>(), 390.0),
        "https://foundation.test/charts/radar?preview=4&width=342",
    )
    .unwrap();
    app.first_render().unwrap();
    let plot = "role:image[Radar Chart - Custom Label]";
    let tooltip = "id:chart-tooltip-content";
    app.wait_for(plot).unwrap();
    let january = TouchAction::Down {
        target: plot.into(),
        position: Some(point(px(125.0), px(44.0))),
    };
    app.touch(&[TouchPointer::new(1, vec![january, TouchAction::Up])])
        .unwrap();
    app.wait_for("id:chart-tooltip-content >> text:January")
        .unwrap();
    app.touch(&[TouchPointer::new(
        1,
        vec![
            TouchAction::Down {
                target: plot.into(),
                position: Some(point(px(125.0), px(44.0))),
            },
            TouchAction::Move {
                position: point(px(165.0), px(82.0)),
            },
            TouchAction::Up,
        ],
    )])
    .unwrap();
    app.wait_for("id:chart-tooltip-content >> text:February")
        .unwrap();
    app.touch(&[TouchPointer::new(
        1,
        vec![
            TouchAction::Down {
                target: "id:chart-standalone-preview".into(),
                position: Some(point(px(15.0), px(30.0))),
            },
            TouchAction::Up,
        ],
    )])
    .unwrap();
    assert_eq!(app.screen().count(tooltip), Ok(0));
}

#[test]
fn interactive_area_touch_updates_the_date_and_dismisses_outside() {
    let mut app = Headless::start_at_page(
        config(Root::of::<App>(), 390.0),
        "https://foundation.test/charts/area?preview=1&width=342",
    )
    .unwrap();
    app.first_render().unwrap();
    let plot = "role:image[Area Chart - Interactive]";
    app.wait_for(plot).unwrap();
    let down = |x, y| TouchAction::Down {
        target: plot.into(),
        position: Some(point(px(x), px(y))),
    };
    let outline = "id:chart-touch-focus-outline";
    app.touch(&[TouchPointer::new(
        1,
        vec![down(91.0, 35.0), TouchAction::Up],
    )])
    .unwrap();
    app.wait_for("id:chart-tooltip-content >> text:Apr 27")
        .unwrap();
    assert_eq!(app.screen().count(outline), Ok(0));

    app.touch(&[TouchPointer::new(
        1,
        vec![
            down(91.0, 35.0),
            TouchAction::Move {
                position: point(px(143.0), px(125.0)),
            },
            TouchAction::Up,
        ],
    )])
    .unwrap();
    app.wait_for("id:chart-tooltip-content >> text:May 12")
        .unwrap();
    assert_eq!(app.screen().count(outline), Ok(0));

    app.touch(&[TouchPointer::new(
        1,
        vec![down(143.0, 125.0), TouchAction::Up],
    )])
    .unwrap();
    app.wait_for(outline).unwrap();

    app.touch(&[TouchPointer::new(
        1,
        vec![
            TouchAction::Down {
                target: "id:chart-standalone-preview".into(),
                position: Some(point(px(15.0), px(30.0))),
            },
            TouchAction::Up,
        ],
    )])
    .unwrap();
    assert_eq!(app.screen().count("id:chart-tooltip-content"), Ok(0));
    assert_eq!(app.screen().count(outline), Ok(0));
}

#[test]
fn tooltip_chart_press_selects_a_band_and_an_outside_press_dismisses_it() {
    let mut app = Headless::start_at_page(
        config(Root::of::<App>(), 390.0),
        "https://foundation.test/charts/tooltip?preview=5&width=342",
    )
    .unwrap();
    app.first_render().unwrap();
    let plot = "role:image[Tooltip - Label Formatter]";
    app.wait_for(plot).unwrap();
    assert!(
        app.screen()
            .layout_nodes()
            .iter()
            .any(|node| { node.test_id.as_deref() == Some("chart-tooltip-content") })
    );
    for (x, date) in [(25.0, "July 15, 2024"), (260.0, "July 20, 2024")] {
        app.press_at(plot, point(px(x), px(40.0))).unwrap();
        assert!(app.screen().layout_nodes().iter().any(|node| {
            node.text
                .as_ref()
                .is_some_and(|text| &*text.text.text == date)
        }));
    }
    app.touch(&[TouchPointer::new(
        1,
        vec![
            TouchAction::Down {
                target: "id:chart-standalone-preview".into(),
                position: Some(point(px(15.0), px(30.0))),
            },
            TouchAction::Up,
        ],
    )])
    .unwrap();
    assert!(
        !app.screen()
            .layout_nodes()
            .iter()
            .any(|node| { node.test_id.as_deref() == Some("chart-tooltip-content") })
    );
}

#[test]
fn unknown_chart_preview_index_opens_the_gallery() {
    let mut app = Headless::start_at_page(
        config(Root::of::<App>(), 390.0),
        "https://foundation.test/charts/radial?preview=7",
    )
    .unwrap();
    app.first_render().unwrap();
    app.wait_for("id:chart-examples").unwrap();
    assert_eq!(app.screen().count("id:chart-standalone-preview"), Ok(0));
}

#[test]
fn tooltip_gallery_formats_the_date_and_keeps_rows_compact() {
    let mut config = config(Root::of::<App>(), 1440.0);
    config.viewport.height = px(3000.0);
    let mut app =
        Headless::start_at_page(config, "https://foundation.test/charts/tooltip").unwrap();
    app.first_render().unwrap();
    app.wait_for("id:chart-examples").unwrap();

    let nodes = app.screen().layout_nodes();
    assert!(nodes.iter().any(|node| {
        node.text
            .as_ref()
            .is_some_and(|text| &*text.text.text == "July 16, 2024")
    }));
    // The standard and custom tooltips share the same numerical typeface.
    for value in ["380", "420", "800", "kcal"] {
        let mut runs = nodes
            .iter()
            .filter_map(|node| node.text.as_ref())
            .filter(|label| label.text.text == value)
            .flat_map(|label| &label.text.spans)
            .peekable();
        assert!(runs.peek().is_some(), "missing tooltip text {value}");
        assert!(
            runs.all(|run| {
                run.style.font_family == Some(nsh_core::FontFamily::new("Foundation Preview 12"))
            }),
            "unexpected tooltip font for {value}"
        );
    }
    for height in [66.0, 44.0] {
        assert!(nodes.iter().any(|node| {
            node.test_id.as_deref() == Some("chart-tooltip-content")
                && (node.bounds.size.height.0 - height).abs() < 1.0
        }));
    }
}

#[test]
fn gallery_switches_the_interactive_series_and_keeps_the_tooltip() {
    let mut app = Headless::start_at_page(
        config(Root::of::<App>(), 390.0),
        "https://foundation.test/#chart",
    )
    .unwrap();
    app.first_render().unwrap();
    app.wait_for("id:chart-docs-scroll").unwrap();

    for name in [
        "Interactive Bar Chart",
        "Line Chart",
        "Area Chart",
        "Basic",
        "Grid",
        "Axis",
        "Add Tooltip",
        "Legend",
        "Tooltip styles",
        "RTL",
    ] {
        assert_eq!(app.screen().count(&format!("role:region[{name}]")), Ok(1));
    }
    let chart = "role:region[Interactive Bar Chart]";
    let desktop = format!("{chart} >> role:button[Desktop]");
    let mobile = format!("{chart} >> role:button[Mobile]");
    assert_eq!(app.screen().selected(&desktop), Ok(true));
    app.hover("label:Daily page views").unwrap();
    app.wait_for(&format!("{chart} >> id:chart-tooltip-content"))
        .unwrap();

    app.press(&mobile).unwrap();
    assert_eq!(app.screen().selected(&desktop), Ok(false));
    assert_eq!(app.screen().selected(&mobile), Ok(true));
    app.hover("label:Daily page views").unwrap();
    app.wait_for(&format!("{chart} >> id:chart-tooltip-content"))
        .unwrap();
    assert!(app.shows("12,486"));

    for name in ["Line Chart", "Area Chart"] {
        let example = format!("role:region[{name}]");
        app.scroll("id:chart-docs-scroll", px(400.0)).unwrap();
        app.hover(&format!("{example} >> role:image[{name}]"))
            .unwrap();
        app.wait_for(&format!("{example} >> id:chart-tooltip-content"))
            .unwrap();
        app.press(&format!("{example} >> role:tab[Rust]")).unwrap();
        app.press(&format!("{example} >> role:button[Copy]"))
            .unwrap();
        assert!(app.screen().clipboard().unwrap().contains("ChartKind::"));
        app.press(&format!("{example} >> role:tab[Preview]"))
            .unwrap();
    }
}

#[component]
fn AccessiblePlot() -> impl IntoElement {
    let config = ChartConfig::new([ChartSeries::new("visitors", "Visitors", || {
        nsh_base::theme().chart_1
    })]);
    ChartContainer::new(
        "RTL traffic",
        config,
        vec![
            ChartRow::new("Monday", [140.0]).tick("Mon"),
            ChartRow::new("Tuesday", [180.0]).tick("Tue"),
            ChartRow::new("Wednesday", [250.0]).tick("Wed"),
        ],
    )
    .rtl(true)
    .axis(3)
    .grid()
    .tooltip(ChartIndicator::Dashed)
    .legend()
}

#[test]
fn keyboard_steps_through_the_reversed_plot_and_dismisses_the_tooltip() {
    let mut app = Headless::start(config(
        nsh_testing::windowed_root::<AccessiblePlot>(),
        1000.0,
    ))
    .unwrap();
    app.first_render().unwrap();
    assert!(app.shows("Mon"));
    let x = |label| {
        app.screen()
            .layout_nodes()
            .into_iter()
            .find(|node| {
                node.text
                    .as_ref()
                    .is_some_and(|text| &*text.text.text == label)
            })
            .unwrap()
            .bounds
            .origin
            .x
            .0
    };
    assert!(x("Mon") > x("Wed"));
    app.press_key("tab").unwrap();
    app.press_key("home").unwrap();
    // The native tooltip's animated translate is omitted from headless bounds.
    let tooltip_has = |app: &Headless, label| {
        app.screen().layout_nodes().into_iter().any(|node| {
            node.text
                .as_ref()
                .is_some_and(|text| &*text.text.text == label)
        })
    };
    assert!(tooltip_has(&app, "Monday"));
    app.press_key("left").unwrap();
    assert!(tooltip_has(&app, "Tuesday"));
    app.press_key("escape").unwrap();
    app.wait_for_gone(
        "id:chart-tooltip-content",
        std::time::Duration::from_secs(2),
    )
    .unwrap();
}
