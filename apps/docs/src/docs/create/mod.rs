use super::*;
use components::{
    dialog::{Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger},
    direction::{Direction, DirectionProvider},
    select::{Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue},
    theme::provide_theme_override,
};
use nsh_base::{PopoverEvent, Theme, popover};
use nsh_core::{
    AccessibilityValue, Hsla, KeyCapture, KeyEvent, RevealOptions, ScrollAlignment,
    canvas::LineCap,
    element::{ClipboardWrite, LayoutDirection, input, set_clipboard_text},
    keymap::Keystroke,
    platform::Os,
    url_scheme::HistoryBehavior,
};
use serde_json::json;

mod create_canvas;
mod create_dashboard;
mod create_icons;
mod create_preset;
mod create_preview;
mod create_showcase;

use create_canvas::{CanvasCapture, PreviewCanvas};
use create_icons::{PreviewIconLibrary, SETTINGS, TRASH};
use create_preset::{BASES, Choice, FRAMEWORKS, Field, MANAGERS, Preset};
use create_preview::{PreviewStyle, contribution_history};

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
    ("workspace", "Workspace"),
];
const SCALES: &[Choice] = &[("75", "75%"), ("100", "100%"), ("125", "125%")];

type HoveredOption = Signal<Option<(Field, &'static str)>>;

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
    capture_canvas: bool,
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
            capture_canvas: false,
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
            url.query_pairs().find(|(key, _)| key == "preset")?;
            self.apply_query(&url)?;
        } else {
            let code = input.strip_prefix("--preset ").unwrap_or(input);
            self.replace_preset(Preset::decode(code)?);
        }
        Some(())
    }

    fn apply_query(&mut self, url: &url::Url) -> Option<()> {
        let parameter = |name| {
            url.query_pairs()
                .find(|(key, _)| key == name)
                .map(|(_, value)| value)
        };
        if let Some(preset) = parameter("preset") {
            self.replace_preset(Preset::decode(&preset)?);
        }
        if let Some(base) = parameter("base")
            && let Some(&(base, _)) = BASES.iter().find(|&&(key, _)| key == base)
        {
            self.base = base;
        }
        match parameter("rtl").as_deref() {
            Some("true") => self.direction = "rtl",
            Some("false") => self.direction = "ltr",
            _ => {}
        }
        match parameter("pointer").as_deref() {
            Some("true") => self.cursor = "pointer",
            Some("false") => self.cursor = "default",
            _ => {}
        }
        self.preview = match parameter("item").as_deref() {
            Some("preview") => "components",
            Some("preview-02") => "examples",
            Some("preview-03") => "placeholder",
            Some("charts") => "charts",
            Some("workspace") => "workspace",
            _ => self.preview,
        };
        if let Some(template) = parameter("template") {
            let (framework, layout) = template
                .strip_suffix("-monorepo")
                .map_or((template.as_ref(), "single"), |framework| {
                    (framework, "monorepo")
                });
            if let Some(&(framework, _)) = FRAMEWORKS.iter().find(|&&(key, _)| key == framework) {
                self.framework = framework;
                self.layout = if framework == "laravel" {
                    "single"
                } else {
                    layout
                };
            }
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

    fn page_query(self) -> String {
        let mut params = url::form_urlencoded::Serializer::new(String::new());
        let defaults = Config::default();
        if self.base != defaults.base {
            params.append_pair("base", self.base);
        }
        if self.preset != defaults.preset {
            params.append_pair("preset", &self.preset.encode());
        }
        if self.cursor == "pointer" {
            params.append_pair("pointer", "true");
        }
        if self.direction == "rtl" {
            params.append_pair("rtl", "true");
        }
        if self.layout == "monorepo" {
            params.append_pair("template", &format!("{}-monorepo", self.framework));
        } else if self.framework != defaults.framework {
            params.append_pair("template", self.framework);
        }
        let item = match self.preview {
            "components" => Some("preview"),
            "placeholder" => Some("preview-03"),
            "charts" => Some("charts"),
            "workspace" => Some("workspace"),
            _ => None,
        };
        if let Some(item) = item {
            params.append_pair("item", item);
        }
        params.finish()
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

    fn native_starter_item(self) -> String {
        let (library, _) = self.preset.choice(Field::IconLibrary);
        if library == "lucide" {
            self.starter.to_owned()
        } else {
            format!("{}-{library}", self.starter)
        }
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

fn load_create_url(config: Signal<Config>) -> Signal<Option<String>> {
    let initial = config.get_untracked().page_query();
    let page_query = signal(None);
    spawn(async move {
        if let Some(address) = app_url().await
            && let Ok(url) = url::Url::parse(&address)
            && url.path().trim_end_matches('/') == CREATE_PATH
            && config.get_untracked().page_query() == initial
        {
            let mut next = config.get_untracked();
            next.capture_canvas = url
                .query_pairs()
                .any(|(key, value)| key == "display" && value == "canvas");
            if next.apply_query(&url).is_some() {
                config.set(next);
                page_query.set(Some(next.page_query()));
                return;
            }
        }
        page_query.set(Some(initial));
    });
    page_query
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

    #[test]
    fn imports_known_frameworks_and_layouts_from_create_links() {
        let mut config = Config::default();
        assert!(
            config
                .import_preset("https://ui.shadcn.com/create?preset=b0&template=vite-monorepo")
                .is_some()
        );
        assert_eq!((config.framework, config.layout), ("vite", "monorepo"));
        assert!(
            config
                .import_preset("https://ui.shadcn.com/create?preset=b0&template=laravel-monorepo")
                .is_some()
        );
        assert_eq!((config.framework, config.layout), ("laravel", "single"));
        assert!(
            config
                .import_preset("https://ui.shadcn.com/create?preset=b0&template=unrecognized")
                .is_some()
        );
        assert_eq!((config.framework, config.layout), ("laravel", "single"));
    }

    #[test]
    fn imports_the_numbered_create_previews() {
        let mut config = Config::default();
        for (item, expected) in [
            ("preview", "components"),
            ("preview-02", "examples"),
            ("preview-03", "placeholder"),
            ("other", "placeholder"),
            ("charts", "charts"),
            ("workspace", "workspace"),
        ] {
            let url =
                url::Url::parse(&format!("https://ui.shadcn.com/create?item={item}")).unwrap();
            config.apply_query(&url).unwrap();
            assert_eq!(config.preview, expected);
        }
    }

    #[test]
    fn rejects_invalid_presets_before_applying_url_options() {
        let mut config = Config::default();
        let url = url::Url::parse("https://example.com/create?preset=bad%21&base=radix&rtl=true")
            .unwrap();
        assert!(config.apply_query(&url).is_none());
        assert!(config == Config::default());
    }
}

fn sync_create_url(config: Signal<Config>, page_query: String) {
    spawn(async move {
        let Some(address) = app_url().await else {
            return;
        };
        let Ok(current) = url::Url::parse(&address) else {
            return;
        };
        if current.path().trim_end_matches('/') != CREATE_PATH
            || config.get_untracked().page_query() != page_query
        {
            return;
        }
        let mut params = url::form_urlencoded::Serializer::new(String::new());
        params.extend_pairs(current.query_pairs().filter(|(name, _)| {
            !matches!(
                name.as_ref(),
                "base" | "item" | "preset" | "pointer" | "rtl" | "template"
            )
        }));
        params.extend_pairs(url::form_urlencoded::parse(page_query.as_bytes()));
        let query = params.finish();
        let mut destination = CREATE_PATH.to_owned();
        if !query.is_empty() {
            destination.push('?');
            destination.push_str(&query);
        }
        if let Some(fragment) = current.fragment() {
            destination.push('#');
            destination.push_str(fragment);
        }
        let _ = set_app_url_with(destination, HistoryBehavior::Replace);
    });
}

pub(super) fn page(web: Option<Scope<DesignerEvent>>) -> View {
    let initial = Config {
        appearance: if dark() { "dark" } else { "light" },
        ..Config::default()
    };
    let config = signal(initial);
    let hovered_option: HoveredOption = signal(None);
    let initial_query = load_create_url(config);
    let last_query = stored(None::<String>);
    let dialog_pending = stored(false);
    let export = Dialog::new(signal(false));
    let open_preset = Dialog::new(signal(false));
    let menu = Dialog::new(signal(false));
    let dialog_open = move || export.open.get() || open_preset.open.get() || menu.open.get();
    // Own URL updates at page scope so closing a picker or dialog cannot cancel them.
    effect(move || {
        let Some(initial) = initial_query.get() else {
            return;
        };
        let web = os() == Os::Web;
        if web && dialog_open() {
            dialog_pending.replace(true);
            return;
        }
        let wait_for_history = dialog_pending.get() || (web && !is_desktop());
        let query = config.get().page_query();
        let previous = last_query.get().unwrap_or(initial);
        if query == previous {
            return;
        }
        let update = move || {
            if (web && dialog_open()) || config.get_untracked().page_query() != query {
                return;
            }
            dialog_pending.replace(false);
            last_query.replace(Some(query.clone()));
            sync_create_url(config, query);
        };
        if wait_for_history {
            // Native Shell 0.9 gives dialogs and touch popups temporary history entries.
            // Wait for their exit transitions and history pop before replacing the page URL.
            set_timeout(std::time::Duration::from_millis(750), update);
        } else {
            update();
        }
    });
    effect(move || {
        let appearance = if dark() { "dark" } else { "light" };
        if config.get_untracked().appearance != appearance {
            config.update(|config| config.appearance = appearance);
        }
    });
    let origin = site_origin();
    let preset_input = signal(String::new());
    let status = signal("");
    let preset_status = signal("");
    let saved = signal(false);
    let toaster = Toaster::new();
    let dashboard_state = create_dashboard::DashboardState::new();
    let showcase_state = create_showcase::ShowcaseState::new();
    let templates: Vec<_> = STARTERS.iter().map(|&(id, label, _)| (id, label)).collect();

    let compact = computed(create_is_compact);
    let dock_anchor = element_ref();
    let base_color = computed(move || config.get().preset.choice(Field::BaseColor).0);
    let menu_color = computed(move || config.get().preset.choice(Field::MenuColor).0);
    let design_controls = move |compact: bool| {
        let mut controls = view()
            .px_3()
            .gap(px(if compact { 10.0 } else { 11.0 }))
            .when(compact, |view| view.flex_row().items_center())
            .when(!compact, |view| view.py_3());
        for field in Field::CONTROLS {
            if !compact
                && matches!(
                    field,
                    Field::BaseColor | Field::Heading | Field::IconLibrary | Field::MenuColor
                )
            {
                controls = controls.child(
                    view()
                        .h(px(1.0))
                        .flex_shrink_0()
                        .mx(px(-12.0))
                        .mt(px(3.0))
                        .mb(px(2.0))
                        .bg(create_design_rule()),
                );
            }
            let picker_row = move |preset| {
                preset_picker(
                    field,
                    config,
                    preset,
                    hovered_option,
                    compact.then_some(dock_anchor),
                )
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
        controls.child(when(compact, move || compact_menu_trigger(menu, config)))
    };

    let preset = Button::new(move || format!("--preset {}", config.get().preset.encode()))
        .accessibility_label("Copy preset")
        .style_with(create_dock_button_style)
        .on_press(move || {
            let copy = set_clipboard_text(config.get_untracked().preset.encode());
            spawn(async move {
                use components::toast::{Toast, ToastKind};
                let (message, kind) = if copy.await == ClipboardWrite::Failed {
                    ("Could not copy the preset.", ToastKind::Error)
                } else {
                    ("Preset copied to the clipboard.", ToastKind::Success)
                };
                toaster.show(
                    Toast::message(message)
                        .kind(kind)
                        .timeout(Some(std::time::Duration::from_secs(2))),
                );
            });
        })
        .style_when(create_is_compact, |button| {
            button.flex_1().min_w(px(0.0)).px(px(6.0))
        });
    let shuffle = Button::new("Shuffle")
        .accessibility_label("Randomize")
        .style_with(create_dock_button_style)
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
                preset.set(field, options[((seed >> 32) as usize) % options.len()].0);
            }
            config.update(|c| c.replace_preset(preset));
        });

    let dock = view()
        .test_id("create-dock")
        .element_ref(&dock_anchor)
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
        .rounded(px(18.0))
        .overflow_hidden()
        .bg(AdaptiveColor::new(rgb(0x292929), rgb(0x161616)))
        .style_when(
            || !create_is_compact(),
            |style| style.bg(AdaptiveColor::new(rgb(0x292929), rgb(0x1d1d1d))),
        )
        .text_color(rgb(0xf5f5f5))
        .child(when(
            move || !compact.get(),
            move || {
                view()
                    .flex_shrink_0()
                    .px_3()
                    .py(px(11.0))
                    .bg(create_design_background())
                    .border_b(px(1.0))
                    .border_color(create_design_rule())
                    .child(create_menu_trigger(menu))
            },
        ))
        .child(dynamic(move || {
            let compact = compact.get();
            let viewport = scroll()
                .test_id("create-customizer")
                .w_full()
                .scrollbar(false);
            let viewport = if compact {
                viewport
                    .horizontal()
                    .h(px(62.0))
                    .mt_3()
                    .mb_3()
                    .flex_shrink_0()
            } else {
                viewport
                    .flex_1()
                    .min_h(px(0.0))
                    .bg(create_design_background())
            };
            viewport.child(design_controls(compact))
        }))
        .child(
            view()
                .flex_shrink_0()
                .border_t(px(1.0))
                .border_color(create_dock_rule())
                .style_when(
                    || !create_is_compact(),
                    |bar| bar.border_color(create_dock_footer_rule()),
                )
                .style_when(create_is_compact, |bar| bar.flex_row().items_center())
                .child(
                    view()
                        .min_w(px(0.0))
                        .p_3()
                        .gap_2()
                        .style_when(create_is_compact, |bar| {
                            bar.flex_1().flex_row().items_center().pr(px(0.0))
                        })
                        .child(preset)
                        .child(DialogTrigger::render(
                            open_preset,
                            Button::new(|| {
                                if create_is_compact() {
                                    "Open"
                                } else {
                                    "Open Preset"
                                }
                            })
                            .accessibility_label("Open preset")
                            .style_with(create_dock_button_style)
                            .surface(),
                        ))
                        .child(shuffle),
                )
                .child(
                    view()
                        .p_3()
                        .flex_shrink_0()
                        .style_when(create_is_compact, |style| style.pl(px(8.0)))
                        .style_when(
                            || !create_is_compact(),
                            |style| {
                                style
                                    .border_t(px(1.0))
                                    .border_color(create_dock_footer_rule())
                            },
                        )
                        .child(DialogTrigger::render(export, create_export_trigger())),
                ),
        );

    let preview_icons = computed(move || {
        if let Some((Field::IconLibrary, key)) = hovered_option.get()
            && let Some(choice) = Field::IconLibrary
                .options()
                .iter()
                .find(|choice| choice.0 == key)
        {
            return *choice;
        }
        config.get().preset.choice(Field::IconLibrary)
    });
    let preview_config = computed(move || {
        let mut current = config.get();
        // The icon source is a separate binding. Keep the structural preview
        // stable when only the hovered or selected library changes.
        current.preset.set(
            Field::IconLibrary,
            Preset::default().choice(Field::IconLibrary).0,
        );
        if let Some((field, choice)) = hovered_option.get()
            && field != Field::IconLibrary
        {
            current.set_design_option(field, choice);
        }
        current
    });

    if let Some(web) = web {
        let fonts = computed(move || {
            let preset = preview_config.get().preset;
            (
                preset.choice(Field::Font).0,
                preset.choice(Field::Heading).0,
            )
        });
        effect(move || {
            let (body, heading) = fonts.get();
            web.emit(DesignerEvent::LoadFont(body.into()));
            if heading != "inherit" && heading != body {
                web.emit(DesignerEvent::LoadFont(heading.into()));
            }
        });
    }

    let workshop = view()
        .test_id("create-preview-viewport")
        .relative()
        .flex_1()
        .min_h(px(0.0))
        .min_w(px(0.0))
        .overflow_hidden()
        .style_when(
            move || !config.get().capture_canvas,
            |style| style.rounded(px(18.0)),
        )
        .child(
            DirectionProvider::new(
                move || {
                    if config.get().direction == "rtl" {
                        Direction::Rtl
                    } else {
                        Direction::Ltr
                    }
                },
                move || {
                    let config = preview_config.get();
                    provide_context(CanvasCapture(config.capture_canvas));
                    preview(
                        config,
                        preview_icons,
                        saved,
                        dashboard_state,
                        showcase_state,
                    )
                },
            )
            .style_with(|style| style.w_full().h_full().min_h(px(0.0))),
        )
        .child(when(
            move || !config.get().capture_canvas,
            move || {
                view()
                    .test_id("create-preview-switch")
                    .absolute()
                    .bottom_3()
                    .right_3()
                    .p_1()
                    .gap_1()
                    .flex_row()
                    .rounded(px(14.0))
                    .bg(AdaptiveColor::new(rgb(0x292929), rgb(0x191919)))
                    .children(
                        [
                            ("01", "Preview 01", "examples"),
                            ("02", "Preview 02", "components"),
                        ]
                        .into_iter()
                        .map(|(label, name, mode)| {
                            Button::new(label)
                                .accessibility_label(name)
                                .size(ButtonSize::ExtraSmall)
                                .on_press(move || config.update(|config| config.preview = mode))
                                .h(px(28.0))
                                .w(px(32.0))
                                .rounded(px(10.0))
                                .bg(move || {
                                    if config.get().preview == mode {
                                        AdaptiveColor::new(rgb(0x444444), rgb(0x404040))
                                    } else {
                                        AdaptiveColor::new(rgb(0x292929), rgb(0x191919))
                                    }
                                })
                                .text_color(move || {
                                    rgb(if config.get().preview == mode {
                                        0xf5f5f5
                                    } else {
                                        0xa3a3a3
                                    })
                                })
                                .accessibility_state(move || AccessibilityState {
                                    pressed: Some(if config.get().preview == mode {
                                        nsh_core::Checked::True
                                    } else {
                                        nsh_core::Checked::False
                                    }),
                                    ..Default::default()
                                })
                        }),
                    )
            },
        ));

    view()
        .flex_1()
        .min_h(px(0.0))
        .min_w(px(0.0))
        .child(
            view()
                .test_id("create-scroll")
                .role(AccessibilityRole::Region)
                .label("Create a project")
                .flex_1()
                .min_h(px(0.0))
                .min_w(px(0.0))
                .style_when(
                    move || config.get().preview == "placeholder",
                    |style| {
                        let background = AdaptiveColor::new(rgb(0xffffff), rgb(0x0a0a0a));
                        style
                            .bg(background)
                            .bg_linear_to_b()
                            .gradient_from(background)
                            .gradient_to(AdaptiveColor::new(
                                rgb(0xf8f8f8).opacity(0.4),
                                rgb(0x161616).opacity(0.4),
                            ))
                    },
                )
                .px(move || px(if compact.get() { 16.0 } else { 24.0 }))
                .pt(move || px(if compact.get() { 2.0 } else { 12.0 }))
                .pb(move || px(if compact.get() { 16.0 } else { 24.0 }))
                .gap(move || px(if compact.get() { 16.0 } else { 24.0 }))
                .style_when(move || compact.get(), |style| style.flex_col_reverse())
                .style_when(move || !compact.get(), |style| style.flex_row())
                .child(dock)
                .child(workshop),
        )
        .child(
            DialogContent::new(export, DialogHeader::new(DialogTitle::new("Get code")))
                .max_width(640.0)
                .scrollable(move || export_controls(config, status, origin, &templates)),
        )
        .child(
            DialogContent::new(
                open_preset,
                DialogHeader::new(DialogTitle::new("Open preset")),
            )
            .body(move || {
                view()
                    .gap_3()
                    .child(
                        input()
                            .value(preset_input)
                            .on_change(move |value: &str| preset_input.set(value.to_owned()))
                            .label("Preset code")
                            .placeholder("Code or shadcn Create URL"),
                    )
                    .child(Button::new("Apply preset").on_press(move || {
                        let mut imported = config.get_untracked();
                        if imported
                            .import_preset(&preset_input.get_untracked())
                            .is_some()
                        {
                            config.set(imported);
                            preset_status.set("");
                            open_preset.close();
                        } else {
                            preset_status.set("Enter a supported shadcn preset code.");
                        }
                    }))
                    .child(
                        text(move || preset_status.get())
                            .text_sm()
                            .accessibility_live_region(|| nsh_core::LiveRegion::Polite),
                    )
            }),
        )
        .child(
            DialogContent::new(menu, DialogHeader::new(DialogTitle::new("Create menu")))
                .scrollable(move || {
                    view()
                        .gap_2()
                        .child(picker(
                            "Component library",
                            BASES,
                            config,
                            |c| c.base,
                            |c, v| c.base = v,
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
                        ))
                        .child(
                            Button::new("Open in shadcn")
                                .variant(ButtonVariant::Outline)
                                .on_press(move || {
                                    let c = config.get_untracked();
                                    let template =
                                        if c.layout == "monorepo" && c.framework != "laravel" {
                                            format!("{}-monorepo", c.framework)
                                        } else {
                                            c.framework.to_owned()
                                        };
                                    let _ = open_url(format!(
                                        "https://ui.shadcn.com/create?{}&template={template}",
                                        c.query()
                                    ));
                                }),
                        )
                        .child(Button::new("Reset").variant(ButtonVariant::Ghost).on_press(
                            move || {
                                config.set(Config {
                                    appearance: if dark() { "dark" } else { "light" },
                                    ..Config::default()
                                });
                                preset_input.set(String::new());
                                preset_status.set("");
                                saved.set(false);
                                dashboard_state.reset();
                                showcase_state.reset();
                                menu.close();
                            },
                        ))
                }),
        )
        .child(toaster.viewport())
}

fn create_is_compact() -> bool {
    let viewport = window();
    viewport.width.0 < 768.0 || viewport.height.0 < 420.0
}

fn create_dock_rule() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0x3f3f3f), rgb(0x2c2c2c))
}

