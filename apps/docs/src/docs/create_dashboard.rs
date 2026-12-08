//! Interactive Create dashboard specimens using the preview's selected theme.

use components::{
    button::{Button, ButtonSize, ButtonVariant, button},
    dialog::{Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger},
    dropdown_menu::dropdown_menu_separator,
    progress::{Progress, ProgressIndicator, ProgressTrack},
    select::{Select, SelectContent, SelectItem, SelectTrigger, SelectValue},
    slider::Slider,
};
use nsh_base::{Theme, menu, menu_item, table, table_body, table_cell, table_row};
use nsh_core::{
    Hsla,
    canvas::{LineCap, LineJoin},
    element::{LayoutDirection, announce_for_accessibility, input},
    prelude::*,
};

#[path = "create_dashboard_finance.rs"]
mod finance;

use super::PreviewCanvas;
use super::create_preview::{PreviewStyle, contribution_history};
use finance::{Finance, FinanceState};

#[derive(Clone, Copy)]
struct Currency {
    code: &'static str,
    label: &'static str,
    symbol: &'static str,
    decimals: usize,
}

const CURRENCIES: [Currency; 4] = [
    Currency {
        code: "USD",
        label: "USD — United States Dollar",
        symbol: "$",
        decimals: 2,
    },
    Currency {
        code: "EUR",
        label: "EUR — Euro",
        symbol: "€",
        decimals: 2,
    },
    Currency {
        code: "GBP",
        label: "GBP — British Pound",
        symbol: "£",
        decimals: 2,
    },
    Currency {
        code: "JPY",
        label: "JPY — Japanese Yen",
        symbol: "¥",
        decimals: 0,
    },
];

impl Currency {
    fn selected(code: Option<&str>) -> Self {
        CURRENCIES
            .into_iter()
            .find(|currency| code == Some(currency.code))
            .unwrap_or(CURRENCIES[0])
    }

    fn amount(self, value: f64) -> String {
        format!("{:.*}", self.decimals, value)
    }
}

#[derive(Clone, Copy)]
pub(super) struct DashboardState {
    pub contribution_open: Signal<bool>,
    amount: Signal<[f64; 1]>,
    currency: Signal<Option<SharedString>>,
    payout_status: Signal<String>,
    notes: Signal<String>,
    goal_name: Signal<String>,
    goal_amount: Signal<String>,
    goal: Signal<Option<(String, f64)>>,
    transactions_expanded: Signal<bool>,
    transaction_detail: Signal<String>,
    release_title: Signal<String>,
    release_draft: Signal<String>,
    finance: FinanceState,
}

impl DashboardState {
    pub fn new() -> Self {
        Self {
            contribution_open: signal(false),
            amount: signal([2_500.0]),
            currency: signal(Some(SharedString::from("USD"))),
            payout_status: signal(String::new()),
            notes: signal(String::new()),
            goal_name: signal(String::new()),
            goal_amount: signal(String::new()),
            goal: signal(None),
            transactions_expanded: signal(false),
            transaction_detail: signal(String::new()),
            release_title: signal(String::new()),
            release_draft: signal(String::new()),
            finance: FinanceState::new(),
        }
    }

    pub fn reset(self) {
        self.contribution_open.set(false);
        self.amount.set([2_500.0]);
        self.currency.set(Some(SharedString::from("USD")));
        self.payout_status.set(String::new());
        self.notes.set(String::new());
        self.goal_name.set(String::new());
        self.goal_amount.set(String::new());
        self.goal.set(None);
        self.transactions_expanded.set(false);
        self.transaction_detail.set(String::new());
        self.release_title.set(String::new());
        self.release_draft.set(String::new());
        self.finance.reset();
    }
}

#[derive(Clone, Copy)]
pub(super) struct DashboardMenu {
    pub background: Hsla,
    pub foreground: Hsla,
    pub accent: Hsla,
    pub accent_foreground: Hsla,
}

impl DashboardMenu {
    pub(super) fn popup_class(self) -> String {
        format!(
            "p-1 rounded-xl shadow-lg border border-border backdrop-blur-md transition duration-100 bg-[{}] text-[{}]",
            self.background.to_hex(),
            self.foreground.to_hex()
        )
    }

    pub(super) fn select_row_class(self) -> String {
        format!(
            "min-h-8 px-2 py-1.5 rounded-lg focus:bg-[{}] focus:text-[{}] disabled:opacity-50",
            self.accent.to_hex(),
            self.accent_foreground.to_hex()
        )
    }
}

pub(super) struct DashboardStyle<'a> {
    pub palette: &'a Theme,
    pub specimen: &'a PreviewStyle,
    pub dark: bool,
    pub scale: f32,
    pub card_radius: Points,
    pub button_radius: Points,
    pub body: &'a str,
    pub body_name: &'a str,
    pub heading: &'a str,
    pub icon_library: &'a str,
    pub direction: LayoutDirection,
    pub pointer: bool,
    pub menu: DashboardMenu,
}

