use super::*;
use components::{
    dialog::{Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger},
    select::{Select, SelectContent, SelectItem, SelectTrigger, SelectValue},
};
use nsh_base::Theme;
use nsh_core::{
    Hsla,
    element::{ClipboardWrite, LayoutDirection, input, set_clipboard},
};
use serde_json::json;

#[path = "create_preset.rs"]
mod create_preset;
#[path = "create_preview.rs"]
mod create_preview;

use create_preset::{BASES, Choice, FRAMEWORKS, Field, MANAGERS, Preset};
use create_preview::{PreviewStyle, contribution_history, settings_icon};

macro_rules! starters {
    ($($id:literal, $label:literal, $example:ident;)*) => {
        const STARTERS: &[(&str, &str, TsxExample)] = &[
            $(($id, $label, tsx_examples::$example::EXAMPLE),)*
        ];
    };
}

include!("starters.in");

const APPEARANCES: &[Choice] = &[("light", "Light"), ("dark", "Dark")];
const DIRECTIONS: &[Choice] = &[("ltr", "Left to right"), ("rtl", "Right to left")];
const LAYOUTS: &[Choice] = &[("single", "Single project"), ("monorepo", "Monorepo")];
const CURSORS: &[Choice] = &[("default", "Default"), ("pointer", "Pointer")];
const PREVIEWS: &[Choice] = &[
    ("examples", "Examples"),
    ("charts", "Charts"),
    ("components", "Components"),
];
const SCALES: &[Choice] = &[("75", "75%"), ("100", "100%"), ("125", "125%")];

#[derive(Clone, Copy, PartialEq, Eq)]
struct Config {
    preset: Preset,
    solid_menu_accent: &'static str,
    base: &'static str,
    framework: &'static str,
    manager: &'static str,
    appearance: &'static str,
    direction: &'static str,
    cursor: &'static str,
    layout: &'static str,
    starter: &'static str,
    preview: &'static str,
    scale: &'static str,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            preset: Preset::default(),
            solid_menu_accent: "subtle",
            base: "base",
            framework: "next",
            manager: "pnpm",
            appearance: "light",
            direction: "ltr",
            cursor: "default",
            layout: "single",
            starter: STARTERS[0].0,
            preview: "examples",
            scale: "100",
        }
    }
}

impl Config {
    fn replace_preset(&mut self, preset: Preset) {
        self.preset = preset;
        self.solid_menu_accent = preset.choice(Field::MenuAccent).0;
    }

    fn import_preset(&mut self, input: &str) -> Option<()> {
        let input = input.trim();
        if let Ok(url) = url::Url::parse(input)
            && url.scheme() == "https"
            && url.host_str() == Some("ui.shadcn.com")
            && url.port().is_none()
            && url.username().is_empty()
            && url.password().is_none()
            && matches!(url.path(), "/create" | "/init")
        {
            let parameter = |name| {
                url.query_pairs()
                    .find(|(key, _)| key == name)
                    .map(|(_, value)| value)
            };
            self.replace_preset(Preset::decode(parameter("preset")?.as_ref())?);
            if let Some(base) = parameter("base")
                && let Some(&(base, _)) = BASES.iter().find(|&&(key, _)| key == base)
            {
                self.base = base;
            }
            if let Some(rtl) = parameter("rtl") {
                match rtl.as_ref() {
                    "true" => self.direction = "rtl",
                    "false" => self.direction = "ltr",
                    _ => {}
                }
            }
            if let Some(pointer) = parameter("pointer") {
                match pointer.as_ref() {
                    "true" => self.cursor = "pointer",
                    "false" => self.cursor = "default",
                    _ => {}
                }
            }
        } else {
            let code = input.strip_prefix("--preset ").unwrap_or(input);
            self.replace_preset(Preset::decode(code)?);
        }
        Some(())
    }

    fn set_design_option(&mut self, field: Field, value: &'static str) {
        self.preset.set(field, value);
        if !self.preset.translucent_menu() {
            match field {
                Field::MenuAccent => self.solid_menu_accent = self.preset.choice(field).0,
                Field::MenuColor => self.preset.set(Field::MenuAccent, self.solid_menu_accent),
                _ => {}
            }
        }
    }

