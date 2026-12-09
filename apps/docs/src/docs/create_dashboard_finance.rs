//! Native finance and smart-home specimens for Create's complete first preview.

use components::{
    badge::{Badge, BadgeVariant},
    button::{Button, ButtonSize, ButtonVariant, button},
    calendar::{Date, local_today},
    checkbox::CheckboxState,
    progress::{Progress, ProgressIndicator, ProgressTrack},
    select::{Select, SelectContent, SelectItem, SelectTrigger, SelectValue},
    skeleton::Skeleton,
    spinner::Spinner,
};
use nsh_base::{
    CalendarEntry, CalendarItemKind, SliderValue, calendar, checkbox, menu, menu_item, radio,
    radio_group, slider, switch, tab, tabs,
};
use nsh_core::file_dialog::FileFilter;
use nsh_core::{
    Checked, LiveRegion, SvgPaint,
    canvas::{CanvasGradient, LineCap, LineJoin},
    element::{LayoutDirection, pick_files},
    geometry::{Axis, point, relative},
    picker::FilePickRequest,
    prelude::*,
};

use super::{CURRENCIES, DashboardStyle, dashboard_desktop};

#[derive(Clone, Copy)]
pub(super) struct FinanceState {
    owner: Owner,
    preferences_currency: Signal<Option<SharedString>>,
    public_statistics: Signal<bool>,
    email_notifications: Signal<bool>,
    kitchen_enabled: Signal<bool>,
    kitchen_scene: Signal<usize>,
    investment_amount: Signal<String>,
    investment_order: Signal<Option<SharedString>>,
    catalog_query: Signal<String>,
    catalog_category: Signal<&'static str>,
    account_email: Signal<String>,
    account_password: Signal<String>,
    transfer_amount: Signal<String>,
    from_account: Signal<Option<SharedString>>,
    to_account: Signal<Option<SharedString>>,
    account_holder: Signal<String>,
    receiving_method: Signal<Option<SharedString>>,
    iban: Signal<String>,
    payment_date: Signal<Date>,
    shade_position: Signal<[f64; 1]>,
    ticker: Signal<Option<SharedString>>,
    milestone_name: Signal<String>,
    milestone_amount: Signal<String>,
    milestone_date: Signal<String>,
    spotify_url: Signal<String>,
    instagram: Signal<String>,
    soundcloud_url: Signal<String>,
    website: Signal<String>,
    notifications: Signal<[bool; 4]>,
    artwork_status: Signal<String>,
    artwork_picker_active: Signal<bool>,
    kitchen_values: [Signal<[f64; 1]>; 4],
}

impl FinanceState {
    pub(super) fn new() -> Self {
        Self {
            owner: Owner::current(),
            preferences_currency: signal(Some("USD".into())),
            public_statistics: signal(true),
            email_notifications: signal(true),
            kitchen_enabled: signal(true),
            kitchen_scene: signal(0),
            investment_amount: signal("1,000.00".to_owned()),
            investment_order: signal(Some("market".into())),
            catalog_query: signal(String::new()),
            catalog_category: signal("ETFs"),
            account_email: signal("artist@studio.inc".to_owned()),
            account_password: signal("password123".to_owned()),
            transfer_amount: signal("1,200.00".to_owned()),
            from_account: signal(Some("checking".into())),
            to_account: signal(Some("savings".into())),
            account_holder: signal("Synthetic Horizons Music LLC".to_owned()),
            receiving_method: signal(Some("bank".into())),
            iban: signal(String::new()),
            payment_date: signal(local_today().into()),
            shade_position: signal([50.0]),
            ticker: signal(Some("VOO".into())),
            milestone_name: signal(String::new()),
            milestone_amount: signal("$15,000".to_owned()),
            milestone_date: signal("Dec 2025".to_owned()),
            spotify_url: signal("spotify.com/artist/3j...2k".to_owned()),
            instagram: signal("@julianduryea_music".to_owned()),
            soundcloud_url: signal(String::new()),
            website: signal(String::new()),
            notifications: signal([true, true, false, false]),
            artwork_status: signal(String::new()),
            artwork_picker_active: signal(false),
            kitchen_values: [90.0, 70.0, 30.0, 0.0].map(|value| signal([value])),
        }
    }

    pub(super) fn reset(self) {
        self.preferences_currency.set(Some("USD".into()));
        self.public_statistics.set(true);
        self.email_notifications.set(true);
        self.kitchen_enabled.set(true);
        self.kitchen_scene.set(0);
        self.investment_amount.set("1,000.00".to_owned());
        self.investment_order.set(Some("market".into()));
        self.catalog_query.set(String::new());
        self.catalog_category.set("ETFs");
        self.account_email.set("artist@studio.inc".to_owned());
        self.account_password.set("password123".to_owned());
        self.transfer_amount.set("1,200.00".to_owned());
        self.from_account.set(Some("checking".into()));
        self.to_account.set(Some("savings".into()));
        self.account_holder
            .set("Synthetic Horizons Music LLC".to_owned());
        self.receiving_method.set(Some("bank".into()));
        self.iban.set(String::new());
        self.payment_date.set(local_today().into());
        self.shade_position.set([50.0]);
        self.ticker.set(Some("VOO".into()));
        self.milestone_name.set(String::new());
        self.milestone_amount.set("$15,000".to_owned());
        self.milestone_date.set("Dec 2025".to_owned());
        self.reset_social_links();
        self.notifications.set([true, true, false, false]);
        self.artwork_status.set(String::new());
        for (slider, value) in self.kitchen_values.into_iter().zip([90.0, 70.0, 30.0, 0.0]) {
            slider.set([value]);
        }
    }

    fn reset_social_links(self) {
        self.spotify_url
            .set("spotify.com/artist/3j...2k".to_owned());
        self.instagram.set("@julianduryea_music".to_owned());
        self.soundcloud_url.set(String::new());
        self.website.set(String::new());
    }
}

pub(super) struct Finance<'a, 'theme>(pub &'a DashboardStyle<'theme>, pub FinanceState);

impl Finance<'_, '_> {
    fn shell(&self, id: &'static str, desktop: f32, phone: f32) -> View {
        self.0
            .card(id)
            .min_h(move || px(if dashboard_desktop() { desktop } else { phone }))
    }

    fn body(&self) -> View {
        view()
            .px(px(self.0.specimen.padding))
            .pb(px(self.0.specimen.padding))
            .gap_3()
    }

    fn tile(&self) -> View {
        view()
            .rounded(self.0.button_radius)
            .bg(self.0.color(self.0.palette.muted))
    }

    fn line(&self) -> View {
        view()
            .w_full()
            .h(px(1.0))
            .bg(self.0.color(self.0.palette.border))
    }

    fn setting_switch(
        &self,
        label: &'static str,
        detail: Option<&'static str>,
        checked: Signal<bool>,
    ) -> impl IntoElement {
        let style = self.0;
        let border = style.color(style.palette.input);
        let primary = style.color(style.palette.primary);
        let ring = style.color(style.palette.ring);
        let (track_off, thumb_off, thumb_on) = if style.dark {
            (
                border.opacity(0.8),
                style.color(style.palette.foreground),
                style.color(style.palette.primary_foreground),
            )
        } else {
            let thumb = style.color(style.palette.background);
            (border, thumb, thumb)
        };
        let travel = if style.direction == LayoutDirection::Rtl {
            -14
        } else {
            14
        };
        let mut control = switch().accessibility_label(label);
        if let Some(detail) = detail {
            control = control.accessibility_description(detail);
        }
        control
            .checked(checked)
            .on_change(move |value: &bool| checked.set(*value))
            .track_class(format!(
                "w-8 h-[18.39px] flex-row items-center rounded-full px-px bg-[{}] checked:bg-[{}]",
                track_off.to_hex(),
                primary.to_hex(),
            ))
            .thumb_class(format!(
                "size-4 rounded-full bg-[{}] checked:bg-[{}] checked:translate-x-[{travel}px] motion-safe:transition-transform motion-safe:duration-150",
                thumb_off.to_hex(),
                thumb_on.to_hex(),
            ))
            .flex_shrink_0()
            .rounded_full()
            .focus_visible(move |s| s.ring(px(2.0)).ring_color(ring))
            .hit_slop(nsh_core::geometry::Edges {
                top: px(8.0),
                right: px(12.0),
                bottom: px(8.0),
                left: px(12.0),
            })
    }

    fn line_icon(path: &str, size: f32) -> CanvasView {
        canvas(
            Painter::new()
                .scale(size / 24.0, size / 24.0)
                .stroke_style_from_view(SvgPaint::CurrentColor)
                .line_width(2.0)
                .line_cap(LineCap::Round)
                .line_join(LineJoin::Round)
                .stroke_svg(path),
        )
        .size(px(size))
        .flex_shrink_0()
        .accessibility_elements_hidden(true)
    }

    fn outline(&self, label: &'static str) -> Button {
        let radius = self.0.button_radius;
        let height = self.0.specimen.button_height;
        let border = self.0.color(self.0.palette.border);
        Button::new(label)
            .variant(ButtonVariant::Outline)
            .style_with(move |s| s.rounded(radius).h(px(height)).border_color(border))
    }

    fn action_with_button(&self, button: Button, response: &'static str) -> View {
        let message = signal("");
        view()
            .w_full()
            .gap_1()
            .child(button.on_press(move || message.set(response)).w_full())
            .child(when(
                move || !message.get().is_empty(),
                move || {
                    text(move || message.get())
                        .text_xs()
                        .accessibility_live_region(|| LiveRegion::Polite)
                },
            ))
    }

    fn outlined_input(&self, label: &'static str, value: Signal<String>) -> Input {
        let style = self.0;
        let border = style.color(style.palette.input);
        let fill = if style.dark {
            border.opacity(0.3)
        } else {
            hsla(0.0, 0.0, 0.0, 0.0)
        };
        let ring = style.color(style.palette.ring);
        nsh_core::element::input()
            .label(label)
            .value(value)
            .w_full()
            .min_w(px(0.0))
            .px(px(10.0))
            .h(px(style.specimen.button_height))
            .rounded(style.button_radius)
            .border(px(1.0))
            .border_color(border)
            .bg(fill)
            .text_color(style.color(style.palette.foreground))
            .placeholder_color(style.color(style.palette.muted_foreground))
            .text_size(|| px(if window().width.0 < 768.0 { 16.0 } else { 14.0 }))
            .when(style.direction == LayoutDirection::Rtl, |field| {
                field.text_right()
            })
            .focus_visible(move |s| {
                s.border_color(ring)
                    .ring(px(3.0))
                    .ring_color(ring.opacity(0.3))
            })
            .on_change(move |text: &str| value.set(text.to_owned()))
    }

    fn input_group(&self, icon: impl IntoElement, field: Input, gap: f32) -> View {
        let style = self.0;
        let border = style.color(style.palette.input);
        let ring = style.color(style.palette.ring);
        let transparent = hsla(0.0, 0.0, 0.0, 0.0);
        let fill = if style.dark {
            border.opacity(0.3)
        } else {
            transparent
        };
        view()
            .h(px(style.specimen.button_height))
            .min_w(px(0.0))
            .flex_row()
            .items_center()
            .pl(px(8.0))
            .pr(px(9.0))
            .gap(px(gap))
            .rounded(style.button_radius)
            .border(px(1.0))
            .border_color(border)
            .bg(fill)
            .focus_within(move |s| {
                s.border_color(ring)
                    .ring(px(3.0))
                    .ring_color(ring.opacity(0.3))
            })
            .child(icon)
            .child(
                field
                    .border(px(0.0))
                    .bg(transparent)
                    .px(px(0.0))
                    .flex_1()
                    .focus_visible(|s| s.ring(px(0.0))),
            )
    }

    fn picker(
        &self,
        label: &'static str,
        selected: Signal<Option<SharedString>>,
        values: &[(&'static str, &'static str)],
        label_baseline: Points,
    ) -> View {
        let style = self.0;
        let size = px(style.specimen.body_size * style.scale);
        let border = style.color(style.palette.input);
        let ring = style.color(style.palette.ring);
        let muted = style.color(style.palette.muted_foreground);
        let surface = view()
            .h(px(style.specimen.button_height))
            .rounded(style.button_radius)
            .border(px(1.0))
            .border_color(border)
            .style_when(style.dark, move |s| s.bg(border.opacity(0.3)))
            .px(px(10.0))
            .flex_row()
            .items_center()
            .justify_between()
            .focus_visible(move |s| {
                s.border_color(ring)
                    .ring(px(3.0))
                    .ring_color(ring.opacity(0.3))
            })
            .child(
                text(move || selected.get().unwrap_or_else(|| label.into()))
                    .text_size(|| px(if window().width.0 < 768.0 { 16.0 } else { 14.0 }))
                    .line_height(px(20.0 * style.scale)),
            )
            .child(Self::line_icon("m6 9 6 6 6-6", 16.0).text_color(muted));
        let mut content =
            SelectContent::new().classes(self.0.menu.popup_class(), self.0.menu.select_row_class());
        for &(value, title) in values {
            content = content.item(SelectItem::new(value, title));
        }
        view()
            .gap_2()
            .child(
                text(label)
                    .text_size(size)
                    .line_height(px(14.0 * style.scale))
                    .font_weight(FontWeight::MEDIUM)
                    .translate_y(label_baseline),
            )
            .child(
                Select::new(
                    label,
                    SelectTrigger::new(SelectValue::new(label)).surface(surface),
                    content,
                )
                .value(selected),
            )
    }

    fn bar_row(&self, values: &[f32], height: f32) -> View {
        let max = values.iter().copied().fold(1.0, f32::max);
        let tone = self.0.color(self.0.palette.chart_2);
        let radius = px(self.0.button_radius.0.min(3.0));
        view()
            .h(px(height))
            .flex_row()
            .items_end()
            .gap(px(6.0))
            .children(values.iter().map(|value| {
                view()
                    .flex_1()
                    .h(px(height * value / max))
                    .rounded_t(radius)
                    .bg(tone)
            }))
    }

    fn stock_chart(&self, ticker: Signal<Option<SharedString>>) -> View {
        let tone = self.0.color(self.0.palette.chart_1);
        let grid = self.0.color(self.0.palette.border).opacity(0.5);
        let width = signal(0.0_f32);
        view()
            .w_full()
            .h(px(200.0))
            .flex_shrink_0()
            .overflow_hidden()
            .on_layout(move |bounds: &Bounds<Points>| width.set(bounds.size.width.0))
            .child(
                canvas(move || {
                    let width = width.get();
                    let (values, ceiling) = ticker.with(|selected| match selected.as_deref() {
                        Some("VOO") => ([412.0, 438.0, 395.0, 450.0, 420.0, 462.0], 600.0),
                        Some("AAPL") => ([185.0, 210.0, 172.0, 198.0, 178.0, 215.0], 220.0),
                        _ => ([100.0, 118.0, 95.0, 125.0, 108.0, 130.0], 140.0),
                    });
                    let y = values.map(|price| 200.0_f32 - 192.0 * price / ceiling);
                    let step = width / 5.0;
                    let mut curve = format!("M0 {}", y[0]);
                    // The demo's alternating prices have horizontal tangents at each interior extremum.
                    for (index, pair) in y.windows(2).enumerate() {
                        let x = index as f32 * step;
                        let [start, end] = [pair[0], pair[1]];
                        let first_control_y = if index == 0 {
                            (start + end) / 2.0
                        } else {
                            start
                        };
                        let last_control_y = if index == 4 { (start + end) / 2.0 } else { end };
                        curve.push_str(&format!(
                            " C{} {first_control_y} {} {last_control_y} {} {end}",
                            x + step / 3.0,
                            x + 2.0 * step / 3.0,
                            x + step,
                        ));
                    }
                    let shade = format!("{curve} L{width} 200 H0 Z");
                    let grid_path = [8, 56, 104, 152, 200]
                        .map(|y| format!("M0 {y} H{width}"))
                        .join(" ");
                    let top = y.into_iter().fold(200.0, f32::min);
                    let gradient =
                        CanvasGradient::linear(point(px(0.0), px(top)), point(px(0.0), px(200.0)))
                            // The reference composites its 0.3 / 0.05 stops at 0.6 area opacity.
                            .add_color_stop(percentage(0.0), tone.opacity(0.18))
                            .add_color_stop(percentage(1.0), tone.opacity(0.03));
                    Painter::new()
                        .stroke_color(grid)
                        .line_dash(&[px(3.0), px(3.0)])
                        .line_width(1.0)
                        .stroke_svg(&grid_path)
                        .fill_style(gradient)
                        .fill_svg(&shade)
                        .line_dash(&[])
                        .stroke_color(tone)
                        .line_width(2.0)
                        .stroke_svg(&curve)
                })
                .w_full()
                .h_full()
                .test_id("create-stock-chart")
                .role(AccessibilityRole::Image)
                .label(move || {
                    format!(
                        "Six-month price history for {}",
                        ticker.get().as_deref().unwrap_or("the selected ticker")
                    )
                }),
            )
    }

    fn progress(&self, amount: f32, label: &'static str) -> Progress {
        Progress::new(amount).accessibility_label(label).track(
            ProgressTrack::new(
                ProgressIndicator::new().color(self.0.color(self.0.palette.primary).into()),
            )
            .height(4.0),
        )
    }

