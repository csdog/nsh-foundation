//! Native typography playground for the five official Typeset preview fixtures.

use std::{borrow::Cow, sync::LazyLock};

use components::{
    button::{Button, ButtonSize, ButtonVariant, button},
    dialog::{Dialog, DialogContent, DialogHeader, DialogTitle},
    select::{Select, SelectContent, SelectItem, SelectTrigger, SelectValue},
};
use nsh_base::{table, table_body, table_cell, table_head, table_header, table_row, theme};
use nsh_core::{
    AccessibilityState, Checked, SvgPaint, WebElement,
    element::{StyleRefinement, app_url, pixel_ratio, round_to_nearest_pixel, set_clipboard_text},
    prelude::*,
};
use serde_json::Value;

use crate::examples::toggle_examples::icon;

const SAMPLES: [(&str, &str); 5] = [
    ("docs", "Docs"),
    ("chat", "Chat"),
    ("article", "Article"),
    ("changelog", "Changelog"),
    ("notes", "Notes"),
];

const LABELS: [&str; 7] = [
    "Measure", "Heading", "Body", "Mono", "Size", "Leading", "Flow",
];
const QUERY_KEYS: [&str; 7] = [
    "measure", "heading", "body", "mono", "scale", "leading", "flow",
];
const HEADINGS: &[&str] = &[
    "Inherit",
    "Geist",
    "Inter",
    "Noto Sans",
    "Nunito Sans",
    "Figtree",
    "Roboto",
    "Raleway",
    "DM Sans",
    "Public Sans",
    "Outfit",
    "Oxanium",
    "Manrope",
    "Space Grotesk",
    "Montserrat",
    "IBM Plex Sans",
    "Source Sans 3",
    "Instrument Sans",
    "Noto Serif",
    "Roboto Slab",
    "Merriweather",
    "Lora",
    "JetBrains Mono",
    "Geist Mono",
];
const FONTS: &[&str] = HEADINGS.split_at(1).1;
const OPTIONS: [&[&str]; 7] = [
    &["60ch", "70ch", "80ch", "90ch"],
    HEADINGS,
    FONTS,
    FONTS,
    &["14px", "15px", "16px", "18px"],
    &["Tight (1.6)", "Regular (1.75)", "Loose (1.9)"],
    &["Compact (1em)", "Regular (1.25em)", "Airy (2em)"],
];
const DEFAULTS: [&str; 7] = [
    "80ch",
    "Inherit",
    "Geist",
    "Geist Mono",
    "15px",
    "Regular (1.75)",
    "Regular (1.25em)",
];
// Previously shared Native Shell links can still load their original values.
const LEGACY_OPTIONS: [&[&str]; 7] = [
    &["50ch", "65ch", "Full width"],
    &["Playfair Display"],
    &["Playfair Display"],
    &[],
    &["20px"],
    &["Compact (1.45)", "Relaxed (2.0)"],
    &["Compact (0.8em)", "Relaxed (1.6em)"],
];
const UI_FONT: &str = "Foundation Preview 11";
const MONO_FONT: &str = "Foundation Preview 12";
const EXPORT_PANE_BREAKPOINT: f32 = 1280.0;
const MATH_FONT: &str = "15px 'Latin Modern Math'";
const MATH_SCRIPT_FONT: &str = "10.5px 'Latin Modern Math'";
const TYPESET_CSS: &str = include_str!("../../../../../vendors/shadcn/typeset/typeset.css");
const CHAT_QUESTION: &str =
    "My Next.js dev server takes forever to start. How do I figure out what's actually slow?";

static SAMPLE_DATA: LazyLock<Value> = LazyLock::new(|| {
    serde_json::from_str(include_str!(
        "../../../../../vendors/shadcn/typeset/samples.json"
    ))
    .expect("bundled Typeset fixtures")
});

type Settings = [Signal<Option<SharedString>>; 7];

fn selected(settings: Settings, index: usize) -> SharedString {
    settings[index].get().unwrap_or(DEFAULTS[index].into())
}

fn selected_font(settings: Settings, index: usize) -> SharedString {
    let face = selected(settings, index);
    if index == 1 && face.as_ref() == "Inherit" {
        selected(settings, 2)
    } else {
        face
    }
}

fn option_value(index: usize, label: &str) -> Cow<'_, str> {
    if (1..=3).contains(&index) {
        return Cow::Owned(font_slug(label));
    }
    Cow::Borrowed(match index {
        0 => label.strip_suffix("ch").unwrap_or(label),
        4 => label.strip_suffix("px").unwrap_or(label),
        _ => label
            .split_once(" (")
            .and_then(|(_, value)| value.strip_suffix(')'))
            .unwrap_or(label),
    })
}

fn query_choice(index: usize, value: &str) -> Option<&'static str> {
    OPTIONS[index]
        .iter()
        .chain(LEGACY_OPTIONS[index])
        .copied()
        .find(|label| *label == value || option_value(index, label).as_ref() == value)
}

fn preview_query(settings: Settings, scene: usize) -> String {
    let mut query = url::form_urlencoded::Serializer::new(String::new());
    query.append_pair("item", SAMPLES[scene].0);
    query.append_pair("display", "preview");
    for (index, key) in QUERY_KEYS.into_iter().enumerate() {
        let value = selected(settings, index);
        if value.as_ref() != DEFAULTS[index] {
            query.append_pair(key, &option_value(index, &value));
        }
    }
    query.finish()
}

fn font(font: &str) -> &'static str {
    match font {
        "Inter" => "Foundation Preview 01",
        "Noto Sans" => "Foundation Preview 02",
        "Nunito Sans" => "Foundation Preview 03",
        "Figtree" => "Foundation Preview 04",
        "Roboto" => "Foundation Preview 05",
        "Raleway" => "Foundation Preview 06",
        "DM Sans" => "Foundation Preview 07",
        "Public Sans" => "Foundation Preview 08",
        "Outfit" => "Foundation Preview 09",
        "JetBrains Mono" => "Foundation Preview 10",
        "Lora" => "Foundation Preview 13",
        "Merriweather" => "Foundation Preview 14",
        "Playfair Display" => "Foundation Preview 15",
        "Noto Serif" => "Foundation Preview 16",
        "Roboto Slab" => "Foundation Preview 17",
        "Oxanium" => "Foundation Preview 18",
        "Manrope" => "Foundation Preview 19",
        "Space Grotesk" => "Foundation Preview 20",
        "Montserrat" => "Foundation Preview 21",
        "IBM Plex Sans" => "Foundation Preview 22",
        "Source Sans 3" => "Foundation Preview 23",
        "Instrument Sans" => "Foundation Preview 24",
        "Geist Mono" => MONO_FONT,
        _ => UI_FONT,
    }
}

#[derive(Clone, Copy)]
enum Measure {
    Em(f32),
    LegacyCh(f32),
    Full,
}

impl Measure {
    fn read(label: &str) -> Self {
        match label {
            "60ch" => Self::Em(28.0),
            "70ch" => Self::Em(33.0),
            "90ch" => Self::Em(42.0),
            "50ch" => Self::LegacyCh(50.0),
            "65ch" => Self::LegacyCh(65.0),
            "Full width" => Self::Full,
            _ => Self::Em(37.0),
        }
    }

    fn width(self, size: f32, rendered_size: f32, available: f32) -> f32 {
        match self {
            Self::Em(ems) => (ems * size).min(available),
            Self::LegacyCh(chars) => (chars * rendered_size * 0.4625).min(available),
            Self::Full => available,
        }
    }

    fn css(self) -> String {
        match self {
            Self::Em(ems) => format!("{ems}em"),
            Self::LegacyCh(chars) => format!("{chars}ch"),
            Self::Full => "none".to_owned(),
        }
    }
}

#[derive(Clone, Copy)]
struct Typography {
    size: f32,
    leading: f32,
    flow: f32,
    measure: Measure,
    body: &'static str,
    heading: &'static str,
    mono: &'static str,
}

impl Typography {
    fn read(values: Settings) -> Self {
        let number = |index, fallback| {
            option_value(index, &selected(values, index))
                .trim_end_matches("em")
                .parse()
                .unwrap_or(fallback)
        };
        Self {
            size: number(4, 15.0),
            leading: number(5, 1.75),
            flow: number(6, 1.25),
            measure: Measure::read(&selected(values, 0)),
            body: font(&selected_font(values, 2)),
            heading: font(&selected_font(values, 1)),
            mono: font(&selected_font(values, 3)),
        }
    }
}