fn create_dock_footer_rule() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0x3f3f3f), rgb(0x343434))
}

fn create_design_background() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0x2e2e2e), rgb(0x161616))
}

fn create_design_rule() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0x424242), rgb(0x2c2c2c))
}

fn create_dock_button_style(
    style: nsh_core::element::StyleRefinement,
) -> nsh_core::element::StyleRefinement {
    style
        .h(|| px(if create_is_compact() { 40.0 } else { 32.0 }))
        .rounded(px(10.0))
        .bg(AdaptiveColor::new(rgb(0x292929), rgb(0x1d1d1d)))
        .border_color(AdaptiveColor::new(rgb(0x474747), rgb(0x3f3f3f)))
        .style_when(
            || !create_is_compact(),
            |button| button.border_color(AdaptiveColor::new(rgb(0x494949), rgb(0x3f3f3f))),
        )
        .text_color(rgb(0xf5f5f5))
}

// The compact rail ends with the selected component library. It opens the
// same project and preview settings as the desktop Menu button.
fn compact_menu_trigger(menu: Dialog, config: Signal<Config>) -> DialogTrigger {
    DialogTrigger::render(
        menu,
        view()
            .label("Create menu")
            .focusable(true)
            .w(px(144.0))
            .h(px(60.0))
            .flex_shrink_0()
            .flex_row()
            .items_center()
            .justify_between()
            .px(px(10.0))
            .rounded(px(12.0))
            .border(px(1.0))
            .border_color(create_design_rule())
            .bg(create_design_background())
            .focus_visible(|style| style.ring(px(2.0)).ring_color(rgb(0xa3a3a3)))
            .child(
                view()
                    .gap(px(2.0))
                    .child(text("Base").text_xs().text_color(rgb(0xa3a3a3)))
                    .child(
                        text(move || {
                            let base = config.get().base;
                            BASES
                                .iter()
                                .find(|(key, _)| *key == base)
                                .map_or(base, |(_, label)| *label)
                        })
                        .text_sm()
                        .font_weight(FontWeight::MEDIUM),
                    ),
            )
            .child(
                canvas(
                    Painter::new()
                        .fill_style(rgb(0xf5f5f5))
                        .fill_svg("M2 1Q8 1 8 7V15Q2 15 2 9ZM10 5Q15 5 15 10V15Q10 15 10 10Z"),
                )
                .size(px(16.0))
                .accessibility_elements_hidden(true),
            ),
    )
}

