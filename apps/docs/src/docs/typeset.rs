//! Native typography playground for the five official Typeset preview fixtures.

use std::sync::LazyLock;

use components::{
    button::{Button, ButtonSize, ButtonVariant, button},
    dialog::{Dialog, DialogContent, DialogHeader, DialogTitle},
    select::{Select, SelectContent, SelectItem, SelectTrigger, SelectValue},
};
use nsh_base::theme;
use nsh_core::{
    Checked,
    element::{StyleRefinement, app_url, set_clipboard},
    prelude::*,
};
use serde_json::Value;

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
const FONTS: &[&str] = &["Geist", "Inter", "Lora", "Manrope", "Playfair Display"];
const OPTIONS: [&[&str]; 7] = [
    &["80ch", "65ch", "50ch", "Full width"],
    FONTS,
    FONTS,
    &["Geist Mono", "JetBrains Mono"],
    &["15px", "14px", "16px", "18px", "20px"],
    &["Regular (1.75)", "Compact (1.45)", "Relaxed (2.0)"],
    &["Regular (1.25em)", "Compact (0.8em)", "Relaxed (1.6em)"],
];
const UI_FONT: &str = "Foundation Preview 11";
const MONO_FONT: &str = "Foundation Preview 12";

static SAMPLE_DATA: LazyLock<Value> = LazyLock::new(|| {
    serde_json::from_str(include_str!("../../../../references/typeset/samples.json"))
        .expect("bundled Typeset fixtures")
});

type Settings = [Signal<Option<SharedString>>; 7];

fn selected(settings: Settings, index: usize) -> SharedString {
    settings[index].get().unwrap_or(OPTIONS[index][0].into())
}

fn font(font: &str) -> &'static str {
    match font {
        "Inter" => "Foundation Preview 01",
        "Lora" => "Foundation Preview 13",
        "Manrope" => "Foundation Preview 19",
        "Playfair Display" => "Foundation Preview 15",
        "JetBrains Mono" => "Foundation Preview 10",
        "Geist Mono" => MONO_FONT,
        _ => UI_FONT,
    }
}

#[derive(Clone, Copy)]
struct Typography {
    size: f32,
    leading: f32,
    flow: f32,
    measure: f32,
    body: &'static str,
    heading: &'static str,
    mono: &'static str,
}

impl Typography {
    fn read(values: Settings) -> Self {
        let size = selected(values, 4)
            .trim_end_matches("px")
            .parse()
            .unwrap_or(15.0);
        let leading = match selected(values, 5).as_ref() {
            "Compact (1.45)" => 1.45,
            "Relaxed (2.0)" => 2.0,
            _ => 1.75,
        };
        let flow = match selected(values, 6).as_ref() {
            "Compact (0.8em)" => 0.8,
            "Relaxed (1.6em)" => 1.6,
            _ => 1.25,
        };
        let measure = match selected(values, 0).as_ref() {
            "50ch" => 50.0,
            "65ch" => 65.0,
            "Full width" => 240.0,
            _ => 80.0,
        };
        Self {
            size,
            leading,
            flow,
            measure,
            body: font(&selected(values, 2)),
            heading: font(&selected(values, 1)),
            mono: font(&selected(values, 3)),
        }
    }
}

fn dark_panel(style: StyleRefinement) -> StyleRefinement {
    style
        .bg(rgb(0x2c2c2c))
        .text_color(rgb(0xf5f5f5))
        .rounded(px(18.0))
        .p_3()
}

fn frame_style(style: StyleRefinement) -> StyleRefinement {
    style
        .min_h(px(0.0))
        .min_w(px(0.0))
        .rounded(px(18.0))
        .border(px(1.0))
        .border_color(|| theme().border)
        .bg(|| theme().card)
}