// The shadcn site uses black on light surfaces and white in the export pane.
// Keep these overrides local so the surrounding docs retain their own palette.
fn preview_foreground() -> AdaptiveColor {
    let palette = theme();
    palette
        .color("typeset-foreground")
        .unwrap_or_else(|| AdaptiveColor::new(nsh_core::Hsla::black(), palette.foreground.dark))
}

fn export_foreground() -> AdaptiveColor {
    theme()
        .color("typeset-export-foreground")
        .unwrap_or_else(|| AdaptiveColor::new(preview_foreground().light, nsh_core::Hsla::white()))
}

fn dark_panel(style: StyleRefinement) -> StyleRefinement {
    style
        .bg(control_background())
        .text_color(|| theme().foreground.dark)
        .rounded(px(18.0))
        .p(px(11.0))
}

fn control_background() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0x2e2e2e), rgb(0x161616))
}

fn control_border() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0x424242), rgb(0x2c2c2c))
}

const CONTROL_FOOTER_BACKGROUND: AdaptiveColor = AdaptiveColor::rgb(0x292929, 0x1d1d1d);

fn control_footer(style: StyleRefinement) -> StyleRefinement {
    style
        .border_t(px(1.0))
        .border_color(AdaptiveColor::new(rgb(0x3f3f3f), rgb(0x343434)))
        .bg(CONTROL_FOOTER_BACKGROUND)
}

fn frame_style(style: StyleRefinement) -> StyleRefinement {
    style
        .min_h(px(0.0))
        .min_w(px(0.0))
        // A ring leaves the entire measured viewport available for the preview.
        .rounded(px(18.0))
        .ring(px(1.0))
        .ring_color(|| theme().border)
        .bg(|| theme().background)
}

fn picker(index: usize, settings: Settings, mobile: bool) -> Select {
    let label = LABELS[index];
    let font_marker = (1..=3).contains(&index);
    let marker = match index {
        1..=3 => text("Aa")
            .text_size(px(16.0))
            .font_family(move || font(&selected_font(settings, index)))
            .whitespace_nowrap()
            .into_element(),
        _ => icon(
            match index {
                0 => "M1.3 8h13.4M3.4 6 1.3 8l2.1 2M12.6 6l2.1 2-2.1 2",
                4 => "M1.5 5.7Q1.5 4 3.2 4h5.3q1.5 0 1.5 1.7M5.7 4v9M4.2 13h3M9 9V8h5v1M11.5 8v6M10.5 14h2",
                5 => "M2 2.5h10M2 13.5h10M4.25 11l2.4-5.6q.35-.7.7 0L9.75 11M5.1 9h3.8",
                _ => "M3 2h10M3 14h10M8 4.5v7M6 6.5l2-2 2 2M6 9.5l2 2 2-2",
            },
            false,
        )
        .into_element(),
    };
    let surface = view()
        .h(px(if mobile { 62.0 } else { 54.0 }))
        .w_full()
        .px(px(if mobile { 11.0 } else { 10.0 }))
        .flex_row()
        .items_center()
        .gap_1()
        .rounded(px(if mobile { 15.0 } else { 12.0 }))
        .border(px(1.0))
        .border_color(control_border())
        .bg(control_background())
        .focus_visible(|style| style.ring(px(2.0)).ring_color(rgb(0xa3a3a3)))
        .child(
            view()
                .flex_1()
                .min_w(px(0.0))
                .child(
                    text(label)
                        .text_xs()
                        .text_color(|| theme().muted_foreground.dark),
                )
                .child(
                    text(move || {
                        if index == 1 {
                            selected_font(settings, index)
                        } else {
                            selected(settings, index)
                        }
                    })
                    .text_sm()
                    .font_weight(FontWeight::MEDIUM)
                    .text_color(|| theme().foreground.dark)
                    .truncate(),
                )
                .accessibility_elements_hidden(true),
        )
        .child(
            view()
                .size(px(16.0))
                .flex_shrink_0()
                .items_center()
                .justify_center()
                .when(font_marker, |mark| {
                    mark.me(px(if mobile { 6.0 } else { -2.0 }))
                        .translate_y(px(-1.0))
                })
                .text_color(|| theme().foreground.dark)
                .accessibility_elements_hidden(true)
                .child(marker),
        );
    let content = OPTIONS[index]
        .iter()
        .fold(SelectContent::new(), |menu, &choice| {
            menu.item(SelectItem::new(choice, choice))
        });
    Select::new(
        label,
        SelectTrigger::new(SelectValue::new(DEFAULTS[index])).surface(surface),
        content,
    )
    .value(settings[index])
}

fn panel_button(
    label: &'static str,
    height: f32,
    background: AdaptiveColor,
    border: AdaptiveColor,
    action: impl Fn() + 'static,
) -> View {
    Button::new(label)
        .variant(ButtonVariant::Outline)
        .style_with(move |button| {
            button
                .w_full()
                .h(px(height))
                .bg(background)
                .border_color(border)
                .text_color(|| theme().foreground.dark)
                .rounded(px(10.0))
        })
        .on_press(action)
}

fn footer_button(label: &'static str, height: f32, action: impl Fn() + 'static) -> View {
    panel_button(
        label,
        height,
        CONTROL_FOOTER_BACKGROUND,
        AdaptiveColor::new(rgb(0x494949), rgb(0x3f3f3f)),
        action,
    )
}

fn rail_rule(before: f32, after: f32) -> View {
    view()
        .h(px(1.0))
        .flex_shrink_0()
        .mx(px(-11.0))
        .mt(px(before))
        .mb(px(after))
        .bg(control_border())
}

fn desktop_controls(
    settings: Settings,
    menu: Dialog,
    get_code: Dialog,
    shuffle: impl Fn() + 'static,
) -> View {
    view()
        .style_with(dark_panel)
        .w(px(192.0))
        .self_start()
        .overflow_hidden()
        .child(
            panel_button(
                "Menu",
                38.0,
                control_background(),
                control_border(),
                move || menu.open.set(true),
            )
            .justify_between()
            .px(px(10.0))
            .child(
                view()
                    .accessibility_elements_hidden(true)
                    .child(icon("M1 5h14M1 11h14", false)),
            ),
        )
        .child(rail_rule(11.0, 12.0))
        .child(picker(0, settings, false))
        .child(rail_rule(14.0, 13.0))
        .child(
            view()
                .gap(px(11.0))
                .children((1..4).map(move |index| picker(index, settings, false))),
        )
        .child(rail_rule(14.0, 13.0))
        .child(
            view()
                .gap(px(11.0))
                .children((4..7).map(move |index| picker(index, settings, false))),
        )
        .child(
            view()
                .style_with(control_footer)
                .mx(px(-11.0))
                .mt(px(12.0))
                .mb(px(-11.0))
                .p_3()
                .gap(px(6.0))
                .child(footer_button("Shuffle", 32.0, shuffle))
                .child(when(
                    || window().width.0 < EXPORT_PANE_BREAKPOINT,
                    move || footer_button("Get Code", 32.0, move || get_code.open.set(true)),
                )),
        )
}

fn mobile_controls(settings: Settings, get_code: Dialog, shuffle: impl Fn() + 'static) -> View {
    view()
        .h(px(152.0))
        .flex_shrink_0()
        .overflow_hidden()
        .rounded(px(18.0))
        .border(px(1.0))
        .border_color(AdaptiveColor::new(rgb(0x333333), rgb(0x1f1f1f)))
        .bg(control_background())
        .pt(px(11.0))
        .gap(px(12.0))
        .child(
            scroll()
                .horizontal()
                .w_full()
                .h(px(62.0))
                .flex_shrink_0()
                .scrollbar(false)
                .test_id("typeset-settings-scroll")
                .child(
                    view()
                        .flex_row()
                        .gap_2()
                        .px(px(11.0))
                        .w(px(7.0 * 146.0 + 6.0 * 8.0 + 22.0))
                        .children((1..7).chain(std::iter::once(0)).map(move |index| {
                            view()
                                .w(px(146.0))
                                .flex_shrink_0()
                                .child(picker(index, settings, true))
                        })),
                ),
        )
        .child(
            view()
                .flex_row()
                .flex_1()
                .gap_2()
                .style_with(control_footer)
                .px(px(11.0))
                .py(px(12.0))
                .child(footer_button("Get Code", 40.0, move || get_code.open.set(true)).flex_1())
                .child(footer_button("Shuffle", 40.0, shuffle).flex_1()),
        )
}