fn create_menu_trigger(menu: Dialog) -> DialogTrigger {
    DialogTrigger::render(
        menu,
        view()
            .label("Create menu")
            .focusable(true)
            .flex_row()
            .items_center()
            .h(px(38.0))
            .px(px(10.0))
            .rounded(px(10.0))
            .border(px(1.0))
            .bg(AdaptiveColor::new(rgb(0x2c2c2c), rgb(0x161616)))
            .border_color(AdaptiveColor::new(rgb(0x454545), rgb(0x2c2c2c)))
            .style_when(
                || !create_is_compact(),
                |style| {
                    style
                        .bg(create_design_background())
                        .border_color(create_design_rule())
                },
            )
            .hover(|style| style.bg(rgb(0x383838)))
            .focus_visible(|style| style.ring(px(2.0)).ring_color(rgb(0xa3a3a3)))
            .justify_between()
            .child(text("Menu").text_sm().font_weight(FontWeight::MEDIUM))
            .child(
                canvas(
                    Painter::new()
                        .stroke_style(rgb(0xf5f5f5))
                        .line_width(2.0)
                        .line_cap(LineCap::Round)
                        .stroke_svg("M2 5h12M2 11h12"),
                )
                .size(px(16.0))
                .accessibility_elements_hidden(true),
            ),
    )
}

