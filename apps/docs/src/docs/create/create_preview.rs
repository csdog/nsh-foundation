use components::button::Button;
use nsh_base::Theme;
use nsh_core::{
    AccessibilityActionDef, AccessibilityValue, Hsla, SvgPaint,
    canvas::{LineCap, LineJoin},
    element::Input,
    keymap::Keystroke,
    prelude::*,
};

use super::create_canvas::preview_is_compact;

pub(super) fn resizable_textarea(
    input: Input,
    min_height: f32,
    handle_label: &'static str,
    handle_test_id: &'static str,
    direction: LayoutDirection,
    dark: bool,
    ring: Hsla,
) -> View {
    const STEP: f32 = 8.0;
    const GRIP: &str = concat!(
        "M6 0h1v1H6z M5 1h1v1H5z M4 2h1v1H4z M3 3h1v1H3z ",
        "M2 4h1v1H2z M1 5h1v1H1z M0 6h1v1H0z M6 4h1v1H6z M5 5h1v1H5z M4 6h1v1H4z",
    );
    let height = signal(min_height);
    let measured_height = signal(min_height);
    let drag_start = stored(min_height);
    let rtl = direction == LayoutDirection::Rtl;
    let grip = if rtl {
        Painter::new().translate(px(7.0), px(0.0)).scale(-1.0, 1.0)
    } else {
        Painter::new()
    };
    let grip = if dark {
        grip.fill_style(rgb(0x0d0d0d))
            .fill_svg(GRIP)
            .translate(px(0.0), px(1.0))
            .fill_style(rgb(0xa6a6a6))
            .fill_svg(GRIP)
    } else {
        grip.fill_style(rgb(0x666666)).fill_svg(GRIP)
    };
    let adjust = move |delta: f32| height.set((measured_height.get() + delta).max(min_height));
    let keys = KeyCapture::keys(
        ["up", "down", "home"]
            .into_iter()
            .filter_map(|key| Keystroke::parse(key, os()).ok()),
    );
    view()
        .relative()
        .w_full()
        .child(
            input
                .min_h(move || px(height.get()))
                .on_layout(move |bounds: &Bounds<Points>| {
                    measured_height.set(bounds.size.height.0);
                }),
        )
        .child(
            view()
                .absolute()
                .bottom(px(0.0))
                .when(rtl, |handle| handle.left(px(0.0)).items_start())
                .when(!rtl, |handle| handle.right(px(0.0)).items_end())
                .justify_end()
                .size(px(18.0))
                .px(px(3.0))
                .pb(px(2.0))
                .cursor(Cursor::RowResize)
                .test_id(handle_test_id)
                .role(AccessibilityRole::Adjustable)
                .label(handle_label)
                .focusable(true)
                .focus_visible(move |handle| handle.ring_inset().ring(px(2.0)).ring_color(ring))
                .accessibility_value(move || {
                    Some(AccessibilityValue {
                        text: Some(format!("{:.0} pixels", measured_height.get()).into()),
                        ..AccessibilityValue::default()
                    })
                })
                .accessibility_actions(vec![
                    AccessibilityActionDef {
                        name: "increment".into(),
                        label: None,
                    },
                    AccessibilityActionDef {
                        name: "decrement".into(),
                        label: None,
                    },
                ])
                .on_accessibility_action(move |action: &str| match action {
                    "increment" => adjust(STEP),
                    "decrement" => adjust(-STEP),
                    _ => {}
                })
                .capture_keys(keys)
                .on_key_down(move |event: &KeyEvent| {
                    if event.default_prevented {
                        match event.key.as_ref() {
                            "ArrowDown" => adjust(STEP),
                            "ArrowUp" => adjust(-STEP),
                            "Home" => height.set(min_height),
                            _ => {}
                        }
                    }
                })
                .claim_touches(TouchClaim::on_start().ask(|request: &ClaimRequest| request.claim()))
                .keep_touches(true)
                .on_responder_grant(move |_: &ResponderEvent| {
                    drag_start.replace(measured_height.get());
                })
                .on_responder_move(move |event: &ResponderEvent| {
                    height.set((drag_start.get() + event.gesture.delta.y.0).max(min_height));
                })
                .child(
                    canvas(grip)
                        .w(px(7.0))
                        .h(px(8.0))
                        .pointer_events(PointerEvents::None)
                        .accessibility_elements_hidden(true),
                ),
        )
}