fn inline(runs: &'static Value, typography: Typography) -> Text {
    inline_with_prefix(runs, typography, None)
}

fn inline_with_prefix(
    runs: &'static Value,
    typography: Typography,
    prefix: Option<(View, Points)>,
) -> Text {
    let (prefix, space_adjustment) = prefix.unzip();
    let mut line = text("")
        .font_family(typography.body)
        .text_size(px(typography.size))
        .child(prefix)
        .child(space_adjustment.map(|adjustment| text(" ").letter_spacing(adjustment)));
    let mut space = true;
    for run in runs.as_array().into_iter().flatten() {
        if run[0] == "math" && run[1] == "euler-identity" {
            line = line.child(inline_euler_identity(typography.size));
            space = false;
            continue;
        }
        let mut content = String::new();
        for ch in run[1].as_str().unwrap_or_default().chars() {
            if ch.is_ascii_whitespace() {
                if !space {
                    content.push(' ');
                }
                space = true;
            } else {
                content.push(ch);
                space = false;
            }
        }
        let span = match run[0].as_str().unwrap_or_default() {
            "bold" => text(content).font_weight(FontWeight::SEMIBOLD),
            "code" => text(content)
                .font_family(typography.mono)
                .text_size(px(typography.size * 0.85))
                .px(px(typography.size * 0.85 * 0.3))
                .py(px(typography.size * 0.85 * 0.125))
                .rounded(px(typography.size * 0.85 * 0.35))
                .bg(|| theme().muted),
            "emphasis" => text(content).italic(),
            "link" => text(content)
                .font_weight(FontWeight::MEDIUM)
                .underline()
                .text_decoration_color(|| preview_foreground().opacity(0.3)),
            _ => text(content),
        };
        line = line.child(span);
    }
    line
}

fn inline_euler_identity(size: f32) -> CanvasView {
    let scale = size / 15.0;
    let painter = Painter::new()
        .scale(scale, scale)
        .fill_style_from_view(SvgPaint::CurrentColor)
        .font(MATH_SCRIPT_FONT)
        .fill_text("𝑖𝜋", 7.0, 8.0)
        .font(MATH_FONT)
        .fill_text("𝑒", 0.0, 13.4)
        .fill_text("+", 20.8, 13.4)
        .fill_text("1", 35.8, 13.4)
        .fill_text("=", 47.5, 13.4)
        .fill_text("0", 63.3, 13.4);
    canvas(painter)
        .w(px(70.8 * scale))
        .h(px(15.5 * scale))
        // Canvas attaches by its bottom edge, but the formula's baseline is above it.
        .translate_y(px(2.1 * scale))
        .role(AccessibilityRole::Image)
        .label("e to the power of i pi plus one equals zero")
}

// Chromium advances its layout in units of 1/64 CSS pixel.
const CSS_LAYOUT_UNIT: f32 = 1.0 / 64.0;

fn css_layout_points(points: f32) -> f32 {
    if cfg!(target_arch = "wasm32") {
        (points / CSS_LAYOUT_UNIT).floor() * CSS_LAYOUT_UNIT
    } else {
        points
    }
}

// Restore a fractional text origin inside a pixel-aligned Web view.
fn text_inset_offset(left: f32, inset: f32) -> Points {
    if cfg!(target_arch = "wasm32") {
        px(inset) - (round_to_nearest_pixel(px(left + inset)) - round_to_nearest_pixel(px(left)))
    } else {
        px(0.0)
    }
}

// NSH keeps fractional line advances. Match Chromium's layout precision once
// instead of subtracting a rounding margin from every paragraph and list item.
fn text_block(text: Text, line_height: f32) -> View {
    view().child(text.line_height(px(css_layout_points(line_height))))
}

// Web rounds both edges of a block, but the text runs keep fractional
// advances. When the rounded box gained more than half a physical pixel,
// avoid moving the whole paragraph up if the lines already span that phase.
fn paragraph_shift(height: f32, leading: f32, ratio: f32) -> f32 {
    let step = leading * ratio;
    let measured = height * ratio;
    let lines = (measured / step).round();
    let excess = measured - lines * step;
    let phase = (step - step.round()).abs() * (lines - 1.0);
    if phase >= 0.5 && excess > 0.5 && excess < 1.0 {
        0.0
    } else {
        -1.0
    }
}

fn paragraph_block(block: View, leading: f32) -> View {
    if !cfg!(target_arch = "wasm32") {
        return block;
    }
    let leading = css_layout_points(leading);
    let ratio = pixel_ratio().max(f32::MIN_POSITIVE);
    if (leading * ratio).fract() == 0.0 {
        return block.translate_y(px(-1.0));
    }
    let offset = signal(-1.0);
    block
        .on_layout(move |bounds: &Bounds<Points>| {
            let shift = paragraph_shift(bounds.size.height.0, leading, ratio);
            if offset.get_untracked() != shift {
                offset.set(shift);
            }
        })
        .translate_y(move || px(offset.get()))
}

fn heading_metrics(tag: &str) -> Option<(f32, f32)> {
    match tag {
        "h1" => Some((1.75, 1.3)),
        "h2" => Some((1.25, 1.4)),
        "h3" => Some((1.125, 1.45)),
        _ => None,
    }
}

fn task_checkbox(item: &'static Value, typography: Typography) -> (View, Points) {
    let checked = item["checked"].as_bool().unwrap_or(false);
    let state = if checked {
        Checked::True
    } else {
        Checked::False
    };
    let width = px(13.0 + typography.size * 0.5);
    // Restore the fractional attachment width through the following space.
    let space_adjustment = if cfg!(target_arch = "wasm32") {
        width - round_to_nearest_pixel(width)
    } else {
        px(0.0)
    };
    let checkbox = view().align_text_bottom().w(width).h(px(13.0)).child(
        view()
            .size(px(13.0))
            .translate_y(px(-typography.size * 0.22))
            .items_center()
            .justify_center()
            .rounded(px(2.0))
            .when(!checked, |checkbox| {
                checkbox
                    .border(px(1.0))
                    .border_color(AdaptiveColor::new(rgb(0xd1d1d1), rgb(0x626262)))
            })
            .bg(if checked {
                AdaptiveColor::new(rgb(0xd1d1d1), rgb(0x757575))
            } else {
                AdaptiveColor::new(rgb(0xf8f8f8), rgb(0x3b3b3b))
            })
            .text_color(AdaptiveColor::new(rgb(0xededed), rgb(0x3b3b3b)))
            .role(AccessibilityRole::Checkbox)
            .disabled(true)
            .label(item["label"].as_str().unwrap_or("Action item"))
            .accessibility_state(move || AccessibilityState {
                checked: Some(state),
                disabled: true,
                ..Default::default()
            })
            .child(checked.then(|| icon("M2.8 6.5l2.6 2.7 4.8-6", false).size(px(13.0)))),
    );
    (checkbox, space_adjustment)
}

fn list_marker(index: usize, typography: Typography, depth: usize, ordered: bool) -> View {
    let size = typography.size;
    let line_height = size * typography.leading;
    let mark = view().absolute().accessibility_elements_hidden(true);
    if ordered {
        return mark.left(px(0.0)).top(px(0.0)).child(
            text(format!("{}.", index + 1))
                .font_family(typography.body)
                .text_size(px(size))
                .w(px(size * 1.25))
                .text_right()
                .whitespace_nowrap()
                .line_height(px(line_height))
                .text_color(|| theme().muted_foreground),
        );
    }
    let diameter = size * 0.35;
    mark.left(px(size * 0.4))
        .top(px((line_height - diameter) * 0.5))
        .size(px(diameter))
        .when(depth < 2, |mark| mark.rounded_full())
        .when(depth == 1, |mark| {
            mark.border(px(1.0))
                .border_color(|| theme().muted_foreground)
        })
        .when(depth != 1, |mark| mark.bg(|| theme().muted_foreground))
}