impl DashboardStyle<'_> {
    fn color(&self, token: AdaptiveColor) -> Hsla {
        if self.dark { token.dark } else { token.light }
    }

    fn card(&self, id: &'static str) -> View {
        let background = self.color(self.palette.card);
        view()
            .test_id(id)
            .w_full()
            .flex_shrink_0()
            .overflow_hidden()
            .rounded(self.card_radius)
            .border(px(1.0))
            .border_color(if self.specimen.uses_card_ring {
                // Keep the established content inset while painting Nova's outline outside.
                background
            } else {
                self.color(self.palette.border)
            })
            .when(self.specimen.uses_card_ring, |card| {
                card.ring(px(1.0))
                    .ring_color(self.color(self.palette.foreground).opacity(0.10))
            })
            .bg(background)
            .text_color(self.color(self.palette.card_foreground))
    }

    fn title(&self, label: &'static str) -> Text {
        text(label)
            .font_family(self.heading.to_owned())
            .font_weight(FontWeight::MEDIUM)
            .text_size(px(16.0 * self.scale))
    }

    fn muted(&self, label: &'static str) -> Text {
        text(label)
            .font_family(self.body.to_owned())
            .text_color(self.color(self.palette.muted_foreground))
            .text_size(px(self.specimen.body_size * self.scale))
    }

    fn section_header(&self, title: &'static str, description: &'static str) -> View {
        view()
            .p(px(self.specimen.padding))
            .gap(px(4.0))
            .child(self.title(title))
            .child(self.muted(description))
    }

    fn footer(&self) -> View {
        view()
            .p(px(self.specimen.padding))
            .border_t(px(1.0))
            .border_color(self.color(self.palette.border))
            .bg(self.color(self.palette.muted).opacity(0.55))
    }

    fn button(&self, label: &'static str) -> Button {
        let primary = self.color(self.palette.primary);
        let foreground = self.color(self.palette.primary_foreground);
        let radius = self.button_radius;
        let height = self.specimen.button_height;
        let size = self.specimen.button_size * self.scale;
        let button = Button::new(label).style_with(move |style| {
            style
                .bg(primary)
                .text_color(foreground)
                .rounded(radius)
                .h(px(height))
                .text_size(px(size))
        });
        if self.pointer {
            button.pointer_cursor()
        } else {
            button
        }
    }
}

fn dashboard_desktop() -> bool {
    !super::create_canvas::preview_is_compact()
}

pub(super) fn dashboard(style: DashboardStyle<'_>, state: DashboardState) -> View {
    let canvas = PreviewCanvas::new(style.specimen, style.direction);
    let gap = canvas.gap;
    let track = canvas.track;
    let compact = canvas.compact;
    let nova_default = style.specimen.uses_card_ring && style.scale == 1.0;
    let finance = Finance(&style, state.finance);
    let column = |width: Points| view().w(width).flex_shrink_0().p(px(4.0)).gap(gap);
    let split = || view().flex_row().items_start().gap(gap);
    let half = || view().flex_1().min_w(px(0.0)).gap(gap);
    let contribution = contribution_history(
        style.palette,
        style.dark,
        style.specimen,
        style.card_radius,
        style.button_radius,
        style.scale,
        (style.body, style.heading),
        state.contribution_open,
    )
    .max_w(track)
    .min_h(px(if compact { 579.0 } else { 471.0 }));
    let backdrop = style.color(if style.dark {
        style.palette.background
    } else {
        style.palette.muted
    });
    let border = style.color(style.palette.border);
    canvas.render(
        "create-dashboard-preview",
        backdrop,
        border,
        view()
            .font_family(style.body.to_owned())
            .child(
                column(track)
                    .child(contribution)
                    .child(distribute_track(&style, state).min_h(px(if compact {
                        264.25
                    } else {
                        241.5
                    })))
                    .child(finance.qr_connect())
                    .child(
                        finance.dividend_income().when(nova_default && !compact, |card| {
                            card.mt(px(-1.0))
                        }),
                    )
                    .child(finance.index_investing())
                    .child(
                        finance.syncing_state().when(nova_default && compact, |card| {
                            // The last card's position also defines the canvas scroll extent.
                            card.mt(px(-1.0))
                        }),
                    ),
            )
            .child(
                column(track)
                    .child(payout_threshold(&style, state).min_h(px(468.0)))
                    .child(claimable_balance(&style).min_h(px(if compact { 394.0 } else { 374.0 })))
                    .child(finance.preferences())
                    .child(finance.savings_progress())
                    .child(finance.kitchen_island()),
            )
            .child(
                column(px(2.0 * track.0 + gap.0))
                    .child(
                        split()
                            .test_id("create-savings-targets-group")
                            .child(half().child(savings_targets(&style, state).min_h(px(427.0))))
                            .child(half().child(finance.buy_investment())),
                    )
                    .child(recent_transactions(&style, state).min_h(px(378.0)))
                    .child(
                        split()
                            .child(half().child(finance.sidebar_nav()).child(finance.faq()))
                            .child(half().child(finance.payments()).child(finance.front_door())),
                    )
                    .child(finance.release_catalog()),
            )
            .child(
                column(track)
                    .child(finance.account_access())
                    .child(finance.card_overview())
                    .child(finance.transfer_funds())
                    .child(finance.cover_art())
                    .child(finance.loading_card()),
            )
            .child(
                column(track)
                    .child(finance.receiving_method())
                    .child(finance.power_usage())
                    .child(
                        finance.empty(
                            "create-empty-connect-bank-card",
                            (241.5, 264.25),
                            "Connect Bank",
                            "Link your payout method to receive monthly royalty distributions automatically.",
                            "M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z M2 10h20",
                            "Set Up Payouts",
                        )
                        .when(nova_default, |card| card.translate_y(px(-1.0))),
                    )
                    .child(finance.upcoming_payments())
                    .child(
                        finance.roller_shades().when(nova_default && compact, |card| {
                            card.mt(px(-1.0))
                        }),
                    ),
            )
            .child(
                column(track)
                    .child(finance.stock_performance())
                    .child(finance.empty(
                        "create-empty-explore-catalog-card",
                        (241.5, 241.5),
                        "Explore Catalog",
                        "Check your ISRC codes, metadata, and visual assets before going live.",
                        "M2 10v4m4-7v10m4-14v18m4-15v12m4-9v6m4-5v4",
                        "View Catalog",
                    ))
                    .child(finance.new_milestone())
                    .child(
                        finance.social_links().when(nova_default && !compact, |card| {
                            card.translate_y(px(-1.0))
                        }),
                    )
                    .child(finance.notification_settings()),
            ),
    )
}