fn create_export_trigger() -> View {
    view()
        .focusable(true)
        .label("Get code")
        .flex_shrink_0()
        .h(|| px(if create_is_compact() { 40.0 } else { 32.0 }))
        .px(px(8.0))
        .items_center()
        .justify_center()
        .bg(rgb(0xe5e5e5))
        .text_color(rgb(0x171717))
        .rounded(px(10.0))
        .style_when(
            || !create_is_compact(),
            |button| {
                button
                    .rounded(px(11.0))
                    .border(px(1.0))
                    .border_color(AdaptiveColor::new(rgb(0x292929), rgb(0x1d1d1d)))
            },
        )
        .hover(|style| style.bg(rgb(0xd4d4d4)))
        .focus_visible(|style| style.ring(px(2.0)).ring_color(rgb(0xa3a3a3)))
        .child(
            text(|| {
                if create_is_compact() {
                    "</>"
                } else {
                    "Get Code"
                }
            })
            .text_sm()
            .font_weight(FontWeight::MEDIUM),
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
        .child(muted("The starter includes the selected icon library. For a registry install, save the preset JSON as nsh-preset.json and apply it after the starter item. For a ZIP download, paste the copied nsh.json into the starter."))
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
            let starter = config.get().native_starter_item();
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
                    config.get_untracked().native_starter_item())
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
            let copy = set_clipboard_text(content());
            spawn(async move {
                status.set(if copy.await == ClipboardWrite::Failed {
                    "Could not copy to the clipboard."
                } else {
                    "Copied to clipboard."
                });
            });
        })
}