fn picker(index: usize, settings: Settings) -> Select {
    let label = LABELS[index];
    let marker = ["↔", "Aa", "Aa", "Aa", "Tₜ", "↕", "↕"][index];
    let surface = view()
        .h(px(54.0))
        .w_full()
        .px(px(10.0))
        .flex_row()
        .items_center()
        .gap_1()
        .rounded(px(12.0))
        .border(px(1.0))
        .border_color(rgb(0x454545))
        .bg(rgb(0x2c2c2c))
        .focus_visible(|style| style.ring(px(2.0)).ring_color(rgb(0xa3a3a3)))
        .child(
            view()
                .flex_1()
                .min_w(px(0.0))
                .gap_1()
                .child(text(label).text_size(px(11.0)).text_color(rgb(0xa3a3a3)))
                .child(
                    text(move || selected(settings, index))
                        .text_sm()
                        .font_weight(FontWeight::MEDIUM)
                        .text_color(rgb(0xf5f5f5))
                        .truncate(),
                )
                .accessibility_elements_hidden(true),
        )
        .child(
            text(marker)
                .text_size(px(15.0))
                .text_color(rgb(0xf5f5f5))
                .whitespace_nowrap()
                .accessibility_elements_hidden(true),
        );
    let content = OPTIONS[index]
        .iter()
        .fold(SelectContent::new(), |menu, &choice| {
            menu.item(SelectItem::new(choice, choice))
        });
    Select::new(
        label,
        SelectTrigger::new(SelectValue::new(OPTIONS[index][0])).surface(surface),
        content,
    )
    .value(settings[index])
}

fn panel_button(label: &'static str, action: impl Fn() + 'static) -> View {
    Button::new(label)
        .variant(ButtonVariant::Outline)
        .style_with(|button| {
            button
                .w_full()
                .h(px(34.0))
                .bg(rgb(0x2c2c2c))
                .border_color(rgb(0x454545))
                .text_color(rgb(0xf5f5f5))
                .rounded(px(10.0))
        })
        .on_press(action)
}

fn inline(runs: &'static Value, typography: Typography) -> Text {
    let mut line = text("")
        .font_family(typography.body)
        .text_size(px(typography.size))
        .line_height(px(typography.size * typography.leading));
    for run in runs.as_array().into_iter().flatten() {
        let content = run[1].as_str().unwrap_or_default();
        let span = match run[0].as_str().unwrap_or_default() {
            "bold" => text(content).font_weight(FontWeight::BOLD),
            "code" => text(content)
                .font_family(typography.mono)
                .text_size(px(typography.size * 0.9))
                .bg(|| theme().muted),
            "emphasis" => text(content).italic(),
            "link" => text(content).underline(),
            _ => text(content),
        };
        line = line.child(span);
    }
    line
}