    pub(super) fn qr_connect(&self) -> View {
        let style = self.0;
        let used = signal(false);
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let border = style.color(style.palette.border);
        let radius = style.button_radius;
        let height = px(style.specimen.button_height);
        let secondary = style.color(style.palette.secondary);
        let foreground = style.color(style.palette.secondary_foreground);
        let nova_default = style.specimen.uses_card_ring && style.scale == 1.0;
        self.shell("create-qr-connect-card", 397.0, 397.0)
            .gap(padding)
            .child(
                view()
                    .pt(px(inset.0 + 24.0))
                    .items_center()
                    .child(
                        view()
                            .size(px(194.0))
                            .rounded(px(14.0))
                            .bg(rgb(0xffffff))
                            .border(px(1.0))
                            .border_color(border)
                            .items_center()
                            .justify_center()
                            .child(
                                canvas(
                                    Painter::new()
                                        .scale(160.0 / 29.0, 160.0 / 29.0)
                                        .fill_style_from_view(SvgPaint::CurrentColor)
                                        .fill_svg(DEMO_QR),
                                )
                                .size(px(160.0))
                                .text_color(rgb(0x000000))
                                .accessibility_elements_hidden(true),
                            ),
                    ),
            )
            .child(
                view()
                    .px(inset)
                    .items_center()
                    .gap_1()
                    .child(
                        style
                            .title("Scan to connect your mobile device")
                            .line_height(px(22.0 * style.scale))
                            .text_center(),
                    )
                    .child(
                        style
                            .muted("Open the Ledger mobile app and scan this code to link your device.")
                            .line_height(px(20.0 * style.scale))
                            .when(nova_default, |description| description.translate_y(px(-1.0)))
                            .text_center(),
                    ),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pb(inset)
                    .bg(style.color(style.palette.muted).opacity(0.5))
                    .child(
                        Button::new(move || if used.get() { "Ready" } else { "Got it" })
                            .variant(ButtonVariant::Secondary)
                            .style_with(move |s| {
                                s.h(height).rounded(radius).bg(secondary).text_color(foreground)
                            })
                            .on_press(move || {
                                used.set(true);
                                announce_for_accessibility("Demo QR code acknowledged.");
                            })
                            .w_full(),
                    ),
            )
    }