fn payout_threshold(style: &DashboardStyle<'_>, state: DashboardState) -> View {
    let DashboardState {
        amount,
        currency,
        payout_status: saved,
        notes,
        ..
    } = state;
    let selected_currency = move || currency.with(|value| Currency::selected(value.as_deref()));
    let choices = CURRENCIES.into_iter().fold(
        SelectContent::new()
            .align_item_with_trigger(false)
            .classes(style.menu.popup_class(), style.menu.select_row_class()),
        |content, currency| content.item(SelectItem::new(currency.code, currency.label)),
    );
    let field_border = style.color(style.palette.input);
    let ring = style.color(style.palette.ring);
    let rail = style.color(style.palette.muted);
    let footer_background = rail.opacity(0.5);
    let button_edge = style.color(style.palette.card).blend(footer_background);
    let foreground = style.color(style.palette.foreground);
    let muted = style.color(style.palette.muted_foreground);
    let radius = style.button_radius;
    let padding = px(style.specimen.padding);
    let inset = px((padding.0 - 1.0).max(0.0));
    let scale = style.scale;
    let text_baseline = px(-1.0);
    let desktop = dashboard_desktop();
    let compact_alignment = !desktop && style.specimen.uses_card_ring && scale == 1.0;
    let inline_end = px(if style.direction == LayoutDirection::Rtl {
        -1.0
    } else {
        1.0
    });
    let (note_size, note_line) = if desktop { (14.0, 20.0) } else { (16.0, 24.0) };
    let field_fill = if style.dark {
        style.color(style.palette.input).opacity(0.3)
    } else {
        AdaptiveColor::TRANSPARENT.light
    };
    let field_label = |label| {
        text(label)
            .text_size(px(14.0 * scale))
            .line_height(px(14.0 * scale))
            .font_weight(FontWeight::MEDIUM)
            .translate_y(text_baseline)
    };
    let choice_trigger = SelectTrigger::new(SelectValue::new("Preferred Currency")).surface(
        view()
            .h(px(style.specimen.button_height))
            .w_full()
            .pl(px(10.0))
            .pr_2()
            .gap_2()
            .flex_row()
            .items_center()
            .justify_between()
            .rounded(radius)
            .border(px(1.0))
            .border_color(field_border)
            .bg(field_fill)
            .text_color(foreground)
            .child(
                text(move || selected_currency().label)
                    .text_size(px(14.0 * scale))
                    .line_height(px(20.0 * scale))
                    .translate_y(text_baseline)
                    .truncate(),
            )
            .child(
                canvas(
                    Painter::new()
                        .stroke_style(muted)
                        .line_width(1.4)
                        .line_cap(LineCap::Round)
                        .stroke_svg("M4.5 6.5 8 10l3.5-3.5"),
                )
                .size(px(16.0))
                .flex_shrink_0()
                .accessibility_elements_hidden(true),
            ),
    );
    style
        .card("create-payout-card")
        .child(
            view()
                .px(inset)
                .pt(inset)
                .pb(padding)
                .flex_row()
                .items_start()
                .gap_1()
                .child(
                    view()
                        .flex_1()
                        .min_w(px(0.0))
                        .gap(px(4.0))
                        .child(style.title("Payout Threshold").line_height(px(22.0 * scale)))
                        .child(style.muted(
                            "Set the minimum balance required before a payout is triggered.",
                        ).line_height(px(20.0 * scale)).translate_y(text_baseline)),
                )
                .child(
                    view()
                        .size(px(28.0))
                        .flex_shrink_0()
                        .rounded(px((radius.0 - 2.0).max(0.0)))
                        .bg(style.color(style.palette.muted))
                        .items_center()
                        .justify_center()
                        .accessibility_elements_hidden(true)
                        .child(canvas(Painter::new().stroke_style(foreground).line_width(1.4)
                            .line_cap(LineCap::Round).stroke_svg("M4 4l8 8m0-8-8 8")).size(px(16.0))),
                ),
        )
        .child(
            view()
                .px(inset)
                .pb(padding)
                .gap(px(20.0))
                .child(
                    view()
                        .gap_2()
                        .child(field_label("Preferred Currency"))
                        .child(
                            Select::new("Preferred Currency", choice_trigger, choices)
                                .value(currency),
                        ),
                )
                .child(
                    view()
                        .child(
                            view()
                                .flex_row()
                                .items_baseline()
                                .justify_between()
                                .child(
                                    field_label("Minimum Payout Amount")
                                        .flex_1()
                                        .min_w(px(0.0)),
                                )
                                .child(
                                    text(move || {
                                        let currency = selected_currency();
                                        format!(
                                            "{}{}",
                                            currency.symbol,
                                            currency.amount(amount.get()[0])
                                        )
                                    })
                                    .text_size(px(24.0 * scale))
                                    .line_height(px(32.0 * scale))
                                    .flex_shrink_0()
                                    .whitespace_nowrap()
                                    .tabular_nums()
                                    .translate_y(text_baseline)
                                    .when(compact_alignment, |value| value.translate_x(inline_end))
                                    .font_weight(FontWeight::SEMIBOLD),
                                ),
                        )
                        .child(
                            Slider::new([2_500.0])
                                .value(amount)
                                .range(50.0, 10_000.0)
                                .step(50.0)
                                .large_step(500.0)
                                .labels(["Minimum Payout Amount"])
                                .track_style_with(move |track| track.bg(rail))
                                .thumb_style_with(move |thumb| {
                                    thumb.scale(0.75).shadow_none().ring_color(ring)
                                })
                                .surface()
                                .mt(px(-4.0))
                                .h(px(20.0)),
                        )
                        .child(
                            view()
                                .flex_row()
                                .justify_between()
                                .pt(px(2.0))
                                .child(
                                    text(move || format!("{}50 (MIN)", selected_currency().symbol))
                                        .text_size(px(14.0 * scale))
                                        .line_height(px(21.0 * scale))
                                        .text_color(muted),
                                )
                                .child(
                                    text(move || {
                                        format!("{}10,000 (MAX)", selected_currency().symbol)
                                    })
                                    .text_size(px(14.0 * scale))
                                    .line_height(px(21.0 * scale))
                                    .pt(px(2.0))
                                    .when(compact_alignment, |value| value.translate_x(inline_end))
                                    .text_color(muted),
                                ),
                        ),
                )
                .child(
                    view().gap_2().child(field_label("Notes")).child(
                        input()
                            .multiline(true)
                            .label("Notes")
                            .value(notes)
                            .on_change(move |value: &str| notes.set(value.to_owned()))
                            .placeholder("Add any notes for this payout configuration...")
                            .w_full()
                            .min_w(px(0.0))
                            .h(px(100.0))
                            .px(px(10.0))
                            .py_2()
                            .text_size(px(note_size * scale))
                            .line_height(px(note_line * scale))
                            .rounded(radius)
                            .border(px(1.0))
                            .border_color(field_border)
                            .bg(field_fill)
                            .text_color(foreground)
                            .placeholder_color(muted)
                            .direction(style.direction)
                            .focus_visible(move |style| {
                                style
                                    .border_color(ring)
                                    .ring(px(3.0))
                                    .ring_color(ring.opacity(0.3))
                            }),
                    ),
                ),
        )
        .child(
            style
                .footer()
                .px(inset)
                .pb(inset)
                .bg(footer_background)
                .gap_2()
                .child(
                    style
                        .button("Save Threshold")
                        .style_with(move |button| {
                            // Keep the button's hit area while matching the inset paint.
                            let button = button
                                .border(px(1.0))
                                .pb(px(2.0))
                                .border_color(button_edge);
                            if compact_alignment {
                                button.ps(px(13.0)).pe(px(11.0))
                            } else {
                                button
                            }
                        })
                        .on_press(move || {
                            let currency = currency.get_untracked();
                            let currency = Currency::selected(currency.as_deref());
                            let status = format!(
                                "Threshold saved: {} {}",
                                currency.code,
                                currency.amount(amount.get_untracked()[0])
                            );
                            announce_for_accessibility(status.clone());
                            saved.set(status);
                        })
                        .w_full(),
                )
                .child(when(
                    move || !saved.get().is_empty(),
                    move || {
                        text(move || saved.get())
                            .text_sm()
                            .test_id("create-payout-status")
                    },
                )),
        )
}

