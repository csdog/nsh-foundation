//! The component showcase used by Create's second preview.

use components::{
    badge::{Badge, BadgeVariant},
    button::{Button, ButtonSize, ButtonVariant, button as empty_button},
    button_group::ButtonGroup,
    dialog::{
        Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader,
        DialogTitle, DialogTrigger,
    },
    dropdown_menu::{dropdown_menu_label, dropdown_menu_separator},
    input::input,
    select::{Select, SelectContent, SelectItem, SelectTrigger, SelectValue},
    slider::Slider,
    switch::Switch,
    textarea::textarea,
};
use nsh_base::{Theme, checkbox, menu, menu_item, radio, radio_group};
use nsh_core::{
    Checked, Hsla, LiveRegion, PointerEvents, SvgPaint,
    canvas::{LineCap, LineJoin},
    element::{LayoutDirection, StyleRefinement},
    prelude::*,
};

#[path = "create_showcase_cards.rs"]
mod cards;

use super::create_preset::{Field, Preset};
use super::create_preview::{PreviewStyle, settings_icon};
use super::{PreviewCanvas, create_dashboard::DashboardMenu};

pub(super) struct ShowcaseStyle<'a> {
    pub palette: &'a Theme,
    pub specimen: &'a PreviewStyle,
    pub dark: bool,
    pub scale: f32,
    pub card_radius: Points,
    pub button_radius: Points,
    pub body: &'a str,
    pub heading: &'a str,
    pub body_name: &'a str,
    pub heading_name: &'a str,
    pub style_name: &'a str,
    pub icon_library: &'a str,
    pub direction: LayoutDirection,
    pub pointer: bool,
    pub menu: DashboardMenu,
}

#[derive(Clone, Copy)]
pub(super) struct ShowcaseState {
    slider: Signal<[f64; 1]>,
    name: Signal<String>,
    message: Signal<String>,
    enabled: Signal<bool>,
    updates: Signal<bool>,
    confirmations: Signal<bool>,
    fruit: Signal<&'static str>,
    live_preview: Signal<bool>,
    feedback_name: Signal<String>,
    feedback_email: Signal<String>,
    feedback_message: Signal<String>,
    feedback_category: Signal<Option<SharedString>>,
    feedback_status: Signal<&'static str>,
    environment: Signal<String>,
    environment_status: Signal<&'static str>,
    control_status: Signal<&'static str>,
    drafts: cards::Drafts,
}

impl ShowcaseState {
    pub(super) fn new() -> Self {
        Self {
            slider: signal([500.0]),
            name: signal(String::new()),
            message: signal(String::new()),
            enabled: signal(false),
            updates: signal(true),
            confirmations: signal(false),
            fruit: signal("Apple"),
            live_preview: signal(true),
            feedback_name: signal(String::new()),
            feedback_email: signal(String::new()),
            feedback_message: signal(String::new()),
            feedback_category: signal(Some("general".into())),
            feedback_status: signal(""),
            environment: signal("https://api.example.com".to_owned()),
            environment_status: signal(""),
            control_status: signal(""),
            drafts: cards::Drafts::new(),
        }
    }

    pub(super) fn reset(self) {
        self.slider.set([500.0]);
        self.name.set(String::new());
        self.message.set(String::new());
        self.enabled.set(false);
        self.updates.set(true);
        self.confirmations.set(false);
        self.fruit.set("Apple");
        self.live_preview.set(true);
        self.feedback_name.set(String::new());
        self.feedback_email.set(String::new());
        self.feedback_message.set(String::new());
        self.feedback_category.set(Some("general".into()));
        self.feedback_status.set("");
        self.environment.set("https://api.example.com".to_owned());
        self.environment_status.set("");
        self.control_status.set("");
        self.drafts.reset();
    }
}