fn preset_picker(
    field: Field,
    config: Signal<Config>,
    preset: Preset,
    hovered_option: HoveredOption,
    dock: Option<ElementRef>,
) -> View {
    let disabled =
        (matches!(field, Field::MenuAccent) && preset.translucent_menu()).then_some("bold");
    let options: Vec<_> = field
        .options()
        .iter()
        .copied()
        .filter(|&(key, _)| preset.available(field, key) || disabled == Some(key))
        .collect();
    if let Some(dock) = dock {
        // The base Select presents a sheet on touch screens. Anchor this menu to the dock.
        return compact_design_picker(field, config, dock, &options, disabled, hovered_option);
    }
    picker_with_disabled(
        field.label(),
        &options,
        disabled,
        Some((field, hovered_option)),
        config,
        move |c| c.preset.choice(field).0,
        move |c, value| c.set_design_option(field, value),
    )
}

const DESIGN_POPUP: &str = "p-1.5 md:w-[208px] bg-[#363636] text-[#f5f5f5] rounded-xl border border-[#4a4a4a] shadow-lg transition duration-100";

fn design_groups(field: Field, options: &[Choice]) -> Vec<(&'static str, Vec<Choice>)> {
    let groups = field.picker_groups();
    if groups.is_empty() {
        return vec![("", options.to_vec())];
    }
    let mut grouped = Vec::new();
    if matches!(field, Field::Heading)
        && let Some(inherit) = options.iter().copied().find(|choice| choice.0 == "inherit")
    {
        grouped.push(("", vec![inherit]));
    }
    grouped.extend(groups.iter().filter_map(|&(label, keys)| {
        let choices: Vec<_> = keys
            .iter()
            .filter_map(|key| options.iter().copied().find(|choice| choice.0 == *key))
            .collect();
        (!choices.is_empty()).then_some((label, choices))
    }));
    grouped
}