fn sample_block(block: &'static Value, typography: Typography) -> View {
    let tag = block["tag"].as_str().unwrap_or_default();
    match tag {
        "h1" | "h2" | "h3" => {
            let size = typography.size
                * match tag {
                    "h1" => 1.75,
                    "h2" => 1.3,
                    _ => 1.1,
                };
            view().child(
                inline(&block["runs"], typography)
                    .font_family(typography.heading)
                    .text_size(px(size))
                    .line_height(px(size * 1.2))
                    .font_weight(FontWeight::BOLD),
            )
        }
        "ul" | "ol" => view().gap(px(6.0)).children(
            block["items"]
                .as_array()
                .into_iter()
                .flatten()
                .enumerate()
                .map(move |(index, item)| {
                    let mark = if tag == "ol" {
                        format!("{}.", index + 1)
                    } else {
                        "•".to_owned()
                    };
                    view()
                        .flex_row()
                        .items_start()
                        .gap(px(10.0))
                        .child(
                            text(mark)
                                .text_size(px(typography.size))
                                .w(px(18.0))
                                .line_height(px(typography.size * typography.leading))
                                .text_color(|| theme().muted_foreground),
                        )
                        .child(
                            view()
                                .flex_1()
                                .min_w(px(0.0))
                                .child(inline(item, typography)),
                        )
                }),
        ),
        "pre" => snippet(block["plain"].as_str().unwrap_or_default(), typography.mono),
        "hr" => view().h(px(1.0)).bg(|| theme().border),
        "blockquote" => view()
            .border_l(px(2.0))
            .border_color(|| theme().border)
            .pl_4()
            .child(inline(&block["runs"], typography).italic()),
        "table" => view()
            .rounded(px(8.0))
            .border(px(1.0))
            .border_color(|| theme().border)
            .children(
                block["rows"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .enumerate()
                    .map(|(index, row)| {
                        view()
                            .flex_row()
                            .gap_3()
                            .px_2()
                            .py_1()
                            .when(index == 0, |row| row.bg(|| theme().muted))
                            .children(row.as_array().into_iter().flatten().map(|cell| {
                                view()
                                    .flex_1()
                                    .min_w(px(0.0))
                                    .child(text(cell.as_str().unwrap_or_default()).text_sm())
                            }))
                    }),
            ),
        "figure" => {
            let caption = block["caption"].as_str().unwrap_or_default();
            let portrait = caption == "Space is material.";
            let source = if portrait {
                asset!("typeset-article-2.jpg")
            } else {
                asset!("typeset-article-1.jpg")
            };
            view()
                .gap_2()
                .items_center()
                .child(
                    image(source)
                        .label(caption)
                        .w_full()
                        .rounded(px(8.0))
                        .aspect_ratio(if portrait { 3.0 / 4.0 } else { 16.0 / 9.0 }),
                )
                .child(
                    text(caption)
                        .text_xs()
                        .text_color(|| theme().muted_foreground),
                )
        }
        _ => view().child(inline(&block["runs"], typography)),
    }
}

fn snippet(value: impl Into<SharedString>, face: &'static str) -> View {
    view()
        .w_full()
        .p_3()
        .rounded(px(10.0))
        .bg(|| theme().muted)
        .child(
            text(value.into())
                .font_family(face)
                .text_size(px(13.0))
                .line_height(px(21.0)),
        )
}

fn export_css(settings: Settings) -> String {
    let typography = Typography::read(settings);
    format!(
        ".typeset {{\n  --typeset-font-heading: \"{}\";\n  --typeset-font-body: \"{}\";\n  --typeset-font-mono: \"{}\";\n  --typeset-size: {}px;\n  --typeset-leading: {};\n  --typeset-flow: {}em;\n  max-width: {};\n}}",
        selected(settings, 1),
        selected(settings, 2),
        selected(settings, 3),
        typography.size,
        typography.leading,
        typography.flow,
        if typography.measure == 240.0 {
            "none".into()
        } else {
            format!("{}ch", typography.measure)
        },
    )
}

fn export_body(settings: Settings, prompt: Signal<bool>) -> View {
    let copied = signal(false);
    view().gap_4().font_family(UI_FONT)
        .child(view().flex_row().gap_1()
            .child(Button::new("Docs").variant(ButtonVariant::Secondary).size(ButtonSize::Small).on_press(move || prompt.set(false)))
            .child(Button::new("Prompt").variant(ButtonVariant::Ghost).size(ButtonSize::Small).on_press(move || prompt.set(true))))
        .child(dynamic(move || {
            let css = export_css(settings);
            if prompt.get() {
                return view().gap_3().child(text("Use these typography settings for my content.").text_sm())
                    .child(snippet(css, MONO_FONT));
            }
            view().gap_4()
                .child(text("1. Create typeset.css").text_sm().font_weight(FontWeight::SEMIBOLD))
                .child(text("Copy the stylesheet into a typeset.css file next to your main CSS file, then import it.").text_sm()
                    .text_color(|| theme().muted_foreground))
                .child(Button::new(move || if copied.get() {"Copied"} else {"Copy typeset.css"})
                    .variant(ButtonVariant::Outline).size(ButtonSize::Small).on_press(move || {
                        let stylesheet = export_css(settings);
                        spawn(async move {
                            copied.set(set_clipboard(stylesheet).await != nsh_core::element::ClipboardWrite::Failed);
                        });
                    }))
                .child(snippet("@import \"tailwindcss\";\n@import \"./typeset.css\";", MONO_FONT))
                .child(text("2. Add the fonts").text_sm().font_weight(FontWeight::SEMIBOLD))
                .child(text("Load the fonts in your root layout.").text_sm().text_color(|| theme().muted_foreground))
                .child(snippet("import { Geist, Geist_Mono } from \"next/font/google\"", MONO_FONT))
                .child(text("3. Create your custom typeset").text_sm().font_weight(FontWeight::SEMIBOLD))
                .child(snippet(css, MONO_FONT))
                .child(text("4. Wrap your content").text_sm().font_weight(FontWeight::SEMIBOLD))
                .child(snippet("<div className=\"typeset\">{content}</div>", MONO_FONT))
        }))
}

fn preview(scene: Signal<usize>, settings: Settings, mobile: bool, standalone: bool) -> View {
    let origin = super::site_origin();
    view()
        .flex_1()
        .relative()
        .style_with(frame_style)
        .overflow_hidden()
        .test_id("typeset-preview")
        .child(dynamic(move || {
            let i = scene.get();
            let typo = Typography::read(settings);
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
                        .px(px(if mobile { 24.0 } else { 32.0 }))
                        .pt(px(if mobile { 32.0 } else { 94.0 }))
                        .pb(px(80.0))
                        .items_center()
                        .child(
                            view()
                                .w_full()
                                .max_w(px(typo.measure * typo.size * 0.46))
                                .gap(px(typo.size * typo.flow))
                                .children(
                                    blocks.iter().map(move |block| sample_block(block, typo)),
                                ),
                        ),
                )
        }))
        .child((!standalone).then(|| {
            view()
                .absolute()
                .bottom(px(10.0))
                .left(px(0.0))
                .right(px(0.0))
                .flex_row()
                .gap_2()
                .justify_center()
                .child(
                    view()
                        .flex_row()
                        .p_1()
                        .gap_1()
                        .bg(rgb(0x2c2c2c))
                        .rounded_full()
                        .children(SAMPLES.iter().enumerate().map(move |(index, &(_, label))| {
                            button()
                                .accessibility_label(label)
                                .variant(ButtonVariant::Ghost)
                                .size(ButtonSize::IconExtraSmall)
                                .style_with(move |button| {
                                    button.text_color(rgb(0xf5f5f5)).bg(move || {
                                        if scene.get() == index {
                                            rgb(0x555555)
                                        } else {
                                            rgb(0x2c2c2c)
                                        }
                                    })
                                })
                                .child(text(format!("{:02}", index + 1)).text_xs())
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
                .child(
                    Button::new(if mobile { "↗" } else { "Open in New Tab" })
                        .accessibility_label("Open in New Tab")
                        .size(ButtonSize::ExtraSmall)
                        .style_with(|button| {
                            button
                                .bg(rgb(0x2c2c2c))
                                .text_color(rgb(0xf5f5f5))
                                .rounded_full()
                        })
                        .disabled(move || origin.get().is_none())
                        .on_press(move || {
                            if let Some(origin) = origin.get_untracked() {
                                let _ = open_url(format!(
                                    "{origin}/typeset?item={}&display=preview",
                                    SAMPLES[scene.get_untracked()].0
                                ));
                            }
                        }),
                )
        }))
}

pub(super) fn page() -> View {
    let settings: Settings = std::array::from_fn(|index| signal(Some(OPTIONS[index][0].into())));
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
                }
            }
        }
    });
    let get_code = Dialog::new(signal(false));
    let menu = Dialog::new(signal(false));
    let prompt = signal(false);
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
            let controls = view()
                .style_with(dark_panel)
                .gap_3()
                .when(!mobile, |panel| panel.w(px(192.0)).self_start())
                .child((!mobile).then(|| panel_button("Menu", move || menu.open.set(true))))
                .child(if mobile {
                    scroll()
                        .horizontal()
                        .w_full()
                        .h(px(62.0))
                        .scrollbar(false)
                        .child(view().flex_row().gap_2().w(px(7.0 * 112.0 - 8.0)).children(
                            (1..7).chain(std::iter::once(0)).map(move |index| {
                                view()
                                    .w(px(104.0))
                                    .flex_shrink_0()
                                    .child(picker(index, settings))
                            }),
                        ))
                        .into_element()
                } else {
                    view()
                        .gap_2()
                        .children((0..7).map(move |index| picker(index, settings)))
                        .into_element()
                })
                .child(if mobile {
                    view()
                        .flex_row()
                        .gap_2()
                        .child(panel_button("Get Code", move || get_code.open.set(true)).flex_1())
                        .child(panel_button("Shuffle", shuffle).flex_1())
                } else {
                    panel_button("Shuffle", shuffle)
                });
            let content = preview(scene, settings, mobile, false);
            let layout = view()
                .flex_1()
                .min_h(px(0.0))
                .gap(px(if mobile { 16.0 } else { 24.0 }))
                .px(px(if mobile { 16.0 } else { 24.0 }))
                .pt(px(6.0))
                .pb(px(16.0));
            if mobile {
                layout.child(content).child(controls)
            } else {
                layout.flex_row().child(controls).child(content).child(
                    view()
                        .w(px(352.0))
                        .flex_shrink_0()
                        .style_with(frame_style)
                        .overflow_hidden()
                        .child(scroll().flex_1().child(export_body(settings, prompt).p_5())),
                )
            }
        }))
        .child(
            DialogContent::new(get_code, DialogHeader::new(DialogTitle::new("Get Code")))
                .scrollable(move || export_body(settings, prompt)),
        )
        .child(
            DialogContent::new(
                menu,
                DialogHeader::new(DialogTitle::new("Typeset settings")),
            )
            .body(move || {
                view().gap_3().child(picker(0, settings)).child(
                    Button::new("Reset settings")
                        .variant(ButtonVariant::Outline)
                        .on_press(move || {
                            for (index, field) in settings.into_iter().enumerate() {
                                field.set(Some(OPTIONS[index][0].into()));
                            }
                            menu.close();
                        }),
                )
            }),
        )
}