fn sample_list(block: &'static Value, typography: Typography, depth: usize, left: f32) -> View {
    let ordered = block["tag"] == "ol";
    let tasks = block["task_list"].as_bool().unwrap_or(false);
    let row_gap = px(typography.size * 0.5);
    let indent = css_layout_points(typography.size * if tasks { 0.25 } else { 1.5 })
        + css_layout_points(typography.size * 0.4);
    let content_left = left + indent;
    let offset = text_inset_offset(left, indent);
    view()
        .web_element(if ordered {
            WebElement::Ol
        } else {
            WebElement::Ul
        })
        .role(AccessibilityRole::List)
        .gap(row_gap)
        .children(
            block["items"]
                .as_array()
                .into_iter()
                .flatten()
                .enumerate()
                .map(move |(index, item)| {
                    let runs = if item.is_array() { item } else { &item["runs"] };
                    let line = inline_with_prefix(
                        runs,
                        typography,
                        tasks.then(|| task_checkbox(item, typography)),
                    );
                    view()
                        .web_element(WebElement::Li)
                        .relative()
                        .min_w(px(0.0))
                        .pl(px(indent))
                        .gap(row_gap)
                        .child(
                            text_block(line, typography.size * typography.leading)
                                .when(offset.0 != 0.0, |line| line.translate_x(offset)),
                        )
                        .child(item["nested"].is_object().then(|| {
                            sample_list(&item["nested"], typography, depth + 1, content_left)
                                .when(offset.0 != 0.0, |list| list.translate_x(offset))
                        }))
                        .child((!tasks).then(|| list_marker(index, typography, depth, ordered)))
                }),
        )
}

fn sample_block(
    block: &'static Value,
    typography: Typography,
    content_width: f32,
    article_left: f32,
    fixed_code_height: bool,
    compact_content: bool,
) -> View {
    let tag = block["tag"].as_str().unwrap_or_default();
    let line_height = typography.size * typography.leading;
    if let Some((ratio, leading)) = heading_metrics(tag) {
        let size = typography.size * ratio;
        return text_block(
            inline(&block["runs"], typography)
                .font_family(typography.heading)
                .role(AccessibilityRole::Header)
                .accessibility_level(match tag {
                    "h1" => 1_u32,
                    "h2" => 2,
                    _ => 3,
                })
                .text_size(px(size))
                .font_weight(FontWeight::SEMIBOLD),
            size * leading,
        );
    }
    match tag {
        "ul" | "ol" => sample_list(block, typography, 0, article_left),
        "pre" => {
            let size = typography.size * 0.875;
            let code = block["plain"].as_str().unwrap_or_default();
            let lines = code.split('\n').count() as f32;
            let leading = size * 1.5;
            let text_leading = css_layout_points(leading);
            let inset_x = css_layout_points(size);
            let inset = css_layout_points(size * 0.75);
            let height = lines * text_leading + 2.0 * inset;
            let origin = code_origin_adjustment(compact_content);
            code_surface(
                code,
                typography.mono,
                size,
                text_leading,
                [inset_x, inset + origin, inset - origin],
                [text_inset_offset(article_left, inset_x), px(0.0)],
            )
            .when(fixed_code_height, |surface| surface.h(px(height)))
            .rounded(px(11.0))
            .bg(|| theme().muted)
        }
        "hr" => view().h(px(1.0)).bg(|| theme().border),
        "blockquote" => {
            let border = 2.0;
            let padding = css_layout_points(typography.size);
            let offset = text_inset_offset(article_left, border + padding);
            view()
                .web_element(WebElement::Blockquote)
                .border_l(px(border))
                .border_color(|| theme().border)
                .pl(px(padding))
                .child(
                    text_block(inline(&block["runs"], typography), line_height)
                        .when(offset.0 != 0.0, |quote| quote.translate_x(offset)),
                )
        }
        "math" => sample_math(block, typography, content_width, compact_content),
        "figure" => {
            let caption = block["caption"].as_str().unwrap_or_default();
            let portrait = caption == "Space is material.";
            let source = if portrait {
                asset!("typeset-article-2.jpg")
            } else {
                asset!("typeset-article-1.jpg")
            };
            view()
                .web_element(WebElement::Figure)
                .gap(px(typography.size * 0.75))
                .items_center()
                .child(
                    image(source)
                        .label(caption)
                        .w_full()
                        .rounded(px(10.0))
                        .grayscale(1.0)
                        .style_when(dark, |style| style.brightness(0.5))
                        .object_fit(ResizeMode::Cover)
                        .aspect_ratio(if portrait { 3.0 / 4.0 } else { 16.0 / 9.0 }),
                )
                .child(
                    text_block(
                        text(caption)
                            .font_family(typography.body)
                            .text_size(px(typography.size * 0.875))
                            .text_color(|| theme().muted_foreground),
                        typography.size * 0.875 * typography.leading,
                    )
                    .web_element(WebElement::Figcaption),
                )
        }
        _ => {
            let paragraph = inline(&block["runs"], typography);
            // NSH Web measures words and spaces in separate spans. Rounding
            // each advance to 1/64 px can push an otherwise fitting line
            // over the boundary. Allow up to 1/8 px for accumulated error
            // without widening the paragraph container or moving its origin.
            let paragraph = if cfg!(target_arch = "wasm32") && tag == "p" {
                paragraph.mr(px(-8.0 * CSS_LAYOUT_UNIT))
            } else {
                paragraph
            };
            if tag == "p" {
                let text = paragraph.web_element(WebElement::P);
                paragraph_block(text_block(text, line_height), line_height)
            } else {
                text_block(paragraph, line_height)
            }
        }
    }
}

fn sample_math(
    block: &Value,
    typography: Typography,
    content_width: f32,
    compact_content: bool,
) -> View {
    // The bundled examples use Latin Modern Math, with coordinates in points at 15 px.
    const QUADRATIC_MAIN_BASELINE: f32 = 30.078_125;
    const QUADRATIC_NUMERATOR_BASELINE: f32 = 19.9375;
    const QUADRATIC_DENOMINATOR_BASELINE: f32 = 40.359_375;
    let (symbol_width, height, tokens, label): (f32, f32, &[_], _) = match block["formula"].as_str()
    {
        Some("quadratic") => (
            134.0,
            44.0,
            &[
                ("𝑥", 0.0, QUADRATIC_MAIN_BASELINE, 15),
                ("=", 13.0, QUADRATIC_MAIN_BASELINE, 15),
                ("−", 29.0, QUADRATIC_NUMERATOR_BASELINE, 15),
                ("𝑏", 40.5, QUADRATIC_NUMERATOR_BASELINE, 15),
                ("±", 50.3, QUADRATIC_NUMERATOR_BASELINE, 15),
                ("𝑏", 77.6, QUADRATIC_NUMERATOR_BASELINE, 15),
                ("2", 84.2, 12.6875, 10),
                ("−", 93.5, QUADRATIC_NUMERATOR_BASELINE, 15),
                ("4", 108.5, QUADRATIC_NUMERATOR_BASELINE, 15),
                ("𝑎", 116.1, QUADRATIC_NUMERATOR_BASELINE, 15),
                ("𝑐", 124.0, QUADRATIC_NUMERATOR_BASELINE, 15),
                ("2", 73.5, QUADRATIC_DENOMINATOR_BASELINE, 15),
                ("𝑎", 81.0, QUADRATIC_DENOMINATOR_BASELINE, 15),
            ],
            "x equals negative b plus or minus the square root of b squared minus four a c, all divided by two a",
        ),
        Some("binomial-fourth-power") => (
            275.0,
            28.0,
            &[
                ("(", 4.0, 20.0, 15),
                ("𝑎", 13.1, 20.0, 15),
                ("+", 24.4, 20.0, 15),
                ("𝑏", 39.4, 20.0, 15),
                (")", 49.0, 20.0, 15),
                ("4", 59.0, 11.5, 10),
                ("=", 69.2, 20.0, 15),
                ("𝑎", 85.0, 20.0, 15),
                ("4", 93.0, 14.3, 10),
                ("+", 102.4, 20.0, 15),
                ("4", 117.4, 20.0, 15),
                ("𝑎", 124.9, 20.0, 15),
                ("3", 132.8, 14.3, 10),
                ("𝑏", 138.9, 20.0, 15),
                ("+", 148.7, 20.0, 15),
                ("6", 163.7, 20.0, 15),
                ("𝑎", 171.2, 20.0, 15),
                ("2", 179.1, 14.3, 10),
                ("𝑏", 185.2, 20.0, 15),
                ("2", 191.6, 12.5, 10),
                ("+", 201.0, 20.0, 15),
                ("4", 216.0, 20.0, 15),
                ("𝑎", 223.5, 20.0, 15),
                ("𝑏", 231.5, 20.0, 15),
                ("3", 237.9, 12.5, 10),
                ("+", 247.3, 20.0, 15),
                ("𝑏", 262.3, 20.0, 15),
                ("4", 268.8, 12.5, 10),
            ],
            "a plus b to the fourth power equals a to the fourth plus four a cubed b plus six a squared b squared plus four a b cubed plus b to the fourth",
        ),
        _ => return view(),
    };
    let scale = typography.size / 15.0;
    let width = symbol_width * scale;
    let mut painter = Painter::new()
        .scale(scale, scale)
        .fill_style_from_view(SvgPaint::CurrentColor);
    let quadratic = block["formula"] == "quadratic";
    if quadratic {
        painter = painter
            .fill_rect(29.0, 25.9, 104.0, 0.7)
            .stroke_style_from_view(SvgPaint::CurrentColor)
            .line_width(0.75)
            .stroke_svg("M64 15.3 67.1 13.4 70.9 21.2 77.9 6.6H130");
    }
    for &(symbol, x, y, size) in tokens {
        painter = painter
            .font(if size == 15 {
                MATH_FONT
            } else {
                MATH_SCRIPT_FONT
            })
            .fill_text(symbol, x, y);
    }
    view()
        .w_full()
        .min_w(px(0.0))
        .when(
            cfg!(target_arch = "wasm32") && !compact_content,
            // Keep the fractional advance of the 15px reference MathML box.
            |formula| {
                if quadratic {
                    formula.min_h(px(css_layout_points(44.109_375 * scale)))
                } else {
                    formula.mb(px(css_layout_points(27.75 * scale) - height * scale))
                }
            },
        )
        .child(
            scroll().horizontal().w_full().scrollbar(false).child(
                view()
                    .w(px(content_width.max(width)))
                    .flex_shrink_0()
                    .items_center()
                    .child(
                        canvas(painter)
                            .w(px(width))
                            .h(px(height * scale))
                            .when(
                                cfg!(target_arch = "wasm32") && !compact_content && !quadratic,
                                |canvas| canvas.translate_y(px(-1.0)),
                            )
                            .role(AccessibilityRole::Image)
                            .label(label),
                    ),
            ),
        )
}