fn compact_design_picker(
    field: Field,
    config: Signal<Config>,
    dock: ElementRef,
    options: &[Choice],
    disabled: Option<&'static str>,
    hovered_option: HoveredOption,
) -> View {
    let open = signal(false);
    let groups = design_groups(field, options);
    let rows = stored(
        groups
            .iter()
            .flat_map(|(_, choices)| choices.iter().copied())
            .filter(|&(key, _)| disabled != Some(key))
            .map(|choice| (choice, element_ref()))
            .collect::<Vec<_>>(),
    );
    let listbox = element_ref();
    let active = signal(None::<usize>);
    let typed = stored((String::new(), 0.0));
    let close = move || {
        open.set(false);
        if hovered_option
            .get_untracked()
            .is_some_and(|(owner, _)| owner == field)
        {
            hovered_option.set(None);
        }
    };
    let choose = move |key| {
        config.update(|state| state.set_design_option(field, key));
        close();
    };
    let highlight = move |index| {
        active.set(index);
        if let Some(row) =
            index.and_then(|index| rows.with(|rows| rows.get(index).map(|row| row.1)))
        {
            row.reveal(
                RevealOptions::default()
                    .vertical(ScrollAlignment::Nearest)
                    .animated(false),
            );
        }
    };
    let selected_index = move || {
        let key = config.get_untracked().preset.choice(field).0;
        rows.with(|rows| rows.iter().position(|&((value, _), _)| value == key))
    };
    let closed_keys = compact_picker_keys(false);
    let open_keys = compact_picker_keys(true);
    let on_key = move |event: &KeyEvent| {
        let key = event.key.as_ref();
        let is_open = open.get_untracked();
        if key == "Tab" && is_open {
            close();
            return;
        }
        if !event.default_prevented {
            return;
        }
        let activation = matches!(key, "Enter" | " ");
        if !is_open && (activation || matches!(key, "ArrowUp" | "ArrowDown")) {
            if !event.repeat {
                open.set(true);
            }
            return;
        }
        let current = is_open
            .then(|| active.get_untracked())
            .flatten()
            .or_else(selected_index);
        let continuing_word = key == " "
            && typed.with(|(text, at)| !text.is_empty() && event.timestamp - *at <= 700.0);
        if is_open && activation && !continuing_word {
            if !event.repeat
                && let Some(key) = current.and_then(|index| {
                    rows.with(|rows| rows.get(index).map(|&((value, _), _)| value))
                })
            {
                choose(key);
            }
            return;
        }
        let next = rows.with(|rows| {
            let len = rows.len();
            if len == 0 {
                return None;
            }
            let page = (compact_picker_height().0 / 32.0).floor() as usize;
            match key {
                "ArrowUp" => Some(current.map_or(len - 1, |i| (i + len - 1) % len)),
                "ArrowDown" => Some(current.map_or(0, |i| (i + 1) % len)),
                "Home" if is_open => Some(0),
                "End" if is_open => Some(len - 1),
                "PageUp" if is_open => Some(current.unwrap_or(0).saturating_sub(page)),
                "PageDown" if is_open => Some((current.unwrap_or(0) + page).min(len - 1)),
                _ if (key.len() == 1 && key.as_bytes()[0].is_ascii_alphanumeric())
                    || continuing_word =>
                {
                    typed.with(|(text, at)| {
                        let new_word = text.is_empty() || event.timestamp - *at > 700.0;
                        let character = key.to_ascii_lowercase();
                        let repeated = !new_word && *text == character;
                        if new_word {
                            text.clear();
                        }
                        if !repeated {
                            text.push_str(&character);
                        }
                        *at = event.timestamp;
                        let start =
                            current.map_or(0, |i| (i + usize::from(new_word || repeated)) % len);
                        (0..len)
                            .map(|offset| (start + offset) % len)
                            .find(|&i| rows[i].0.1.to_ascii_lowercase().starts_with(text.as_str()))
                    })
                }
                _ => None,
            }
        });
        if let Some(index) = next {
            if is_open {
                highlight(Some(index));
            } else {
                choose(rows.with(|rows| {
                    let ((value, _), _) = rows[index];
                    value
                }));
            }
        }
    };
    view().min_w(px(0.0)).child(
        popover()
            .anchor(dock)
            .placement(Placement::Top)
            .align(Align::Center)
            .offset(px(12.0))
            .margin(px(12.0))
            .open(move || Some(open.get()))
            .on_open_change(move |event: &PopoverEvent| {
                if let PopoverEvent::OpenChange(next, _) = event {
                    if *next {
                        open.set(true);
                    } else {
                        close();
                    }
                }
            })
            .on_open(move || {
                typed.replace((String::new(), 0.0));
                highlight(selected_index());
            })
            .trigger(
                design_picker_surface(field, config)
                    .role(AccessibilityRole::Combobox)
                    .label(field.label())
                    .accessibility_controls(move || open.get().then_some(listbox))
                    .accessibility_active_descendant(move || {
                        open.get()
                            .then(|| active.get())
                            .flatten()
                            .and_then(|index| rows.with(|rows| rows.get(index).map(|row| row.1)))
                    })
                    .accessibility_value(move || {
                        Some(AccessibilityValue {
                            text: Some(config.get().preset.choice(field).1.into()),
                            ..Default::default()
                        })
                    })
                    .focusable(true)
                    .capture_keys(move || {
                        if open.get() {
                            open_keys.clone()
                        } else {
                            closed_keys.clone()
                        }
                    })
                    .on_key_down(on_key),
            )
            .popup_class(DESIGN_POPUP)
            .popup_style(|style| style.w(|| px((window().width.0 - 24.0).max(1.0))))
            .child({
                let mut list = view().w_full();
                let mut seen_header = false;
                for (group, choices) in &groups {
                    if !group.is_empty() {
                        list = list.child(
                            view()
                                .px_2()
                                .py_1()
                                .when(seen_header, |header| {
                                    header.mt_1().border_t(px(1.0)).border_color(rgb(0x4a4a4a))
                                })
                                .child(text(*group).text_xs().text_color(rgb(0xa3a3a3))),
                        );
                        seen_header = true;
                    }
                    list = list.children(choices.iter().map(|&(key, title)| {
                        let is_disabled = disabled == Some(key);
                        let option = rows.with(|rows| {
                            rows.iter()
                                .enumerate()
                                .find_map(|(index, &((value, _), row))| {
                                    (value == key).then_some((index, row))
                                })
                        });
                        let selected = move || config.get().preset.choice(field).0 == key;
                        view()
                            .role(AccessibilityRole::Option)
                            .label(title)
                            .accessibility_state(move || AccessibilityState {
                                selected: selected(),
                                disabled: is_disabled,
                                ..Default::default()
                            })
                            .disabled(is_disabled)
                            .focusable(false)
                            .app_class(
                                "min-h-8 px-2 rounded-md focus:bg-white/10 disabled:opacity-50",
                            )
                            .flex_row()
                            .items_center()
                            .gap_2()
                            .when_some(option, |item, (index, row)| {
                                item.element_ref(&row).style_when(
                                    move || active.get() == Some(index),
                                    |style| style.bg(rgba(0xffffff1a)),
                                )
                            })
                            .when(!is_disabled, |row| {
                                row.on_mouse_move(move |event: &MouseEvent| {
                                    if open.get_untracked()
                                        && event.pointer_type == PointerType::Mouse
                                        && event.pressed_button.is_none()
                                    {
                                        hovered_option.set(Some((field, key)));
                                    }
                                })
                                .on_mouse_leave(
                                    move |_: &MouseEvent| {
                                        if hovered_option.get_untracked() == Some((field, key)) {
                                            hovered_option.set(None);
                                        }
                                    },
                                )
                            })
                            .on_press(move || choose(key))
                            .child(text(title).text_sm().min_w(px(0.0)).truncate().flex_1())
                            .child(
                                text(move || if selected() { "✓" } else { "" })
                                    .text_sm()
                                    .accessibility_elements_hidden(true),
                            )
                    }));
                }
                scroll()
                    .test_id("create-design-popup")
                    .element_ref(&listbox)
                    .role(AccessibilityRole::Listbox)
                    .label(field.label())
                    .max_h(compact_picker_height)
                    .scrollbar(false)
                    .child(list)
            }),
    )
}