impl ShowcaseStyle<'_> {
    fn color(&self, token: AdaptiveColor) -> Hsla {
        if self.dark { token.dark } else { token.light }
    }

    fn is_nova_at_default_zoom(&self) -> bool {
        self.style_name == "Nova" && self.scale == 1.0
    }

    fn card(&self, id: &'static str) -> View {
        self.card_surface(id, self.specimen.padding)
    }

    fn card_surface(&self, id: &'static str, padding: f32) -> View {
        let border = self.color(self.palette.border);
        let background = self.color(self.palette.card);
        let foreground = self.color(self.palette.card_foreground);
        let radius = self.card_radius;
        let nova_outline = self
            .specimen
            .uses_card_ring
            .then(|| self.color(self.palette.foreground).opacity(0.1));
        view().test_id(id).style_with(move |style| {
            let style = match nova_outline {
                Some(outline) => style.ring(px(1.0)).ring_color(outline),
                None => style.border(px(1.0)).border_color(border),
            };
            style
                .w_full()
                .flex_shrink_0()
                .p(px(padding))
                .rounded(radius)
                .bg(background)
                .text_color(foreground)
        })
    }

    fn input_style(&self) -> impl Fn(StyleRefinement) -> StyleRefinement + 'static {
        let border = self.color(self.palette.input);
        let fill = if self.dark {
            border.opacity(0.30)
        } else {
            AdaptiveColor::TRANSPARENT.light
        };
        let radius = px(self.button_radius.0.min(10.0));
        move |style| style.bg(fill).border_color(border).rounded(radius)
    }

    fn heading(&self, title: impl Into<SharedString>, size: f32) -> Text {
        let title: SharedString = title.into();
        text(title)
            .font_family(self.heading.to_owned())
            .font_weight(FontWeight::MEDIUM)
            .text_size(px(size * self.scale))
    }

    fn muted(&self, copy: &'static str) -> Text {
        text(copy)
            .font_family(self.body.to_owned())
            .text_size(px(self.specimen.body_size * self.scale))
            .text_color(self.color(self.palette.muted_foreground))
    }

    fn button(&self, label: &'static str, variant: ButtonVariant) -> Button {
        let (background, foreground) = match variant {
            ButtonVariant::Default => (
                self.color(self.palette.primary),
                self.color(self.palette.primary_foreground),
            ),
            ButtonVariant::Secondary => (
                self.color(self.palette.secondary),
                self.color(self.palette.secondary_foreground),
            ),
            _ => (
                hsla(0.0, 0.0, 0.0, 0.0),
                self.color(self.palette.card_foreground),
            ),
        };
        let border = if variant == ButtonVariant::Outline {
            self.color(self.palette.border)
        } else {
            AdaptiveColor::TRANSPARENT.light
        };
        let radius = self.button_radius;
        let height = self.specimen.button_height;
        let size = self.specimen.button_size * self.scale;
        let button = Button::new(label)
            .variant(variant)
            .style_with(move |style| {
                style
                    .bg(background)
                    .text_color(foreground)
                    .border_color(border)
                    .rounded(radius)
                    .h(px(height))
                    .text_size(px(size))
            });
        let button = if matches!(variant, ButtonVariant::Default | ButtonVariant::Secondary) {
            inset_button_fill(button, background, radius)
        } else {
            button
        };
        if self.pointer {
            button.pointer_cursor()
        } else {
            button
        }
    }
}

fn inset_button_fill(
    button: Button,
    fill: impl IntoReactive<AdaptiveColor>,
    radius: Points,
) -> Button {
    // Absolute children are positioned inside the button's transparent 1px border.
    button
        .style_with(|button| button.bg(AdaptiveColor::TRANSPARENT))
        .child(
            view()
                .absolute()
                .inset_0()
                .rounded(px((radius.0 - 1.0).max(0.0)))
                .bg(fill)
                .z_index(-1)
                .pointer_events(PointerEvents::None)
                .accessibility_elements_hidden(true),
        )
}

pub(super) fn showcase(style: ShowcaseStyle<'_>, state: ShowcaseState) -> View {
    let canvas = PreviewCanvas::new(style.specimen, style.direction);
    let compact = canvas.compact;
    let track = canvas.track;
    let gap = canvas.gap;
    let column = |content: View| content.w(track).gap(gap).p(px(1.0)).flex_shrink_0();
    let nova = style.is_nova_at_default_zoom();
    let layout_adjustment = if nova { 1.0 } else { 0.0 };
    // The reference's fractional card heights round at the next card's edge.
    let stack_margin = px(-layout_adjustment);
    let ui_height = if compact { 455.0 } else { 415.0 };
    let overview_height = if compact { 229.0 } else { 292.0 };
    let typography_height = if compact { 339.0 } else { 316.0 };
    let controls = ui_elements(&style, state, compact).min_h(px(ui_height - layout_adjustment));
    let (first_controls, second_controls) = if compact {
        (Some(controls), None)
    } else {
        (None, Some(controls))
    };
    let border = style.color(style.palette.border);
    let backdrop = style.color(if style.dark {
        style.palette.background
    } else {
        style.palette.muted
    });
    let row = view()
        .font_family(style.body.to_owned())
        .child(column(
            view()
                .child(
                    style_overview(&style, compact).min_h(px(overview_height - layout_adjustment)),
                )
                .child(typography(&style, state).min_h(px(typography_height - layout_adjustment)))
                .child(first_controls)
                .child(cards::codespaces(&style, compact).mt(stack_margin))
                .child(cards::invoice(&style).mt(stack_margin)),
        ))
        .child(column(
            view()
                .child(icon_grid(&style).min_h(px(112.0)))
                .child(second_controls)
                .child(cards::observability(&style, compact))
                .child(cards::shipping(&style, state.drafts).mt(stack_margin)),
        ))
        .child(column(
            view()
                .child(environment_variables(&style, state).min_h(px(271.0)))
                .child(cards::traffic(&style, compact))
                .child(cards::invite(&style, state.drafts))
                .child(cards::agent(&style, compact)),
        ))
        .child(column(
            view()
                .child(cards::skeleton(&style))
                .child(cards::browser_share(&style))
                .child(cards::empty_team(&style))
                .child(cards::report_bug(&style, state.drafts))
                .child(cards::contributors(&style, compact)),
        ))
        .child(column(
            view()
                .child(cards::feedback(&style, state.drafts))
                .child(cards::appointment(&style))
                .child(cards::sleep_report(&style))
                .child(cards::profile(&style, state.drafts)),
        ))
        .child(column(
            view()
                .child(cards::fitness(&style))
                .child(cards::file_upload(&style, state.drafts))
                .child(cards::analytics(&style, compact).mt(stack_margin))
                .child(cards::usage(&style).when(compact, |card| card.mt(stack_margin)))
                .child(cards::shortcuts(&style).when(!compact, |card| card.mt(stack_margin))),
        ))
        .child(column(
            view()
                .child(cards::anomaly(&style))
                .child(cards::waveform(&style))
                .child(cards::visitors(&style))
                .child(cards::contributions(&style, compact))
                .child(cards::not_found(&style)),
        ));
    canvas.render("create-showcase-preview", backdrop, border, style.dark, row)
}

