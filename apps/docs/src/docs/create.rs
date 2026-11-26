use super::*;
use components::{
    select::{Select, SelectContent, SelectItem, SelectTrigger, SelectValue},
    toggle::ToggleVariant,
    toggle_group::{ToggleGroup, ToggleGroupItem},
};
use nsh_base::Theme;
use nsh_core::Hsla;

macro_rules! starters {
    ($($id:literal, $label:literal, $example:ident;)*) => {
        const STARTERS: &[(&str, &str, TsxExample)] = &[
            $(($id, $label, tsx_examples::$example::EXAMPLE),)*
        ];
    };
}

include!("starters.in");

macro_rules! palettes {
    ($($id:literal, $label:literal;)*) => {
        const PALETTES: &[(&str, &str, &str)] = &[
            $(($id, $label, include_str!(concat!("themes/", $id, ".json"))),)*
        ];
    };
}

include!("palettes.in");

const APPEARANCES: &[(&str, &str)] = &[("light", "Light"), ("dark", "Dark")];

pub(super) fn page() -> View {
    let origin = site_origin();
    let starter = signal(Some(SharedString::from(STARTERS[0].0)));
    let palette = signal(PALETTES[0].0);
    let appearance = signal(APPEARANCES[0].0);
    let palettes: Vec<_> = PALETTES
        .iter()
        .map(|(_, _, json)| Theme::from_json(json).expect("the bundled palette is valid"))
        .collect();
    let palette_options: Vec<_> = PALETTES.iter().map(|&(id, label, _)| (id, label)).collect();
    let starters = STARTERS
        .iter()
        .fold(SelectContent::new(), |content, &(id, label, _)| {
            content.item(SelectItem::new(id, label))
        });
    let controls = view()
        .w_full()
        .style_when(|| window().width.0 >= 760.0, |style| style.w(px(288.0)))
        .flex_shrink_0()
        .p_4()
        .gap_4()
        .rounded(px(12.0))
        .border(px(1.0))
        .border_color(|| theme().border)
        .child(choices("Color theme", &palette_options, palette))
        .child(choices("Appearance", APPEARANCES, appearance))
        .child(
            view().gap_2().child(heading("Starter")).child(
                Select::new(
                    "Starter",
                    SelectTrigger::new(SelectValue::new("Choose a starter")),
                    starters,
                )
                .value(starter),
            ),
        )
        .child(dynamic(move || {
            let palette = palette.get();
            let appearance = appearance.get();
            let starter = starter.get().unwrap_or_else(|| STARTERS[0].0.into());
            artifact_link(
                "Download project",
                ButtonVariant::Default,
                format!("/starters/{palette}/{appearance}/{starter}.zip"),
                origin,
            )
        }));

    view().flex_1().min_h(px(0.0)).child(
        scroll()
            .flex_1()
            .min_h(px(0.0))
            .test_id("create-scroll")
            .child(
                view().items_center().child(
                    view()
                        .w_full()
                        .max_w(px(1120.0))
                        .px(|| {
                            px(if window().width.0 >= 760.0 {
                                36.0
                            } else {
                                16.0
                            })
                        })
                        .py(|| {
                            px(if window().width.0 >= 760.0 {
                                48.0
                            } else {
                                24.0
                            })
                        })
                        .gap_6()
                        .child(
                            text("Create")
                                .role(AccessibilityRole::Header)
                                .text_size(px(40.0))
                                .font_weight(FontWeight::BOLD),
                        )
                        .child(muted(
                            "Choose a color theme and appearance for your Native Shell starter.",
                        ))
                        .child(
                            view()
                                .style_when(|| window().width.0 >= 760.0, |style| style.flex_row())
                                .gap_6()
                                .items_start()
                                .child(controls)
                                .child(
                                    view()
                                        .min_w(px(0.0))
                                        .flex_1()
                                        .w_full()
                                        .gap_3()
                                        .child(heading("Theme preview"))
                                        .child(dynamic(move || {
                                            let selected = palette.get();
                                            let index = PALETTES
                                                .iter()
                                                .position(|&(id, _, _)| selected == id)
                                                .unwrap_or(0);
                                            preview(&palettes[index], appearance.get() == "dark")
                                        })),
                                ),
                        ),
                ),
            ),
    )
}

fn choices(
    label: &'static str,
    options: &[(&'static str, &'static str)],
    selection: Signal<&'static str>,
) -> View {
    view().gap_2().child(heading(label)).child(
        ToggleGroup::new(label)
            .items(
                options
                    .iter()
                    .map(|&(key, label)| ToggleGroupItem::new(key, label)),
            )
            .variant(ToggleVariant::Outline)
            .value(move || vec![selection.get()])
            .on_change(move |values| {
                if let Some(&value) = values.first() {
                    selection.set(value);
                }
            })
            .surface(),
    )
}