pub(super) struct PreviewStyle {
    pub narrow_canvas: bool,
    pub uses_card_ring: bool,
    pub padding: f32,
    pub gap: f32,
    pub card_radius: f32,
    pub button_radius: f32,
    pub button_height: f32,
    pub body_size: f32,
    pub button_size: f32,
}

impl PreviewStyle {
    pub fn from_preset(style: &str) -> Self {
        // Card spacing, button dimensions and corner treatment follow the
        // corresponding Base UI registry specimens.
        let (padding, gap, card_radius, button_radius, button_height, body_size, button_size) =
            match style {
                "vega" => (24.0, 24.0, 12.0, 8.0, 36.0, 14.0, 14.0),
                "maia" => (24.0, 24.0, 18.0, 28.0, 36.0, 14.0, 14.0),
                "lyra" => (16.0, 16.0, 0.0, 0.0, 32.0, 12.0, 12.0),
                "mira" => (16.0, 12.0, 8.0, 8.0, 28.0, 12.0, 12.0),
                "luma" => (24.0, 24.0, 28.0, 28.0, 36.0, 14.0, 14.0),
                "sera" => (32.0, 32.0, 0.0, 0.0, 40.0, 14.0, 12.0),
                "rhea" => (20.0, 20.0, 24.0, 16.0, 32.0, 14.0, 14.0),
                _ => (16.0, 16.0, 14.0, 10.0, 32.0, 14.0, 14.0),
            };
        Self {
            narrow_canvas: matches!(style, "lyra" | "mira"),
            uses_card_ring: style == "nova",
            padding,
            gap,
            card_radius,
            button_radius,
            button_height,
            body_size,
            button_size,
        }
    }
}