fn style_overview(style: &ShowcaseStyle<'_>, compact: bool) -> View {
    let swatches = [
        ("--background", style.palette.background),
        ("--foreground", style.palette.foreground),
        ("--primary", style.palette.primary),
        ("--secondary", style.palette.secondary),
        ("--muted", style.palette.muted),
        ("--accent", style.palette.accent),
        ("--border", style.palette.border),
        ("--chart-1", style.palette.chart_1),
        ("--chart-2", style.palette.chart_2),
        ("--chart-3", style.palette.chart_3),
        ("--chart-4", style.palette.chart_4),
        ("--chart-5", style.palette.chart_5),
    ];
    let border = style.color(style.palette.border);
    let sera = style.style_name == "Sera";
    let corner = if sera { px(0.0) } else { style.button_radius };
    let small_heading = sera || style.specimen.narrow_canvas;
    let heading_size = if small_heading { 18.0 } else { 24.0 };
    let overview_line = if sera {
        22.75
    } else if small_heading {
        20.0
    } else {
        24.0
    };
    let description = "Designers love packing quirky glyphs into test phrases. This is a preview of the typography styles.";
    let title = format!("{} - {}", style.style_name, style.heading_name);
    let padding = style.specimen.padding;
    let mut mono = Preset::default();
    mono.set(Field::Font, "geist-mono");
    let legend_font = mono.preview_font(false);
    let swatch_width = signal(0.0);
    let legend_max = if style.specimen.narrow_canvas {
        40.0
    } else {
        56.0
    };
    let rtl = style.direction == LayoutDirection::Rtl;
    style
        .card("create-style-overview")
        .when(style.is_nova_at_default_zoom(), |card| {
            card.style_with(move |surface| {
                surface.pb(px(padding - if compact { 1.0 } else { 3.0 }))
            })
        })
        .gap(px(if style.specimen.narrow_canvas {
            16.0
        } else {
            24.0
        }))
        .child(
            view()
                .gap_1()
                .child(
                    style
                        .heading(
                            if sera { title.to_uppercase() } else { title },
                            heading_size,
                        )
                        .line_height(px((if small_heading { 28.0 } else { 32.0 }) * style.scale))
                        .when(sera, |heading| {
                            heading
                                .letter_spacing(px(0.45))
                                .font_weight(FontWeight::SEMIBOLD)
                        }),
                )
                .child(
                    style
                        .muted(description)
                        .text_size(px((if small_heading { 14.0 } else { 16.0 }) * style.scale))
                        .line_height(px(overview_line * style.scale))
                        .number_of_lines(2),
                ),
        )
        .child(
            view()
                .gap_3()
                .on_layout(move |bounds: &Bounds<Points>| {
                    swatch_width.set(((bounds.size.width.0 - 60.0) / 6.0).max(0.0));
                })
                .children(swatches.chunks(6).map(|row| {
                    view()
                        .flex_row()
                        .gap_3()
                        .children(row.iter().copied().map(|(name, token)| {
                            let fill = style.color(token);
                            let outlines = if style.dark {
                                fill.l < border.l
                            } else {
                                fill.l > border.l
                            };
                            let legend_font = legend_font.clone();
                            // Geist Mono's fixed advance is 0.6em at the legend's font size.
                            let legend_width = (name.len() as f32 * 5.76).min(legend_max);
                            let overflow_offset = move || {
                                let half = (legend_width - swatch_width.get()).max(0.0) / 2.0;
                                px(if !compact && rtl {
                                    -half
                                } else if !compact {
                                    half
                                } else {
                                    0.0
                                })
                            };
                            view()
                                .min_w(px(0.0))
                                .flex_1()
                                .items_center()
                                .gap_2()
                                .child(
                                    view()
                                        .w_full()
                                        .aspect_ratio(1.0)
                                        .rounded(corner)
                                        .translate_x(overflow_offset)
                                        .bg(fill)
                                        .when(outlines, |swatch| {
                                            swatch.border(px(1.0)).border_color(border)
                                        })
                                        .accessibility_description(name),
                                )
                                .child((!compact).then(|| {
                                    text(name)
                                        .font_family(legend_font)
                                        .text_size(px(9.6))
                                        .line_height(px(13.7143))
                                        .w(px(legend_width))
                                        .min_w(px(0.0))
                                        .translate_x(overflow_offset)
                                        .truncate()
                                }))
                        }))
                })),
        )
}