fn sample_table(
    block: &'static Value,
    typography: Typography,
    content_width: f32,
    viewport_width: f32,
    text_offset_y: f32,
) -> View {
    let rows = block["rows"]
        .as_array()
        .map(Vec::as_slice)
        .unwrap_or_default();
    let Some(header) = rows.first().and_then(Value::as_array) else {
        return view();
    };
    let size = typography.size;
    let leading = size * 1.5;
    let two_columns = header.len() == 2;
    let widths = if two_columns {
        let symptom = (content_width * 0.1864 + size * 2.896).min(content_width / 2.0);
        vec![symptom, content_width - symptom]
    } else {
        // Use the reference table’s intrinsic widths in em, then its proportions when it fits.
        let minimum = [6.0944, 14.7361, 7.8194].map(|em| size * em);
        if content_width >= minimum.iter().sum() {
            [0.1648, 0.423, 0.4122]
                .map(|portion| content_width * portion)
                .to_vec()
        } else {
            minimum.to_vec()
        }
    };
    let right_column_inset = if cfg!(target_arch = "wasm32") && two_columns {
        // Let text use the last partial pixel of the cell's content box.
        let ratio = pixel_ratio().max(f32::MIN_POSITIVE);
        px((size * ratio).floor() / ratio)
    } else {
        px(size)
    };
    let cell_style = |index: usize, width: f32, row_inset: f32| {
        move |style: StyleRefinement| {
            style
                .min_w(px(0.0))
                .w(px(width))
                .flex_shrink_0()
                .pl(px(if index == 0 { 0.0 } else { size }))
                .pr(if index == 1 {
                    right_column_inset
                } else {
                    px(size)
                })
                .py(px(size * row_inset))
        }
    };
    let cell_text = |cell: &'static Value| {
        let content = if let Some(plain) = cell.as_str() {
            text(plain).font_family(typography.body).text_size(px(size))
        } else {
            inline(cell, typography)
        };
        content.tabular_nums()
    };
    let mut column_left = 0.0;
    let offsets: Vec<_> = widths
        .iter()
        .enumerate()
        .map(|(index, width)| {
            let inset = if index == 0 { 0.0 } else { column_left + size };
            column_left += width;
            text_inset_offset(viewport_width - content_width, inset)
        })
        .collect();
    let place_text = |index: usize, content: Text| {
        let content = content.when(!two_columns && index == 0, |text| text.whitespace_nowrap());
        text_block(content, leading)
            .when(offsets[index].0 != 0.0, |text| {
                text.translate_x(offsets[index])
            })
            .when(
                cfg!(target_arch = "wasm32") && text_offset_y != 0.0,
                |text| text.translate_y(px(text_offset_y)),
            )
    };
    let table_width = widths.iter().sum::<f32>();
    let visible_width = table_width.min(viewport_width);
    let surface = view()
        .w_full()
        .min_w(px(0.0))
        .when(visible_width > content_width, |surface| {
            surface.w(px(visible_width))
        });
    surface.child(
        scroll().horizontal().w_full().scrollbar(false).child(
            table()
                .accessibility_label(Some("Typeset example table".into()))
                .w(px(table_width))
                .flex_shrink_0()
                .border_b(px(1.0))
                .border_color(|| theme().border)
                .child(table_header().child(table_row().flex_row().children(
                    header.iter().zip(widths.iter().copied()).enumerate().map(
                        |(index, (cell, width))| {
                            table_head()
                                .style_with(cell_style(index, width, 0.65))
                                .child(place_text(
                                    index,
                                    cell_text(cell).font_weight(FontWeight::MEDIUM),
                                ))
                        },
                    ),
                )))
                .child(table_body().children(rows[1..].iter().map(|row| {
                    table_row()
                        .flex_row()
                        .items_start()
                        .border_t(px(1.0))
                        .border_color(|| theme().border)
                        .children(
                            row.as_array()
                                .into_iter()
                                .flatten()
                                .zip(widths.iter().copied())
                                .enumerate()
                                .map(|(index, (cell, width))| {
                                    table_cell()
                                        .style_with(cell_style(index, width, 0.75))
                                        .child(place_text(index, cell_text(cell)))
                                }),
                        )
                }))),
        ),
    )
}

fn snippet(value: impl Into<SharedString>, face: &'static str) -> View {
    let value = value.into();
    let line_height = 22.75;
    let lines = value.split('\n').count() as f32;
    let inset = 12.0;
    // Web positions each monospace run independently. Align the code
    // baseline without shifting the scroll viewport or its background.
    let baseline = if cfg!(target_arch = "wasm32") {
        -1.0
    } else {
        0.0
    };
    code_surface(
        value,
        face,
        14.0,
        line_height,
        [inset, inset, inset],
        [px(0.0), px(baseline)],
    )
    .h(px(lines * css_layout_points(line_height) + 2.0 * inset))
    .bg(AdaptiveColor::new(rgb(0xf9f9f9), rgb(0x1b1b1b)))
    .text_color(export_foreground)
}

// The desktop code surface begins on the containing pixel. NSH rounds
// both edges, so move the outer box by half a pixel, then compensate in
// its padding and flow margins to keep lines and following blocks in place.
fn code_origin_adjustment(compact: bool) -> f32 {
    if cfg!(target_arch = "wasm32") && !compact {
        0.5 / pixel_ratio().max(1.0)
    } else {
        0.0
    }
}