fn preview(palette: &Theme, dark: bool) -> View {
    let color = |color: AdaptiveColor| -> Hsla { if dark { color.dark } else { color.light } };
    let saved = signal(false);
    let primary = color(palette.primary);
    let ring = color(palette.ring);
    view()
        .w_full()
        .test_id("create-theme-preview")
        .min_h(px(360.0))
        .p_5()
        .items_center()
        .justify_center()
        .rounded(px(16.0))
        .border(px(1.0))
        .border_color(color(palette.border))
        .bg(color(palette.background))
        .child(
            view()
                .w_full()
                .max_w(px(380.0))
                .gap_4()
                .p_5()
                .rounded(px(12.0))
                .border(px(1.0))
                .border_color(color(palette.border))
                .bg(color(palette.card))
                .text_color(color(palette.card_foreground))
                .child(
                    text("Preferences")
                        .text_size(px(22.0))
                        .font_weight(FontWeight::SEMIBOLD),
                )
                .child(
                    text("Save your workspace settings.")
                        .text_sm()
                        .text_color(color(palette.muted_foreground)),
                )
                .child(
                    view()
                        .flex_row()
                        .gap_2()
                        .child(view().flex_1().h(px(36.0)).rounded(px(8.0)).bg(primary))
                        .child(
                            view()
                                .flex_1()
                                .h(px(36.0))
                                .rounded(px(8.0))
                                .bg(color(palette.secondary)),
                        )
                        .child(
                            view()
                                .flex_1()
                                .h(px(36.0))
                                .rounded(px(8.0))
                                .bg(color(palette.accent)),
                        ),
                )
                .child(
                    view()
                        .role(AccessibilityRole::Button)
                        .focusable(true)
                        .cursor_pointer()
                        .items_center()
                        .justify_center()
                        .min_h(px(44.0))
                        .rounded(px(8.0))
                        .bg(primary)
                        .text_color(color(palette.primary_foreground))
                        .hover(|style| style.opacity(0.88))
                        .focus_visible(move |style| style.ring(px(2.0)).ring_color(ring))
                        .on_press(move || saved.set(true))
                        .child(
                            text("Save changes")
                                .text_sm()
                                .font_weight(FontWeight::MEDIUM),
                        ),
                )
                .child(when(move || saved.get(), move || text("Settings saved."))),
        )
}

pub(super) fn installation() -> View {
    let origin = site_origin();

    let mut list = TabsList::new("Starter templates");
    for &(id, label, _) in STARTERS {
        list = list.trigger(TabsTrigger::new(id, label));
    }
    let mut tabs = Tabs::new(list).default_value(STARTERS[0].0);
    for &(id, label, example) in STARTERS {
        tabs = tabs.content(TabsContent::new(id, move || {
            view()
                .gap_4()
                .pt_5()
                .child(
                    view()
                        .flex_row()
                        .flex_wrap()
                        .gap_2()
                        .child(artifact_link(
                            "Download starter",
                            ButtonVariant::Default,
                            format!("/starters/{id}.zip"),
                            origin,
                        ))
                        .child(artifact_link(
                            "Registry item",
                            ButtonVariant::Outline,
                            format!("/r/{id}.json"),
                            origin,
                        )),
                )
                .child(text(format!("{label} example")).font_weight(FontWeight::SEMIBOLD))
                .child(tsx_code_panel(example))
        }));
    }
    let body =
        view()
            .w_full()
            .max_w(px(900.0))
            .px(|| px(if desktop_navigation() { 32.0 } else { 16.0 }))
            .py(|| px(if desktop_navigation() { 56.0 } else { 28.0 }))
            .gap_5()
            .child(
                view()
                    .gap_2()
                    .child(heading("Installation"))
                    .child(text("Create a Native Shell app").text_size(px(30.0)).font_weight(FontWeight::BOLD))
                    .child(muted(
                        "Choose a starter, try the example, and download the complete TSX and Rust project.",
                    )),
            )
            .child(
                view()
                    .gap_3()
                    .child(muted("Install Native Shell, then extract a starter and run these commands from its project folder."))
                    .child(Button::new("Install Native Shell CLI").variant(ButtonVariant::Outline).href("https://nsh.dev/docs/installation/").self_start())
                    .child(code_panel("nsh check\nnsh run --target web", "bash", true)),
            )
            .child(
                view()
                    .min_w(px(0.0))
                    .p_3()
                    .border(px(1.0))
                    .border_color(|| theme().border)
                    .rounded(px(12.0))
                    .child(tabs.surface()),
            )
            .child(
                view()
                    .gap_2()
                    .items_start()
                    .child(text("Component registry").font_weight(FontWeight::SEMIBOLD))
                    .child(muted(
                        "Browse the shadcn-compatible registry for the Rust component workspace and starters.",
                    ))
                    .child(artifact_link(
                        "Open registry",
                        ButtonVariant::Outline,
                        "/r/registry.json".to_owned(),
                        origin,
                    )),
            );
    view().flex_1().min_h(px(0.0)).child(
        scroll()
            .flex_1()
            .test_id("installation-scroll")
            .child(view().items_center().child(body)),
    )
}