fn compact_picker_height() -> Points {
    px((window().height.0 - 172.0).clamp(80.0, 376.0))
}

fn compact_picker_keys(open: bool) -> KeyCapture {
    KeyCapture::keys(
        ["up", "down", "enter", "space"]
            .into_iter()
            .chain(
                open.then_some(["home", "end", "pageup", "pagedown"])
                    .into_iter()
                    .flatten(),
            )
            .map(str::to_owned)
            .chain(('0'..='9').map(|key| key.to_string()))
            .chain(('a'..='z').flat_map(|key| [key.to_string(), format!("shift+{key}")]))
            .filter_map(|key| Keystroke::parse(&key, os()).ok()),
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
    design: Option<(Field, HoveredOption)>,
    config: Signal<Config>,
    read: impl Fn(Config) -> &'static str + 'static,
    write: impl Fn(&mut Config, &'static str) + 'static,
) -> View {
    let value = signal(Some(SharedString::from(read(config.get_untracked()))));
    let field = design.map(|(field, _)| field);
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
    if field.is_some() {
        content = content
            .max_height(376.0)
            .placement(Placement::Right)
            .align(Align::Start)
            .offset(px(20.0))
            .classes(
                DESIGN_POPUP,
                "rounded-md focus:bg-white/10 focus:text-white disabled:opacity-50",
            )
            .item_content_class("min-h-8 px-2");
    }
    let item = |(id, name)| SelectItem::new(id, name).disabled(disabled == Some(id));
    let items = if let Some(field) = field {
        let mut content = content;
        for (label, choices) in design_groups(field, options) {
            if label.is_empty() {
                content = choices
                    .into_iter()
                    .fold(content, |content, choice| content.item(item(choice)));
            } else {
                let group = choices
                    .into_iter()
                    .fold(SelectGroup::new(label), |group, choice| {
                        group.item(item(choice))
                    });
                content = content.group(group);
            }
        }
        content
    } else {
        options
            .iter()
            .copied()
            .fold(content, |content, choice| content.item(item(choice)))
    };
    let options = options.to_vec();
    let stacked_label = field.is_none();
    let mut trigger = SelectTrigger::new(SelectValue::new(label));
    if let Some(field) = field {
        trigger = trigger.surface(design_picker_surface(field, config));
    }
    let mut select = Select::new(label, trigger, items).value(value);
    if let Some((field, hovered_option)) = design {
        select = select.on_item_hover(move |key| {
            let current = hovered_option.get_untracked();
            let next = key.and_then(|key| {
                field
                    .options()
                    .iter()
                    .find_map(|&(option, _)| (option == key).then_some((field, option)))
            });
            if current != next
                && (next.is_some() || current.is_some_and(|(owner, _)| owner == field))
            {
                hovered_option.set(next);
            }
        });
    }
    view()
        .min_w(px(138.0))
        .gap_1()
        .style_when(
            move || field.is_some() && !create_is_compact(),
            |style| style.py(px(1.0)),
        )
        .child(stacked_label.then(|| text(label).text_sm()))
        .child(select.on_change(move |selected| {
            if let Some(selected) = selected
                && let Some(&(key, _)) = options.iter().find(|&&(key, _)| key == selected.as_ref())
            {
                config.update(|config| write(config, key));
            }
        }))
}

fn design_picker_surface(field: Field, config: Signal<Config>) -> View {
    let label = match field {
        Field::BaseColor => "Base Color",
        Field::ChartColor => "Chart Color",
        Field::Heading => "Heading",
        Field::Font => "Font",
        Field::IconLibrary => "Icon Library",
        Field::MenuAccent => "Menu Accent",
        _ => field.label(),
    };
    view()
        .test_id("select-trigger")
        .w_full()
        .h(|| px(if create_is_compact() { 60.0 } else { 52.0 }))
        .px(px(10.0))
        .flex_row()
        .items_center()
        .gap_2()
        .rounded(px(12.0))
        .border(px(1.0))
        .border_color(AdaptiveColor::new(rgb(0x454545), rgb(0x2c2c2c)))
        .bg(AdaptiveColor::new(rgb(0x2c2c2c), rgb(0x161616)))
        .style_when(
            || !create_is_compact(),
            |style| {
                style
                    .bg(create_design_background())
                    .rounded(px(10.0))
                    .border(px(0.0))
                    .ring(px(1.0))
                    .ring_color(create_design_rule())
                    .font_family("Foundation Preview 11")
            },
        )
        .text_color(rgb(0xf5f5f5))
        .focus_visible(|style| {
            let style = style.border_color(rgb(0xa3a3a3)).ring(px(2.0));
            if create_is_compact() {
                style
            } else {
                style.ring_color(rgb(0xa3a3a3))
            }
        })
        .child(
            view()
                .flex_1()
                .min_w(px(0.0))
                .gap(|| px(if create_is_compact() { 2.0 } else { 0.0 }))
                .accessibility_elements_hidden(true)
                .child(
                    text(move || {
                        if matches!(field, Field::MenuColor) && !create_is_compact() {
                            "Menu"
                        } else {
                            label
                        }
                    })
                    .text_xs()
                    .text_color(|| {
                        rgb(if create_is_compact() {
                            0xa3a3a3
                        } else {
                            0xa1a1a1
                        })
                    }),
                )
                .child(
                    text(move || {
                        let preset = config.get().preset;
                        let (key, title) = preset.choice(field);
                        if matches!(field, Field::Heading) && key == "inherit" {
                            preset.choice(Field::Font).1
                        } else if matches!(field, Field::MenuColor) && !create_is_compact() {
                            match key {
                                "default" => "Default / Solid",
                                "inverted" => "Inverted / Solid",
                                "default-translucent" => "Default / Translucent",
                                "inverted-translucent" => "Inverted / Translucent",
                                _ => title,
                            }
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
                .h(move || {
                    px(
                        if matches!(field, Field::IconLibrary) || create_is_compact() {
                            20.0
                        } else {
                            16.0
                        },
                    )
                })
                .w(move || {
                    if matches!(field, Field::IconLibrary) {
                        px(40.0)
                    } else {
                        px(if create_is_compact() { 20.0 } else { 16.0 })
                    }
                })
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
                                return dot.bg(rgb(if create_is_compact() {
                                    0xa3a3a3
                                } else {
                                    0xa1a1a1
                                }));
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
                                .whitespace_nowrap()
                                .font_family(preset.preview_font(matches!(field, Field::Heading))),
                        ),
                        Field::IconLibrary => {
                            let library = preset.choice(field);
                            view()
                                .test_id("create-icon-library-swatch")
                                .flex_row()
                                .items_center()
                                .gap_1()
                                .children(
                                    [SETTINGS, TRASH]
                                        .map(|icon| icon.render(move || library).size(px(18.0))),
                                )
                        }
                        Field::Radius | Field::MenuColor | Field::MenuAccent => {
                            let path = match field {
                                Field::MenuColor => "M4 2h8M4 7h11M4 12h5",
                                Field::MenuAccent => "M2 7L8 1L14 7L8 13ZM1 7H14M5 1L8 4M14 10Q11 14 14 15Q17 14 14 10Z",
                                _ => match preset.choice(field).0 {
                                    "none" => "M4 1h11v11",
                                    "small" => "M4 1h8q3 0 3 3v8",
                                    "large" => "M4 1q11 0 11 11",
                                    _ => "M4 1h5q6 0 6 6v5",
                                },
                            };
                            view().child(
                                canvas(
                                    Painter::new()
                                        .stroke_style(rgb(0xf5f5f5))
                                        .line_width(1.5)
                                        .line_cap(LineCap::Round)
                                        .stroke_svg(path),
                                )
                                .size(px(16.0)),
                            )
                        }
                        Field::Style => view()
                            .w(px(14.0))
                            .h(px(12.0))
                            .rounded(px(4.0))
                            .border(px(1.0))
                            .border_color(rgb(0xf5f5f5)),
                    }
                })),
        )
}

fn preview(
    config: Config,
    icon_library: PreviewIconLibrary,
    saved: Signal<bool>,
    dashboard_state: create_dashboard::DashboardState,
    showcase_state: create_showcase::ShowcaseState,
) -> View {
    let mut preset_theme = config.preset.theme();
    let palette = Theme::from_json(&preset_theme.to_string()).expect("valid bundled theme");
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
    let direction = if config.direction == "rtl" {
        LayoutDirection::Rtl
    } else {
        LayoutDirection::Ltr
    };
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
    let bold = config.preset.choice(Field::MenuAccent).0 == "bold";
    let (accent, accent_foreground) = match (menu.starts_with("inverted"), bold) {
        (true, true) => (menu_fg, menu_bg),
        (true, false) => (menu_bg.mix(menu_fg, 0.88), menu_fg),
        (false, _) => (color(palette.accent), color(palette.accent_foreground)),
    };
    let menu_style = create_dashboard::DashboardMenu {
        background: if config.preset.translucent_menu() {
            menu_bg.opacity(0.84)
        } else {
            menu_bg
        },
        foreground: menu_fg,
        accent,
        accent_foreground,
    };
    if matches!(config.preview, "examples" | "components") {
        let vars = &mut preset_theme["cssVars"];
        // Native Shell chooses adaptive colors using the app's scheme.
        // Show this palette in either scheme inside the preview.
        let colors = vars[config.appearance].clone();
        vars["light"] = colors.clone();
        vars["dark"] = colors;
        provide_theme_override(
            Theme::from_json(&preset_theme.to_string()).expect("valid preview theme"),
            dark,
        );
    }
    if config.preview == "examples" {
        return create_dashboard::dashboard(
            create_dashboard::DashboardStyle {
                palette: &palette,
                specimen: &specimen,
                dark,
                scale,
                card_radius,
                button_radius,
                body: &body,
                body_name: config.preset.choice(Field::Font).1,
                heading: &heading_font,
                icon_library,
                direction,
                pointer: config.cursor == "pointer",
                menu: menu_style,
            },
            dashboard_state,
        );
    }
    if config.preview == "placeholder" {
        let backdrop = if dark {
            color(palette.muted).opacity(0.3)
        } else {
            color(palette.muted)
        };
        return view()
            .test_id("create-theme-preview")
            .w_full()
            .h_full()
            .when(!config.capture_canvas, |view| view.bg(backdrop))
            .child(
                view().w_full().bg(color(palette.background)).child(
                    text("Preview 03")
                        .text_base()
                        .line_height(px(24.0))
                        .font_family(body)
                        .text_color(rgb(if dark { 0xffffff } else { 0x000000 })),
                ),
            );
    }
    if config.preview == "components" {
        let (heading_key, heading_name) = config.preset.choice(Field::Heading);
        let body_name = config.preset.choice(Field::Font).1;
        return create_showcase::showcase(
            create_showcase::ShowcaseStyle {
                palette: &palette,
                specimen: &specimen,
                dark,
                scale,
                card_radius,
                button_radius,
                body: &body,
                heading: &heading_font,
                body_name,
                heading_name: if heading_key == "inherit" {
                    body_name
                } else {
                    heading_name
                },
                style_name: config.preset.choice(Field::Style).1,
                icon_library,
                direction,
                pointer: config.cursor == "pointer",
                menu: menu_style,
            },
            showcase_state,
        );
    }
    let content = if config.preview == "charts" {
        contribution_history(
            &palette,
            dark,
            &specimen,
            card_radius,
            button_radius,
            scale,
            (&body, &heading_font),
            icon_library,
            dashboard_state.contribution_open,
        )
    } else {
        view()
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
            .text_color(color(palette.card_foreground))
            .child(
                text("Workspace settings")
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
                        text(move || icon_library.get().1)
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
                                SETTINGS
                                    .render(icon_library)
                                    .size(px(24.0))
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
            .child(when(move || saved.get(), move || text("Settings saved.")))
    };
    view()
        .test_id("create-theme-preview")
        .w_full()
        .h_full()
        .min_h(px(0.0))
        .direction(direction)
        .rounded(px(14.0))
        .border(px(1.0))
        .border_color(color(palette.border))
        .bg(color(palette.background))
        .child(
            scroll()
                .w_full()
                .h_full()
                .scrollbar(false)
                .child(view().w_full().p_4().items_center().child(content)),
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