fn code_surface(
    value: impl Into<SharedString>,
    face: &'static str,
    size: f32,
    leading: f32,
    [horizontal, top, bottom]: [f32; 3],
    [text_offset_x, text_offset_y]: [Points; 2],
) -> View {
    // Compensate for half the extra leading when a line rounds up. NSH
    // rounds the origin separately. Preserve the overall scroll height.
    let adjustment = if cfg!(target_arch = "wasm32") && text_offset_y == px(0.0) {
        (leading.round() - leading).max(0.0) * 0.5
    } else {
        0.0
    };
    view()
        .w_full()
        .min_w(px(0.0))
        .overflow_hidden()
        .rounded(px(10.0))
        .child(
            scroll()
                .horizontal()
                .w_full()
                .scrollbar(false)
                .test_id("typeset-code-scroll")
                .child(
                    view()
                        .flex_shrink_0()
                        .px(px(horizontal))
                        .pt(px(top - adjustment))
                        .pb(px(bottom + adjustment))
                        .child(
                            text(value.into())
                                .font_family(face)
                                .text_size(px(size))
                                .line_height(px(leading))
                                .when(text_offset_x.0 != 0.0, |text| {
                                    text.translate_x(text_offset_x)
                                })
                                .when(text_offset_y.0 != 0.0, |text| {
                                    text.translate_y(text_offset_y)
                                })
                                .whitespace_nowrap(),
                        ),
                ),
        )
}

fn export_css(settings: Settings, sample: &str, next: bool) -> String {
    let typography = Typography::read(settings);
    let font_value = |index| {
        let face = selected_font(settings, index);
        if next {
            format!("var(--font-{})", font_slug(&face))
        } else {
            format!("\"{face} Variable\"")
        }
    };
    format!(
        ".typeset-{sample} {{\n  --typeset-font-body: {};\n  --typeset-font-heading: {};\n  --typeset-font-mono: {};\n  --typeset-size: {}px;\n  --typeset-leading: {};\n  --typeset-flow: {}em;\n  max-width: {};\n}}",
        font_value(2),
        font_value(1),
        font_value(3),
        typography.size,
        typography.leading,
        typography.flow,
        typography.measure.css(),
    )
}

fn font_slug(face: &str) -> String {
    face.to_ascii_lowercase().replace(' ', "-")
}

fn font_setup(settings: Settings, next: bool) -> (String, String) {
    let mut faces = Vec::new();
    for index in [2, 1, 3] {
        let face = selected_font(settings, index);
        if !faces.contains(&face) {
            faces.push(face);
        }
    }
    if next {
        let imports = faces
            .iter()
            .map(|face| face.replace(' ', "_"))
            .collect::<Vec<_>>()
            .join(", ");
        let mut snippet =
            format!("// app/layout.tsx\nimport {{ {imports} }} from \"next/font/google\"\n");
        let mut classes = Vec::new();
        for face in faces {
            let slug = font_slug(&face);
            let mut words = slug.split('-');
            let mut binding = words.next().unwrap_or_default().to_owned();
            for word in words {
                let mut letters = word.chars();
                if let Some(letter) = letters.next() {
                    binding.extend(letter.to_uppercase());
                    binding.push_str(letters.as_str());
                }
            }
            snippet.push_str(&format!(
                "\nconst {binding} = {}({{\n  subsets: [\"latin\"],\n  variable: \"--font-{slug}\",\n}})\n",
                face.replace(' ', "_"),
            ));
            classes.push(format!("${{{binding}.variable}}"));
        }
        snippet.push_str(&format!("\n<html className={{`{}`}}>", classes.join(" ")));
        (snippet, String::new())
    } else {
        let packages: Vec<_> = faces
            .iter()
            .map(|face| format!("@fontsource-variable/{}", font_slug(face)))
            .collect();
        let imports = packages
            .iter()
            .map(|package| format!("@import \"{package}\";"))
            .collect::<Vec<_>>()
            .join("\n");
        (
            format!("pnpm add {}", packages.join(" ")),
            format!("/* globals.css */\n{imports}"),
        )
    }
}

fn copy_export(label: &'static str, value: impl Fn() -> String + 'static) -> View {
    let copied = signal(false);
    let caption = move || if copied.get() { "Copied" } else { label };
    button()
        .accessibility_label(caption)
        .variant(ButtonVariant::Outline)
        .size(ButtonSize::Small)
        .radius(8.0)
        .icon_start(dynamic(move || {
            icon(
                if copied.get() {
                    "m2.5 7 3 3 6-6"
                } else {
                    "M5.5 5h6a1.5 1.5 0 0 1 1.5 1.5v5A1.5 1.5 0 0 1 11.5 13h-6A1.5 1.5 0 0 1 4 11.5v-5A1.5 1.5 0 0 1 5.5 5z M2.5 9H2a1 1 0 0 1-1-1V2a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v1"
                },
                false,
            )
            .size(px(14.0))
        }))
        .child(
            text(caption)
                .text_size(px(12.8))
                .line_height(px(12.8 * (10.0 / 7.0)))
                .when(cfg!(target_arch = "wasm32"), |caption| caption.translate_y(px(-1.0)))
                .font_weight(FontWeight::MEDIUM)
                .accessibility_elements_hidden(true),
        )
        .style_with(|button| {
            button
                .self_start()
                .ps(px(6.0))
                .pe(px(10.0))
                .bg(AdaptiveColor::new(rgb(0xffffff), rgb(0x141414)))
                .border_color(AdaptiveColor::new(rgb(0xe5e5e5), rgb(0x2e2e2e)))
                .text_color(export_foreground)
        })
        .on_press(move || {
            let value = value();
            spawn(async move {
                copied.set(set_clipboard_text(value).await != nsh_core::element::ClipboardWrite::Failed);
            });
        })
}

fn export_tab(label: &'static str, is_prompt: bool, prompt: Signal<bool>) -> View {
    Button::new(label)
        .variant(ButtonVariant::Ghost)
        .size(ButtonSize::Small)
        .style_with(move |style| {
            style
                .rounded(px(9.0))
                .h(px(26.0))
                .px(px(5.5))
                .style_when(move || prompt.get() == is_prompt, |style| style.shadow_sm())
                .bg(move || {
                    if prompt.get() == is_prompt {
                        theme().card
                    } else {
                        theme().muted
                    }
                })
                .text_color(move || {
                    if prompt.get() == is_prompt {
                        preview_foreground()
                    } else {
                        AdaptiveColor::new(
                            preview_foreground().light.opacity(0.6),
                            theme().muted_foreground.dark,
                        )
                    }
                })
        })
        .on_press(move || prompt.set(is_prompt))
        .accessibility_state(move || AccessibilityState {
            pressed: Some(if prompt.get() == is_prompt {
                Checked::True
            } else {
                Checked::False
            }),
            ..Default::default()
        })
}

fn export_step(label: &'static str) -> Text {
    text(label)
        .text_sm()
        .line_height(px(20.0))
        .font_weight(FontWeight::MEDIUM)
        .text_color(export_foreground)
}

fn export_prose(before: &'static str, code: &'static str, after: &'static str) -> View {
    text_block(
        text("")
            .text_sm()
            .text_color(|| theme().muted_foreground)
            .child(text(before))
            .child(text(code).font_family(MONO_FONT))
            .child(text(after)),
        22.75,
    )
}