fn typography(style: &ShowcaseStyle<'_>, state: ShowcaseState) -> View {
    let menu = style.menu;
    let dialog = Dialog::new(signal(false));
    let heading = if style.heading_name == style.body_name {
        "Inherit"
    } else {
        style.heading_name
    };
    let sera = style.style_name == "Sera";
    let scale = style.scale;
    let nova_default = style.is_nova_at_default_zoom();
    let outline_border = style.color(style.palette.input);
    let outline_fill = if style.dark {
        outline_border.opacity(0.3)
    } else {
        style.color(style.palette.background)
    };
    let field_label = move |label| {
        text(label)
            .text_size(px(14.0 * scale))
            .line_height(px(14.0 * scale))
            .font_weight(FontWeight::MEDIUM)
    };
    style.card_surface("create-typography-specimen", 0.0)
        .child(view().flex_1().p(px(style.specimen.padding)).gap_2()
            .child(text(format!("{} - {}", heading, style.body_name).to_uppercase())
                .font_family(style.body.to_owned()).font_weight(FontWeight::MEDIUM)
                .text_xs().line_height(px(16.0)).text_color(style.color(style.palette.muted_foreground)))
            .child(style.heading(if sera {
                "DESIGNING WITH RHYTHM AND HIERARCHY."
            } else {
                "Designing with rhythm and hierarchy."
            }, if sera { 18.0 } else { 24.0 })
                .line_height(px((if sera { 28.0 } else { 32.0 }) * scale))
                .when(sera, |title| title.font_weight(FontWeight::SEMIBOLD).letter_spacing(px(0.9))))
            .child(style.muted("A strong body style keeps long-form content readable and balances the visual weight of headings.")
                .line_height(px(22.75 * style.scale)))
            .child(style.muted("Thoughtful spacing and cadence help paragraphs scan quickly without feeling dense.")
                .line_height(px(22.75 * style.scale)))
            .child(when(move || !state.feedback_status.get().is_empty(), move || {
                text(move || state.feedback_status.get()).text_sm().accessibility_live_region(|| LiveRegion::Polite)
            })))
        .child(cards::footer(style)
            .when(nova_default, |footer| footer.mt(px(-1.0)).pb(px(17.0)))
            .child(DialogTrigger::render(
                dialog, style.button("Share Feedback", ButtonVariant::Outline)
                    .style_with(move |button| button.bg(outline_fill).border_color(outline_border)
                        .pb(px(if nova_default { 2.0 } else { 0.0 })))
                    .surface().w_full())))
        .child(DialogContent::new(dialog, DialogHeader::new(DialogTitle::new("Share Feedback"))
            .description(DialogDescription::new("Let us know how we can improve your experience.")))
            .scrollable(move || {
                view().gap_3()
                    .child(view().flex_row().gap_3()
                        .child(view().flex_1().min_w(px(0.0)).gap_2()
                            .child(field_label("Name"))
                            .child(input().label("Name").placeholder("Your name").value(state.feedback_name)
                                .on_change(move |value: &str| state.feedback_name.set(value.to_owned()))))
                        .child(view().flex_1().min_w(px(0.0)).gap_2()
                            .child(field_label("Email"))
                            .child(input().label("Email").keyboard_type(KeyboardType::Email)
                                .placeholder("you@example.com").value(state.feedback_email)
                                .on_change(move |value: &str| state.feedback_email.set(value.to_owned())))))
                    .child(view().gap_2().child(field_label("Category")).child(
                        Select::new("Category", SelectTrigger::new(SelectValue::new("Category")),
                            SelectContent::new().classes(menu.popup_class(), menu.select_row_class())
                                .item(SelectItem::new("general","General"))
                                .item(SelectItem::new("bug","Bug Report"))
                                .item(SelectItem::new("feature","Feature Request"))
                                .item(SelectItem::new("improvement","Improvement")))
                            .value(state.feedback_category),
                    ))
                    .child(view().gap_2().child(field_label("Message")).child(
                        textarea().label("Message").min_h(px(96.0)).placeholder("Tell us what's on your mind...").value(state.feedback_message)
                            .on_change(move |value: &str| state.feedback_message.set(value.to_owned())),
                    ))
            })
            .footer(move || {
                DialogFooter::new()
                    .child(DialogClose::new(dialog, "Cancel"))
                    .child(Button::new("Submit")
                        .disabled(move || state.feedback_message.with(|message| message.trim().is_empty()))
                        .on_press(move || {
                            state.feedback_status.set("Feedback preview saved.");
                            dialog.close();
                        }))
            }))
}