fn savings_targets(style: &DashboardStyle<'_>, state: DashboardState) -> View {
    let DashboardState {
        goal_name,
        goal_amount,
        goal,
        ..
    } = state;
    let dialog = Dialog::new(signal(false));
    let indicator = style.color(style.palette.primary);
    let background = style.color(style.palette.muted).opacity(0.5);
    let radius = style.button_radius;
    let scale = style.scale;
    let baseline = px(-scale);
    let outline = style.color(style.palette.input);
    let button_fill = if style.dark {
        outline.opacity(0.3)
    } else {
        style.color(style.palette.background)
    };
    let padding = px(style.specimen.padding);
    let inset = px((padding.0 - 1.0).max(0.0));
    style
        .card("create-savings-card")
        .child(
            view()
                .flex_row()
                .items_start()
                .gap_1()
                .px(inset)
                .pt(inset)
                .pb(padding)
                .child(
                    view()
                        .flex_1()
                        .min_w(px(0.0))
                        .gap_1()
                        .child(style.title("Savings Targets").line_height(px(22.0 * scale)))
                        .child(
                            style
                                .muted("Active milestones for 2024")
                                .line_height(px(20.0 * scale))
                                .translate_y(baseline),
                        ),
                )
                .child(DialogTrigger::render(
                    dialog,
                    button()
                        .accessibility_label("New Goal")
                        .variant(ButtonVariant::Outline)
                        .size(ButtonSize::Small)
                        .style_with(move |button| {
                            button
                                .h(px(28.0))
                                .rounded(px((radius.0 - 2.0).max(0.0)))
                                .px(px(10.0))
                                .bg(button_fill)
                                .border_color(outline)
                        })
                        .child(
                            text("New Goal")
                                .font_family(style.body.to_owned())
                                .font_weight(FontWeight::MEDIUM)
                                .text_size(px(12.8 * scale))
                                .line_height(px(18.2857 * scale))
                                .translate_y(baseline),
                        )
                        .surface(),
                )),
        )
        .child(
            view()
                .px(inset)
                .pb(padding)
                .child(
                    view().gap_3().children(
                        [
                            ("RETIREMENT", "$420,000", 65.0, "$273,000"),
                            ("REAL ESTATE", "$85,000", 32.0, "$27,200"),
                        ]
                        .into_iter()
                        .map(|(name, target, progress, achieved)| {
                            view()
                                .px(px(13.0))
                                .py(px(11.0))
                                .gap_3()
                                .rounded(radius)
                                .bg(background)
                                .child(
                                    style
                                        .muted(name)
                                        .font_family(style.heading.to_owned())
                                        .font_weight(FontWeight::MEDIUM)
                                        .text_size(px(12.0 * scale))
                                        .line_height(px(18.0 * scale))
                                        .translate_y(baseline)
                                        .letter_spacing(px(0.6 * scale)),
                                )
                                .child(
                                    text(target)
                                        .text_size(px(30.0 * scale))
                                        .line_height(px(36.0 * scale))
                                        .font_weight(FontWeight::SEMIBOLD)
                                        .tabular_nums(),
                                )
                                .child(
                                    Progress::new(progress).accessibility_label(name).track(
                                        ProgressTrack::new(
                                            ProgressIndicator::new().color(indicator.into()),
                                        )
                                        .height(4.0),
                                    ),
                                )
                                .child(
                                    view()
                                        .mt(px(-2.0))
                                        .translate_y(baseline)
                                        .flex_row()
                                        .justify_between()
                                        .child(
                                            text(format!("{progress:.0}% achieved"))
                                                .text_size(px(14.0 * scale))
                                                .line_height(px(20.0 * scale))
                                                .text_color(
                                                    style.color(style.palette.muted_foreground),
                                                ),
                                        )
                                        .child(
                                            text(achieved)
                                                .text_size(px(14.0 * scale))
                                                .line_height(px(20.0 * scale))
                                                .letter_spacing(px(0.4 * scale))
                                                .font_weight(FontWeight::MEDIUM)
                                                .tabular_nums(),
                                        ),
                                )
                        }),
                    ),
                )
                .child(dynamic(move || {
                    view().child(goal.get().map(|(name, amount)| {
                        view()
                            .mt_3()
                            .p_3()
                            .gap_2()
                            .rounded(radius)
                            .bg(background)
                            .child(text(name).text_sm().font_weight(FontWeight::MEDIUM))
                            .child(text(format!("${amount:.2}")).text_2xl().tabular_nums())
                    }))
                })),
        )
        .child(
            style.footer().px(inset).pb(inset).bg(background).child(
                style
                    .muted("You have not met your targets for this year.")
                    .line_height(px(20.0 * scale))
                    .translate_y(baseline),
            ),
        )
        .child(
            DialogContent::new(dialog, DialogHeader::new(DialogTitle::new("New Goal"))).body(
                move || {
                    view()
                        .gap_3()
                        .p_4()
                        .child(
                            input()
                                .label("Goal name")
                                .placeholder("Goal name")
                                .value(goal_name)
                                .on_change(move |value: &str| goal_name.set(value.to_owned())),
                        )
                        .child(
                            input()
                                .label("Target amount")
                                .placeholder("Target amount")
                                .value(goal_amount)
                                .on_change(move |value: &str| goal_amount.set(value.to_owned())),
                        )
                        .child(
                            Button::new("Add Goal")
                                .disabled(move || {
                                    goal_name.with(|name| name.trim().is_empty())
                                        || goal_amount.with(|value| {
                                            value
                                                .trim()
                                                .parse::<f64>()
                                                .map_or(true, |n| !n.is_finite() || n <= 0.0)
                                        })
                                })
                                .on_press(move || {
                                    let name = goal_name.get_untracked();
                                    let amount = goal_amount
                                        .get_untracked()
                                        .trim()
                                        .parse::<f64>()
                                        .ok()
                                        .filter(|amount| amount.is_finite() && *amount > 0.0);
                                    if let Some(amount) = amount.filter(|_| !name.trim().is_empty())
                                    {
                                        goal.set(Some((name.trim().to_owned(), amount)));
                                        goal_name.set(String::new());
                                        goal_amount.set(String::new());
                                        dialog.close();
                                    }
                                }),
                        )
                },
            ),
        )
}