fn export_body(
    settings: Settings,
    scene: Signal<usize>,
    prompt: Signal<bool>,
    framework: Signal<Option<SharedString>>,
) -> View {
    let frameworks = [
        "Next.js",
        "Vite",
        "TanStack Start",
        "Laravel",
        "React Router",
        "Astro",
    ];
    let choices = frameworks
        .into_iter()
        .fold(SelectContent::new(), |list, name| {
            list.item(SelectItem::new(name, name))
        });
    let selected_framework = move || framework.get().unwrap_or_else(|| "Next.js".into());
    let framework_trigger = view()
        .h(px(28.0))
        .w_full()
        .px(px(10.0))
        .flex_row()
        .items_center()
        .justify_between()
        .gap_2()
        .rounded(px(8.0))
        .border(px(1.0))
        .border_color(AdaptiveColor::new(rgb(0xe5e5e5), rgb(0x383838)))
        .bg(AdaptiveColor::new(rgb(0xffffff), rgb(0x141414)))
        .focus_visible(|style| style.ring(px(2.0)).ring_color(theme().ring))
        .child(
            text(selected_framework)
                .min_w(px(0.0))
                .text_sm()
                .text_color(export_foreground)
                .truncate()
                .accessibility_elements_hidden(true),
        )
        .child(
            view()
                .size(px(12.0))
                .flex_shrink_0()
                .text_color(|| theme().muted_foreground)
                .child(icon("m2 4 4 4 4-4", false).size(px(12.0)))
                .accessibility_elements_hidden(true),
        );
    let selector = Select::new(
        "Framework",
        SelectTrigger::new(SelectValue::new("Next.js")).surface(framework_trigger),
        choices,
    )
    .value(framework);
    view().min_h(px(0.0)).font_family(UI_FONT)
        .child(view().flex_row().justify_between().items_center().px_4().py_3()
            .border_b(px(1.0)).border_color(|| theme().border)
            .child(view().flex_row().p(px(3.0)).rounded(px(12.0))
                .bg(|| theme().muted)
                .child(export_tab("Docs", false, prompt))
                .child(export_tab("Prompt", true, prompt)))
            .child(view().min_w(px(0.0)).w(move || px(match selected_framework().as_ref() {
                "TanStack Start" => 136.0,
                "React Router" => 128.0,
                _ => 86.0,
            })).child(selector)))
        .child(dynamic(move || {
            let name = framework.get().unwrap_or("Next.js".into());
            let next = name.as_ref() == "Next.js";
            let sample = SAMPLES[scene.get()].0;
            let stylesheet = export_css(settings, sample, next);
            let (setup, imports) = font_setup(settings, next);
            let wrapper = format!("<div className=\"typeset typeset-{sample}\">\n  {{content}}\n</div>");
            let imports_line = "@import \"tailwindcss\";\n@import \"./typeset.css\";";
            if prompt.get() {
                let instructions = format!("Install shadcn/typeset in this {name} project.\n\nCreate typeset.css using the shadcn stylesheet, then import it.\n\n{imports_line}\n\nLoad the selected fonts.\n\n{setup}\n{imports}\n\nAdd this preset to your CSS.\n\n{stylesheet}\n\nWrap the selected content with the preset.\n\n{wrapper}\n\nDocs: https://ui.shadcn.com/docs/typeset");
                return view().p_6().gap_3()
                    .child(text("Copy the prompt to apply these typography settings to your project.").text_sm())
                    .child(snippet(instructions.clone(), MONO_FONT))
                    .child(copy_export("Copy Prompt", move || instructions.clone()));
            }
            view().p_6().gap(px(24.0))
                .child(view().gap(px(10.0))
                    .child(export_step("1. Create typeset.css"))
                    .child(export_prose("Copy the stylesheet into a ", "typeset.css", " file next to your main CSS file, then import it:"))
                    .child(copy_export("Copy typeset.css", || TYPESET_CSS.to_owned()))
                    .child(snippet(imports_line, MONO_FONT)))
                .child(view().gap(px(10.0))
                    .child(export_step("2. Add the fonts"))
                    .child(next.then(|| export_prose("Load the fonts with ", "next/font", " in your root layout:")))
                    .child(snippet(setup, MONO_FONT))
                    .child((!next).then(|| view().gap(px(10.0))
                        .child(text("Then import them in your CSS file:").text_sm()
                            .text_color(|| theme().muted_foreground))
                        .child(snippet(imports, MONO_FONT)))))
                .child(view().gap(px(10.0))
                    .child(export_step("3. Create your custom typeset"))
                    .child(snippet(format!("/* globals.css */\n{imports_line}\n\n{stylesheet}"), MONO_FONT)))
                .child(view().gap(px(10.0))
                    .child(export_step("4. Wrap your content"))
                    .child(snippet(wrapper, MONO_FONT)))
        }))
}

fn preview(scene: Signal<usize>, settings: Settings, mobile: bool, standalone: bool) -> View {
    let estimated_width = move || {
        window().width.0
            - if standalone {
                0.0
            } else if mobile {
                32.0
            } else {
                640.0
            }
    };
    let frame_width = signal(estimated_width());
    view()
        .flex_1()
        .relative()
        .on_layout(move |bounds: &Bounds<Points>| {
            let width = bounds.size.width.0;
            if frame_width.get_untracked() != width {
                frame_width.set(width);
            }
        })
        .style_with(move |style| {
            if standalone {
                style.min_h(px(0.0)).min_w(px(0.0)).bg(theme().background)
            } else {
                frame_style(style)
            }
        })
        .overflow_hidden()
        .test_id("typeset-preview")
        .child(dynamic(move || {
            let i = scene.get();
            let chat = SAMPLES[i].0 == "chat";
            let article = SAMPLES[i].0 == "article";
            let mut typo = Typography::read(settings);
            let question_size = typo.size;
            let frame_width = frame_width.get();
            let padding_and_border = 48.0;
            let viewport = if frame_width > 0.0 {
                frame_width
            } else {
                estimated_width()
            };
            let compact_content = viewport < 768.0;
            if compact_content {
                typo.size *= 1.125;
            }
            let available = (viewport - padding_and_border).max(0.0);
            let content_width = typo.measure.width(question_size, typo.size, available);
            // Preserve the fractional center of the article when the web layout snaps its position.
            let article_left = (viewport - content_width) / 2.0;
            let article_offset = article_left - article_left.round();
            let table_viewport_width = viewport - article_left;
            let blocks = SAMPLE_DATA[SAMPLES[i].0]
                .as_array()
                .expect("bundled Typeset scene");
            scroll()
                .key(SAMPLES[i].0)
                .flex_1()
                .test_id("typeset-preview-scroll")
                .child(
                    view()
                        .w_full()
                        .px(px(24.0))
                        .pt(px(if compact_content { 32.0 } else { 96.0 }))
                        .pb(px(if compact_content { 96.0 } else { 128.0 }))
                        .items_center()
                        .child(
                            view()
                                .web_element(WebElement::Article)
                                .w_full()
                                .max_w(px(content_width))
                                .when(
                                    cfg!(target_arch = "wasm32") && article_offset != 0.0,
                                    |article| article.translate_x(px(article_offset)),
                                )
                                .text_color(preview_foreground)
                                .child(chat.then(|| {
                                    view()
                                        .w(px(content_width * 0.65))
                                        .self_end()
                                        .mb(px(40.0))
                                        .px(px(16.0))
                                        .py(px(10.0))
                                        .rounded(px(22.0))
                                        .bg(|| theme().muted)
                                        .test_id("typeset-chat-question")
                                        .child(
                                            text(CHAT_QUESTION)
                                                .font_family(UI_FONT)
                                                .text_size(px(question_size))
                                                .text_color(export_foreground)
                                                .line_height(px(question_size * 1.5)),
                                        )
                                }))
                                .children(blocks.iter().enumerate().map(move |(index, block)| {
                                    let tag = block["tag"].as_str().unwrap_or_default();
                                    let font_ratio =
                                        heading_metrics(tag).map_or(1.0, |(size, _)| size);
                                    let gap = if index == 0 {
                                        0.0
                                    } else {
                                        let previous =
                                            blocks[index - 1]["tag"].as_str().unwrap_or_default();
                                        let flow = if heading_metrics(previous).is_some()
                                            && matches!(tag, "p" | "h1" | "h2" | "h3")
                                        {
                                            font_ratio
                                        } else {
                                            typo.flow
                                                * match tag {
                                                    "h2" if previous != "hr" => font_ratio * 1.4,
                                                    "hr" => 2.4,
                                                    _ => font_ratio,
                                                }
                                        };
                                        typo.size * flow
                                    };
                                    // Compact previews share the same origin on the designer
                                    // page and on the dedicated preview route.
                                    let text_offset = match (compact_content, tag) {
                                        (_, "table") if chat => -1.0,
                                        (true, "blockquote") if article || chat => 0.0,
                                        (false, "blockquote") if standalone && !article => -1.0,
                                        (true, "h1" | "pre" | "blockquote")
                                        | (false, "h2")
                                        | (_, "ul" | "ol") => -1.0,
                                        _ => 0.0,
                                    };
                                    let painted_block = if tag == "table" {
                                        sample_table(
                                            block,
                                            typo,
                                            content_width,
                                            table_viewport_width,
                                            text_offset,
                                        )
                                    } else {
                                        // Chat keeps its rhythm based on the measured code box.
                                        sample_block(
                                            block,
                                            typo,
                                            content_width,
                                            article_left,
                                            !chat,
                                            compact_content,
                                        )
                                        .when(
                                            cfg!(target_arch = "wasm32") && text_offset != 0.0,
                                            |block| block.translate_y(px(text_offset)),
                                        )
                                    };
                                    let origin = if tag == "pre" {
                                        code_origin_adjustment(compact_content)
                                    } else {
                                        0.0
                                    };
                                    painted_block
                                        .mt(px(css_layout_points(gap) - origin))
                                        .when(origin > 0.0, |block| block.mb(px(origin)))
                                        .test_id(&format!("typeset-block-{}-{tag}", index + 1))
                                })),
                        ),
                )
        }))
        .child((!standalone).then(|| preview_controls(scene, settings, mobile)))
}