fn icon_grid(style: &ShowcaseStyle<'_>) -> View {
    let icons = [
        (
            "Copy",
            "M9 8h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2V10a2 2 0 0 1 2-2Z M3 16V4a2 2 0 0 1 2-2h12",
        ),
        (
            "Alert",
            "M12 8v4m0 4h.01 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0Z",
        ),
        ("Trash", "M4 6h16M9 6V3h6v3m3 0-1 14H7L6 6m4 4v6m4-6v6"),
        ("Share", "M12 16V3m-4 4 4-4 4 4M6 11H4v10h16V11h-2"),
        ("Bag", "M5 7h14l2 14H3L5 7Zm4 2V5a3 3 0 0 1 6 0v4"),
        ("More", "M5 12h.01 M12 12h.01 M19 12h.01"),
        ("Loading", "M21 12a9 9 0 1 1-9-9"),
        ("Add", "M12 5v14M5 12h14"),
        ("Remove", "M5 12h14"),
        ("Previous", "M20 12H4m6-6-6 6 6 6"),
        ("Next", "M4 12h16m-6-6 6 6-6 6"),
        ("Check", "m5 12 5 5 9-10"),
        ("Expand", "m6 9 6 6 6-6"),
        ("Forward", "m9 6 6 6-6 6"),
        ("Search", "m20 20-4-4 M18 11a7 7 0 1 1-14 0 7 7 0 0 1 14 0Z"),
    ];
    let border = style.color(style.palette.border);
    let radius = px(style.button_radius.0.min(6.0));
    let library = style.icon_library;
    let weight = if library == "hugeicons" { 1.5 } else { 2.0 };
    let cell = |label, glyph| {
        view().flex_1().min_w(px(0.0)).items_center().child(
            view()
                .size(px(32.0))
                .flex_shrink_0()
                .items_center()
                .justify_center()
                .rounded(radius)
                .ring(px(1.0))
                .ring_color(border)
                .role(AccessibilityRole::Image)
                .label(label)
                .child(glyph),
        )
    };
    let symbol = |path| {
        canvas(
            Painter::new()
                .scale(16.0 / 24.0, 16.0 / 24.0)
                .stroke_style_from_view(SvgPaint::CurrentColor)
                .line_width(weight)
                .line_cap(LineCap::Round)
                .line_join(LineJoin::Round)
                .stroke_svg(path),
        )
        .size(px(16.0))
    };
    style
        .card("create-icon-grid")
        .gap_4()
        .child(
            view().flex_row().gap_4().children(
                icons[..8]
                    .iter()
                    .copied()
                    .map(|(label, path)| cell(label, symbol(path))),
            ),
        )
        .child(
            view()
                .flex_row()
                .gap_4()
                .children(
                    icons[8..]
                        .iter()
                        .copied()
                        .map(|(label, path)| cell(label, symbol(path))),
                )
                .child(cell("Settings", settings_icon(library).size(px(16.0)))),
        )
}