fn recent_transactions(style: &DashboardStyle<'_>, state: DashboardState) -> View {
    let expanded = state.transactions_expanded;
    let detail = state.transaction_detail;
    let transactions = [
        (
            "Blue Bottle Coffee",
            "Food & Drink",
            "Today, 10:24 AM",
            "-$6.50",
            "M10 2v2 M14 2v2 M16 8a1 1 0 0 1 1 1v8a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V9a1 1 0 0 1 1-1h14a4 4 0 1 1 0 8h-1 M6 2v2",
        ),
        (
            "Whole Foods Market",
            "Groceries",
            "Yesterday",
            "-$142.30",
            "M7 21a1 1 0 1 0 2 0a1 1 0 1 0-2 0 M18 21a1 1 0 1 0 2 0a1 1 0 1 0-2 0 M2.05 2.05h2l2.66 12.42a2 2 0 0 0 2 1.58h9.78a2 2 0 0 0 1.95-1.57l1.65-7.43H5.12",
        ),
        (
            "Stripe Payout",
            "Income",
            "Oct 12",
            "+$4,200.00",
            "M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1 M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4",
        ),
        (
            "Uber Technologies",
            "Transport",
            "Oct 11",
            "-$24.10",
            "M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5c-.6 0-1.1.4-1.4.9l-1.4 2.9A3.7 3.7 0 0 0 2 12v4c0 .6.4 1 1 1h2 M5 17a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M9 17h6 M15 17a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
        ),
        (
            "Netflix Subscription",
            "Entertainment",
            "Oct 10",
            "-$19.99",
            "M4 7h16a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z M17 2l-5 5-5-5",
        ),
    ];
    let border = style.color(style.palette.border);
    let background = style.color(style.palette.muted);
    let ink = style.color(style.palette.foreground);
    let radius = px((style.button_radius.0 - 2.0).max(0.0));
    let inset = px((style.specimen.padding - 1.0).max(0.0));
    let body = px(14.0 * style.scale);
    let line = px(20.0 * style.scale);
    let scale = style.scale;
    let text_baseline = px(-1.0);
    let tone = style.menu;
    let direction = style.direction;
    let view_label = move || {
        if expanded.get() {
            "View Less"
        } else {
            "View All"
        }
    };
    let button_border = style.color(style.palette.input);
    let button_background = if style.dark {
        button_border.opacity(0.3)
    } else {
        style.color(style.palette.card)
    };
    let rows = transactions.into_iter().enumerate().map(|(index, (name, category, date, amount, icon))| {
        let action = |label, status| {
            menu_item()
                .min_h(px(32.0))
                .px_2()
                .rounded(px(8.0))
                .text_color(tone.foreground)
                .hover(move |s| s.bg(tone.accent).text_color(tone.accent_foreground))
                .focus(move |s| s.bg(tone.accent).text_color(tone.accent_foreground))
                .accessibility_label(label)
                    .on_select(move || {
                        let message = format!("{status}: {name}");
                        announce_for_accessibility(message.clone());
                        detail.set(message);
                    })
                .child(text(label).text_sm())
        };
        table_row()
            .items_center()
            .min_h(px(if index == 0 || index == 4 { 56.5 } else { 57.0 }))
            .when(index != 4, |row| row.border_b(px(1.0)).border_color(border))
            .child(
                table_cell().w(px(56.0)).flex_shrink_0().px_2().child(
                    view()
                        .size(px(40.0))
                        .rounded(radius)
                        .bg(background)
                        .items_center()
                        .justify_center()
                        .accessibility_elements_hidden(true)
                        .child(
                            canvas(Painter::new().scale(16.0 / 24.0, 16.0 / 24.0)
                                .stroke_style(ink).line_width(2.0)
                                .line_cap(LineCap::Round).line_join(LineJoin::Round)
                                .stroke_svg(icon))
                                .size(px(16.0)),
                        ),
                ),
            )
            .child(
                table_cell().min_w(px(0.0)).flex_1().flex_grow(0.4093).child(
                    view()
                        .px_2()
                        .translate_y(text_baseline)
                        .child(text(name).text_size(body).line_height(line).truncate().font_weight(FontWeight::MEDIUM))
                        .child(style.muted(category).line_height(line).truncate()),
                ),
            )
            .child(
                table_cell().min_w(px(0.0)).flex_1().flex_grow(0.3352).child(
                    view().px_2().translate_y(text_baseline).child(style.muted(date).line_height(line).truncate()),
                ),
            )
            .child(
                table_cell().min_w(px(0.0)).flex_1().flex_grow(0.2555).child(
                    view().px_2().items_end().translate_y(text_baseline).child(
                        text(amount)
                            .text_size(body)
                            .line_height(line)
                            .tabular_nums()
                            .font_weight(FontWeight::SEMIBOLD)
                            .when(amount.starts_with('+'), |value| value.text_color(rgb(0x00bc7d))),
                    ),
                ),
            )
            .child(
                table_cell().w(px(44.0)).flex_shrink_0().px_2().child(
                    menu()
                        .direction(direction)
                        .align(Align::End)
                        .offset(px(4.0))
                        .margin(px(8.0))
                        .popup_class(tone.popup_class())
                        .popup_starting_class("opacity-0")
                        .popup_ending_class("opacity-0")
                        .trigger(
                            Button::new("")
                                .icon_start(
                                    canvas(Painter::new().scale(16.0 / 24.0, 16.0 / 24.0).fill_style(ink)
                                        .fill_svg("M3 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M17 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0"))
                                        .size(px(16.0)),
                                )
                                .accessibility_label(format!("Actions for {name}"))
                                .variant(ButtonVariant::Ghost)
                                .size(ButtonSize::IconSmall)
                                .style_with(|button| button.size(px(28.0)))
                                .surface(),
                        )
                        .child(action("View details", "Transaction details"))
                        .child(action("Add note", "Note preview"))
                        .child(action("Categorize", "Category preview"))
                        .child(dropdown_menu_separator())
                        .child(action("Dispute", "Dispute preview")),
                ),
            )
    });
    style
        .card("create-transactions-card")
        .child(
            view()
                .flex_row()
                .items_start()
                .gap_1()
                .px(inset)
                .pt(inset)
                .pb(px(style.specimen.padding))
                .child(
                    view()
                        .flex_1()
                        .min_w(px(0.0))
                        .gap_1()
                        .child(
                            style
                                .title("Recent Transactions")
                                .line_height(px(22.0 * scale)),
                        )
                        .child(
                            style
                                .muted("Your latest account activity.")
                                .line_height(line)
                                .translate_y(text_baseline),
                        ),
                )
                .child(
                    button()
                        .accessibility_label(view_label)
                        .variant(ButtonVariant::Outline)
                        .size(ButtonSize::Small)
                        .style_with(move |button| {
                            button
                                .h(px(28.0))
                                .px(px(10.0))
                                .rounded(radius)
                                .bg(button_background)
                                .border_color(button_border)
                        })
                        .child(
                            text(view_label)
                                .font_family(style.body.to_owned())
                                .font_weight(FontWeight::MEDIUM)
                                .text_size(px(12.8 * scale))
                                .line_height(px(18.2857 * scale))
                                .translate_y(text_baseline),
                        )
                        .on_press(move || expanded.update(|value| *value = !*value))
                        .accessibility_state(move || AccessibilityState {
                            expanded: Some(expanded.get()),
                            ..Default::default()
                        }),
                ),
        )
        .child(
            view()
                .px(inset)
                .pb(inset)
                .child(
                    table()
                        .accessibility_label(Some(SharedString::from("Recent transactions")))
                        .child(table_body().children(rows)),
                )
                .child(when(expanded, || {
                    text("Showing all 5 transactions").text_sm().pt_2()
                }))
                .child(when(
                    move || detail.with(|value| !value.is_empty()),
                    move || text(move || detail.get()).text_sm().pt_2(),
                )),
        )
}