    pub(super) fn dividend_income(&self) -> View {
        let holdings = [
            (
                "Vanguard VIG",
                "450 Shares",
                "$1,842.10",
                [380.0, 420.0, 390.0, 652.0],
            ),
            (
                "S&P 500 VOO",
                "112 Shares",
                "$928.40",
                [180.0, 210.0, 320.0, 218.0],
            ),
            (
                "Apple AAPL",
                "85 Shares",
                "$340.00",
                [60.0, 70.0, 120.0, 90.0],
            ),
            (
                "Realty Income",
                "320 Shares",
                "$1,139.50",
                [240.0, 260.0, 280.0, 360.0],
            ),
        ];
        let style = self.0;
        let desktop = dashboard_desktop();
        let nova_default = style.specimen.uses_card_ring && style.scale == 1.0;
        let rtl = style.direction == LayoutDirection::Rtl;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let muted = style.color(style.palette.muted);
        let radius = style.button_radius;
        let scale = style.scale;
        let line = px(20.0 * scale);
        self.shell("create-dividend-income-card", 427.0, 427.0)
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
                            .gap_1()
                            .child(
                                style.title("Q2 Dividend Income")
                                    .line_height(px(22.0 * scale))
                                    .when(desktop, |title| title.translate_y(px(1.0))),
                            )
                            .child(
                                style
                                    .muted("Quarterly dividend payouts across your portfolio holdings.")
                                    .line_height(line),
                            ),
                    )
                    .child(
                        view()
                            .size(px(28.0))
                            .flex_shrink_0()
                            .items_center()
                            .justify_center()
                            .rounded(px((radius.0 - 2.0).max(0.0)))
                            .bg(muted)
                            .child(Self::line_icon("M6 6l12 12 M18 6 6 18", 16.0)),
                    ),
            )
            .child(
                view()
                    .px(inset)
                    .pb(inset)
                    .when(!desktop, |holdings| holdings.translate_y(px(-1.0)))
                    .gap(padding)
                    .children(holdings.into_iter().enumerate().map(|(index, (name, shares, amount, bars))| {
                        let chart_height = if name == "Vanguard VIG" { 26.08 } else { 32.0 };
                        let amount_width = if amount.contains(',') { 71.0 } else { 58.16 };
                        self.tile()
                            .h(px(66.25))
                            .bg(muted.opacity(0.5))
                            .flex_row()
                            .items_center()
                            .px(px(13.0))
                            .gap(px(10.0))
                            .child(
                                view()
                                    .flex_1()
                                    .min_w(px(0.0))
                                    .gap_1()
                                    .child(text(name).text_sm().line_height(line).font_weight(FontWeight::MEDIUM))
                                    .child(style.muted(shares).line_height(line)),
                            )
                            .child(desktop.then(|| {
                                view()
                                    .w(px(96.0))
                                    .h(px(32.0))
                                    .flex_shrink_0()
                                    .justify_end()
                                    .px(px(3.0))
                                    .child(self.bar_row(&bars, chart_height).when(nova_default, |chart| {
                                        chart
                                            .translate_x(px(if rtl { -1.0 } else { 1.0 }))
                                            .when(index < 2, |chart| chart.translate_y(px(1.0)))
                                    }))
                            }))
                            .child(desktop.then(|| {
                                text(amount)
                                    .min_w(px(amount_width * scale))
                                    .when(rtl, |amount| amount.text_left())
                                    .when(!rtl, |amount| amount.text_right())
                                    .text_sm()
                                    .line_height(line)
                                    .tabular_nums()
                                    .font_weight(FontWeight::SEMIBOLD)
                            }))
                    })),
            )
    }

    pub(super) fn index_investing(&self) -> View {
        let style = self.0;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let desktop = dashboard_desktop();
        let nova_default = style.specimen.uses_card_ring && style.scale == 1.0;
        let title_baseline = px(if nova_default && desktop { 1.0 } else { 0.0 });
        let body_baseline = px(if nova_default && !desktop { -1.0 } else { 0.0 });
        self.shell("create-index-investing-card", 242.5, 265.25)
            .px(inset)
            .pt(inset)
            .pb(inset)
            .child(
                view()
                    .gap_1()
                    .child(
                        style
                            .title("Dollar-Cost Averaging")
                            .line_height(px(22.0 * style.scale))
                            .translate_y(title_baseline),
                    )
                    .child(
                        style
                            .muted("A strategy for building wealth over time.")
                            .line_height(px(20.0 * style.scale))
                            .translate_y(body_baseline),
                    ),
            )
            .child(
                style
                    .muted("")
                    .mt(px(padding.0 + 12.0))
                    .line_height(px(22.75 * style.scale))
                    .translate_y(body_baseline)
                    .child(text("Over time").underline().underline_offset(px(4.0)))
                    .child(text(", this smooths out the average cost of your investments. When prices drop, your fixed amount buys more shares. When prices rise, you buy fewer. The result is a lower average cost per share compared to lump-sum investing during volatile periods.")),
            )
    }

    pub(super) fn syncing_state(&self) -> View {
        let style = self.0;
        let scale = style.scale;
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let desktop = dashboard_desktop();
        let cancelled = signal(false);
        self.shell("create-syncing-state-card", 233.5, 233.5)
            .items_center()
            .justify_center()
            .p(px((style.specimen.padding - 1.0).max(0.0)))
            .gap(px(style.specimen.padding))
            .child(
                self.tile()
                    .size(px(32.0))
                    .flex_shrink_0()
                    .items_center()
                    .justify_center()
                    .when(nova_default && !desktop, |tile| tile.translate_y(px(1.0)))
                    .child(when(move || !cancelled.get(), || Spinner::new().decorative())),
            )
            .child(
                view()
                    .items_center()
                    .gap_2()
                    .child(
                        text(move || {
                            if cancelled.get() {
                                "Sync paused"
                            } else {
                                "Syncing your accounts"
                            }
                        })
                        .font_family(style.body.to_owned())
                        .font_weight(FontWeight::MEDIUM)
                        .text_size(px(style.specimen.body_size * scale))
                        .line_height(px(20.0 * scale))
                        .when(nova_default, |title| {
                            title
                                .font_family(style.heading.to_owned())
                                .letter_spacing(px(-0.025 * style.specimen.body_size))
                        })
                        .when(nova_default && desktop, |title| title.translate_y(px(-1.0)))
                        .text_center()
                        .accessibility_live_region(|| LiveRegion::Polite),
                    )
                    .child(
                        text(move || {
                            if cancelled.get() {
                                "The preview stopped syncing your transactions."
                            } else {
                                "We're pulling in your latest transactions. This usually takes a few seconds."
                            }
                        })
                        .font_family(style.body.to_owned())
                        .text_color(style.color(style.palette.muted_foreground))
                        .style_when(move || !cancelled.get(), move |s| {
                            s.max_w(px(280.0 * scale))
                        })
                        .text_size(px(style.specimen.body_size * scale))
                        .line_height(px(22.75 * scale))
                        .when(nova_default && desktop, |body| body.translate_y(px(-1.0)))
                        .text_center()
                        .text_pretty(),
                    ),
            )
            .child(
                self.outline("Cancel")
                    .style_with(move |s| {
                        let s = s.px(px(10.0));
                        if nova_default { s.translate_y(px(-1.0)) } else { s }
                    })
                    .on_press(move || cancelled.set(true)),
            )
    }

    pub(super) fn preferences(&self) -> View {
        let style = self.0;
        let selected = self.1.preferences_currency;
        let public = self.1.public_statistics;
        let email = self.1.email_notifications;
        let notice = signal("");
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let scale = style.scale;
        let size = px(style.specimen.body_size * scale);
        let line = px(20.0 * scale);
        let border = style.color(style.palette.input);
        let ring = style.color(style.palette.ring);
        let muted = style.color(style.palette.muted_foreground);
        let muted_surface = style.color(style.palette.muted);
        let footer = muted_surface.opacity(0.5);
        let radius = style.button_radius;
        let clear = hsla(0.0, 0.0, 0.0, 0.0);
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let footer_text_inset = px(if nova_default { 2.0 } else { 0.0 });
        let save_edge = if nova_default {
            style.color(style.palette.card).blend(footer)
        } else {
            clear
        };
        let fill = if style.dark {
            border.opacity(0.3)
        } else {
            clear
        };
        let text_baseline = px(-1.0);
        let reset_fill = if style.dark {
            fill
        } else {
            style.color(style.palette.background)
        };
        let label = |name| {
            text(name)
                .translate_y(text_baseline)
                .text_size(size)
                .line_height(px(14.0 * scale))
                .font_weight(FontWeight::MEDIUM)
        };
        let separator = || {
            if padding.0 == 32.0 {
                view().h(px(20.0))
            } else {
                view().h(px(28.0)).justify_center().child(self.line())
            }
        };
        let setting = |title, detail, checked: Signal<bool>| {
            view()
                .flex_row()
                .items_start()
                .gap_2()
                .child(
                    view()
                        .flex_1()
                        .min_w(px(0.0))
                        .gap(px(2.0))
                        .child(label(title))
                        .child(style.muted(detail).line_height(px(21.0 * scale))),
                )
                .child(self.setting_switch(title, Some(detail), checked))
        };
        let options = CURRENCIES.iter().fold(
            SelectContent::new().classes(style.menu.popup_class(), style.menu.select_row_class()),
            |options, currency| options.item(SelectItem::new(currency.code, currency.label)),
        );
        let trigger = view()
            .h(px(style.specimen.button_height))
            .ps(px(10.0))
            .pe(px(8.0))
            .items_center()
            .flex_row()
            .gap(px(14.0))
            .border(px(1.0))
            .border_color(border)
            .rounded(radius)
            .bg(fill)
            .focus_visible(move |s| {
                s.border_color(ring)
                    .ring(px(3.0))
                    .ring_color(ring.opacity(0.3))
            })
            .child(
                text(move || {
                    selected.with(|code| {
                        CURRENCIES
                            .iter()
                            .find(|currency| Some(currency.code) == code.as_deref())
                            .map_or("Choose a currency", |currency| currency.label)
                    })
                })
                .flex_1()
                .min_w(px(0.0))
                .text_size(size)
                .line_height(line)
                .translate_y(text_baseline)
                .truncate(),
            )
            .child(Self::line_icon("m6 9 6 6 6-6", 16.0).text_color(muted));
        self.shell("create-preferences-card", 405.0, 405.0)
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
                            .gap_1()
                            .child(style.title("Preferences").line_height(px(22.0 * scale)))
                            .child(
                                style
                                    .muted("Manage your account settings and notifications.")
                                    .line_height(line)
                                    .translate_y(text_baseline),
                            ),
                    )
                    .child(
                        view()
                            .size(px(28.0))
                            .rounded(px((radius.0 - 2.0).max(0.0)))
                            .bg(muted_surface)
                            .items_center()
                            .justify_center()
                            .accessibility_elements_hidden(true)
                            .child(Self::line_icon("M6 6l12 12 M18 6 6 18", 16.0)),
                    ),
            )
            .child(
                view()
                    .px(inset)
                    .pb(padding)
                    .child(
                        view().gap_2().child(label("Default Currency")).child(
                            Select::new(
                                "Default Currency",
                                SelectTrigger::new(SelectValue::new("Default Currency"))
                                    .surface(trigger),
                                options,
                            )
                            .value(selected),
                        ),
                    )
                    .child(separator())
                    .child(setting(
                        "Public Statistics",
                        "Allow others to see your total stream count and listening activity",
                        public,
                    ))
                    .child(separator())
                    .child(setting(
                        "Email Notifications",
                        "Monthly royalty reports and distribution updates",
                        email,
                    )),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pb(inset)
                    .gap_2()
                    .bg(footer)
                    .child(
                        view()
                            .flex_row()
                            .justify_between()
                            .child(
                                self.outline("Reset")
                                    .style_with(move |s| {
                                        s.w(px(59.64))
                                            .bg(reset_fill)
                                            .border_color(border)
                                            .pb(footer_text_inset)
                                    })
                                    .on_press(move || {
                                        selected.set(Some(SharedString::from("USD")));
                                        public.set(true);
                                        email.set(true);
                                        notice.set("");
                                    }),
                            )
                            .child(
                                style
                                    .button("Save Preferences")
                                    .style_with(move |s| {
                                        s.px(px(10.0)).pb(footer_text_inset).border_color(save_edge)
                                    })
                                    .on_press(move || notice.set("Preferences saved")),
                            ),
                    )
                    .child(when(
                        move || !notice.get().is_empty(),
                        move || {
                            text(move || notice.get())
                                .text_xs()
                                .accessibility_live_region(|| LiveRegion::Polite)
                        },
                    )),
            )
    }

    pub(super) fn savings_progress(&self) -> View {
        let style = self.0;
        let saved = style.color(style.palette.chart_2);
        let remaining = style.color(style.palette.chart_1);
        let inset = px((style.specimen.padding - 1.0).max(0.0));
        let nova_default = style.specimen.uses_card_ring && style.scale == 1.0;
        let start = if style.direction == LayoutDirection::Rtl {
            -1.0
        } else {
            1.0
        };
        let chart_x = px(if nova_default { 0.0 } else { start });
        let footer_value_x = px(if dashboard_desktop() || nova_default {
            start
        } else {
            start * 2.0
        });
        let statistic = |label, value: &'static str| {
            view()
                .flex_row()
                .w_full()
                .items_center()
                .justify_between()
                .py_3()
                .child(
                    style
                        .muted(label)
                        .line_height(px(20.0 * style.scale))
                        .translate_x(chart_x)
                        .translate_y(px(-1.0)),
                )
                .child(
                    text(value)
                        .translate_x(footer_value_x)
                        .translate_y(px(-1.0))
                        .text_size(px(style.specimen.body_size * style.scale))
                        .line_height(px(20.0 * style.scale))
                        .style_when(value.starts_with('$'), |s| s.tabular_nums())
                        .font_weight(FontWeight::SEMIBOLD),
                )
        };
        self.shell("create-savings-progress-card", 419.0, 419.0)
            .child(
                view().h(px(251.0)).items_center().justify_center().child(
                    view()
                        .size(px(190.0))
                        .translate_x(chart_x)
                        .translate_y(px(-1.0))
                        .relative()
                        .items_center()
                        .justify_center()
                        .child(
                            canvas(
                                Painter::new()
                                    .stroke_style_from_view(SvgPaint::Color(remaining.into()))
                                    .line_width(25.0)
                                    .begin_path()
                                    .arc(95.0, 95.0, 82.5, 0.0, std::f32::consts::TAU)
                                    .stroke()
                                    .stroke_style_from_view(SvgPaint::Color(saved.into()))
                                    .begin_path()
                                    .arc(
                                        95.0,
                                        95.0,
                                        82.5,
                                        -std::f32::consts::FRAC_PI_2,
                                        std::f32::consts::TAU * 0.55,
                                    )
                                    .stroke(),
                            )
                            .absolute()
                            .inset_0()
                            .size(px(190.0))
                            .accessibility_elements_hidden(true),
                        )
                        .child(
                            text("$24,000")
                                .translate_y(px(-2.0))
                                .text_size(px(24.0 * style.scale))
                                .line_height(px(24.0))
                                .font_weight(FontWeight::BOLD),
                        )
                        .child(
                            style
                                .muted("80% of $30,000")
                                .translate_y(px(-2.0))
                                .text_size(px(12.0 * style.scale))
                                .line_height(px(24.0)),
                        ),
                ),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pb(inset)
                    .bg(style.color(style.palette.muted).opacity(0.5))
                    .child(statistic("Projected Finish", "October 2024"))
                    .child(self.line())
                    .child(statistic("Monthly Average", "$1,250"))
                    .child(self.line())
                    .child(statistic("Top Contributor", "Auto-Transfer")),
            )
    }

    pub(super) fn kitchen_island(&self) -> View {
        let style = self.0;
        let enabled = self.1.kitchen_enabled;
        let sliders = self.1.kitchen_values;
        let scene = self.1.kitchen_scene;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let scale = style.scale;
        let size = px(style.specimen.body_size * scale);
        let line = px(20.0 * scale);
        let radius = style.button_radius;
        let border = style.color(style.palette.border);
        let muted = style.color(style.palette.muted);
        let primary = style.color(style.palette.primary);
        let ring = style.color(style.palette.ring);
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let disabled = move || !enabled.get();
        let rail_class = format!("h-1 rounded-full bg-[{}]", muted.to_hex());
        let range_class = format!("rounded-full bg-[{}]", primary.to_hex());
        let thumb_class = format!(
            "size-3 rounded-full border border-[{}] bg-[#ffffff] focus-visible:ring-2 focus-visible:ring-[{}] disabled:opacity-50",
            primary.opacity(0.35).to_hex(),
            ring.to_hex(),
        );
        let scenes = [
            ("Cooking", 77.64, [90.0, 70.0, 30.0, 0.0]),
            ("Dining", 64.69, [50.0, 40.0, 20.0, 60.0]),
            ("Nightlight", 86.91, [15.0, 20.0, 0.0, 80.0]),
            ("Focus", 62.25, [100.0, 85.0, 0.0, 0.0]),
        ];
        let controls = [
            (
                "Brightness",
                "M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0z",
            ),
            (
                "Color Temp",
                "M14 14.76V4a2 2 0 1 0-4 0v10.76a4 4 0 1 0 4 0z M12 12v5",
            ),
            (
                "Volume",
                "M11 5 6 9H3v6h3l5 4V5z M15 9a4 4 0 0 1 0 6m3-9a8 8 0 0 1 0 12",
            ),
            (
                "Fade",
                "M10 2h4m4 4 2-2m-8 5v4m8 1a8 8 0 1 1-16 0 8 8 0 1 1 16 0z",
            ),
        ];

        self.shell("create-kitchen-island-card", 337.0, 373.0)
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
                            .gap_1()
                            .child(style.title("Kitchen Island").line_height(px(22.0 * scale)))
                            .child(
                                style
                                    .muted("Hue Color Ambient")
                                    .line_height(line)
                                    .when(nova_default, |label| label.translate_y(px(-1.0))),
                            ),
                    )
                    .child(self.setting_switch("Kitchen Island power", None, enabled)),
            )
            .child(
                view()
                    .px(inset)
                    .pb(inset)
                    .gap(padding)
                    .child(
                        view()
                            .flex_row()
                            .flex_wrap()
                            .gap_1()
                            .when(nova_default, |presets| presets.translate_y(px(-1.0)))
                            .children(scenes.into_iter().enumerate().map(
                                |(i, (label, width, values))| {
                                    let selected = move || scene.get() == i;
                                    view()
                                        .role(AccessibilityRole::Button)
                                        .label(label)
                                        .focusable(enabled)
                                        .disabled(disabled)
                                        .accessibility_state(move || AccessibilityState {
                                            pressed: Some(if selected() {
                                                CheckboxState::True
                                            } else {
                                                CheckboxState::False
                                            }),
                                            disabled: disabled(),
                                            ..Default::default()
                                        })
                                        .on_press(move || {
                                            scene.set(i);
                                            for (slider, value) in sliders.into_iter().zip(values) {
                                                slider.set([value]);
                                            }
                                        })
                                        .style_when(selected, move |s| s.bg(muted))
                                        .style_when(disabled, |s| s.opacity(0.5))
                                        .focus_visible(move |s| s.ring(px(2.0)).ring_color(ring))
                                        .w(px(width))
                                        .h(px(style.specimen.button_height))
                                        .flex_shrink_0()
                                        .rounded(radius)
                                        .border(px(1.0))
                                        .border_color(border)
                                        .items_center()
                                        .justify_center()
                                        .child(
                                            text(label)
                                                .text_size(size)
                                                .line_height(line)
                                                .font_weight(FontWeight::MEDIUM),
                                        )
                                },
                            )),
                    )
                    .child(
                        view()
                            .gap(px(10.0))
                            .children(controls.into_iter().zip(sliders).map(
                                |((label, path), value)| {
                                    view()
                                    .flex_row()
                                    .items_center()
                                    .gap(px(10.0))
                                    .min_h(px(41.25))
                                    .px(px(12.0))
                                    .py(px(6.0))
                                    .border(px(1.0))
                                    .rounded(radius)
                                    .border_color(border)
                                    .child(Self::line_icon(path, 16.0))
                                    .child(
                                        view().flex_1().min_w(px(0.0)).child(
                                            text(label)
                                                .text_size(size)
                                                .line_height(px(19.25 * scale))
                                                .font_weight(FontWeight::MEDIUM),
                                        ),
                                    )
                                    .child(
                                        view()
                                            .flex_1()
                                            .min_w(px(0.0))
                                            .style_when(disabled, |s| s.opacity(0.5))
                                            .child(
                                                slider()
                                                    .value(move || {
                                                        Some(SliderValue::Single(value.get()[0]))
                                                    })
                                                    .on_change(move |next: &SliderValue| {
                                                        value.set([next.end()])
                                                    })
                                                    .accessibility_label(label)
                                                    .disabled(disabled)
                                                    .track_class(
                                                        "h-6 min-w-0 w-full px-1.5 justify-center",
                                                    )
                                                    .indicator_class(rail_class.clone())
                                                    .range_class(range_class.clone())
                                                    .thumb_class(thumb_class.clone()),
                                            ),
                                    )
                                },
                            )),
                    ),
            )
    }

    pub(super) fn sidebar_nav(&self) -> View {
        let style = self.0;
        let accent = style.color(style.palette.sidebar_accent);
        let accent_foreground = style.color(style.palette.sidebar_accent_foreground);
        let foreground = style.color(style.palette.sidebar_foreground);
        let border = style.color(style.palette.sidebar_border);
        let heading_color = foreground.opacity(0.7);
        let start = if style.direction == LayoutDirection::Rtl {
            -1.0
        } else {
            1.0
        };
        let heading_shift = px(start);
        let item_shift = px(if dashboard_desktop() { start } else { 0.0 });
        let text_baseline = px(-1.0);
        let radius = px((style.button_radius.0 - 2.0).max(0.0));
        let label_size = px(12.0 * style.scale);
        let text_size = px(style.specimen.body_size * style.scale);
        let overview = signal("Dashboard");
        let account = signal("Billing");

        let group = |heading: &'static str,
                     entries: &[(&'static str, &'static str)],
                     selection: Signal<&'static str>| {
            view()
                .child(
                    view().h(px(32.0)).px_2().justify_center().child(
                        style
                            .muted(heading)
                            .text_color(heading_color)
                            .font_weight(FontWeight::MEDIUM)
                            .translate_x(heading_shift)
                            .translate_y(text_baseline)
                            .text_size(label_size)
                            .line_height(px(16.0)),
                    ),
                )
                .children(entries.iter().map(|&(label, path)| {
                    let selected = move || selection.get() == label;
                    view()
                        .role(AccessibilityRole::Button)
                        .label(label)
                        .focusable(true)
                        .accessibility_state(move || AccessibilityState {
                            pressed: Some(if selected() {
                                nsh_core::Checked::True
                            } else {
                                nsh_core::Checked::False
                            }),
                            ..Default::default()
                        })
                        .on_press(move || selection.set(label))
                        .flex_row()
                        .items_center()
                        .h(px(32.0))
                        .rounded(radius)
                        .px_2()
                        .gap_2()
                        .text_color(foreground)
                        .hover(move |s| s.bg(accent).text_color(accent_foreground))
                        .focus_visible(move |s| s.ring(px(2.0)).ring_color(border))
                        .style_when(selected, move |s| {
                            s.bg(accent).text_color(accent_foreground)
                        })
                        .child(Self::line_icon(path, 16.0).translate_x(item_shift))
                        .child(
                            text(label)
                                .min_w(px(0.0))
                                .text_size(text_size)
                                .line_height(px(20.0))
                                .translate_x(item_shift)
                                .translate_y(text_baseline)
                                .font_weight(FontWeight::NORMAL)
                                .style_when(selected, |s| s.font_weight(FontWeight::MEDIUM))
                                .truncate(),
                        )
                }))
        };

        let rail = |id, main, secondary| {
            style
                .card(id)
                .min_w(px(0.0))
                .w(px(0.0))
                .flex_1()
                .px(px(7.0))
                .pt(px(7.0))
                .pb(px(7.0))
                .child(main)
                .child(self.line().my_1())
                .child(secondary)
        };

        view()
            .test_id("create-sidebar-nav-card")
            .w_full()
            .flex_shrink_0()
            .when(dashboard_desktop(), |card| card.translate_x(px(-start)))
            .flex_row()
            .gap_6()
            .child(rail(
                "create-sidebar-overview",
                group(
                    "Overview",
                    &[
                        ("Dashboard", "M4 3h5a1 1 0 0 1 1 1v7a1 1 0 0 1 -1 1h-5a1 1 0 0 1 -1 -1v-7a1 1 0 0 1 1 -1z M15 3h5a1 1 0 0 1 1 1v3a1 1 0 0 1 -1 1h-5a1 1 0 0 1 -1 -1v-3a1 1 0 0 1 1 -1z M15 12h5a1 1 0 0 1 1 1v7a1 1 0 0 1 -1 1h-5a1 1 0 0 1 -1 -1v-7a1 1 0 0 1 1 -1z M4 16h5a1 1 0 0 1 1 1v3a1 1 0 0 1 -1 1h-5a1 1 0 0 1 -1 -1v-3a1 1 0 0 1 1 -1z"),
                        ("Transactions", "M8 3 4 7l4 4 M4 7h16 m16 21 4-4-4-4 M20 17H4"),
                        ("Investments", "M22 7 13.5 15.5 8.5 10.5 2 17 M16 7 22 7 22 13"),
                        ("Accounts", "M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2 M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2 M10 6h4 M10 10h4 M10 14h4 M10 18h4"),
                        ("Spending", "M21 12c.552 0 1.005-.449.95-.998a10 10 0 0 0-8.953-8.951c-.55-.055-.998.398-.998.95v8a1 1 0 0 0 1 1z M21.21 15.89A10 10 0 1 1 8 2.83"),
                    ],
                    overview,
                ),
                group(
                    "Planning",
                    &[
                        ("Goals", "M22 12a10 10 0 1 0 -20 0a10 10 0 1 0 20 0z M18 12a6 6 0 1 0 -12 0a6 6 0 1 0 12 0z M14 12a2 2 0 1 0 -4 0a2 2 0 1 0 4 0z"),
                        ("Budget", "M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1 M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"),
                        ("Reports", "M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z M14 2v4a2 2 0 0 0 2 2h4 M8 18v-2 M12 18v-4 M16 18v-6"),
                        ("Documents", "M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z M14 2v4a2 2 0 0 0 2 2h4 M10 9H8 M16 13H8 M16 17H8"),
                    ],
                    overview,
                ),
            ))
            .child(rail(
                "create-sidebar-account",
                group(
                    "Account",
                    &[
                        ("Profile", "M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2 M16 7a4 4 0 1 0 -8 0a4 4 0 1 0 8 0z"),
                        ("Billing", "M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1 -2 2h-16a2 2 0 0 1 -2 -2v-10a2 2 0 0 1 2 -2z M2 10L22 10"),
                        ("Notifications", "M10.268 21a2 2 0 0 0 3.464 0 M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"),
                        ("Security", "M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"),
                        ("Appearance", "m14.622 17.897-10.68-2.913 M18.376 2.622a1 1 0 1 1 3.002 3.002L17.36 9.643a.5.5 0 0 0 0 .707l.944.944a2.41 2.41 0 0 1 0 3.408l-.944.944a.5.5 0 0 1-.707 0L8.354 7.348a.5.5 0 0 1 0-.707l.944-.944a2.41 2.41 0 0 1 3.408 0l.944.944a.5.5 0 0 0 .707 0z M9 8c-1.804 2.71-3.97 3.46-6.583 3.948a.507.507 0 0 0-.302.819l7.32 8.883a1 1 0 0 0 1.185.204C12.735 20.405 16 16.792 16 15"),
                    ],
                    account,
                ),
                group(
                    "Support",
                    &[
                        ("Help Center", "M22 12a10 10 0 1 0 -20 0a10 10 0 1 0 20 0z M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3 M12 17h.01"),
                        ("Contact Us", "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"),
                        ("Documentation", "M12 7v14 M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"),
                        ("Status", "M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"),
                    ],
                    account,
                ),
            ))
    }

    pub(super) fn faq(&self) -> View {
        const CATEGORIES: [&str; 3] = ["General", "Billing", "Goals"];
        let category = signal(0usize);
        let panel = element_ref();
        let question = signal(Some(0usize));
        let data = [
            [
                (
                    "How secure is my financial data with Ledger?",
                    "We use bank-level AES-256 encryption, SOC 2 Type II certified infrastructure, and never store your credentials. All connections use read-only access tokens. We are a SEC registered investment advisor.",
                ),
                (
                    "How do I connect my bank or investment accounts?",
                    "Go to Settings > Linked Accounts and search for your institution. We support over 12,000 banks and brokerages via Plaid and MX.",
                ),
                (
                    "Can I export my data for tax purposes?",
                    "Yes. Navigate to Reports > Tax Export to download a CSV or PDF summary of your transactions, dividends, and capital gains for any tax year.",
                ),
            ],
            [
                (
                    "What is the difference between Basic and Pro pricing tiers?",
                    "Basic includes budgeting, goal tracking, and up to 3 linked accounts. Pro adds unlimited accounts, dividend tracking, portfolio analysis, and priority support.",
                ),
                (
                    "How do I cancel my subscription?",
                    "Go to Settings > Billing > Manage Plan and click Cancel. Your access continues until the end of your current billing period.",
                ),
                (
                    "Do you offer a free trial?",
                    "Yes. All new accounts start with a 14-day Pro trial. No credit card required.",
                ),
            ],
            [
                (
                    "How do I set up a custom financial goal?",
                    "Click New Goal from the Savings Targets card. Choose a category, set a target amount and date, and we'll calculate the monthly contribution needed.",
                ),
                (
                    "Can I track multiple goals at once?",
                    "Yes. Pro accounts can track unlimited goals. Basic accounts support up to 3 active goals.",
                ),
                (
                    "How are monthly contributions calculated?",
                    "We divide the remaining amount by the number of months until your target date, adjusted for your current savings rate and any auto-transfer schedules.",
                ),
            ],
        ];
        let style = self.0;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let radius = style.button_radius;
        let tab_radius = px((radius.0 - 2.0).max(0.0));
        let font_size = px(style.specimen.body_size * style.scale);
        let line = px(20.0 * style.scale);
        let rtl = style.direction == LayoutDirection::Rtl;
        let optical_x = if dashboard_desktop() { 1.0 } else { 0.0 };
        let optical_x = if rtl { -optical_x } else { optical_x };
        let title_x = px(optical_x + if rtl { -1.0 } else { 1.0 });
        let content_x = px(optical_x);
        let text_y = px(-1.0);
        let tabs_shadow = !style.dark;
        let height = px(style.specimen.button_height);
        let foreground = style.color(style.palette.foreground);
        let muted = style.color(style.palette.muted_foreground);
        let border = style.color(style.palette.border);
        let input = style.color(style.palette.input);
        let background = style.color(style.palette.background);
        let tab_fill = if style.dark {
            input.opacity(0.3)
        } else {
            background
        };
        let inactive = if style.dark {
            muted
        } else {
            foreground.opacity(0.6)
        };
        let active_border = if style.dark {
            input
        } else {
            hsla(0.0, 0.0, 0.0, 0.0)
        };

        self.shell("create-faq-card", 375.0, 435.0)
            .when(dashboard_desktop(), |card| card.translate_x(px(-optical_x)))
            .justify_between()
            .child(
                view()
                    .px(inset)
                    .pt(inset)
                    .pb(padding)
                    .gap_2()
                    .child(
                        tabs()
                            .accessibility_label("FAQ category")
                            .orientation(Axis::Horizontal)
                            .h(px(32.0))
                            .p(px(3.0))
                            .flex_row()
                            .items_center()
                            .rounded(radius)
                            .bg(style.color(style.palette.muted))
                            .children(CATEGORIES.into_iter().enumerate().map(|(index, label)| {
                                let selected = move || category.get() == index;
                                tab()
                                    .accessibility_label(label)
                                    .selected(selected)
                                    .accessibility_controls(move || selected().then_some(panel))
                                    .on_press(move || {
                                        if !selected() {
                                            category.set(index);
                                            question.set(Some(0));
                                        }
                                    })
                                    .flex_1()
                                    .h(px(25.0))
                                    .border(px(1.0))
                                    .border_color(hsla(0.0, 0.0, 0.0, 0.0))
                                    .rounded(tab_radius)
                                    .items_center()
                                    .justify_center()
                                    .text_color(inactive)
                                    .focus_visible(move |s| s.ring(px(2.0)).ring_color(input))
                                    .style_when(selected, move |s| {
                                        let s = s
                                            .bg(tab_fill)
                                            .border_color(active_border)
                                            .text_color(foreground);
                                        if tabs_shadow { s.shadow_xs() } else { s }
                                    })
                                    .child(
                                        text(label)
                                            .translate_x(content_x)
                                            .translate_y(text_y)
                                            .text_size(font_size)
                                            .line_height(line)
                                            .font_weight(FontWeight::MEDIUM),
                                    )
                            })),
                    )
                    .child(
                        view()
                            .role(AccessibilityRole::TabPanel)
                            .element_ref(&panel)
                            .label(move || CATEGORIES[category.get()])
                            .child(dynamic(move || {
                                view().children(data[category.get()].into_iter().enumerate().map(
                                    |(index, (title, answer))| {
                                        let expanded = move || question.get() == Some(index);
                                        let chevron = |path: &str| {
                                            Painter::new()
                                                .stroke_style_from_view(SvgPaint::CurrentColor)
                                                .line_width(1.5)
                                                .line_cap(LineCap::Round)
                                                .line_join(LineJoin::Round)
                                                .stroke_svg(path)
                                        };
                                        let up = chevron("M4 9l4-4 4 4");
                                        let down = chevron("M4 6l4 4 4-4");
                                        view()
                                            .when(index < 2, |row| {
                                                row.border_b(px(1.0)).border_color(border)
                                            })
                                            .child(
                                                view()
                                                    .role(AccessibilityRole::Button)
                                                    .label(title)
                                                    .focusable(true)
                                                    .on_press(move || {
                                                        question.set(if expanded() {
                                                            None
                                                        } else {
                                                            Some(index)
                                                        });
                                                    })
                                                    .accessibility_state(move || {
                                                        AccessibilityState {
                                                            expanded: Some(expanded()),
                                                            ..Default::default()
                                                        }
                                                    })
                                                    .focus_visible(move |s| {
                                                        s.ring(px(2.0)).ring_color(input)
                                                    })
                                                    .flex_row()
                                                    .items_start()
                                                    .gap_3()
                                                    .py(px(11.0))
                                                    .child(
                                                        text(title)
                                                            .flex_1()
                                                            .min_w(px(0.0))
                                                            .translate_x(title_x)
                                                            .translate_y(text_y)
                                                            .text_size(font_size)
                                                            .line_height(line)
                                                            .font_weight(FontWeight::MEDIUM),
                                                    )
                                                    .child(
                                                        view()
                                                            .size(px(16.0))
                                                            .when(rtl, |icon| icon.ml(px(1.0)))
                                                            .when(!rtl, |icon| icon.mr(px(1.0)))
                                                            .flex_shrink_0()
                                                            .text_color(muted)
                                                            .accessibility_elements_hidden(true)
                                                            .child(when(expanded, move || {
                                                                canvas(up.clone()).size(px(16.0))
                                                            }))
                                                            .child(when(
                                                                move || !expanded(),
                                                                move || {
                                                                    canvas(down.clone())
                                                                        .size(px(16.0))
                                                                },
                                                            )),
                                                    ),
                                            )
                                            .child(when(expanded, move || {
                                                text(answer)
                                                    .translate_x(content_x)
                                                    .translate_y(text_y)
                                                    .text_size(font_size)
                                                    .line_height(line)
                                                    .pb(px(10.0))
                                            }))
                                    },
                                ))
                            })),
                    ),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pb(inset)
                    .bg(style.color(style.palette.muted).opacity(0.5))
                    .child(
                        view()
                            .role(AccessibilityRole::Button)
                            .label("Contact Support")
                            .focusable(true)
                            .focus_visible(move |s| s.ring(px(2.0)).ring_color(input))
                            .w_full()
                            .h(height)
                            .rounded(radius)
                            .border(px(1.0))
                            .border_color(input)
                            .bg(tab_fill)
                            .items_center()
                            .justify_center()
                            .child(
                                text("Contact Support")
                                    .translate_x(content_x)
                                    .translate_y(text_y)
                                    .text_color(foreground)
                                    .text_size(font_size)
                                    .line_height(line)
                                    .font_weight(FontWeight::MEDIUM),
                            ),
                    ),
            )
    }

    pub(super) fn payments(&self) -> View {
        let style = self.0;
        let active = signal("");
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let scale = style.scale;
        let text_size = px(style.specimen.body_size * scale);
        let line = px(20.0 * scale);
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let breadcrumb_baseline = px(if nova_default { -1.0 } else { 0.0 });
        let breadcrumb_inset = px(if !nova_default {
            0.0
        } else if style.direction == LayoutDirection::Rtl {
            1.0
        } else {
            -1.0
        });
        let fill = style.color(style.palette.muted).opacity(0.5);
        let muted = style.color(style.palette.muted_foreground);
        let ring = style.color(style.palette.ring);
        let navigation = style.menu;
        let rows = [
            (
                "Change transfer limit",
                "Adjust how much you can send from your balance.",
                "m12 14 4-4 M3.34 19a10 10 0 1 1 17.32 0",
                -1.0,
            ),
            (
                "Scheduled transfers",
                "Set up a transfer to send at a later date.",
                "M8 2v4 M16 2v4 M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z M3 10h18",
                0.0,
            ),
            (
                "Direct Debits",
                "Set up and manage regular payments.",
                "m17 2 4 4-4 4 M3 11v-1a4 4 0 0 1 4-4h14 M7 22l-4-4 4-4 M21 13v1a4 4 0 0 1-4 4H3",
                -1.0,
            ),
            (
                "Recurring card payments",
                "Manage your repeated card transactions.",
                "M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8 M21 3v5h-5 M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16 M8 16H3v5",
                -1.0,
            ),
        ];
        let breadcrumb_separator = || Self::line_icon("m9 18 6-6-6-6", 14.0).text_color(muted);
        self.shell("create-payments-card", 431.0, 473.0)
            .px(inset)
            .pt(inset)
            .pb(inset)
            .gap(padding)
            .child(
                view()
                    .flex_row()
                    .items_center()
                    .gap(px(6.0))
                    .child(
                        view()
                            .role(AccessibilityRole::Button)
                            .label("Home")
                            .focusable(true)
                            .focus_visible(move |s| s.ring(px(2.0)).ring_color(ring))
                            .on_press(move || active.set("Home"))
                            .child(
                                style
                                    .muted("Home")
                                    .line_height(line)
                                    .translate_y(breadcrumb_baseline),
                            ),
                    )
                    .child(breadcrumb_separator())
                    .child(
                        menu()
                            .direction(style.direction)
                            .align(Align::Start)
                            .offset(px(4.0))
                            .margin(px(8.0))
                            .popup_class(navigation.popup_class())
                            .popup_starting_class("opacity-0")
                            .popup_ending_class("opacity-0")
                            .trigger(
                                Button::new("Account options")
                                    .accessibility_label("Account options")
                                    .variant(ButtonVariant::Ghost)
                                    .size(ButtonSize::IconSmall)
                                    .style_with(|s| s.size(px(28.0)))
                                    .icon_start(
                                        Self::line_icon("M5 12h.01m7 0h.01m7 0h.01", 16.0)
                                            .text_color(muted)
                                            .translate_x(breadcrumb_inset),
                                    )
                                    .surface(),
                            )
                            .children(["Profile", "Statements", "Documents"].map(|item| {
                                menu_item()
                                    .accessibility_label(item)
                                    .min_h(px(32.0))
                                    .px_2()
                                    .rounded(px(8.0))
                                    .text_color(navigation.foreground)
                                    .focus(move |s| {
                                        s.bg(navigation.accent)
                                            .text_color(navigation.accent_foreground)
                                    })
                                    .on_select(move || active.set(item))
                                    .child(text(item).text_sm())
                            })),
                    )
                    .child(breadcrumb_separator())
                    .child(
                        text("Payments")
                            .text_size(text_size)
                            .line_height(line)
                            .translate_x(breadcrumb_inset)
                            .translate_y(breadcrumb_baseline),
                    ),
            )
            .children(
                rows.into_iter()
                    .map(|(title, description, path, baseline)| {
                        self.tile()
                            .role(AccessibilityRole::Button)
                            .label(title)
                            .accessibility_description(description)
                            .focusable(true)
                            .focus_visible(move |s| s.ring(px(2.0)).ring_color(ring))
                            .on_press(move || active.set(title))
                            .bg(fill)
                            .flex_row()
                            .items_center()
                            .px(px(13.0))
                            .pt(px(11.0))
                            .pb(px(10.25))
                            .gap(px(10.0))
                            .child(
                                view()
                                    .self_start()
                                    .mt(px(2.0))
                                    .child(Self::line_icon(path, 16.0)),
                            )
                            .child(
                                view()
                                    .flex_1()
                                    .min_w(px(0.0))
                                    .gap_1()
                                    .child(
                                        text(title)
                                            .text_size(text_size)
                                            .line_height(px(19.25 * scale))
                                            .font_weight(FontWeight::MEDIUM),
                                    )
                                    .child(
                                        style
                                            .muted(description)
                                            .line_height(px(21.0 * scale))
                                            .when(nova_default, |copy| {
                                                copy.translate_y(px(baseline))
                                            }),
                                    ),
                            )
                            .child(Self::line_icon("m9 18 6-6-6-6", 16.0).text_color(muted))
                    }),
            )
            .child(when(
                move || !active.get().is_empty(),
                move || {
                    text(move || active.get())
                        .text_xs()
                        .accessibility_live_region(|| LiveRegion::Polite)
                },
            ))
    }

    pub(super) fn front_door(&self) -> View {
        let style = self.0;
        let stripe = style.color(style.palette.border).to_hex();
        let stripes = format!(
            "bg-[repeating-linear-gradient(45deg,transparent_0px,transparent_10px,{stripe}_10px,{stripe}_11px)]"
        );
        let nova_default = style.specimen.uses_card_ring && style.scale == 1.0;
        let muted = style.color(style.palette.muted_foreground);
        let padding = style.specimen.padding;
        let end = if style.direction == LayoutDirection::Rtl {
            -1.0
        } else {
            1.0
        };
        self.shell("create-front-door-card", 290.0, 257.0)
            .child(
                view()
                    .flex_row()
                    .items_start()
                    .pe(px(16.0))
                    .when(nova_default, |header| header.min_h(px(77.0)))
                    .child(
                        view()
                            .p(px(padding))
                            .when(nova_default, |heading| heading.ps(px(padding - 1.0)))
                            .gap_1()
                            .flex_1()
                            .child(style.title("Front Door"))
                            .child(style.muted("Smart Lock Pro").when(nova_default, |detail| {
                                detail.translate_y(px(2.0))
                            })),
                    )
                    .child(
                        view()
                            .flex_row()
                            .items_center()
                            .gap(px(6.0))
                            .pt_4()
                            .child(style.muted("Locked").when(nova_default, |status| {
                                status.translate_x(px(2.0 * end))
                            }))
                            .child(
                                Self::line_icon(
                                    "M5 11h14a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2z M7 11V7a5 5 0 0 1 10 0v4",
                                    16.0,
                                )
                                .when(nova_default, |icon| icon.translate_x(px(end)))
                                .text_color(muted),
                            ),
                    ),
            )
            .child(
                self.body()
                    .when(nova_default, |body| body.px(px(style.specimen.padding - 1.0)))
                    .flex_1()
                    .child(
                        self.tile()
                            .relative()
                            .w_full()
                            .flex_1()
                            .min_h(px(130.0))
                            .overflow_hidden()
                            .app_class(Some(SharedString::from(stripes)))
                            .child(
                                view()
                                    .absolute()
                                    .top_2()
                                    .right_2()
                                    .child(Badge::new("Live").variant(BadgeVariant::Destructive)),
                            ),
                    ),
            )
    }

    pub(super) fn buy_investment(&self) -> View {
        let style = self.0;
        let order_type = self.1.investment_order;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let scale = style.scale;
        let line = px(20.0 * scale);
        let height = px(style.specimen.button_height);
        let muted = style.color(style.palette.muted_foreground);
        let border = style.color(style.palette.input);
        let ring = style.color(style.palette.ring);
        let footer = style.color(style.palette.muted).opacity(0.5);
        let button_edge = style.color(style.palette.card).blend(footer);
        let baseline = px(-scale);
        let transparent = hsla(0.0, 0.0, 0.0, 0.0);
        let fill = if style.dark {
            border.opacity(0.3)
        } else {
            transparent
        };
        let field_label = |name| {
            text(name)
                .text_size(px(style.specimen.body_size * scale))
                .line_height(px(14.0 * scale))
                .font_weight(FontWeight::MEDIUM)
                .translate_y(baseline)
        };
        let estimate = |name, amount| {
            view()
                .flex_row()
                .justify_between()
                .gap_2()
                .child(style.muted(name).translate_y(px(scale)))
                .child(
                    text(amount)
                        .text_sm()
                        .font_weight(FontWeight::SEMIBOLD)
                        .tabular_nums()
                        .translate_y(baseline),
                )
        };
        let trigger = view()
            .h(height)
            .flex_row()
            .items_center()
            .justify_between()
            .ps(px(10.0))
            .pe(px(9.0))
            .gap_2()
            .border(px(1.0))
            .border_color(border)
            .bg(fill)
            .rounded(style.button_radius)
            .focus_visible(move |s| {
                s.border_color(ring)
                    .ring(px(3.0))
                    .ring_color(ring.opacity(0.3))
            })
            .child(
                text(move || {
                    order_type.with(|choice| match choice.as_deref() {
                        Some("limit") => "Limit Order",
                        Some("stop") => "Stop Order",
                        _ => "Market Order",
                    })
                })
                .text_size(px(style.specimen.body_size * scale))
                .line_height(line)
                .translate_y(baseline),
            )
            .child(Self::line_icon("m6 9 6 6 6-6", 16.0).text_color(muted));
        let options = SelectContent::new()
            .classes(style.menu.popup_class(), style.menu.select_row_class())
            .item(SelectItem::new("market", "Market Order"))
            .item(SelectItem::new("limit", "Limit Order"))
            .item(SelectItem::new("stop", "Stop Order"));
        let review = style.button("Review Order");
        let review = if style.specimen.uses_card_ring && scale == 1.0 {
            review.style_with(move |surface| {
                surface
                    .border(px(1.0))
                    .border_color(button_edge)
                    .pb(px(2.0))
            })
        } else {
            review
        };

        self.shell("create-buy-investment-card", 427.0, 427.0)
            .justify_between()
            .child(
                view()
                    .px(inset)
                    .pt(inset)
                    .gap(padding)
                    .child(style.title("Buy Investment").line_height(px(22.0 * scale)))
                    .child(
                        view()
                            .gap(px(20.0))
                            .child(
                                view().gap_2().child(field_label("Amount to Invest")).child(
                                    view()
                                        .h(height)
                                        .flex_row()
                                        .items_center()
                                        .pl(px(8.0))
                                        .pr(px(9.0))
                                        .gap(px(6.0))
                                        .rounded(style.button_radius)
                                        .border(px(1.0))
                                        .border_color(border)
                                        .bg(fill)
                                        .focus_within(move |s| {
                                            s.border_color(ring)
                                                .ring(px(3.0))
                                                .ring_color(ring.opacity(0.3))
                                        })
                                        .child(
                                            style
                                                .muted("$")
                                                .line_height(line)
                                                .translate_y(baseline),
                                        )
                                        .child(
                                            self.outlined_input(
                                                "Amount to Invest",
                                                self.1.investment_amount,
                                            )
                                            .border(px(0.0))
                                            .bg(transparent)
                                            .px(px(0.0))
                                            .flex_1()
                                            .placeholder("0.00"),
                                        ),
                                ),
                            )
                            .child(
                                view()
                                    .gap_2()
                                    .child(field_label("Order Type"))
                                    .child(
                                        Select::new(
                                            "Order Type",
                                            SelectTrigger::new(SelectValue::new("Order Type"))
                                                .surface(trigger),
                                            options,
                                        )
                                        .value(order_type),
                                    )
                                    .child(
                                        style
                                            .muted("Market orders execute at the current price.")
                                            .line_height(px(21.0 * scale)),
                                    ),
                            )
                            .child(
                                view()
                                    .gap_2()
                                    .child(estimate("Estimated Shares", "1.95"))
                                    .child(estimate("Buying Power", "$12,450.00")),
                            ),
                    ),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pb(inset)
                    .gap_3()
                    .bg(footer)
                    .child(self.action_with_button(review, "The demo order is ready for review"))
                    .child(
                        style
                            .muted(
                                "Trades are typically executed within minutes during market hours.",
                            )
                            .line_height(line)
                            .text_center()
                            .text_pretty()
                            .translate_y(baseline),
                    ),
            )
    }

    pub(super) fn release_catalog(&self) -> View {
        let style = self.0;
        let search = self.1.catalog_query;
        let selection = self.1.catalog_category;
        let data = [
            (
                "VOO",
                "Vanguard S&P 500 ETF",
                "ETF",
                "112 SHARES · JAN 2021",
                "$48,230.40",
            ),
            (
                "VIG",
                "Vanguard Dividend Appreciation",
                "ETF",
                "450 SHARES · MAR 2022",
                "$26,033.79",
            ),
            (
                "AAPL",
                "Apple Inc.",
                "Stock",
                "85 SHARES · NOV 2020",
                "$18,488.90",
            ),
            (
                "O",
                "Realty Income Corp",
                "REIT",
                "320 SHARES · JUN 2023",
                "$15,136.59",
            ),
        ];
        let fill = style.color(style.palette.muted);
        let muted = style.color(style.palette.muted_foreground);
        let radius = style.button_radius;
        let border = style.color(style.palette.border);
        let ring = style.color(style.palette.ring);
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let height = px(style.specimen.button_height);
        let scale = style.scale;
        let title_size = px(style.specimen.body_size * scale);
        let caption_size = px(12.0 * scale);
        let font = style.body.to_owned();
        let text_baseline = px(-1.0);
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let caption_baseline = if nova_default { text_baseline } else { px(0.0) };
        let inline_end = px(if style.direction == LayoutDirection::Rtl {
            -1.0
        } else {
            1.0
        });

        self.shell("create-release-catalog-card", 408.0, 408.0)
            .p(inset)
            .gap(padding)
            .child(
                view()
                    .flex_row()
                    .items_center()
                    .justify_between()
                    .gap_3()
                    .child(
                        self.input_group(
                            Self::line_icon(
                                "M19 11a8 8 0 1 1-16 0 8 8 0 1 1 16 0z M21 21l-4.3-4.3",
                                16.0,
                            )
                            .text_color(muted),
                            self.outlined_input("Search holdings or tickers", search)
                                .placeholder("Search holdings or tickers..."),
                            0.0,
                        )
                        .max_w(px(384.0))
                        .pr(px(0.0))
                        .flex_1(),
                    )
                    .child(
                        view().flex_row().gap_1().children(
                            [("Stocks", 67.58), ("ETFs", 55.38), ("REITs", 58.98)]
                                .into_iter()
                                .map(|(name, width)| {
                                    let selected = move || selection.get() == name;
                                    view()
                                        .role(AccessibilityRole::Button)
                                        .label(name)
                                        .focusable(true)
                                        .accessibility_state(move || AccessibilityState {
                                            pressed: Some(if selected() {
                                                CheckboxState::True
                                            } else {
                                                CheckboxState::False
                                            }),
                                            ..Default::default()
                                        })
                                        .on_press(move || {
                                            selection.update(|selected| {
                                                *selected =
                                                    if *selected == name { "" } else { name }
                                            })
                                        })
                                        .focus_visible(move |s| s.ring(px(2.0)).ring_color(ring))
                                        .flex_shrink_0()
                                        .w(px(width))
                                        .h(height)
                                        .rounded(radius)
                                        .border(px(1.0))
                                        .border_color(border)
                                        .items_center()
                                        .justify_center()
                                        .style_when(selected, move |s| s.bg(fill))
                                        .child(
                                            text(name)
                                                .text_size(title_size)
                                                .font_weight(FontWeight::MEDIUM)
                                                .translate_y(text_baseline),
                                        )
                                }),
                        ),
                    ),
            )
            .child(dynamic(move || {
                let query = search.with(|query| query.trim().to_lowercase());
                let holdings = data.into_iter().filter(|(code, name, _, _, _)| {
                    code.to_lowercase().contains(&query) || name.to_lowercase().contains(&query)
                });
                if holdings.clone().next().is_none() {
                    return view().child(
                        text("No holdings match your search.")
                            .font_family(font.clone())
                            .text_size(title_size)
                            .text_color(muted)
                            .accessibility_live_region(|| LiveRegion::Polite),
                    );
                }
                view()
                    .gap(padding)
                    .children(holdings.map(|(code, name, class, shares, amount)| {
                        view()
                            .min_h(px(70.0))
                            .flex_row()
                            .items_center()
                            .gap(px(10.0))
                            .px(px(13.0))
                            .py(px(11.0))
                            .rounded(radius)
                            .bg(fill.opacity(0.5))
                            .child(
                                view()
                                    .size(px(48.0))
                                    .flex_shrink_0()
                                    .rounded(px((radius.0 - 2.0).max(0.0)))
                                    .border(px(1.0))
                                    .border_color(border)
                                    .items_center()
                                    .justify_center()
                                    .child(
                                        text(code)
                                            .text_size(title_size)
                                            .font_weight(FontWeight::SEMIBOLD),
                                    ),
                            )
                            .child(
                                view()
                                    .flex_1()
                                    .min_w(px(0.0))
                                    .gap_1()
                                    .child(
                                        text(name)
                                            .text_size(title_size)
                                            .line_height(px(19.25 * scale))
                                            .font_weight(FontWeight::MEDIUM),
                                    )
                                    .child(
                                        text(shares)
                                            .text_size(caption_size)
                                            .line_height(px(18.0 * scale))
                                            .letter_spacing(px(0.6))
                                            .text_color(muted)
                                            .translate_y(caption_baseline),
                                    ),
                            )
                            .child(
                                view()
                                    .flex_row()
                                    .flex_shrink_0()
                                    .items_center()
                                    .gap_6()
                                    .translate_x(inline_end)
                                    .translate_y(text_baseline)
                                    .child(
                                        view()
                                            .h(px(20.0))
                                            .px_2()
                                            .rounded_full()
                                            .border(px(1.0))
                                            .border_color(border)
                                            .justify_center()
                                            .child(
                                                text(class)
                                                    .text_size(caption_size)
                                                    .font_weight(FontWeight::MEDIUM),
                                            ),
                                    )
                                    .child(
                                        view()
                                            .items_end()
                                            .gap(px(2.0))
                                            .child(
                                                text("VALUE")
                                                    .text_size(caption_size)
                                                    .line_height(px(16.0))
                                                    .letter_spacing(px(0.6))
                                                    .text_color(muted),
                                            )
                                            .child(
                                                text(amount)
                                                    .text_size(title_size)
                                                    .line_height(px(20.0))
                                                    .font_weight(FontWeight::MEDIUM)
                                                    .tabular_nums(),
                                            ),
                                    ),
                            )
                    }))
            }))
    }

    pub(super) fn account_access(&self) -> View {
        let style = self.0;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let scale = style.scale;
        let rtl = style.direction == LayoutDirection::Rtl;
        let text_baseline = px(-1.0);
        let button_bias = if dashboard_desktop() {
            if rtl { -1.0 } else { 1.0 }
        } else {
            0.0
        };
        let message = signal("");
        let ring = style.color(style.palette.ring);
        let footer = style.color(style.palette.muted).opacity(0.5);
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let button_edge = if nova_default {
            style.color(style.palette.card).blend(footer)
        } else {
            hsla(0.0, 0.0, 0.0, 0.0)
        };
        let label = |name| {
            text(name)
                .text_size(px(style.specimen.body_size * scale))
                .line_height(px(14.0 * scale))
                .font_weight(FontWeight::MEDIUM)
        };
        self.shell("create-account-access-card", 371.25, 391.25)
            .child(
                view()
                    .px(inset)
                    .pt(inset)
                    .pb(padding)
                    .gap_1()
                    .child(style.title("Account Access").line_height(px(22.0 * scale)))
                    .child(
                        style
                            .muted("Update your credentials or re-authenticate.")
                            .line_height(px(20.0 * scale))
                            .translate_y(text_baseline),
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
                            .child(label("Email Address").translate_y(text_baseline))
                            .child(
                                self.outlined_input("Email Address", self.1.account_email)
                                    .keyboard_type(KeyboardType::Email)
                                    .placeholder("name@example.com"),
                            ),
                    )
                    .child(
                        view()
                            .gap_2()
                            .child(
                                view()
                                    .flex_row()
                                    .items_center()
                                    .justify_between()
                                    .child(label("Current Password").translate_y(text_baseline))
                                    .child(
                                        view()
                                            .role(AccessibilityRole::Link)
                                            .label("Forgot?")
                                            .focusable(true)
                                            .focus_visible(move |s| s.ring(px(2.0)).ring_color(ring))
                                            .on_press(move || {
                                                message.set("Password recovery is unavailable in this preview.");
                                            })
                                            .child(
                                                style
                                                    .muted("FORGOT?")
                                                    .text_size(px(12.0 * scale))
                                                    .line_height(px(16.0 * scale))
                                                    .letter_spacing(px(0.6))
                                                    .font_weight(FontWeight::MEDIUM)
                                                    .translate_x(px(if rtl { -1.0 } else { 1.0 }))
                                                    .translate_y(text_baseline),
                                            ),
                                    ),
                            )
                            .child(
                                self.outlined_input("Current Password", self.1.account_password)
                                    .placeholder("Password")
                                    .pt(px(2.0))
                                    .when(rtl, |field| field.pr(px(12.0)))
                                    .when(!rtl, |field| field.pl(px(12.0)))
                                    .letter_spacing(|| {
                                        px(if window().width.0 < 768.0 { 3.4 } else { 3.0 })
                                    })
                                    .masked(true),
                            ),
                    ),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pb(inset)
                    .gap(padding)
                    .bg(footer)
                    .child(
                        style
                            .button("Update Security")
                            .style_with(move |button| {
                                button
                                    .pl(px(11.0 + button_bias))
                                    .pr(px(11.0 - button_bias))
                                    .pb(px(2.0))
                                    .border_color(button_edge)
                            })
                            .icon_start(
                                Self::line_icon(
                                    "M12 15a1 1 0 1 1 0 2a1 1 0 1 1 0-2z \
                                     M5 10h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z \
                                     M7 10V7a5 5 0 0 1 10 0v3",
                                    16.0,
                                )
                                .when(nova_default, |icon| icon.translate_y(px(1.0))),
                            )
                            .on_press(move || message.set("Demo security settings updated"))
                            .w_full(),
                    )
                    .child(
                        self.tile()
                            .role(AccessibilityRole::Link)
                            .label("Danger Zone")
                            .focusable(true)
                            .focus_visible(move |s| s.ring(px(2.0)).ring_color(ring))
                            .on_press(move || {
                                message.set("Account archiving is unavailable in this preview.");
                            })
                            .h(px(66.25))
                            .flex_row()
                            .items_center()
                            .px(px(13.0))
                            .gap(px(10.0))
                            .bg(style.color(style.palette.muted).opacity(0.5))
                            .child(
                                view()
                                    .self_start()
                                    .pt(px(13.0))
                                    .text_color(style.color(style.palette.destructive))
                                    .child(Self::line_icon("M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0z M12 7v5m0 4h.01", 16.0)),
                            )
                            .child(
                                view()
                                    .flex_1()
                                    .min_w(px(0.0))
                                    .gap_1()
                                    .child(label("Danger Zone").line_height(px(19.25 * scale)))
                                    .child(
                                        style
                                            .muted("Archive account and remove catalog")
                                            .line_height(px(21.0 * scale))
                                            .translate_y(text_baseline)
                                            .truncate(),
                                    ),
                            )
                            .child(Self::line_icon("M5 12h14m-7-7 7 7-7 7", 16.0)),
                    )
                    .child(when(
                        move || !message.get().is_empty(),
                        move || {
                            text(move || message.get())
                                .text_xs()
                                .accessibility_live_region(|| LiveRegion::Polite)
                        },
                    )),
            )
    }

    pub(super) fn card_overview(&self) -> View {
        const MONTHS: [(&str, f32); 12] = [
            ("Jan", 40.0),
            ("Feb", 55.0),
            ("Mar", 35.0),
            ("Apr", 60.0),
            ("May", 45.0),
            ("Jun", 50.0),
            ("Jul", 65.0),
            ("Aug", 40.0),
            ("Sep", 55.0),
            ("Oct", 70.0),
            ("Nov", 45.0),
            ("Dec", 80.0),
        ];
        let style = self.0;
        let inset = px((style.specimen.padding - 1.0).max(0.0));
        let scale = style.scale;
        let chart_color = style.color(style.palette.chart_2);
        let input_border = style.color(style.palette.input);
        let dark = style.dark;
        let bar_offset = px(if dashboard_desktop() {
            if style.direction == LayoutDirection::Rtl {
                1.0
            } else {
                -1.0
            }
        } else {
            0.0
        });
        let value = |label| {
            style
                .title(label)
                .text_size(px(24.0 * scale))
                .line_height(px(33.0 * scale))
        };
        let description = |label| style.muted(label).line_height(px(20.0 * scale));
        let caption = |label| description(label).translate_y(px(-1.0));
        let payment_height = px((style.specimen.button_height - 4.0).max(24.0));
        let payment_radius = px((style.button_radius.0 - 2.0).max(0.0));
        view()
            .test_id("create-card-overview-card")
            .w_full()
            .min_h(px(281.0))
            .flex_shrink_0()
            .gap_3()
            .child(
                view()
                    .flex_row()
                    .items_stretch()
                    .gap_3()
                    .child(
                        style
                            .card("create-card-overview-balance")
                            .w(px(0.0))
                            .min_w(px(0.0))
                            .min_h(px(129.0))
                            .flex_1()
                            .p(inset)
                            .child(caption("Card Balance"))
                            .child(value("US$12.94").tabular_nums())
                            .child(caption("US$11,337.06 Available").tabular_nums()),
                    )
                    .child(
                        style
                            .card("create-card-overview-payment")
                            .w(px(0.0))
                            .min_w(px(0.0))
                            .min_h(px(129.0))
                            .flex_1()
                            .p(inset)
                            .gap_3()
                            .justify_between()
                            .child(
                                view()
                                    .gap_1()
                                    .child(caption("Payment Due"))
                                    .child(value("1 Apr")),
                            )
                            .child(
                                button()
                                    .accessibility_label("Pay Early")
                                    .variant(ButtonVariant::Outline)
                                    .size(ButtonSize::Small)
                                    .style_with(move |s| {
                                        s.h(payment_height)
                                            .rounded(payment_radius)
                                            .border_color(input_border)
                                    })
                                    .child(
                                        text("Pay Early")
                                            .font_family(style.body.to_owned())
                                            .font_weight(FontWeight::MEDIUM)
                                            .text_size(px(12.8 * scale))
                                            .line_height(px(18.2857 * scale))
                                            .truncate(),
                                    )
                                    .surface()
                                    .style_when(dark, move |s| s.bg(input_border.opacity(0.3)))
                                    .w_full(),
                            ),
                    ),
            )
            .child(
                style
                    .card("create-card-overview-activity")
                    .p(inset)
                    .gap_2()
                    .child(
                        view()
                            .flex_row()
                            .items_center()
                            .justify_between()
                            .translate_y(px(-1.0))
                            .child(description("Yearly Activity"))
                            .child(
                                view()
                                    .h(px(20.0))
                                    .px_2()
                                    .rounded_full()
                                    .justify_center()
                                    .bg(style.color(style.palette.secondary))
                                    .text_color(style.color(style.palette.secondary_foreground))
                                    .child(
                                        text("+US$0.25 Daily Cash")
                                            .text_size(px(12.0 * scale))
                                            .line_height(px(16.0))
                                            .font_weight(FontWeight::MEDIUM),
                                    ),
                            ),
                    )
                    .child(view().h(px(80.0)).flex_row().items_start().children(
                        MONTHS.into_iter().map(|(month, amount)| {
                            view()
                                .flex_1()
                                .min_w(px(0.0))
                                .items_center()
                                .gap(px(7.0))
                                .role(AccessibilityRole::Image)
                                .label(format!("{month}: {amount}"))
                                .child(
                                    view()
                                        .h(px(50.0))
                                        .w_full()
                                        .items_center()
                                        .justify_end()
                                        .child(
                                            view()
                                                .w(relative(0.79))
                                                .h(px(amount * 46.0 / 80.0))
                                                .translate_x(bar_offset)
                                                .rounded_t(px(3.0))
                                                .bg(chart_color),
                                        ),
                                )
                                .child(
                                    description(&month[..1])
                                        .text_size(px(10.0 * scale))
                                        .line_height(px(14.0)),
                                )
                        }),
                    )),
            )
    }

    pub(super) fn transfer_funds(&self) -> View {
        const FROM: &[(&str, &str)] = &[
            ("checking", "Main Checking (··8402) — $12,450.00"),
            ("brokerage", "Business (··7731) — $8,920.00"),
        ];
        const TO: &[(&str, &str)] = &[
            ("savings", "High Yield Savings (··1192) — $42,100.00"),
            ("brokerage", "Investment (··3349) — $18,200.00"),
        ];
        let style = self.0;
        let closed = signal(false);
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let scale = style.scale;
        let body_size = px(style.specimen.body_size * scale);
        let line = px(20.0 * scale);
        let border = style.color(style.palette.input);
        let ring = style.color(style.palette.ring);
        let muted = style.color(style.palette.muted_foreground);
        let muted_surface = style.color(style.palette.muted);
        let footer = muted_surface.opacity(0.5);
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let fill = if style.dark {
            border.opacity(0.3)
        } else {
            hsla(0.0, 0.0, 0.0, 0.0)
        };
        let radius = style.button_radius;
        let height = px(style.specimen.button_height);
        let (select_left, select_right) = if style.direction == LayoutDirection::Rtl {
            (px(8.0), px(10.0))
        } else {
            (px(10.0), px(8.0))
        };
        let text_baseline = px(-1.0);
        let label = |value| {
            text(value)
                .text_size(body_size)
                .line_height(px(14.0 * scale))
                .font_weight(FontWeight::MEDIUM)
                .translate_y(text_baseline)
        };
        let account = |title: &'static str,
                       selected: Signal<Option<SharedString>>,
                       choices: &'static [(&'static str, &'static str)]| {
            let trigger = view()
                .h(height)
                .pl(select_left)
                .pr(select_right)
                .items_center()
                .flex_row()
                .gap(px(6.0))
                .border(px(1.0))
                .border_color(border)
                .rounded(radius)
                .bg(fill)
                .focus_visible(move |s| {
                    s.border_color(ring)
                        .ring(px(3.0))
                        .ring_color(ring.opacity(0.3))
                })
                .child(
                    text(move || {
                        selected.with(|selected| {
                            choices
                                .iter()
                                .find(|&&(key, _)| selected.as_deref() == Some(key))
                                .map_or(title, |&(_, value)| value)
                        })
                    })
                    .flex_1()
                    .min_w(px(0.0))
                    .text_size(body_size)
                    .line_height(line)
                    .translate_y(text_baseline)
                    .overflow_hidden()
                    .whitespace_nowrap(),
                )
                .child(Self::line_icon("m6 9 6 6 6-6", 16.0).text_color(muted));
            let options = choices.iter().fold(
                SelectContent::new()
                    .classes(style.menu.popup_class(), style.menu.select_row_class()),
                |options, &(key, value)| options.item(SelectItem::new(key, value)),
            );
            view().gap_2().child(label(title)).child(
                Select::new(
                    title,
                    SelectTrigger::new(SelectValue::new(title)).surface(trigger),
                    options,
                )
                .value(selected),
            )
        };
        let amount_alignment = px(if style.direction == LayoutDirection::Rtl {
            -1.0
        } else {
            1.0
        });
        let confirm = style.button("Confirm Transfer");
        let confirm = if nova_default {
            let edge = style.color(style.palette.card).blend(footer);
            confirm.style_with(move |button| button.border_color(edge).pb(px(2.0)))
        } else {
            confirm
        };
        let summary = |name, value: &'static str, total| {
            view()
                .flex_row()
                .items_center()
                .justify_between()
                .gap_2()
                .child(if total {
                    label(name).line_height(line)
                } else {
                    style
                        .muted(name)
                        .line_height(line)
                        .translate_y(text_baseline)
                })
                .child(
                    text(value)
                        .text_size(body_size)
                        .line_height(line)
                        .translate_y(text_baseline)
                        .style_when(nova_default || value.starts_with('$'), |s| {
                            s.translate_x(amount_alignment)
                        })
                        .style_when(value.starts_with('$'), |s| s.tabular_nums())
                        .font_weight(if total {
                            FontWeight::SEMIBOLD
                        } else {
                            FontWeight::MEDIUM
                        }),
                )
        };

        self.shell("create-transfer-funds-card", 533.0, 533.0)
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
                            .gap_1()
                            .child(style.title("Transfer Funds").line_height(px(22.0 * scale)))
                            .child(
                                style
                                    .muted("Move money between your connected accounts.")
                                    .line_height(line)
                                    .translate_y(text_baseline),
                            ),
                    )
                    .child(
                        Button::new("Close transfer funds")
                            .accessibility_label("Close transfer funds")
                            .size(ButtonSize::IconSmall)
                            .variant(ButtonVariant::Ghost)
                            .style_with(move |s| {
                                s.size(px(28.0))
                                    .rounded(px((radius.0 - 2.0).max(0.0)))
                                    .bg(muted_surface)
                            })
                            .icon_start(Self::line_icon("M6 6l12 12 M18 6 6 18", 16.0))
                            .on_press(move || closed.set(true)),
                    ),
            )
            .child(
                view()
                    .px(inset)
                    .pb(padding)
                    .gap(px(20.0))
                    .child(
                        view().gap_2().child(label("Amount to Transfer")).child(
                            self.input_group(
                                style.muted("$").line_height(line),
                                self.outlined_input("Amount to Transfer", self.1.transfer_amount)
                                    .placeholder("0.00"),
                                7.0,
                            ),
                        ),
                    )
                    .child(account("From Account", self.1.from_account, FROM))
                    .child(account("To Account", self.1.to_account, TO))
                    .child(
                        self.tile()
                            .px(px(13.0))
                            .py(px(11.0))
                            .gap_3()
                            .bg(muted_surface.opacity(0.5))
                            .child(summary("Estimated arrival", "Today, Apr 14", false))
                            .child(self.line())
                            .child(summary("Transaction fee", "$0.00", false))
                            .child(self.line())
                            .child(summary("Total amount", "$1,200.00", true)),
                    ),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pb(inset)
                    .gap_2()
                    .bg(footer)
                    .child(self.action_with_button(confirm, "Transfer preview confirmed"))
                    .child(when(closed, || {
                        text("This preview keeps the transfer form open.")
                            .text_xs()
                            .accessibility_live_region(|| LiveRegion::Polite)
                    })),
            )
    }

    pub(super) fn cover_art(&self) -> View {
        let status = self.1.artwork_status;
        let active = self.1.artwork_picker_active;
        let owner = self.1.owner;
        let pick = move || {
            if active.get_untracked() {
                return;
            }
            active.set(true);
            let request = FilePickRequest::new(false, 1)
                .max_size(0)
                .filter(FileFilter::new("Artwork", ["png", "jpg", "jpeg"]));
            // Keep the request alive when a palette edit rebuilds this card.
            owner.run(|| {
                let pending = pick_files(request);
                spawn(async move {
                    let files = pending.await;
                    active.set(false);
                    if let Some(file) = files.first() {
                        let can_show = file.name.rsplit_once('.').is_some_and(|(_, extension)| {
                            ["png", "jpg", "jpeg"]
                                .iter()
                                .any(|image| extension.eq_ignore_ascii_case(image))
                        });
                        if can_show && file.len > 0 {
                            status.set(format!("Selected: {}", file.name));
                        } else {
                            status.set("Choose a nonempty JPEG or PNG image.".to_owned());
                        }
                    }
                });
            });
        };
        let style = self.0;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let muted = style.color(style.palette.muted_foreground);
        let border = style.color(style.palette.border);
        let secondary = style.color(style.palette.secondary);
        let foreground = style.color(style.palette.secondary_foreground);
        let radius = style.button_radius;
        let height = px(style.specimen.button_height);
        let image = Painter::new()
            .scale(40.0 / 24.0, 40.0 / 24.0)
            .stroke_style_from_view(SvgPaint::CurrentColor)
            .line_width(2.0)
            .line_cap(LineCap::Round)
            .line_join(LineJoin::Round)
            .stroke_svg(
                "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z M7.5 8.5a1.5 1.5 0 1 0 3 0 1.5 1.5 0 1 0-3 0z M21 15l-3.1-3.1a2 2 0 0 0-2.8 0L6 21",
            );
        self.shell("create-cover-art-card", 503.8594, 445.5625)
            .child(
                view()
                    .px(inset)
                    .pt(inset)
                    .pb(padding)
                    .gap_3()
                    .child(
                        text("COVER ART")
                            .text_size(px(12.0 * style.scale))
                            .line_height(px(12.0 * style.scale))
                            .letter_spacing(px(0.6))
                            .text_color(muted),
                    )
                    .child(
                        view()
                            .w_full()
                            .aspect_ratio(1.0)
                            .border(px(1.0))
                            .border_color(border)
                            .rounded(radius)
                            .items_center()
                            .justify_center()
                            .role(AccessibilityRole::Button)
                            .label("Choose artwork")
                            .focusable(true)
                            .focus_visible(move |s| s.ring(px(2.0)).ring_color(border))
                            .disabled(active)
                            .on_press(pick)
                            .when(style.pointer, |surface| surface.cursor_pointer())
                            .child(
                                canvas(image)
                                    .size(px(40.0))
                                    .text_color(muted.opacity(0.5))
                                    .accessibility_elements_hidden(true),
                            ),
                    ),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pb(inset)
                    .gap_2()
                    .bg(style.color(style.palette.muted).opacity(0.5))
                    .child(
                        Button::new("Upload Artwork")
                            .variant(ButtonVariant::Secondary)
                            .style_with(move |s| {
                                s.h(height)
                                    .rounded(radius)
                                    .bg(secondary)
                                    .text_color(foreground)
                            })
                            .disabled(active)
                            .on_press(pick)
                            .w_full(),
                    )
                    .child(
                        text("Minimum 3000 × 3000px\nJPEG or PNG only")
                            .text_size(px(12.0 * style.scale))
                            .line_height(px(16.0 * style.scale))
                            .text_color(muted)
                            .text_center(),
                    )
                    .child(when(
                        move || status.with(|message| !message.is_empty()),
                        move || {
                            text(move || status.get())
                                .text_sm()
                                .truncate()
                                .accessibility_live_region(|| LiveRegion::Polite)
                        },
                    )),
            )
    }

    pub(super) fn loading_card(&self) -> View {
        let style = self.0;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let radius = px((style.button_radius.0 - 2.0).max(0.0));
        let placeholder = |height| {
            Skeleton::new()
                .surface()
                .test_id("create-loading-placeholder")
                .rounded(radius)
                .h(px(height))
                .bg(style.color(style.palette.muted))
                .flex_shrink_0()
        };
        self.shell("create-loading-card", 348.0, 348.0)
            .p(inset)
            .gap(padding)
            .child(
                view()
                    .gap_1()
                    .child(placeholder(20.0).w(px(128.0)))
                    .child(placeholder(16.0).w(px(192.0))),
            )
            .child(placeholder(128.0).w_full().rounded(style.button_radius))
            .child(
                view()
                    .gap_2()
                    .child(placeholder(16.0).w_full())
                    .child(placeholder(16.0).w(relative(0.75)))
                    .child(placeholder(16.0).w(relative(0.5))),
            )
            .child(
                view()
                    .flex_row()
                    .gap_2()
                    .child(placeholder(36.0).flex_1())
                    .child(placeholder(36.0).flex_1()),
            )
    }

    pub(super) fn receiving_method(&self) -> View {
        let style = self.0;
        let selection = self.1.receiving_method;
        let closed = signal(false);
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let scale = style.scale;
        let text_size = px(style.specimen.body_size * scale);
        let line = px(20.0 * scale);
        let label = |name| {
            text(name)
                .text_size(text_size)
                .line_height(px(14.0 * scale))
                .font_weight(FontWeight::MEDIUM)
        };
        let radius = style.button_radius;
        let close_radius = px((radius.0 - 2.0).max(0.0));
        let primary = style.color(style.palette.primary);
        let primary_foreground = style.color(style.palette.primary_foreground);
        let border = style.color(style.palette.border);
        let input_border = style.color(style.palette.input);
        let muted = style.color(style.palette.muted);
        let ring = style.color(style.palette.ring);
        let transparent = hsla(0.0, 0.0, 0.0, 0.0);
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let text_baseline = px(if nova_default { -1.0 } else { 0.0 });
        let footer = muted.opacity(0.5);
        let button_edge = if nova_default {
            style.color(style.palette.card).blend(footer)
        } else {
            transparent
        };
        let radio_fill = if style.dark {
            input_border.opacity(0.3)
        } else {
            transparent
        };
        let selected_fill = primary.opacity(if style.dark { 0.1 } else { 0.05 });
        let selected_border = primary.opacity(if style.dark { 0.2 } else { 0.3 });
        let side_by_side = dashboard_desktop() && padding.0 < 32.0;
        let methods = radio_group()
            .accessibility_label("Receiving Method")
            .when(side_by_side, |group| group.flex_row())
            .gap_3()
            .children(
                [
                    ("bank", "Bank Transfer", "SWIFT / IBAN"),
                    ("paypal", "PayPal", "Instant Payout"),
                ]
                .into_iter()
                .map(|(key, name, detail)| {
                    let selected = move || selection.with(|value| value.as_deref() == Some(key));
                    radio()
                        .accessibility_label(name)
                        .accessibility_description(detail)
                        .checked(selected)
                        .on_change(move |_: &bool| selection.set(Some(key.into())))
                        .when(side_by_side, |item| item.flex_1())
                        .min_w(px(0.0))
                        .min_h(px(64.25))
                        .flex_row()
                        .items_start()
                        .gap_2()
                        .px(px(10.0))
                        .pt(px(10.0))
                        .pb(px(9.25))
                        .rounded(radius)
                        .border(px(1.0))
                        .border_color(move || if selected() { selected_border } else { border })
                        .bg(move || {
                            if selected() {
                                selected_fill
                            } else {
                                transparent
                            }
                        })
                        .focus_visible(move |s| s.ring(px(2.0)).ring_color(ring))
                        .child(
                            view()
                                .size(px(16.0))
                                .mt(px(1.0))
                                .flex_shrink_0()
                                .rounded_full()
                                .border(px(1.0))
                                .border_color(
                                    move || if selected() { primary } else { input_border },
                                )
                                .bg(move || if selected() { primary } else { radio_fill })
                                .items_center()
                                .justify_center()
                                .accessibility_elements_hidden(true)
                                .child(when(selected, move || {
                                    view().size(px(8.0)).rounded_full().bg(primary_foreground)
                                })),
                        )
                        .child(
                            view()
                                .min_w(px(0.0))
                                .gap(px(2.0))
                                .child(label(name).line_height(px(19.25 * scale)))
                                .child(
                                    style
                                        .muted(detail)
                                        .line_height(px(21.0 * scale))
                                        .truncate()
                                        .when(side_by_side || key == "bank", |copy| {
                                            copy.translate_y(text_baseline)
                                        }),
                                ),
                        )
                }),
            );
        self.shell("create-receiving-method-card", 397.25, 473.5)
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
                            .gap_1()
                            .child(
                                style
                                    .muted("Payout Preferences")
                                    .line_height(line)
                                    .translate_y(text_baseline),
                            )
                            .child(
                                style
                                    .title("Receiving Method")
                                    .line_height(px(22.0 * scale)),
                            ),
                    )
                    .child(
                        Button::new("Close receiving method")
                            .accessibility_label("Close receiving method")
                            .size(ButtonSize::IconSmall)
                            .variant(ButtonVariant::Ghost)
                            .style_with(move |s| s.size(px(28.0)).rounded(close_radius).bg(muted))
                            .icon_start(Self::line_icon("M6 6l12 12 M18 6 6 18", 16.0))
                            .on_press(move || closed.set(true)),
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
                            .child(label("Account Holder Name").translate_y(text_baseline))
                            .child(
                                self.outlined_input("Account Holder Name", self.1.account_holder)
                                    .placeholder("Account holder"),
                            ),
                    )
                    .child(
                        view()
                            .gap(px(6.0))
                            .child(
                                label("Receiving Method")
                                    .line_height(line)
                                    .translate_y(text_baseline),
                            )
                            .child(methods),
                    )
                    .child(
                        view()
                            .gap_2()
                            .child(label("IBAN / Account Number").translate_y(text_baseline))
                            .child(
                                self.outlined_input("IBAN / Account Number", self.1.iban)
                                    .placeholder("DE89 3704 0044 ...."),
                            ),
                    ),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pb(inset)
                    .gap_2()
                    .bg(footer)
                    .child(
                        style
                            .button("Save Payout Settings")
                            .style_with(move |button| {
                                button.border_color(button_edge).pb(px(if nova_default {
                                    2.0
                                } else {
                                    0.0
                                }))
                            })
                            .disabled(true)
                            .surface()
                            .w_full(),
                    )
                    .child(when(closed, || {
                        text("This preview keeps payout settings open.")
                            .text_xs()
                            .accessibility_live_region(|| LiveRegion::Polite)
                    })),
            )
    }

    pub(super) fn power_usage(&self) -> View {
        const USAGE: [(&str, f32); 8] = [
            ("6a", 1.2),
            ("8a", 2.8),
            ("10a", 3.1),
            ("12p", 2.4),
            ("2p", 3.4),
            ("4p", 2.9),
            ("6p", 3.8),
            ("8p", 3.2),
        ];
        let style = self.0;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let scale = style.scale;
        let line = px(20.0 * scale);
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let text_baseline = px(if nova_default { -1.0 } else { 0.0 });
        let battery_readout_x = px(if !nova_default {
            0.0
        } else if style.direction == LayoutDirection::Rtl {
            -1.0
        } else {
            1.0
        });
        let bar_color = style.color(style.palette.chart_2);
        let foreground = style.color(style.palette.foreground);
        let muted = style.color(style.palette.muted_foreground);
        let rounded = px(if style.specimen.card_radius > 0.0 {
            4.0
        } else {
            0.0
        });
        let stat = |label, value, color| {
            view()
                .flex_1()
                .min_w(px(0.0))
                .gap(px(2.0))
                .child(
                    style
                        .muted(label)
                        .line_height(line)
                        .translate_y(text_baseline),
                )
                .child(
                    text(value)
                        .text_size(px(18.0 * scale))
                        .line_height(px(28.0 * scale))
                        .text_color(color)
                        .font_weight(FontWeight::SEMIBOLD)
                        .tabular_nums()
                        .translate_y(text_baseline),
                )
        };

        self.shell("create-power-usage-card", 394.0, 394.0)
            .gap(padding)
            .child(
                view()
                    .px(inset)
                    .pt(inset)
                    .gap_1()
                    .child(style.title("Power Usage").line_height(px(22.0 * scale)))
                    .child(
                        style
                            .muted("Whole Home")
                            .line_height(line)
                            .translate_y(text_baseline),
                    ),
            )
            .child(
                view()
                    .px(inset)
                    .gap(padding)
                    .child(
                        view()
                            .role(AccessibilityRole::Group)
                            .label("Hourly power usage")
                            .h(px(140.0))
                            .flex_row()
                            .items_start()
                            .children(USAGE.into_iter().map(|(hour, usage)| {
                                view()
                                    .role(AccessibilityRole::Text)
                                    .label(format!("{hour}, {usage:.1} kilowatts"))
                                    .flex_1()
                                    .min_w(px(0.0))
                                    .items_center()
                                    .gap_2()
                                    .child(
                                        view()
                                            .h(px(110.0))
                                            .w_full()
                                            .items_center()
                                            .justify_end()
                                            .child(
                                                view()
                                                    .w(relative(0.79))
                                                    .h(px(usage * 106.0 / 3.8))
                                                    .rounded_t(rounded)
                                                    .bg(bar_color),
                                            ),
                                    )
                                    .child(
                                        text(hour)
                                            .text_color(muted)
                                            .text_size(px(12.0 * scale))
                                            .line_height(px(16.0 * scale))
                                            .accessibility_elements_hidden(true),
                                    )
                            })),
                    )
                    .child(self.line())
                    .child(
                        view()
                            .flex_row()
                            .gap(padding)
                            .child(stat("Currently Using", "3.4 kW", foreground))
                            .child(stat(
                                "Solar Gen",
                                "+1.2 kW",
                                style.color(style.palette.chart_1),
                            )),
                    ),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pb(inset)
                    .gap_1()
                    .bg(style.color(style.palette.muted).opacity(0.5))
                    .child(
                        style
                            .muted("Battery Level")
                            .line_height(line)
                            .translate_y(text_baseline),
                    )
                    .child(
                        view()
                            .flex_row()
                            .items_center()
                            .gap_2()
                            .child(view().flex_1().child(self.progress(85.0, "Battery Level")))
                            .child(
                                text("85%")
                                    .text_size(px(style.specimen.body_size * scale))
                                    .line_height(line)
                                    .font_weight(FontWeight::MEDIUM)
                                    .tabular_nums()
                                    .translate_x(battery_readout_x)
                                    .translate_y(text_baseline),
                            ),
                    ),
            )
    }

    pub(super) fn empty(
        &self,
        id: &'static str,
        height: (f32, f32),
        title: &'static str,
        hint: &'static str,
        icon_path: &'static str,
        action: &'static str,
    ) -> View {
        let style = self.0;
        let desktop = dashboard_desktop();
        let nova_default = style.specimen.uses_card_ring && style.scale == 1.0;
        let connect_bank = id == "create-empty-connect-bank-card";
        let card_fill = style.color(style.palette.card);
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 * 2.0 - 1.0).max(0.0));
        // Preserve the reference's balanced line breaks within narrower native text layouts.
        let hint_width = match (connect_bank, desktop) {
            (true, true) => 284.0,
            (true, false) => 179.0,
            _ => 252.0,
        };
        let icon_spacing = if id == "create-empty-explore-catalog-card" {
            7.0
        } else {
            8.0
        };
        let selected = signal(false);
        self.shell(id, height.0, height.1)
            .p(inset)
            .gap(padding)
            .items_center()
            .child(
                self.tile()
                    .size(px(32.0))
                    .flex_shrink_0()
                    .mb(px(icon_spacing))
                    .justify_center()
                    .items_center()
                    .when(nova_default && connect_bank, |icon| {
                        icon.translate_y(px(1.0))
                    })
                    .child(Self::line_icon(icon_path, 16.0)),
            )
            .child(
                view()
                    .items_center()
                    .gap_2()
                    .child(
                        text(title)
                            .text_size(px(style.specimen.body_size * style.scale))
                            .line_height(px(20.0 * style.scale))
                            .font_weight(FontWeight::MEDIUM)
                            .when(nova_default, |title| {
                                title.letter_spacing(px(-0.025 * style.specimen.body_size))
                            })
                            .text_center(),
                    )
                    .child(
                        style
                            .muted(hint)
                            .max_w(px(hint_width * style.scale))
                            .text_center()
                            .text_pretty()
                            .line_height(px(22.75 * style.scale)),
                    ),
            )
            .child(
                style
                    .button(action)
                    .style_with(move |s| {
                        if nova_default {
                            // The reference paints the primary color inside its transparent border.
                            s.px(px(9.5)).border_color(card_fill)
                        } else {
                            s.px(px(10.0))
                        }
                    })
                    .on_press(move || selected.set(true))
                    .when(nova_default && (desktop || !connect_bank), |button| {
                        button.translate_y(px(1.0))
                    }),
            )
            .child(when(selected, || {
                text("Preview action selected")
                    .text_xs()
                    .accessibility_live_region(|| LiveRegion::Polite)
            }))
    }

    pub(super) fn upcoming_payments(&self) -> View {
        let style = self.0;
        let date = self.1.payment_date;
        let desktop = dashboard_desktop();
        let rtl = style.direction == LayoutDirection::Rtl;
        let scale = style.scale;
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let inline_end = px(if rtl { -1.0 } else { 1.0 });
        let inset = px((style.specimen.padding - 1.0).max(0.0));
        let border = style.color(style.palette.border);
        let muted = style.color(style.palette.muted_foreground);
        let secondary = style.color(style.palette.secondary);
        let secondary_foreground = style.color(style.palette.secondary_foreground);
        let primary = style.color(style.palette.primary);
        let primary_foreground = style.color(style.palette.primary_foreground);
        let ring = style.color(style.palette.ring);
        let font = style.body.to_owned();
        let radius = style.button_radius;
        let caption_baseline = px(if desktop { 0.0 } else { -1.0 });
        let caption_offset = if nova_default && !desktop {
            inline_end
        } else {
            px(0.0)
        };
        let calendar_classes = format!(
            "min-w-0 items-stretch justify-center rounded-lg hover:bg-[{}] focus-visible:ring-2 focus-visible:ring-[{}] selected:bg-[{}] selected:text-[{}] disabled:opacity-40",
            secondary.to_hex(),
            ring.to_hex(),
            primary.to_hex(),
            primary_foreground.to_hex(),
        );
        let top_inset = if nova_default && !desktop { 1.0 } else { 0.0 };
        let card = self.shell(
            "create-upcoming-payments-card",
            707.9531,
            658.3125 + top_inset,
        );
        // Align the top edge while retaining the calendar's painted position.
        let card = card.when(top_inset > 0.0, |card| {
            card.mt(px(-top_inset)).pt(px(top_inset))
        });
        card.gap(px(style.specimen.padding))
            .child(
                view()
                    .px(inset)
                    .pt(inset)
                    .gap_1()
                    .child(
                        style
                            .title("Upcoming Payments")
                            .line_height(px(22.0 * scale))
                            .translate_y(caption_baseline),
                    )
                    .child(
                        style
                            .muted("Select a date to view scheduled payments.")
                            .line_height(px(20.0 * scale))
                            .translate_y(px(caption_baseline.0 - 1.0)),
                    ),
            )
            .child(
                view()
                    .px(inset)
                    .pb(inset)
                    .gap_4()
                    .child(
                        view()
                            .px(px(20.0))
                            .py(px(18.0))
                            .rounded(radius)
                            .border(px(1.0))
                            .border_color(border)
                            .translate_y(px(-1.0))
                            .child(
                                calendar()
                                    .value(move || date.get())
                                    .on_change(move |value: &Date| date.set(*value))
                                    .previous_accessibility_label("Previous month")
                                    .next_accessibility_label("Next month")
                                    .header_class("mb-4 gap-1")
                                    .header_style(|header| {
                                        header.grid().grid_template_columns(
                                            "minmax(0, 1fr) max-content max-content minmax(0, 1fr)",
                                        )
                                    })
                                    .month_class("gap-2")
                                    .item_class(calendar_classes)
                                    .render_item(move |entry: &CalendarEntry| {
                                        let nav_height = if desktop { 40.0 } else { 32.0 };
                                        let day_height = if desktop { 42.98 } else { 34.66 };
                                        let caption = |label: String| {
                                            text(label)
                                                .font_family(font.clone())
                                                .text_size(px(14.0 * scale))
                                                .line_height(px(20.0 * scale))
                                        };
                                        let (height, content) = match entry.kind {
                                            CalendarItemKind::Previous | CalendarItemKind::Next => {
                                                let previous =
                                                    entry.kind == CalendarItemKind::Previous;
                                                let path = if previous != rtl {
                                                    "m15 18-6-6 6-6"
                                                } else {
                                                    "m9 18 6-6-6-6"
                                                };
                                                let padding = px((nav_height - 16.0) / 2.0);
                                                return view()
                                                    .self_stretch()
                                                    .w_full()
                                                    .min_w(px(nav_height))
                                                    .h(px(nav_height))
                                                    .px(padding)
                                                    .justify_center()
                                                    .when(previous, |item| item.items_start())
                                                    .when(!previous, |item| item.items_end())
                                                    .child(
                                                        Self::line_icon(path, 16.0).when(
                                                            nova_default && desktop,
                                                            |icon| icon.translate_y(px(1.0)),
                                                        ),
                                                    );
                                            }
                                            CalendarItemKind::Weekday => {
                                                let label =
                                                    ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"]
                                                        [entry.value.clamp(0, 6) as usize];
                                                (
                                                    18.28,
                                                    caption(label.to_owned())
                                                        .text_size(px(12.6 * scale))
                                                        .text_color(muted)
                                                        .when(nova_default && !desktop, |item| {
                                                            item.translate_y(px(-1.0))
                                                        })
                                                        .into_element(),
                                                )
                                            }
                                            CalendarItemKind::MonthToggle
                                            | CalendarItemKind::Month => {
                                                let month = [
                                                    "January",
                                                    "February",
                                                    "March",
                                                    "April",
                                                    "May",
                                                    "June",
                                                    "July",
                                                    "August",
                                                    "September",
                                                    "October",
                                                    "November",
                                                    "December",
                                                ]
                                                    [entry.value.clamp(1, 12) as usize - 1];
                                                (
                                                    nav_height,
                                                    caption(month.to_owned())
                                                        .font_weight(FontWeight::MEDIUM)
                                                        .when(
                                                            entry.kind
                                                                == CalendarItemKind::MonthToggle,
                                                            |month| {
                                                                month
                                                                    .translate_y(caption_baseline)
                                                                    .translate_x(caption_offset)
                                                            },
                                                        )
                                                        .into_element(),
                                                )
                                            }
                                            CalendarItemKind::Day => (
                                                day_height,
                                                caption(entry.value.to_string())
                                                    .translate_y(px(-1.0))
                                                    .when(entry.outside, |day| {
                                                        day.text_color(muted)
                                                    })
                                                    .into_element(),
                                            ),
                                            _ => (
                                                nav_height,
                                                caption(entry.value.to_string())
                                                    .font_weight(FontWeight::MEDIUM)
                                                    .when(
                                                        entry.kind == CalendarItemKind::YearToggle,
                                                        |year| {
                                                            year.translate_y(caption_baseline)
                                                                .translate_x(caption_offset)
                                                        },
                                                    )
                                                    .into_element(),
                                            ),
                                        };
                                        view()
                                            .h(px(height))
                                            .min_w(px(0.0))
                                            .items_center()
                                            .justify_center()
                                            .child(content)
                                    }),
                            ),
                    )
                    .children(
                        [
                            ("Netflix Subscription", "Apr 15, 2024", "$19.99"),
                            ("Rent Payment", "Apr 1, 2024", "$2,400.00"),
                            ("Auto Insurance", "Apr 22, 2024", "$186.00"),
                        ]
                        .into_iter()
                        .map(|(label, hint, value)| {
                            view()
                                .rounded(radius)
                                .translate_y(px(-1.0))
                                .bg(style.color(style.palette.muted).opacity(0.5))
                                .px(px(13.0))
                                .pt(px(11.0))
                                .pb(px(10.25))
                                .flex_row()
                                .items_center()
                                .gap(px(10.0))
                                .child(
                                    view()
                                        .flex_1()
                                        .min_w(px(0.0))
                                        .gap_1()
                                        .child(
                                            text(label)
                                                .text_size(px(14.0 * scale))
                                                .line_height(px(19.25 * scale))
                                                .font_weight(FontWeight::MEDIUM),
                                        )
                                        .child(style.muted(hint).line_height(px(21.0 * scale))),
                                )
                                .child(
                                    view()
                                        .flex_shrink_0()
                                        .rounded_full()
                                        .bg(secondary)
                                        .text_color(secondary_foreground)
                                        .px(px(9.0))
                                        .py(px(2.0))
                                        .when(nova_default, |badge| {
                                            badge.translate_x(inline_end).translate_y(px(-1.0))
                                        })
                                        .child(
                                            text(value)
                                                .text_size(px(12.0 * scale))
                                                .line_height(px(16.0 * scale))
                                                .font_weight(FontWeight::MEDIUM),
                                        ),
                                )
                        }),
                    ),
            )
    }

    pub(super) fn roller_shades(&self) -> View {
        let style = self.0;
        let position = self.1.shade_position;
        let desktop = dashboard_desktop();
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let scale = style.scale;
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let inline_end = px(if style.direction == LayoutDirection::Rtl {
            -1.0
        } else {
            1.0
        });
        let tone = style.color(style.palette.muted_foreground);
        let muted = style.color(style.palette.muted);
        let primary = style.color(style.palette.primary);
        let ring = style.color(style.palette.ring);
        let border = style.color(style.palette.border);
        let input = style.color(style.palette.input);
        let radius = style.button_radius;
        let caption = |label| {
            text(label)
                .text_size(px(12.0 * scale))
                .line_height(px(16.0 * scale))
                .text_color(tone)
                .font_weight(FontWeight::MEDIUM)
                .letter_spacing(px(0.6))
                .flex_shrink_0()
        };

        self.shell("create-roller-shades-card", 319.0, 319.0)
            .gap(padding)
            .child(
                view()
                    .px(inset)
                    .pt(inset)
                    .gap_1()
                    .child(style.title("Living Room").line_height(px(22.0 * scale)))
                    .child(style.muted("Roller Shades").line_height(px(20.0 * scale))),
            )
            .child(
                view()
                    .px(inset)
                    .gap(padding)
                    .child(
                        self.tile()
                            .h(px(128.0))
                            .border(px(1.0))
                            .border_color(border)
                            .overflow_hidden()
                            .child(
                                view()
                                    .test_id("create-shade-fill")
                                    .w_full()
                                    .h(px(126.0))
                                    .origin_top()
                                    .scale_y(move || position.get()[0] as f32 / 100.0)
                                    .bg(tone)
                                    .style_when(|| !reduce_motion(), |s| s.transition_transform().duration(300.0)),
                            ),
                    )
                    .child(
                        view()
                            .h(px(16.0))
                            .flex_row()
                            .items_center()
                            .gap_3()
                            .child(caption("OPEN"))
                            .child(
                                view()
                                    .flex_1()
                                    .min_w(px(0.0))
                                    .child(
                                        slider()
                                            .value(move || Some(SliderValue::Single(position.get()[0])))
                                            .on_change(move |value: &SliderValue| position.set([value.end()]))
                                            .accessibility_label("Shade position")
                                            .track_class("h-6 min-w-0 w-full px-1.5 justify-center")
                                            .indicator_class(format!("h-1 rounded-full bg-[{}]", muted.to_hex()))
                                            .range_class(format!("rounded-full bg-[{}]", primary.to_hex()))
                                            .thumb_class(format!(
                                                "size-3 rounded-full border border-[{}] bg-[#ffffff] focus-visible:ring-2 focus-visible:ring-[{}]",
                                                primary.opacity(0.35).to_hex(),
                                                ring.to_hex(),
                                            )),
                                    ),
                            )
                            .child(caption("CLOSE")),
                    ),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pb(inset)
                    .bg(muted.opacity(0.5))
                    .child(
                        view().flex_row().gap_1().children(
                            [("Open", 0.0), ("Half", 50.0), ("Closed", 100.0)]
                                .into_iter()
                                .enumerate()
                                .map(|(index, (label, value))| {
                                    let selected = move || {
                                        let value = position.get()[0];
                                        match index {
                                            0 => value <= 10.0,
                                            2 => value >= 90.0,
                                            _ => value > 10.0 && value < 90.0,
                                        }
                                    };
                                    view()
                                        .role(AccessibilityRole::Button)
                                        .label(label)
                                        .accessibility_state(move || AccessibilityState {
                                            pressed: Some(if selected() { Checked::True } else { Checked::False }),
                                            ..Default::default()
                                        })
                                        .focusable(true)
                                        .on_press(move || position.set([value]))
                                        .focus_visible(move |s| s.ring(px(2.0)).ring_color(ring))
                                        .style_when(selected, move |s| s.bg(muted))
                                        .flex_1()
                                        .h(px(style.specimen.button_height))
                                        .rounded(radius)
                                        .border(px(1.0))
                                        .border_color(input)
                                        .items_center()
                                        .justify_center()
                                        .child(
                                            text(label)
                                                .text_size(px(style.specimen.body_size * scale))
                                                .line_height(px(20.0 * scale))
                                                .font_weight(FontWeight::MEDIUM)
                                                .when(nova_default, |caption| caption.translate_y(px(-1.0)))
                                                .when(nova_default && !desktop && index < 2, |caption| {
                                                    caption.translate_x(inline_end)
                                                }),
                                        )
                                }),
                        ),
                    ),
            )
    }

    pub(super) fn stock_performance(&self) -> View {
        let style = self.0;
        let ticker = self.1.ticker;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let caption_baseline = px(if style.specimen.uses_card_ring && style.scale == 1.0 {
            -1.0
        } else {
            0.0
        });
        self.shell("create-stock-performance-card", 381.0, 381.0)
            .gap(padding)
            .child(
                view()
                    .px(inset)
                    .pt(inset)
                    .gap_1()
                    .child(
                        style
                            .title("Stock Performance")
                            .line_height(px(22.0 * style.scale)),
                    )
                    .child(
                        style
                            .muted("6-month price history.")
                            .line_height(px(20.0 * style.scale))
                            .translate_y(caption_baseline),
                    ),
            )
            .child(
                view()
                    .px(inset)
                    .pb(inset)
                    .gap(padding)
                    .child(self.picker(
                        "Ticker",
                        ticker,
                        &[
                            ("VOO", "VOO"),
                            ("VIG", "VIG"),
                            ("AAPL", "AAPL"),
                            ("MSFT", "MSFT"),
                            ("GOOGL", "GOOGL"),
                            ("AMZN", "AMZN"),
                            ("TSLA", "TSLA"),
                        ],
                        caption_baseline,
                    ))
                    .child(self.line())
                    .child(self.stock_chart(ticker)),
            )
    }

    pub(super) fn new_milestone(&self) -> View {
        let style = self.0;
        let desktop = dashboard_desktop();
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let nova_default = style.specimen.uses_card_ring && style.scale == 1.0;
        let mobile_baseline = px(if nova_default && !desktop { -1.0 } else { 0.0 });
        let footer_offset = if nova_default { 1.0 } else { 0.0 };
        let (footer_top, footer_bottom) = if desktop {
            (padding, inset)
        } else {
            (inset, padding)
        };
        let footer = style.color(style.palette.muted).opacity(0.5);
        let footer_color = style.color(style.palette.card).blend(footer);
        let outline = style.color(style.palette.input);
        let foreground = style.color(style.palette.foreground);
        let cancel_border = if nova_default && style.dark {
            footer_color.blend(outline)
        } else {
            outline
        };
        let cancel_fill = if style.dark {
            outline.opacity(0.3)
        } else {
            style.color(style.palette.background)
        };
        let field = |label, value: Signal<String>, placeholder| {
            view()
                .gap_2()
                .child(
                    text(label)
                        .text_size(px(style.specimen.body_size * style.scale))
                        .line_height(px(14.0 * style.scale))
                        .font_weight(FontWeight::MEDIUM)
                        .translate_y(mobile_baseline),
                )
                .child(self.outlined_input(label, value).placeholder(placeholder))
        };
        let create_goal = style.button("Create Goal");
        let create_goal = if nova_default {
            create_goal.style_with(move |button| button.border_color(footer_color).pb(px(2.0)))
        } else {
            create_goal
        };

        self.shell("create-new-milestone-card", 347.0, 347.0)
            .when(desktop, |card| card.translate_y(px(-1.0)))
            .child(
                view()
                    .px(inset)
                    .pt(inset)
                    .pb(padding)
                    .gap_1()
                    .child(
                        style
                            .title("Set a new milestone")
                            .line_height(px(22.0 * style.scale))
                            .when(nova_default && desktop, |title| title.translate_y(px(1.0))),
                    )
                    .child(
                        style
                            .muted("Define your financial target and we'll help you pace your savings.")
                            .line_height(px(20.0 * style.scale))
                            .translate_y(mobile_baseline),
                    ),
            )
            .child(
                view()
                    .px(inset)
                    .pb(padding)
                    .gap(px(20.0))
                    .child(field(
                        "Goal Name",
                        self.1.milestone_name,
                        "e.g. New Car, Home Downpayment",
                    ))
                    .child(
                        view()
                            .flex_row()
                            .gap_3()
                            .child(view().flex_1().min_w(px(0.0)).child(field(
                                "Target Amount",
                                self.1.milestone_amount,
                                "",
                            )))
                            .child(view().flex_1().min_w(px(0.0)).child(field(
                                "Target Date",
                                self.1.milestone_date,
                                "",
                            ))),
                    ),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pt(px(footer_top.0 + footer_offset))
                    .pb(px((footer_bottom.0 - footer_offset).max(0.0)))
                    .gap_2()
                    .bg(footer)
                    .child(self.action_with_button(create_goal, "Goal preview created"))
                    .child(
                        self.outline("Cancel")
                            .style_with(move |button| {
                                button
                                    .bg(cancel_fill)
                                    .border_color(cancel_border)
                                    .text_color(foreground)
                                    .pb(px(2.0 * footer_offset))
                            })
                            .surface()
                            .w_full(),
                    ),
            )
    }

    pub(super) fn social_links(&self) -> View {
        let style = self.0;
        let desktop = dashboard_desktop();
        let saved = signal(false);
        let state = self.1;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let scale = style.scale;
        let muted = style.color(style.palette.muted_foreground);
        let secondary = style.color(style.palette.secondary);
        let secondary_foreground = style.color(style.palette.secondary_foreground);
        let radius = style.button_radius;
        let height = px(style.specimen.button_height);
        let full_buttons = padding.0 == 32.0;
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let desktop_baseline = px(if nova_default && desktop { 1.0 } else { 0.0 });
        let mobile_baseline = px(if nova_default && !desktop { -1.0 } else { 0.0 });
        let footer = style.color(style.palette.muted).opacity(0.5);
        let edge_color = if nova_default {
            style.color(style.palette.card).blend(footer)
        } else {
            hsla(0.0, 0.0, 0.0, 0.0)
        };
        let button_text_inset = px(if nova_default { 2.0 } else { 0.0 });
        let inline = px(if style.direction == LayoutDirection::Rtl {
            -1.0
        } else {
            1.0
        });
        let fields = [
            (
                "Spotify Artist URL",
                state.spotify_url,
                "Spotify artist URL",
                "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0z M12 8v8m-4-4h8",
            ),
            (
                "Instagram Handle",
                state.instagram,
                "@handle",
                "M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z M15 13a3 3 0 1 1-6 0 3 3 0 1 1 6 0z",
            ),
            (
                "SoundCloud URL",
                state.soundcloud_url,
                "soundcloud.com/username",
                "M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z",
            ),
            (
                "Website",
                state.website,
                "https://yoursite.com",
                "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0z M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20 M2 12h20",
            ),
        ];
        self.shell("create-social-links-card", 411.0, 411.0)
            .gap(padding)
            .child(
                view().px(inset).pt(inset).child(
                    style
                        .title("Social Links")
                        .line_height(px(22.0 * scale))
                        .translate_y(desktop_baseline),
                ),
            )
            .child(
                view()
                    .px(inset)
                    .gap(px(20.0))
                    .children(fields.into_iter().map(|(label, value, placeholder, icon)| {
                        view()
                            .gap_2()
                            .child(
                                text(label)
                                    .text_size(px(style.specimen.body_size * scale))
                                    .font_weight(FontWeight::MEDIUM)
                                    .line_height(px(14.0 * scale))
                                    .translate_y(mobile_baseline),
                            )
                            .child(
                                self.input_group(
                                    Self::line_icon(icon, 16.0)
                                        .text_color(muted)
                                        .translate_y(desktop_baseline),
                                    self.outlined_input(label, value).placeholder(placeholder),
                                    6.0,
                                ),
                            )
                    })),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pt(px(padding.0 + desktop_baseline.0))
                    .pb(px((inset.0 - desktop_baseline.0).max(0.0)))
                    .gap_2()
                    .bg(footer)
                    .child(
                        view()
                            .flex_row()
                            .justify_end()
                            .gap_2()
                            .translate_x(inline)
                            .child(
                                Button::new("Discard")
                                    .variant(ButtonVariant::Secondary)
                                    .style_with(move |s| {
                                        let s = s
                                            .w(px(73.14))
                                            .h(height)
                                            .rounded(radius)
                                            .bg(secondary)
                                            .border_color(edge_color)
                                            .pb(button_text_inset)
                                            .text_color(secondary_foreground);
                                        if full_buttons { s.flex_1() } else { s }
                                    })
                                    .on_press(move || {
                                        state.reset_social_links();
                                        saved.set(false);
                                    }),
                            )
                            .child(
                                style
                                    .button("Save Changes")
                                    .style_with(move |s| {
                                        let s = s
                                            .w(px(118.02))
                                            .border_color(edge_color)
                                            .pb(button_text_inset);
                                        if full_buttons { s.flex_1() } else { s }
                                    })
                                    .on_press(move || saved.set(true)),
                            ),
                    )
                    .child(when(saved, || {
                        text("Social links saved in preview")
                            .text_xs()
                            .accessibility_live_region(|| LiveRegion::Polite)
                    })),
            )
    }

    pub(super) fn notification_settings(&self) -> View {
        let style = self.0;
        let checked = self.1.notifications;
        let padding = px(style.specimen.padding);
        let inset = px((padding.0 - 1.0).max(0.0));
        let scale = style.scale;
        let text_baseline = px(-1.0);
        let nova_default = style.specimen.uses_card_ring && scale == 1.0;
        let indicator_baseline = if nova_default { px(0.0) } else { text_baseline };
        let footer_offset = if nova_default { 1.0 } else { 0.0 };
        let footer = style.color(style.palette.muted).opacity(0.5);
        let text_size = px(style.specimen.body_size * scale);
        let primary = style.color(style.palette.primary);
        let primary_foreground = style.color(style.palette.primary_foreground);
        let foreground = style.color(style.palette.foreground);
        let input = style.color(style.palette.input);
        let ring = style.color(style.palette.ring);
        let fill = if style.dark {
            input.opacity(0.3)
        } else {
            hsla(0.0, 0.0, 0.0, 0.0)
        };
        let save = style.button("Save Preferences");
        let save = if nova_default {
            let edge = style.color(style.palette.card).blend(footer);
            save.style_with(move |button| button.border_color(edge).pb(px(2.0)))
        } else {
            save
        };
        let settings = [
            ("Select all", None),
            (
                "Transaction alerts",
                Some("Deposits, withdrawals, and transfers."),
            ),
            (
                "Security alerts",
                Some("Login attempts and account changes."),
            ),
            (
                "Goal milestones",
                Some("Updates at 25%, 50%, 75%, and 100%."),
            ),
            (
                "Market updates",
                Some("Daily portfolio summary and price alerts."),
            ),
        ];
        self.shell("create-notification-settings-card", 404.0, 466.0)
            .gap(padding)
            .child(
                view()
                    .px(inset)
                    .pt(inset)
                    .gap_1()
                    .child(style.title("Notifications").line_height(px(22.0 * scale)))
                    .child(
                        style
                            .muted("Choose what you want to be notified about.")
                            .line_height(px(20.0 * scale))
                            .translate_y(text_baseline),
                    ),
            )
            .child(
                view()
                    .px(inset)
                    .gap(px(20.0))
                    .children(settings.into_iter().enumerate().map(
                        |(index, (name, description))| {
                            let index = index.checked_sub(1);
                            let selected = move || {
                                checked.with(|values| match index {
                                    Some(index) => values[index],
                                    None => values.iter().all(|&value| value),
                                })
                            };
                            let mixed = move || {
                                index.is_none()
                                    && checked.with(|values| {
                                        values.iter().any(|&value| value)
                                            && !values.iter().all(|&value| value)
                                    })
                            };
                            checkbox()
                                .accessibility_label(name)
                                .when_some(description, |control, detail| {
                                    control.accessibility_description(detail)
                                })
                                .checked(selected)
                                .indeterminate(mixed)
                                .on_change(move |value: &bool| {
                                    if let Some(index) = index {
                                        checked.update(|values| values[index] = *value);
                                    } else {
                                        checked.set([*value; 4]);
                                    }
                                })
                                .group()
                                .flex_row()
                                .items_start()
                                .gap_2()
                                .indicator(
                                    view()
                                        .size(px(16.0))
                                        .mt(px(1.0))
                                        .translate_y(indicator_baseline)
                                        .flex_shrink_0()
                                        .rounded(px(4.0))
                                        .border(px(1.0))
                                        .border_color(
                                            move || if selected() { primary } else { input },
                                        )
                                        .bg(move || if selected() { primary } else { fill })
                                        .text_color(move || {
                                            if selected() {
                                                primary_foreground
                                            } else {
                                                foreground
                                            }
                                        })
                                        .items_center()
                                        .justify_center()
                                        .group_focus_visible(move |s| {
                                            s.ring(px(2.0)).ring_color(ring)
                                        })
                                        .accessibility_elements_hidden(true)
                                        .child(when(
                                            move || selected() || mixed(),
                                            || Self::line_icon("M20 6 9 17l-5-5", 14.0),
                                        )),
                                )
                                .child(
                                    view()
                                        .flex_1()
                                        .min_w(px(0.0))
                                        .gap(px(2.0))
                                        .child(
                                            text(name)
                                                .text_size(text_size)
                                                .line_height(px(14.0 * scale))
                                                .font_weight(FontWeight::MEDIUM)
                                                .translate_y(text_baseline),
                                        )
                                        .child(description.map(|detail| {
                                            style.muted(detail).line_height(px(21.0 * scale))
                                        })),
                                )
                        },
                    )),
            )
            .child(
                style
                    .footer()
                    .px(inset)
                    .pt(px(inset.0 + footer_offset))
                    .pb(px((padding.0 - footer_offset).max(0.0)))
                    .bg(footer)
                    .child(self.action_with_button(save, "Notification preferences saved")),
            )
    }
}