    fn query(self) -> String {
        format!(
            "base={}&preset={}&rtl={}&pointer={}",
            self.base,
            self.preset.encode(),
            self.direction == "rtl",
            self.cursor == "pointer"
        )
    }

    fn registry_url(self) -> String {
        format!("https://ui.shadcn.com/init?{}", self.query())
    }

    fn cli(self, mode: &'static str) -> String {
        let command = match self.manager {
            "npm" => "npx shadcn@latest",
            "bun" => "bunx --bun shadcn@latest",
            "yarn" => "yarn dlx shadcn@latest",
            _ => "pnpm dlx shadcn@latest",
        };
        let mut flags = format!("--preset {} --base {}", self.preset.encode(), self.base);
        if self.direction == "rtl" {
            flags.push_str(" --rtl");
        }
        if self.cursor == "pointer" {
            flags.push_str(" --pointer");
        }
        match mode {
            "new" => format!(
                "{command} init {flags} --template {}{}",
                self.framework,
                if self.layout == "monorepo" && self.framework != "laravel" {
                    " --monorepo"
                } else {
                    ""
                }
            ),
            _ => {
                let only = match mode {
                    "theme" => " --only theme",
                    "fonts" => " --only font",
                    _ => "",
                };
                // The registry URL carries inputs that do not fit in the preset code.
                format!("{command} apply --preset '{}'{only}", self.registry_url())
            }
        }
    }