pub(super) fn contribution_history(
    palette: &Theme,
    dark: bool,
    style: &PreviewStyle,
    radius: Points,
    button_radius: Points,
    scale: f32,
    fonts: (&str, &str),
    show_report: Signal<bool>,
) -> View {
    let (body, heading) = fonts;
    let color = |token: AdaptiveColor| if dark { token.dark } else { token.light };
    let muted = color(palette.muted_foreground);
    let bar = color(palette.chart_2);
    let footer = color(palette.muted).opacity(0.5);
    let button_edge = color(palette.card).blend(footer);
    let nova_default = style.uses_card_ring && scale == 1.0;
    let stats = [
        ("UPCOMING", "May 25, 2024", "$1,000 scheduled"),
        ("AUTO-SAVE PLAN", "Accelerated", "Recurring weekly"),
    ];
    view()
        .test_id("create-contribution-card")
        .w_full()
        .max_w(px(376.0))
        .overflow_hidden()
        .rounded(radius)
        .ring(px(1.0))
        .ring_color(color(palette.foreground).opacity(0.10))
        .bg(color(palette.card))
        .text_color(color(palette.card_foreground))
        .child(
            view()
                .p(px(style.padding))
                .gap(px(4.0))
                .child(
                    text("Contribution History")
                        .font_family(heading.to_owned())
                        .text_size(px(16.0 * scale))
                        .font_weight(FontWeight::MEDIUM)
                        .when(nova_default, |title| title.translate_y(px(1.0))),
                )
                .child(
                    text("Last 6 months of activity")
                        .font_family(body.to_owned())
                        .text_size(px(style.body_size * scale))
                        .text_color(muted)
                        .when(nova_default, |description| description.translate_y(px(3.0))),
                ),
        )
        .child(
            view()
                .px(px(style.padding))
                .pb_4()
                .gap(px(22.0))
                .child(
                    view().h(px(199.0)).flex_row().items_end().children(
                        [
                            ("Dec", 92.0),
                            ("Jan", 127.0),
                            ("Feb", 104.0),
                            ("Mar", 150.0),
                            ("Apr", 86.0),
                            ("May", 162.0),
                        ]
                        .into_iter()
                        .map(|(month, height)| {
                            view()
                                .flex_1()
                                .items_center()
                                .gap_2()
                                .child(
                                    view()
                                        .w(relative(0.8))
                                        .max_w(px(40.0))
                                        .h(px(height))
                                        .rounded_t(px(radius.0.min(6.0)))
                                        .bg(bar),
                                )
                                .child(
                                    text(month)
                                        .text_xs()
                                        .text_color(muted)
                                        .when(nova_default, |label| label.translate_y(px(2.0))),
                                )
                        }),
                    ),
                )
                .child(
                    view()
                        .gap_3()
                        .style_when(|| !preview_is_compact(), |style| style.flex_row())
                        .children(stats.into_iter().map(|(label, value, hint)| {
                            view()
                                .flex_1()
                                .p_3()
                                .when(nova_default, |tile| tile.px(px(13.0)))
                                .gap_1()
                                .rounded(button_radius)
                                .bg(color(palette.muted).opacity(0.5))
                                .child(
                                    text(label)
                                        .text_xs()
                                        .letter_spacing(px(0.6))
                                        .font_weight(FontWeight::MEDIUM)
                                        .when(nova_default, |label| label.translate_y(px(-1.0)))
                                        .text_color(muted),
                                )
                                .child(text(value).text_lg().font_weight(FontWeight::SEMIBOLD))
                                .child(text(hint).text_sm().text_color(muted))
                        })),
                )
                .child(when(
                    move || show_report.get(),
                    move || text("6 contributions scheduled over the last 6 months.").text_sm(),
                )),
        )
        .child(
            view()
                .p(px(style.padding))
                .border_t(px(1.0))
                .border_color(color(palette.border))
                .bg(footer)
                .child(
                    Button::new("View Full Report")
                        .on_press(move || show_report.update(|open| *open = !*open))
                        .accessibility_state(move || AccessibilityState {
                            expanded: Some(show_report.get()),
                            ..Default::default()
                        })
                        .w_full()
                        .h(px(style.button_height))
                        .rounded(button_radius)
                        .bg(color(palette.primary))
                        .text_color(color(palette.primary_foreground))
                        .when(nova_default, |button| {
                            // Match the inset fill without shrinking the report button's hit area.
                            button.style_with(move |surface| {
                                surface
                                    .border(px(1.0))
                                    .border_color(button_edge)
                                    .pb(px(2.0))
                            })
                        }),
                ),
        )
}

pub(super) fn settings_icon(library: &str) -> CanvasView {
    let (path, stroke, scale) = match library {
        "hugeicons" => (
            include_str!("../../../assets/create-icons/hugeicons.path"),
            1.5,
            1.0,
        ),
        "tabler" => (
            include_str!("../../../assets/create-icons/tabler.path"),
            2.0,
            1.0,
        ),
        "phosphor" => (
            include_str!("../../../assets/create-icons/phosphor.path"),
            0.0,
            24.0 / 256.0,
        ),
        "remixicon" => (
            include_str!("../../../assets/create-icons/remixicon.path"),
            0.0,
            1.0,
        ),
        _ => (
            include_str!("../../../assets/create-icons/lucide.path"),
            2.0,
            1.0,
        ),
    };
    let painter = Painter::new().scale(scale, scale);
    let painter = if stroke > 0.0 {
        painter
            .stroke_style_from_view(SvgPaint::CurrentColor)
            .line_width(stroke)
            .line_cap(LineCap::Round)
            .line_join(LineJoin::Round)
            .stroke_svg(path)
    } else {
        painter
            .fill_style_from_view(SvgPaint::CurrentColor)
            .fill_svg(path)
    };
    canvas(painter).size(px(24.0)).flex_shrink_0()
}