fn ui_elements(style: &ShowcaseStyle<'_>, state: ShowcaseState, compact: bool) -> View {
    let dialog = Dialog::new(signal(false));
    let border = style.color(style.palette.border);
    let radius = style.button_radius;
    let ring = style.color(style.palette.ring);
    let primary = style.color(style.palette.primary);
    let on_primary = style.color(style.palette.primary_foreground);
    let muted_color = style.color(style.palette.muted);
    let background = style.color(style.palette.background);
    let (outline_fill, outline_border) = if style.dark {
        let input = style.color(style.palette.input);
        (input.opacity(0.3), input)
    } else {
        (background, border)
    };
    let secondary_ink = style.color(style.palette.secondary_foreground);
    let destructive = style.color(style.palette.destructive);
    let direction = style.direction;
    let clear = AdaptiveColor::TRANSPARENT.light;
    let scale = style.scale;
    let nova_default = style.is_nova_at_default_zoom();
    let controls_gap = px(match (compact, nova_default) {
        (true, true) => 6.0,
        (true, false) => 4.0,
        (false, _) => 12.0,
    });
    let icon = |path: &'static str, color| {
        canvas(
            Painter::new()
                .scale(16.0 / 24.0, 16.0 / 24.0)
                .stroke_style(color)
                .line_width(2.0)
                .line_cap(LineCap::Round)
                .line_join(LineJoin::Round)
                .stroke_svg(path),
        )
        .size(px(16.0))
        .accessibility_elements_hidden(true)
    };
    let button = |label, variant| {
        style.button(label, variant).style_with(move |button| {
            let button = button.px(px(10.0));
            if variant == ButtonVariant::Outline {
                button.bg(outline_fill).border_color(outline_border)
            } else {
                button
            }
        })
    };
    let radios = radio_group()
        .accessibility_label("Pick a fruit")
        .flex_row()
        .gap(controls_gap)
        .children(["Apple", "Banana"].map(|option| {
            let selected = move || state.fruit.get() == option;
            radio()
                .accessibility_label(option)
                .checked(selected)
                .on_change(move |_: &bool| state.fruit.set(option))
                .items_center()
                .justify_center()
                .size(px(16.0))
                .rounded_full()
                .border(px(1.0))
                .border_color(move || if selected() { primary } else { border })
                .bg(move || if selected() { primary } else { clear })
                .focus_visible(move |s| s.ring(px(2.0)).ring_color(ring))
                .child(when(selected, move || {
                    view().size(px(8.0)).rounded_full().bg(on_primary)
                }))
        }));
    let switches = view().flex_row().gap(controls_gap).children(
        [
            ("Updates", state.updates),
            ("Confirmations", state.confirmations),
        ]
        .map(|(label, selected)| {
            checkbox()
                .test_id("checkbox-mark")
                .accessibility_label(label)
                .checked(move || selected.get())
                .on_change(move |value: &bool| selected.set(*value))
                .size(px(16.0))
                .rounded(px(4.0))
                .items_center()
                .justify_center()
                .border(px(1.0))
                .border_color(move || if selected.get() { primary } else { border })
                .bg(move || if selected.get() { primary } else { clear })
                .focus_visible(move |s| s.ring(px(2.0)).ring_color(ring))
                .indicator(when(
                    move || selected.get(),
                    move || {
                        canvas(
                            Painter::new()
                                .stroke_style(on_primary)
                                .line_width(1.4)
                                .line_cap(LineCap::Round)
                                .line_join(LineJoin::Round)
                                .stroke_svg("m1.8 5.2 2.3 2.2 4.2-4.5"),
                        )
                        .size(px(10.0))
                        .accessibility_elements_hidden(true)
                    },
                ))
        }),
    );
    let menu_style = style.menu;
    let trigger = Button::new("")
        .variant(ButtonVariant::Outline)
        .size(ButtonSize::Icon)
        .accessibility_label("Conversation actions")
        .style_with(move |button| {
            button
                .bg(outline_fill)
                .border_color(outline_border)
                .rounded(radius)
        })
        .icon_start(icon("m6 15 6-6 6 6", secondary_ink))
        .surface();
    let menu_action = move |label, danger| {
        menu_item()
            .accessibility_label(label)
            .px_2()
            .py_1()
            .rounded(px(6.0))
            .hover(move |s| {
                s.bg(menu_style.accent)
                    .text_color(menu_style.accent_foreground)
            })
            .focus(move |s| {
                s.bg(menu_style.accent)
                    .text_color(menu_style.accent_foreground)
            })
            .on_select(move || state.control_status.set(label))
            .child(
                text(label)
                    .text_sm()
                    .when(danger, |text| text.text_color(destructive)),
            )
    };
    let button_group = ButtonGroup::new("Conversation quick actions")
        .child(
            button(
                if style.style_name == "Sera" {
                    "Group"
                } else {
                    "Button Group"
                },
                ButtonVariant::Outline,
            )
            .on_press(move || state.control_status.set("Button Group")),
        )
        .control(move |join| {
            menu()
                .direction(direction)
                .align(Align::End)
                .placement(Placement::Top)
                .offset(px(4.0))
                .popup_class(menu_style.popup_class())
                .trigger(join.apply(trigger))
                .child(dropdown_menu_label("Quick Actions", direction))
                .children(
                    ["Mute Conversation", "Mark as Read", "Block User"]
                        .map(|label| menu_action(label, false)),
                )
                .child(dropdown_menu_separator())
                .child(dropdown_menu_label("Conversation", direction))
                .children(
                    [
                        "Share Conversation",
                        "Copy Conversation",
                        "Report Conversation",
                    ]
                    .map(|label| menu_action(label, false)),
                )
                .child(dropdown_menu_separator())
                .child(menu_action("Delete Conversation", true))
        });
    let search = icon(
        "m21 21-4.35-4.35 M19 11a8 8 0 1 1-16 0 8 8 0 0 1 16 0Z",
        style.color(style.palette.muted_foreground),
    )
    .absolute()
    .when(direction == LayoutDirection::Rtl, |icon| {
        icon.left(px(10.0))
    })
    .when(direction != LayoutDirection::Rtl, |icon| {
        icon.right(px(10.0))
    })
    .top(px(8.0))
    .pointer_events(PointerEvents::None);
    let slider = Slider::new([500.0])
        .range(0.0, 1000.0)
        .step(10.0)
        .value(state.slider)
        .labels(["Slider"])
        .track_style_with(move |track| track.bg(muted_color))
        .thumb_style_with(move |thumb| thumb.scale(0.75).shadow_none().ring_color(ring))
        .surface()
        .absolute()
        .top(px(-12.0));
    let input_type = px(if compact { 16.0 } else { 14.0 } * scale);
    let actions = view()
        .flex_row()
        .items_center()
        .gap_4()
        .when(nova_default, |row| row.translate_y(px(-1.0)))
        .child(DialogTrigger::render(
            dialog,
            button(
                if compact || style.style_name == "Sera" {
                    "Dialog"
                } else {
                    "Alert Dialog"
                },
                ButtonVariant::Outline,
            )
            .accessibility_label("Alert Dialog")
            .surface(),
        ))
        .child(button_group)
        .child(view().flex_1())
        .child(
            Switch::new("Live preview")
                .checked(move || state.live_preview.get())
                .on_change(move |value| state.live_preview.set(value)),
        );
    let padding = style.specimen.padding;
    style.card("create-ui-elements")
        .when(nova_default, |card| {
            card.style_with(move |surface| surface.pt(px(padding - 1.0)))
        })
        .overflow_hidden()
        .gap(px(style.specimen.gap + 8.0))
        .child(
            view().gap(px(style.specimen.gap))
                .child(view().flex_row().flex_wrap().gap_2()
                    .when(nova_default && compact, |row| row.translate_y(px(-1.0)))
                    .children([
                    ("Button", ButtonVariant::Default),
                    ("Secondary", ButtonVariant::Secondary),
                    ("Outline", ButtonVariant::Outline),
                    ("Ghost", ButtonVariant::Ghost),
                ].into_iter().map(|(label, variant)| {
                    let button = button(label, variant).on_press(move || state.control_status.set(label));
                    view().when(compact && variant == ButtonVariant::Ghost, |item| item.w_full().items_start())
                        .child(button)
                })))
                .child(
                    view().flex_row().items_center().justify_between().gap(px(10.0))
                        .when(nova_default && !compact, |item| item.translate_y(px(1.0)))
                        .px(px(12.0)).pt(px(10.0)).pb(px(10.25))
                        .rounded(radius).border(px(1.0)).border_color(border)
                        .child(view().flex_1().min_w(px(0.0)).gap_1()
                            .child(text("Two-factor authentication").text_size(px(14.0 * scale))
                                .line_height(px(19.25 * scale)).font_weight(FontWeight::MEDIUM))
                            .child(style.muted("Verify via email or phone number.").line_height(px(21.0 * scale))))
                        .child((!compact).then(|| {
                            let label = move || if state.enabled.get() { "Enabled" } else { "Enable" };
                            let radius = px((radius.0 - 2.0).max(0.0));
                            inset_button_fill(
                                empty_button()
                                    .accessibility_label(label)
                                    .variant(ButtonVariant::Secondary).size(ButtonSize::Small)
                                    .style_with(move |s| s.rounded(radius).px(px(10.0)).text_color(secondary_ink)),
                                muted_color,
                                radius,
                            )
                            .child(text(label).font_weight(FontWeight::MEDIUM).text_size(px(12.0 * scale)).line_height(px(16.0 * scale)))
                            .on_press(move || state.enabled.update(|value| *value = !*value))
                            .accessibility_state(move || AccessibilityState { pressed: Some(if state.enabled.get() { Checked::True } else { Checked::False }), ..Default::default() })
                        })),
                )
        )
        .child(view().relative().h(px(4.0)).child(slider))
        .child(
            view().gap(px(style.specimen.gap + 4.0))
                .child(view().relative().w_full()
                    .child(input().label("Name").placeholder("Name").value(state.name)
                        .w_full().h(px(style.specimen.button_height))
                        .when(direction == LayoutDirection::Rtl, |field| field.pl(px(28.0)).pr(px(10.0)))
                        .when(direction != LayoutDirection::Rtl, |field| field.pl(px(10.0)).pr(px(28.0)))
                        .text_size(input_type).style_with(style.input_style())
                        .on_change(move |value: &str| state.name.set(value.to_owned())))
                    .child(search))
                .child(textarea().label("Message").placeholder("Message").value(state.message)
                    .min_h(px(64.0)).px(px(10.0)).py_2().text_size(input_type).style_with(style.input_style())
                    .on_change(move |value: &str| state.message.set(value.to_owned()))),
        )
        .child(view().flex_row().items_center().gap(px(if compact { 4.0 } else { 8.0 }))
            .when(nova_default, |row| row.translate_y(px(-1.0)))
            .child(view().flex_row().gap(px(if compact && !nova_default { 4.0 } else { 8.0 }))
                .child(Badge::new("Badge").colors(AdaptiveColor::new(primary, primary), AdaptiveColor::new(on_primary, on_primary)))
                .child(Badge::new("Secondary").variant(BadgeVariant::Secondary))
                .child(Badge::new("Outline").variant(BadgeVariant::Outline)))
            .child(view().flex_1().min_w(px(0.0)))
            .child(radios)
            .child(switches))
        .child(actions)
        .child(when(move || !state.control_status.get().is_empty(), move || {
            text(move || format!("{} selected", state.control_status.get()))
                .text_sm().accessibility_live_region(|| LiveRegion::Polite)
        }))
        .child(DialogContent::new(dialog, DialogHeader::new(DialogTitle::new("Allow accessory to connect?"))
            .description(DialogDescription::new("Do you want to allow the USB accessory to connect to this device and your data?")))
            .footer(move || DialogFooter::new().child(DialogClose::new(dialog,"Don't allow"))
                .child(Button::new("Allow").on_press(move || {
                    state.control_status.set("Allow");
                    dialog.close();
                }))))
}