    fn native_config(self) -> String {
        serde_json::to_string_pretty(&json!({
            "name": format!("nsh-foundation-{}", self.starter),
            "id": format!("com.example.nshfoundation.{}", self.starter),
            "version": "1.0.0",
            "build": 1,
            "rust": "app",
            "entry": "App.tsx",
            "appearance": self.appearance,
            "theme": self.preset.theme(),
        }))
        .expect("native config is serializable")
            + "\n"
    }
    fn native_registry_preset(self) -> String {
        serde_json::to_string_pretty(&json!({
            "$schema": "https://ui.shadcn.com/schema/registry-item.json",
            "name": "nsh-preset",
            "title": "Native Shell preset",
            "type": "registry:item",
            "files": [{
                "type": "registry:file",
                "path": "nsh.json",
                "target": format!("~/nsh-foundation-{}/nsh.json", self.starter),
                "content": self.native_config(),
            }],
        }))
        .expect("native registry preset is serializable")
            + "\n"
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn imports_url_direction_and_cursor_and_preserves_them_for_a_bare_preset() {
        let source = Config {
            base: "radix",
            direction: "rtl",
            cursor: "pointer",
            ..Config::default()
        };
        let mut imported = Config::default();
        assert!(imported.import_preset(&source.registry_url()).is_some());
        assert!(imported == source);
        assert!(imported.import_preset("b0").is_some());
        assert!(imported == source);
        assert!(
            imported
                .import_preset(&Config::default().registry_url())
                .is_some()
        );
        assert!(imported == Config::default());
    }
}

pub(super) fn page() -> View {
    let config = signal(Config::default());
    let origin = site_origin();
    let preset_input = signal(String::new());
    let status = signal("");
    let preset_status = signal("");
    let saved = signal(false);
    let export = Dialog::new(signal(false));
    let templates: Vec<_> = STARTERS.iter().map(|&(id, label, _)| (id, label)).collect();

    let compact = computed(|| window().width.0 < 768.0);
    let base_color = computed(move || config.get().preset.choice(Field::BaseColor).0);
    let menu_color = computed(move || config.get().preset.choice(Field::MenuColor).0);
    let build_controls = move |compact: bool| {
        let mut controls = view()
            .gap(px(if compact { 10.0 } else { 13.0 }))
            .when(compact, |view| view.flex_row().items_center());
        for field in Field::CONTROLS {
            let picker_row = move |preset| {
                preset_picker(field, config, preset)
                    .when(compact, |view| view.w(px(144.0)).flex_shrink_0())
            };
            if matches!(field, Field::Theme | Field::ChartColor) {
                controls = controls.child(dynamic(move || {
                    let mut preset = Preset::default();
                    preset.set(Field::BaseColor, base_color.get());
                    picker_row(preset)
                }));
            } else if matches!(field, Field::MenuAccent) {
                controls = controls.child(dynamic(move || {
                    let mut preset = Preset::default();
                    preset.set(Field::MenuColor, menu_color.get());
                    picker_row(preset)
                }));
            } else {
                controls = controls.child(picker_row(Preset::default()));
            }
        }
        controls
            .child(picker(
                "Component library",
                BASES,
                config,
                |c| c.base,
                |c, value| {
                    c.base = value;
                },
            ))
            .child(picker(
                "Direction",
                DIRECTIONS,
                config,
                |c| c.direction,
                |c, v| c.direction = v,
            ))
            .child(picker(
                "Button cursor",
                CURSORS,
                config,
                |c| c.cursor,
                |c, v| c.cursor = v,
            ))
            .child(
                input()
                    .min_w(px(144.0))
                    .value(preset_input)
                    .on_change(move |value: &str| preset_input.set(value.to_owned()))
                    .label("Preset code")
                    .placeholder("Code or shadcn Create URL"),
            )
            .child(
                view()
                    .flex_row()
                    .flex_wrap()
                    .gap_2()
                    .child(
                        Button::new("Open preset")
                            .variant(ButtonVariant::Outline)
                            .on_press(move || {
                                let mut imported = config.get_untracked();
                                if imported
                                    .import_preset(&preset_input.get_untracked())
                                    .is_some()
                                {
                                    config.set(imported);
                                    preset_status.set("Preset loaded.");
                                } else {
                                    preset_status.set("Enter a supported shadcn preset code.");
                                }
                            }),
                    )
                    .child(Button::new("Reset").variant(ButtonVariant::Ghost).on_press(
                        move || {
                            config.set(Config::default());
                            preset_input.set(String::new());
                            saved.set(false);
                            preset_status.set("Defaults restored.");
                        },
                    )),
            )
            .child(text(move || preset_status.get()).text_sm())
    };
    let workshop = view()
        .flex_1()
        .w_full()
        .min_w(px(0.0))
        .gap_3()
        .child(
            view()
                .flex_row()
                .flex_wrap()
                .items_end()
                .gap_2()
                .child(picker(
                    "Preview",
                    PREVIEWS,
                    config,
                    |c| c.preview,
                    |c, v| c.preview = v,
                ))
                .child(picker(
                    "Appearance",
                    APPEARANCES,
                    config,
                    |c| c.appearance,
                    |c, v| c.appearance = v,
                ))
                .child(picker(
                    "Zoom",
                    SCALES,
                    config,
                    |c| c.scale,
                    |c, v| c.scale = v,
                )),
        )
        .child(dynamic(move || preview(config.get(), saved)))
        .child(
            view()
                .flex_row()
                .flex_wrap()
                .gap_2()
                .child(copy_button("Copy preset", status, move || {
                    config.get_untracked().preset.encode()
                }))
                .child(
                    Button::new("Randomize")
                        .variant(ButtonVariant::Outline)
                        .on_press(move || {
                            let mut preset = Preset::default();
                            let mut seed = nsh_core::time::unix_ms().to_bits();
                            for field in Field::CONTROLS {
                                let options: Vec<_> = field
                                    .options()
                                    .iter()
                                    .filter(|&&(key, _)| preset.available(field, key))
                                    .collect();
                                seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
                                preset
                                    .set(field, options[((seed >> 32) as usize) % options.len()].0);
                            }
                            config.update(|c| c.replace_preset(preset));
                        }),
                )
                .child(
                    Button::new("Open in shadcn")
                        .variant(ButtonVariant::Outline)
                        .on_press(move || {
                            let c = config.get_untracked();
                            let template = if c.layout == "monorepo" && c.framework != "laravel" {
                                format!("{}-monorepo", c.framework)
                            } else {
                                c.framework.to_owned()
                            };
                            let _ = open_url(format!(
                                "https://ui.shadcn.com/create?{}&template={template}",
                                c.query()
                            ));
                        }),
                ),
        );

    let customizer = view()
        .w_full()
        .flex_shrink_0()
        .min_h(px(0.0))
        .style_when(
            move || !compact.get(),
            |style| {
                style.w(|| {
                    px(if window().width.0 >= 1536.0 {
                        224.0
                    } else {
                        192.0
                    })
                })
            },
        )
        .p_3()
        .gap_3()
        .rounded(px(16.0))
        .bg(rgb(0x292929))
        .text_color(rgb(0xf5f5f5))
        .child(dynamic(move || {
            let compact = compact.get();
            let viewport = scroll().test_id("create-customizer").scrollbar(false);
            let viewport = if compact {
                viewport.horizontal().h(px(60.0))
            } else {
                viewport.max_h(|| px((window().height.0 - 234.0).max(320.0)))
            };
            viewport.child(build_controls(compact))
        }))
        .child(DialogTrigger::render(
            export,
            Button::new("Get code")
                .surface()
                .bg(rgb(0xe5e5e5))
                .text_color(rgb(0x171717))
                .rounded(px(10.0)),
        ));

    view()
        .flex_1()
        .min_h(px(0.0))
        .child(
            scroll()
                .flex_1()
                .min_h(px(0.0))
                .test_id("create-scroll")
                .child(
                    view().items_center().child(
                        view()
                            .w_full()
                            .max_w(px(1440.0))
                            .p_4()
                            .gap_4()
                            .child(
                                text("Create a project")
                                    .role(AccessibilityRole::Header)
                                    .text_size(px(24.0))
                                    .font_weight(FontWeight::SEMIBOLD),
                            )
                            .child(
                                view()
                                    .gap_5()
                                    .items_start()
                                    .style_when(
                                        || window().width.0 >= 768.0,
                                        |style| style.flex_row(),
                                    )
                                    .style_when(
                                        || window().width.0 < 768.0,
                                        |style| style.flex_col_reverse(),
                                    )
                                    .child(customizer)
                                    .child(workshop),
                            ),
                    ),
                ),
        )
        .child(
            DialogContent::new(export, DialogHeader::new(DialogTitle::new("Get code")))
                .max_width(640.0)
                .scrollable(move || export_controls(config, status, origin, &templates)),
        )
}

fn export_controls(
    config: Signal<Config>,
    status: Signal<&'static str>,
    origin: Signal<Option<String>>,
    templates: &[Choice],
) -> View {
    view().gap_4().p_4().rounded(px(12.0)).border(px(1.0)).border_color(|| theme().border)
        .child(heading("shadcn/ui"))
        .child(view().flex_row().flex_wrap().gap_2()
            .child(picker("Framework", FRAMEWORKS, config, |c| c.framework, |c, v| {
                c.framework = v;
                if v == "laravel" { c.layout = "single"; }
            }))
            .child(when(move || config.get().framework != "laravel", move || {
                picker("Project layout", LAYOUTS, config, |c| c.layout, |c, v| c.layout = v)
            }))
            .child(picker("Package manager", MANAGERS, config, |c| c.manager, |c, v| c.manager = v))
        )
        .child(view().flex_row().flex_wrap().gap_2()
            .child(copy_button("Copy create command", status, move || config.get_untracked().cli("new")))
            .child(copy_button("Copy apply command", status, move || config.get_untracked().cli("full")))
            .child(copy_button("Copy theme command", status, move || config.get_untracked().cli("theme")))
            .child(copy_button("Copy font command", status, move || config.get_untracked().cli("fonts")))
        )
        .child(view().flex_row().flex_wrap().gap_2()
            .child(Button::new("Open shadcn registry item").variant(ButtonVariant::Outline)
                .on_press(move || {
                    let _ = open_url(config.get_untracked().registry_url());
                }).role(AccessibilityRole::Link))
            .child(copy_button("Copy registry URL", status, move || config.get_untracked().registry_url()))
        )
        .child(heading("Native Shell"))
        .child(picker("Starter", templates, config, |c| c.starter, |c, v| c.starter = v))
        .child(muted("Paste the copied nsh.json into the starter. For a registry install, save the preset JSON as nsh-preset.json and apply it after the starter item."))
        .child(dynamic(move || {
            let preset = config.get().preset;
            let body = preset.choice(Field::Font).1;
            let heading = preset.choice(Field::Heading);
            let families = if heading.0 == "inherit" || heading.1 == body {
                body.to_owned()
            } else {
                format!("{body} and {}", heading.1)
            };
            text(format!("To use {families} in your app, add the original font files as described in the starter README.")).text_sm().text_color(|| theme().muted_foreground)
        }))
        .child(dynamic(move || {
            let starter = config.get().starter;
            view().flex_row().flex_wrap().gap_2()
                .child(artifact_link("Download Native Shell starter", ButtonVariant::Default,
                    format!("/starters/{starter}.zip"), origin))
                .child(artifact_link("Open Native Shell registry item", ButtonVariant::Outline,
                    format!("/r/{starter}.json"), origin))
        }))
        .child(view().flex_row().flex_wrap().gap_2()
            .child(copy_button("Copy nsh.json", status, move || config.get_untracked().native_config()))
            .child(copy_button("Copy Native Shell registry preset", status, move || {
                config.get_untracked().native_registry_preset()
            }))
            .child(copy_button("Copy Native Shell install command", status, move || {
                format!("npx shadcn@latest add ./{}.json && npx shadcn@latest add ./nsh-preset.json",
                    config.get_untracked().starter)
            })))
        .child(text(move || status.get()).text_sm().text_color(|| theme().muted_foreground))
}

fn copy_button(
    label: &'static str,
    status: Signal<&'static str>,
    content: impl Fn() -> String + 'static,
) -> View {
    Button::new(label)
        .variant(ButtonVariant::Outline)
        .on_press(move || {
            let copy = set_clipboard(content());
            spawn(async move {
                status.set(if copy.await == ClipboardWrite::Failed {
                    "Could not copy to the clipboard."
                } else {
                    "Copied to clipboard."
                });
            });
        })
}

fn preset_picker(field: Field, config: Signal<Config>, preset: Preset) -> View {
    let disabled =
        (matches!(field, Field::MenuAccent) && preset.translucent_menu()).then_some("bold");
    let options: Vec<_> = field
        .options()
        .iter()
        .copied()
        .filter(|&(key, _)| preset.available(field, key) || disabled == Some(key))
        .collect();
    picker_with_disabled(
        field.label(),
        &options,
        disabled,
        Some(design_picker_surface(field, config)),
        config,
        move |c| c.preset.choice(field).0,
        move |c, value| c.set_design_option(field, value),
    )
}

fn picker(
    label: &'static str,
    options: &[Choice],
    config: Signal<Config>,
    read: impl Fn(Config) -> &'static str + 'static,
    write: impl Fn(&mut Config, &'static str) + 'static,
) -> View {
    picker_with_disabled(label, options, None, None, config, read, write)
}

fn picker_with_disabled(
    label: &'static str,
    options: &[Choice],
    disabled: Option<&'static str>,
    surface: Option<View>,
    config: Signal<Config>,
    read: impl Fn(Config) -> &'static str + 'static,
    write: impl Fn(&mut Config, &'static str) + 'static,
) -> View {
    let value = signal(Some(SharedString::from(read(config.get_untracked()))));
    effect(move || {
        let current = read(config.get());
        if !value
            .get_untracked()
            .as_ref()
            .is_some_and(|v| v.as_ref() == current)
        {
            value.set(Some(current.into()));
        }
    });
    let mut content = SelectContent::new().align_item_with_trigger(false);
    if surface.is_some() {
        content = content.max_height(376.0).classes(
            "p-1.5 md:w-[208px] bg-[#363636] text-[#f5f5f5] rounded-xl border border-[#4a4a4a] shadow-lg transition duration-100",
            "min-h-8 px-2 rounded-md focus:bg-white/10 focus:text-white disabled:opacity-50",
        );
    }
    let items = options.iter().fold(content, |content, &(id, name)| {
        content.item(SelectItem::new(id, name).disabled(disabled == Some(id)))
    });
    let options = options.to_vec();
    let stacked_label = surface.is_none();
    let mut trigger = SelectTrigger::new(SelectValue::new(label));
    if let Some(surface) = surface {
        trigger = trigger.surface(surface);
    }
    view()
        .min_w(px(138.0))
        .gap_1()
        .child(stacked_label.then(|| text(label).text_sm()))
        .child(
            Select::new(label, trigger, items)
                .value(value)
                .on_change(move |selected| {
                    if let Some(selected) = selected
                        && let Some(&(key, _)) =
                            options.iter().find(|&&(key, _)| key == selected.as_ref())
                    {
                        config.update(|config| write(config, key));
                    }
                }),
        )
}

fn design_picker_surface(field: Field, config: Signal<Config>) -> View {
    let label = match field {
        Field::Heading => "Heading",
        Field::Font => "Font",
        _ => field.label(),
    };
    view()
        .test_id("select-trigger")
        .w_full()
        .h(|| {
            px(if window().width.0 >= 768.0 {
                52.0
            } else {
                60.0
            })
        })
        .px(px(10.0))
        .flex_row()
        .items_center()
        .gap_2()
        .rounded(px(12.0))
        .border(px(1.0))
        .border_color(rgb(0x454545))
        .bg(rgb(0x2c2c2c))
        .text_color(rgb(0xf5f5f5))
        .focus_visible(|style| style.border_color(rgb(0xa3a3a3)).ring(px(2.0)))
        .child(
            view()
                .flex_1()
                .min_w(px(0.0))
                .gap(px(2.0))
                .accessibility_elements_hidden(true)
                .child(text(label).text_xs().text_color(rgb(0xa3a3a3)))
                .child(
                    text(move || {
                        let preset = config.get().preset;
                        let (key, title) = preset.choice(field);
                        if matches!(field, Field::Heading) && key == "inherit" {
                            preset.choice(Field::Font).1
                        } else {
                            title
                        }
                    })
                    .text_sm()
                    .font_weight(FontWeight::MEDIUM)
                    .truncate(),
                ),
        )
        .child(
            view()
                .size(px(20.0))
                .flex_shrink_0()
                .items_center()
                .justify_center()
                .accessibility_elements_hidden(true)
                .child(dynamic(move || {
                    let preset = config.get().preset;
                    match field {
                        Field::BaseColor | Field::Theme | Field::ChartColor => {
                            let dot = view().size(px(16.0)).rounded_full();
                            if preset.choice(field).0 == "neutral" {
                                return dot.bg(rgb(0xa3a3a3));
                            }
                            let palette = Theme::from_json(&preset.theme().to_string())
                                .expect("valid bundled theme");
                            match field {
                                Field::BaseColor => dot.bg(palette.muted_foreground.light),
                                Field::ChartColor => dot.bg(palette.chart_1.light),
                                _ => dot.bg(palette.primary.light),
                            }
                        }
                        Field::Heading | Field::Font => view().child(
                            text("Aa")
                                .text_size(px(16.0))
                                .font_family(preset.preview_font(matches!(field, Field::Heading))),
                        ),
                        Field::IconLibrary => {
                            view().child(settings_icon(preset.choice(field).0).size(px(16.0)))
                        }
                        Field::Style | Field::Radius => view()
                            .w(px(14.0))
                            .h(px(12.0))
                            .rounded(px(4.0))
                            .border(px(1.0))
                            .border_color(rgb(0xf5f5f5)),
                        _ => view().child(text("⌄").text_sm()),
                    }
                })),
        )
}

fn preview(config: Config, saved: Signal<bool>) -> View {
    let palette =
        Theme::from_json(&config.preset.theme().to_string()).expect("valid bundled theme");
    let dark = config.appearance == "dark";
    let color = |color: AdaptiveColor| -> Hsla { if dark { color.dark } else { color.light } };
    let body = config.preset.preview_font(false);
    let heading_font = config.preset.preview_font(true);
    let radius = palette.radius;
    let ring = color(palette.ring);
    let scale: f32 = match config.scale {
        "75" => 0.75,
        "125" => 1.25,
        _ => 1.0,
    };
    let style = config.preset.choice(Field::Style).0;
    let specimen = PreviewStyle::from_preset(style);
    let shape = |default| {
        if config.preset.choice(Field::Radius).0 == "default" {
            px(default)
        } else {
            radius
        }
    };
    let card_radius = shape(specimen.card_radius);
    let button_radius = shape(specimen.button_radius);
    let icon_library = config.preset.choice(Field::IconLibrary);
    let menu = config.preset.choice(Field::MenuColor).0;
    let menu_bg = if menu.starts_with("inverted") {
        color(palette.foreground)
    } else {
        color(palette.popover)
    };
    let menu_fg = if menu.starts_with("inverted") {
        color(palette.background)
    } else {
        color(palette.popover_foreground)
    };
    let charts = [
        palette.chart_1,
        palette.chart_2,
        palette.chart_3,
        palette.chart_4,
        palette.chart_5,
    ];
    let mut content = view()
        .test_id("create-preview-card")
        .w_full()
        .max_w(px(520.0))
        .gap(px(specimen.gap))
        .p(px(specimen.padding))
        .rounded(card_radius)
        .border(px(1.0))
        .border_color(color(palette.border))
        .style_when(
            move || matches!(style, "vega" | "sera" | "rhea"),
            |style| style.shadow_sm(),
        )
        .style_when(move || style == "luma", |style| style.shadow_md())
        .bg(color(palette.card))
        .text_color(color(palette.card_foreground));
    if config.preview != "charts" {
        content = content
            .child(
                text(if config.preview == "components" {
                    "Components"
                } else {
                    "Workspace settings"
                })
                .font_family(heading_font.clone())
                .text_size(px(24.0 * scale))
                .font_weight(FontWeight::SEMIBOLD),
            )
            .child(
                text("Manage preferences, visibility and workspace shortcuts.")
                    .font_family(body.clone())
                    .text_size(px(specimen.body_size * scale))
                    .text_color(color(palette.muted_foreground)),
            )
            .child(
                view()
                    .w_full()
                    .gap_2()
                    .p_3()
                    .rounded(button_radius)
                    .bg(if config.preset.translucent_menu() {
                        menu_bg.opacity(0.8)
                    } else {
                        menu_bg
                    })
                    .text_color(menu_fg)
                    .child(
                        text(icon_library.1)
                            .font_family(body.clone())
                            .text_size(px(13.0 * scale)),
                    )
                    .child(
                        view()
                            .flex_row()
                            .items_center()
                            .gap_2()
                            .p_2()
                            .rounded(button_radius)
                            .bg(color(palette.accent))
                            .text_color(color(palette.accent_foreground))
                            .child(
                                settings_icon(icon_library.0)
                                    .test_id("create-preview-settings-icon"),
                            )
                            .child(
                                text("General")
                                    .font_family(body.clone())
                                    .text_size(px(specimen.body_size * scale)),
                            ),
                    ),
            )
            .child(
                view()
                    .role(AccessibilityRole::Button)
                    .label("Save changes")
                    .focusable(true)
                    .items_center()
                    .justify_center()
                    .style_when(
                        move || config.cursor == "pointer",
                        |style| style.cursor_pointer(),
                    )
                    .min_h(px(44.0))
                    .rounded(button_radius)
                    .hover(|style| style.opacity(0.88))
                    .focus_visible(move |style| style.ring(px(2.0)).ring_color(ring))
                    .on_press(move || saved.set(true))
                    .child(
                        view()
                            .test_id("create-preview-save-surface")
                            .w_full()
                            .h(px(specimen.button_height))
                            .items_center()
                            .justify_center()
                            .rounded(button_radius)
                            .bg(color(palette.primary))
                            .text_color(color(palette.primary_foreground))
                            .child(
                                text(if style == "sera" {
                                    "SAVE CHANGES"
                                } else {
                                    "Save changes"
                                })
                                .font_family(body.clone())
                                .text_size(px(specimen.button_size * scale)),
                            ),
                    ),
            )
            .child(when(move || saved.get(), move || text("Settings saved.")));
    }
    if config.preview == "charts" {
        content = contribution_history(
            &palette,
            dark,
            &specimen,
            card_radius,
            scale,
            &body,
            &heading_font,
        );
    } else if config.preview != "components" {
        content = content
            .child(
                text("Activity")
                    .font_family(heading_font.clone())
                    .text_size(px(18.0 * scale)),
            )
            .child(
                view().flex_row().items_end().gap_2().h(px(88.0)).children(
                    charts
                        .into_iter()
                        .zip([40.0, 70.0, 56.0, 80.0, 62.0])
                        .map(|(bar, height)| {
                            view().flex_1().h(px(height)).rounded(radius).bg(color(bar))
                        }),
                ),
            );
    }
    view()
        .test_id("create-theme-preview")
        .w_full()
        .min_h(|| {
            px(if window().width.0 >= 768.0 {
                570.0
            } else {
                360.0
            })
        })
        .p_4()
        .direction(if config.direction == "rtl" {
            LayoutDirection::Rtl
        } else {
            LayoutDirection::Ltr
        })
        .items_center()
        .justify_center()
        .rounded(px(14.0))
        .border(px(1.0))
        .border_color(color(palette.border))
        .bg(color(palette.background))
        .child(content)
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