fn preview_controls(scene: Signal<usize>, settings: Settings, mobile: bool) -> View {
    let origin = super::site_origin();
    let dock = AdaptiveColor::new(rgb(0x2d2d2d), rgb(0x171717));
    let open = button()
        .variant(ButtonVariant::Ghost)
        .accessibility_label("Open in New Tab")
        .style_with(move |style| {
            style
                .w(px(if mobile { 42.0 } else { 123.0 }))
                .h(px(36.0))
                .px(px(0.0))
                .shadow_lg()
                .bg(dock)
                .text_color(|| theme().muted_foreground.dark)
                .rounded(px(14.0))
        });
    let open = if mobile {
        open.icon_start(icon(
            "M9.8 2.7H13V6M13 2.7 7.5 8.2M12.6 8.4v1.7c0 2.2-.9 3.1-3.1 3.1H5.1C2.9 13.2 2 12.3 2 10.1V5.8c0-2.2.9-3.1 3.1-3.1H7",
            false,
        ))
    } else {
        open.child(
            text("Open in New Tab")
                .text_xs()
                .font_weight(FontWeight::MEDIUM),
        )
    };
    let open = open
        .disabled(move || origin.get().is_none())
        .on_press(move || {
            if let Some(origin) = origin.get_untracked() {
                drop(open_url(format!(
                    "{origin}/typeset?{}",
                    preview_query(settings, scene.get_untracked()),
                )));
            }
        });
    view()
        .absolute()
        .bottom(px(12.0))
        .left(px(0.0))
        .right(px(0.0))
        .flex_row()
        .gap(px(6.0))
        .justify_center()
        .child(
            view()
                .flex_row()
                .p_1()
                .gap_1()
                .bg(dock)
                .rounded(px(14.0))
                .shadow_lg()
                .test_id("typeset-scene-controls")
                .children(SAMPLES.iter().enumerate().map(move |(index, &(_, label))| {
                    button()
                        .accessibility_label(label)
                        .variant(ButtonVariant::Ghost)
                        .size(ButtonSize::ExtraSmall)
                        .style_with(move |style| {
                            style
                                .px(px(6.8))
                                .h(px(28.0))
                                .rounded(px(10.0))
                                .bg(move || {
                                    if scene.get() == index {
                                        AdaptiveColor::new(rgb(0x404040), rgb(0x404040))
                                    } else {
                                        dock
                                    }
                                })
                                .text_color(move || {
                                    if scene.get() == index {
                                        theme().foreground.dark
                                    } else {
                                        theme().muted_foreground.dark
                                    }
                                })
                        })
                        .child(
                            text(format!("{:02}", index + 1))
                                .text_xs()
                                .font_weight(FontWeight::MEDIUM),
                        )
                        .on_press(move || scene.set(index))
                        .accessibility_state(move || AccessibilityState {
                            pressed: Some(if scene.get() == index {
                                Checked::True
                            } else {
                                Checked::False
                            }),
                            ..Default::default()
                        })
                })),
        )
        .child(open)
}

pub(super) fn page() -> View {
    let settings: Settings = std::array::from_fn(|index| signal(Some(DEFAULTS[index].into())));
    let scene = signal(0);
    let standalone = signal(false);
    spawn(async move {
        if let Some(address) = app_url().await
            && let Ok(url) = url::Url::parse(&address)
        {
            for (key, value) in url.query_pairs() {
                if key == "item"
                    && let Some(index) = SAMPLES.iter().position(|(id, _)| *id == value)
                {
                    scene.set(index);
                } else if key == "display" && value == "preview" {
                    standalone.set(true);
                } else if let Some(index) = QUERY_KEYS.iter().position(|candidate| {
                    *candidate == key || (*candidate == "scale" && key == "size")
                }) && let Some(choice) = query_choice(index, &value)
                {
                    settings[index].set(Some(choice.into()));
                }
            }
        }
    });
    let get_code = Dialog::new(signal(false));
    let menu = Dialog::new(signal(false));
    let prompt = signal(false);
    let framework = signal(Some(SharedString::from("Next.js")));
    let shuffle = move || {
        let seed = nsh_core::time::unix_ms().to_bits();
        for (index, field) in settings.into_iter().enumerate() {
            let choices = OPTIONS[index];
            field.set(Some(
                choices[(seed.rotate_left((index * 7) as u32) as usize) % choices.len()].into(),
            ));
        }
    };
    view()
        .flex_1()
        .min_h(px(0.0))
        .font_family(UI_FONT)
        .test_id("typeset-page")
        .child(dynamic(move || {
            let mobile = window().width.0 < 1024.0;
            if standalone.get() {
                return preview(scene, settings, mobile, true);
            }
            let controls = if mobile {
                mobile_controls(settings, get_code, shuffle)
            } else {
                desktop_controls(settings, menu, get_code, shuffle)
            };
            let content = preview(scene, settings, mobile, false);
            let layout = view()
                .style_with(super::designer_background)
                .flex_1()
                .min_h(px(0.0))
                .gap(px(if mobile { 16.0 } else { 24.0 }))
                .px(px(if mobile { 16.0 } else { 24.0 }))
                .pt(px(if mobile { 2.0 } else { 12.0 }))
                .pb(px(if mobile { 15.0 } else { 24.0 }));
            if mobile {
                layout.child(content).child(controls)
            } else {
                layout.flex_row().child(controls).child(content).child(when(
                    || window().width.0 >= EXPORT_PANE_BREAKPOINT,
                    move || {
                        view()
                            .test_id("typeset-export-pane")
                            .w(|| {
                                px(if window().width.0 >= 1536.0 {
                                    416.0
                                } else {
                                    352.0
                                })
                            })
                            .flex_shrink_0()
                            .gap_3()
                            .self_start()
                            .child(
                                view()
                                    .w_full()
                                    .h(|| px((window().height.0 - 256.0).max(0.0)))
                                    .style_with(frame_style)
                                    .overflow_hidden()
                                    .child(
                                        scroll()
                                            .flex_1()
                                            .child(export_body(settings, scene, prompt, framework)),
                                    ),
                            )
                            .child(
                                button()
                                    .accessibility_label("Read the docs")
                                    .child(
                                        text("Read the docs")
                                            .font_weight(FontWeight::MEDIUM)
                                            .text_size(px(12.8)),
                                    )
                                    .variant(ButtonVariant::Link)
                                    .size(ButtonSize::Small)
                                    .style_with(|button| {
                                        button.px(px(10.0)).text_color(|| theme().muted_foreground)
                                    })
                                    .href("https://ui.shadcn.com/docs/typeset")
                                    .self_start(),
                            )
                    },
                ))
            }
        }))
        .child(
            DialogContent::new(get_code, DialogHeader::new(DialogTitle::new("Get Code")))
                .scrollable(move || export_body(settings, scene, prompt, framework)),
        )
        .child(
            DialogContent::new(
                menu,
                DialogHeader::new(DialogTitle::new("Typeset settings")),
            )
            .body(move || {
                view().gap_3().child(picker(0, settings, false)).child(
                    Button::new("Reset settings")
                        .variant(ButtonVariant::Outline)
                        .on_press(move || {
                            for (index, field) in settings.into_iter().enumerate() {
                                field.set(Some(DEFAULTS[index].into()));
                            }
                            menu.close();
                        }),
                )
            }),
        )
}

#[cfg(test)]
mod tests {
    use super::paragraph_shift;

    #[test]
    fn rounding_preserves_short_lines_and_adapts_after_reflow() {
        // Same text line advance at two different wrapping widths.
        assert_eq!(paragraph_shift(132.0, 26.25, 1.0), 0.0);
        assert_eq!(paragraph_shift(131.0, 26.25, 1.0), -1.0);
        assert_eq!(paragraph_shift(27.0, 26.25, 1.0), -1.0);
        assert_eq!(paragraph_shift(178.0, 29.53125, 1.0), 0.0);
        assert_eq!(paragraph_shift(89.0, 14.765625, 2.0), 0.0);
        assert_eq!(paragraph_shift(60.0, 20.0, 1.0), -1.0);
    }
}