fn distribute_track(style: &DashboardStyle<'_>, state: DashboardState) -> View {
    let dialog = Dialog::new(signal(false));
    let name = state.release_title;
    let draft = state.release_draft;
    let desktop = dashboard_desktop();
    let nova_default = style.specimen.uses_card_ring && style.scale == 1.0;
    let ink = style.color(style.palette.foreground);
    let button_edge = style.color(style.palette.card);
    let rtl = style.direction == LayoutDirection::Rtl;
    let caption_width = px(293.0 * style.scale);
    // Native Shell's pretty wrapping avoids short last lines. The reference
    // also distributes words across the earlier lines on compact Nova.
    let caption = if !desktop && nova_default && style.body_name == "Inter" {
        "Upload your first master to\nstart reaching listeners on\nSpotify, Apple Music, and more."
    } else {
        "Upload your first master to start reaching listeners on Spotify, Apple Music, and more."
    };
    let icon = Painter::new().scale(16.0 / 24.0, 16.0 / 24.0);
    let icon = match style.icon_library {
        "remixicon" => icon
            .fill_style(ink)
            .fill_svg("M11 11V5h2v6h6v2h-6v6h-2v-6H5v-2z"),
        "hugeicons" => icon
            .stroke_style(ink)
            .line_width(1.5)
            .line_cap(LineCap::Round)
            .stroke_svg("M12 4v16M4 12h16"),
        "phosphor" => icon
            .stroke_style(ink)
            .line_width(1.5)
            .line_cap(LineCap::Round)
            .stroke_svg("M12 3v18M3 12h18"),
        _ => icon
            .stroke_style(ink)
            .line_width(2.0)
            .line_cap(LineCap::Round)
            .stroke_svg("M12 5v14M5 12h14"),
    };
    style
        .card("create-distribute-card")
        .items_center()
        .p(px(style.specimen.padding + 15.0))
        .when(!desktop, |card| card.pb(px(style.specimen.padding + 14.0)))
        .child(
            view()
                .size(px(32.0))
                .rounded(style.button_radius)
                .bg(style.color(style.palette.muted))
                .items_center()
                .justify_center()
                .accessibility_elements_hidden(true)
                .child(canvas(icon).size(px(16.0))),
        )
        .child(
            view()
                .w_full()
                .items_center()
                .pt_6()
                .pb_4()
                .gap_2()
                .when(nova_default, |block| block.translate_y(px(-1.0)))
                .child(
                    style
                        .title("Distribute Track")
                        .text_size(px(14.0 * style.scale))
                        .when(nova_default, |title| title.letter_spacing(px(-0.35)))
                        .line_height(px(20.0 * style.scale)),
                )
                .child(
                    style
                        .muted(caption)
                        .w_full()
                        .when(desktop, |caption| caption.max_w(caption_width))
                        .line_height(px(22.75 * style.scale))
                        .text_center(),
                ),
        )
        .child(DialogTrigger::render(
            dialog,
            style
                .button("Create Release")
                .style_with(move |button| {
                    if !nova_default {
                        return button.px(px(10.0));
                    }
                    // Inset the fill while retaining the full-size trigger.
                    let button = button
                        .border_color(button_edge)
                        .pl(px(if rtl { 8.0 } else { 10.0 }))
                        .pr(px(if rtl { 10.0 } else { 8.0 }))
                        .pb(px(2.0));
                    if desktop {
                        button
                    } else {
                        button.border_t(px(0.0)).border_b(px(2.0))
                    }
                })
                .surface(),
        ))
        .child(when(
            move || !draft.get().is_empty(),
            move || {
                text(move || format!("Release draft: {}", draft.get()))
                    .text_sm()
                    .pt_4()
            },
        ))
        .child(
            DialogContent::new(
                dialog,
                DialogHeader::new(DialogTitle::new("Create Release")),
            )
            .body(move || {
                view()
                    .gap_3()
                    .p_4()
                    .child(
                        input()
                            .label("Release title")
                            .placeholder("Release title")
                            .value(name)
                            .on_change(move |value: &str| name.set(value.to_owned())),
                    )
                    .child(
                        Button::new("Create Draft")
                            .disabled(move || name.with(|value| value.trim().is_empty()))
                            .on_press(move || {
                                let value = name.get_untracked();
                                if !value.trim().is_empty() {
                                    draft.set(value.trim().to_owned());
                                    name.set(String::new());
                                    dialog.close();
                                }
                            }),
                    )
            }),
        )
}