// QR version 3/M, mask 7, encoding the same reserved example.com demo URL.
const DEMO_QR: &str = concat!(
    "M0 0h7v1h-7zM9 0h1v1h-1zM11 0h2v1h-2zM14 0h1v1h-1zM17 0h3v1h-3zM22 0h7v1h-7z",
    "M0 1h1v1h-1zM6 1h1v1h-1zM10 1h3v1h-3zM16 1h1v1h-1zM18 1h1v1h-1zM20 1h1v1h-1zM22 1h1v1h-1zM28 1h1v1h-1z",
    "M0 2h1v1h-1zM2 2h3v1h-3zM6 2h1v1h-1zM9 2h1v1h-1zM14 2h2v1h-2zM17 2h4v1h-4zM22 2h1v1h-1zM24 2h3v1h-3zM28 2h1v1h-1z",
    "M0 3h1v1h-1zM2 3h3v1h-3zM6 3h1v1h-1zM11 3h3v1h-3zM18 3h1v1h-1zM22 3h1v1h-1zM24 3h3v1h-3zM28 3h1v1h-1z",
    "M0 4h1v1h-1zM2 4h3v1h-3zM6 4h1v1h-1zM9 4h1v1h-1zM11 4h1v1h-1zM17 4h2v1h-2zM22 4h1v1h-1zM24 4h3v1h-3zM28 4h1v1h-1z",
    "M0 5h1v1h-1zM6 5h1v1h-1zM8 5h2v1h-2zM11 5h2v1h-2zM15 5h5v1h-5zM22 5h1v1h-1zM28 5h1v1h-1z",
    "M0 6h7v1h-7zM8 6h1v1h-1zM10 6h1v1h-1zM12 6h1v1h-1zM14 6h1v1h-1zM16 6h1v1h-1zM18 6h1v1h-1zM20 6h1v1h-1zM22 6h7v1h-7z",
    "M9 7h3v1h-3zM13 7h1v1h-1zM15 7h3v1h-3zM19 7h1v1h-1z",
    "M0 8h1v1h-1zM3 8h1v1h-1zM5 8h2v1h-2zM8 8h2v1h-2zM11 8h1v1h-1zM14 8h2v1h-2zM21 8h1v1h-1zM23 8h1v1h-1z",
    "M0 9h1v1h-1zM3 9h2v1h-2zM7 9h1v1h-1zM9 9h1v1h-1zM13 9h1v1h-1zM17 9h1v1h-1zM20 9h1v1h-1zM22 9h1v1h-1zM25 9h1v1h-1zM28 9h1v1h-1z",
    "M1 10h1v1h-1zM3 10h2v1h-2zM6 10h4v1h-4zM13 10h2v1h-2zM19 10h1v1h-1zM23 10h5v1h-5z",
    "M1 11h1v1h-1zM3 11h2v1h-2zM8 11h2v1h-2zM11 11h3v1h-3zM18 11h1v1h-1zM21 11h1v1h-1zM23 11h2v1h-2zM26 11h2v1h-2z",
    "M0 12h1v1h-1zM2 12h2v1h-2zM6 12h1v1h-1zM9 12h1v1h-1zM12 12h1v1h-1zM14 12h1v1h-1zM17 12h1v1h-1zM19 12h4v1h-4zM25 12h1v1h-1zM27 12h2v1h-2z",
    "M0 13h1v1h-1zM2 13h1v1h-1zM5 13h1v1h-1zM10 13h2v1h-2zM13 13h2v1h-2zM16 13h2v1h-2zM19 13h1v1h-1zM21 13h1v1h-1z",
    "M0 14h8v1h-8zM10 14h1v1h-1zM12 14h3v1h-3zM16 14h1v1h-1zM18 14h1v1h-1zM20 14h2v1h-2zM24 14h5v1h-5z",
    "M2 15h1v1h-1zM4 15h1v1h-1zM8 15h2v1h-2zM11 15h2v1h-2zM15 15h1v1h-1zM17 15h5v1h-5zM23 15h1v1h-1zM25 15h1v1h-1zM27 15h1v1h-1z",
    "M2 16h2v1h-2zM6 16h1v1h-1zM8 16h2v1h-2zM11 16h3v1h-3zM15 16h3v1h-3zM20 16h2v1h-2zM27 16h1v1h-1z",
    "M1 17h1v1h-1zM7 17h3v1h-3zM13 17h2v1h-2zM18 17h1v1h-1zM21 17h3v1h-3zM25 17h1v1h-1zM28 17h1v1h-1z",
    "M0 18h1v1h-1zM2 18h1v1h-1zM6 18h2v1h-2zM10 18h1v1h-1zM14 18h1v1h-1zM16 18h1v1h-1zM21 18h2v1h-2zM24 18h1v1h-1zM27 18h2v1h-2z",
    "M2 19h1v1h-1zM8 19h1v1h-1zM10 19h2v1h-2zM14 19h2v1h-2zM17 19h1v1h-1zM19 19h2v1h-2zM22 19h3v1h-3zM27 19h2v1h-2z",
    "M0 20h1v1h-1zM4 20h1v1h-1zM6 20h1v1h-1zM8 20h1v1h-1zM11 20h2v1h-2zM18 20h7v1h-7zM26 20h1v1h-1z",
    "M8 21h3v1h-3zM14 21h1v1h-1zM19 21h2v1h-2zM24 21h1v1h-1zM26 21h3v1h-3z",
    "M0 22h7v1h-7zM9 22h1v1h-1zM12 22h1v1h-1zM16 22h2v1h-2zM20 22h1v1h-1zM22 22h1v1h-1zM24 22h1v1h-1zM27 22h1v1h-1z",
    "M0 23h1v1h-1zM6 23h1v1h-1zM8 23h1v1h-1zM11 23h1v1h-1zM14 23h3v1h-3zM18 23h1v1h-1zM20 23h1v1h-1zM24 23h3v1h-3zM28 23h1v1h-1z",
    "M0 24h1v1h-1zM2 24h3v1h-3zM6 24h1v1h-1zM9 24h4v1h-4zM15 24h3v1h-3zM20 24h5v1h-5zM28 24h1v1h-1z",
    "M0 25h1v1h-1zM2 25h3v1h-3zM6 25h1v1h-1zM8 25h1v1h-1zM10 25h1v1h-1zM13 25h1v1h-1zM16 25h1v1h-1zM19 25h4v1h-4zM24 25h4v1h-4z",
    "M0 26h1v1h-1zM2 26h3v1h-3zM6 26h1v1h-1zM9 26h1v1h-1zM13 26h2v1h-2zM16 26h1v1h-1zM18 26h1v1h-1zM24 26h3v1h-3zM28 26h1v1h-1z",
    "M0 27h1v1h-1zM6 27h1v1h-1zM13 27h1v1h-1zM15 27h3v1h-3zM19 27h2v1h-2zM22 27h1v1h-1zM27 27h1v1h-1z",
    "M0 28h7v1h-7zM8 28h4v1h-4zM17 28h1v1h-1zM20 28h1v1h-1zM22 28h4v1h-4zM27 28h1v1h-1z",
);