fn environment_variables(style: &ShowcaseStyle<'_>, state: ShowcaseState) -> View {
    let dialog = Dialog::new(signal(false));
    let border = style.color(style.palette.border);
    let muted = style.color(style.palette.muted_foreground);
    let radius = px(style.button_radius.0.min(8.0));
    let padding = px(style.specimen.padding);
    let gap = px(style.specimen.gap);
    let line = px(20.0 * style.scale);
    let mono_size = px(12.0 * style.scale);
    let mono_line = px(16.0 * style.scale);
    let footer_fill = style.color(style.palette.muted).opacity(0.5);
    let nova_default = style.is_nova_at_default_zoom();
    let edit = style.button("Edit", ButtonVariant::Outline);
    let deploy = style.button("Deploy", ButtonVariant::Default);
    let (edit, deploy) = if nova_default {
        let card = style.color(style.palette.card);
        let footer_edge = card.blend(footer_fill);
        let edit_fill = if style.dark {
            footer_edge.blend(style.color(style.palette.input).opacity(0.3))
        } else {
            card
        };
        let edit_border = style.color(style.palette.input);
        (
            edit.style_with(move |button| {
                button.px(px(10.0)).bg(edit_fill).border_color(edit_border)
            }),
            deploy.style_with(move |button| button.px(px(10.0))),
        )
    } else {
        (edit, deploy)
    };
    style
        .card_surface("create-environment-variables", 0.0)
        .overflow_hidden()
        .child(
            view()
                .flex_1()
                .p(padding)
                .gap(gap)
                .child(
                    view()
                        .gap_1()
                        .child(
                            style
                                .heading("Environment Variables", 16.0)
                                .line_height(px(22.0 * style.scale)),
                        )
                        .child(style.muted("Production · 8 variables").line_height(line)),
                )
                .child(
                    view().gap_2().children(
                        ["DATABASE_URL", "NEXT_PUBLIC_API", "STRIPE_SECRET"]
                            .into_iter()
                            .map(|name| {
                                let public = name == "NEXT_PUBLIC_API";
                                view()
                                    .flex_row()
                                    .items_center()
                                    .justify_between()
                                    .gap_2()
                                    .px(px(10.0))
                                    .py_2()
                                    .rounded(radius)
                                    .ring(px(1.0))
                                    .ring_color(border)
                                    .child(
                                        text(name)
                                            .font_family("monospace")
                                            .font_weight(FontWeight::MEDIUM)
                                            .text_size(mono_size)
                                            .line_height(mono_line)
                                            .whitespace_nowrap(),
                                    )
                                    .child(
                                        text(move || {
                                            if public {
                                                state.environment.get()
                                            } else {
                                                "••••••••".to_owned()
                                            }
                                        })
                                        .min_w(px(0.0))
                                        .truncate()
                                        .font_family("monospace")
                                        .text_size(mono_size)
                                        .when(nova_default && !public, |mask| {
                                            mask.text_size(px(10.0)).letter_spacing(px(1.2))
                                        })
                                        .line_height(mono_line)
                                        .text_color(muted),
                                    )
                            }),
                    ),
                )
                .child(when(
                    move || !state.environment_status.get().is_empty(),
                    move || {
                        text(move || state.environment_status.get())
                            .text_sm()
                            .accessibility_live_region(|| LiveRegion::Polite)
                    },
                )),
        )
        .child(
            cards::footer(style)
                .style_with(move |footer| footer.bg(footer_fill))
                .child(DialogTrigger::render(dialog, edit.surface()))
                .child(
                    deploy.on_press(move || {
                        state.environment_status.set("Deployment preview ready.")
                    }),
                ),
        )
        .child(
            DialogContent::new(
                dialog,
                DialogHeader::new(DialogTitle::new("Edit environment variables")),
            )
            .body(move || {
                view().child(
                    input()
                        .label("NEXT_PUBLIC_API")
                        .value(state.environment)
                        .on_change(move |value: &str| state.environment.set(value.to_owned())),
                )
            })
            .footer(move || DialogFooter::new().child(DialogClose::new(dialog, "Done"))),
        )
}