fn claimable_balance(style: &DashboardStyle<'_>) -> View {
    let border = style.color(style.palette.border);
    let wash = style.color(style.palette.muted).opacity(0.5);
    let padding = px(style.specimen.padding);
    let size = px(14.0 * style.scale);
    let line = px(20.0 * style.scale);
    let baseline_offset = px(-1.0);
    let amount_inset = px(if style.direction == LayoutDirection::Rtl {
        -1.0
    } else {
        1.0
    });
    let pair = |label, amount, weight, align_end| {
        view()
            .flex_row()
            .items_center()
            .justify_between()
            .gap_2()
            .translate_y(baseline_offset)
            .child(style.muted(label).text_size(size).line_height(line))
            .child(
                text(amount)
                    .text_size(size)
                    .line_height(line)
                    .font_weight(weight)
                    .tabular_nums()
                    .when(align_end, |amount| amount.translate_x(amount_inset)),
            )
    };
    style
        .card("create-balance-card")
        .border(px(0.0))
        .ring(px(1.0))
        .ring_color(style.color(style.palette.foreground).opacity(0.10))
        .child(
            view()
                .px(padding)
                .pt(padding)
                .pb(padding)
                .items_start()
                .gap_1()
                .child(style.muted("Claimable Balance").line_height(line).translate_y(baseline_offset))
                .child(
                    text("$0.00")
                        .font_family(style.heading.to_owned())
                        .text_size(px(48.0 * style.scale))
                        .line_height(px(66.0 * style.scale))
                        .font_weight(FontWeight::MEDIUM)
                        .translate_y(baseline_offset)
                        .tabular_nums(),
                )
                .child(
                    view()
                        .flex_row()
                        .items_center()
                        .gap_1()
                        .px_2()
                        .py(px(1.0))
                        .rounded_full()
                        .border(px(1.0))
                        .border_color(border)
                        .child(view().size(px(8.0)).rounded_full().bg(rgb(0xf0b100)))
                        .child(
                            text("Pending Setup")
                                .text_size(px(12.0 * style.scale))
                                .line_height(px(16.0 * style.scale))
                                .font_weight(FontWeight::MEDIUM)
                                .translate_y(baseline_offset),
                        ),
                ),
        )
        .child(
            view().px(padding).pb(padding).child(
                view()
                    .gap_3()
                    .px(px(13.0))
                    .py(px(11.0))
                    .rounded(style.button_radius)
                    .bg(wash)
                    .child(pair("Net Royalties", "$0.00", FontWeight::MEDIUM, true))
                    .child(pair("Processing Fee", "-$0.00", FontWeight::MEDIUM, true))
                    .child(view().w_full().h(px(1.0)).bg(border))
                    .child(pair(
                        "Total Ready to Claim",
                        "$0.00 USD",
                        FontWeight::SEMIBOLD,
                        !dashboard_desktop(),
                    )),
            ),
        )
        .child(
            style.footer().bg(wash).child(
                style.muted(
                    "Once your bank is connected, balances over $10.00 are automatically eligible for monthly distribution on the 15th of each month.",
                ).line_height(line).translate_y(baseline_offset),
            ),
        )
}
