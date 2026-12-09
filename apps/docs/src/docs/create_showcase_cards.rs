//! Additional interactive cards in the Create theme showcase.

use std::time::Duration;

use components::{
    badge::{Badge, BadgeVariant},
    button::{Button, ButtonSize, ButtonVariant, button},
    chart::{
        ChartIndicator, ChartSeries, ChartTooltipContent, ChartTooltipRow, LineInterpolation,
        format_value,
    },
    input::input,
    label::Label,
    select::{Select, SelectContent, SelectItem, SelectTrigger, SelectValue},
    textarea::textarea,
    toggle_group::{ToggleGroup, ToggleGroupItem},
};
use nsh_base::{
    menu, menu_item, menu_separator,
    plot::{
        BandScale, BarCornerRadii, Curve, PlotAccessibilityValue, Scale, TickFormat,
        TooltipPlacement, area as area_mark, bar, plot, plot_axis,
    },
    tab, table, table_body, table_cell, table_head, table_header, table_row, tabs,
};
use nsh_core::{
    AccessibilityActionDef, AccessibilityValue, BlendMode, LiveRegion, SvgPaint,
    canvas::{CanvasGradient, Composite, LineCap, LineJoin},
    element::{ClipboardWrite, RowAccessor, Rows, pick_files, set_clipboard},
    file_dialog::FileFilter,
    geometry::Axis,
    keymap::Keystroke,
    picker::{FilePickRequest, PickedFile},
    prelude::*,
};

use super::super::charts::{BAR_BAND_PADDING, PAIRED_BAR_GAP, paired_bar_width_for_band};
use super::{ShowcaseStyle, inset_button_fill};

#[derive(Clone, Copy)]
pub(super) struct Drafts {
    shipping: ShippingDraft,
    invite: InviteDraft,
    report: ReportDraft,
    feedback: FeedbackDraft,
    profile: ProfileDraft,
    upload_pending: Signal<bool>,
    upload_status: Signal<&'static str>,
}

#[derive(Clone, Copy)]
struct ShippingDraft {
    street: Signal<String>,
    suite: Signal<String>,
    city: Signal<String>,
    zip: Signal<String>,
    state: Signal<Option<SharedString>>,
    country: Signal<Option<SharedString>>,
    is_default: Signal<bool>,
}

const INVITE_EMAILS: [&str; 3] = ["alex@example.com", "sam@example.com", ""];

#[derive(Clone, Copy)]
struct InviteDraft {
    emails: [Signal<String>; 3],
    roles: [Signal<Option<SharedString>>; 3],
    added: Signal<bool>,
}

#[derive(Clone, Copy)]
struct ReportDraft {
    title: Signal<String>,
    steps: Signal<String>,
    severity: Signal<Option<SharedString>>,
    component: Signal<Option<SharedString>>,
    attachment_pending: Signal<bool>,
    status: Signal<&'static str>,
}

#[derive(Clone, Copy)]
struct FeedbackDraft {
    text: Signal<String>,
    topic: Signal<Option<SharedString>>,
}

#[derive(Clone, Copy)]
struct ProfileDraft {
    name: Signal<String>,
    bio: Signal<String>,
    email: Signal<Option<SharedString>>,
}

impl Drafts {
    pub(super) fn new() -> Self {
        Self {
            shipping: ShippingDraft {
                street: signal(String::new()),
                suite: signal(String::new()),
                city: signal(String::new()),
                zip: signal(String::new()),
                state: signal(None),
                country: signal(None),
                is_default: signal(true),
            },
            invite: InviteDraft {
                emails: INVITE_EMAILS.map(|email| signal(email.to_owned())),
                roles: std::array::from_fn(|_| signal(None)),
                added: signal(false),
            },
            report: ReportDraft {
                title: signal(String::new()),
                steps: signal(String::new()),
                severity: signal(None),
                component: signal(None),
                attachment_pending: signal(false),
                status: signal(""),
            },
            feedback: FeedbackDraft {
                text: signal(String::new()),
                topic: signal(None),
            },
            profile: ProfileDraft {
                name: signal(String::new()),
                bio: signal(String::new()),
                email: signal(None),
            },
            upload_pending: signal(false),
            upload_status: signal(""),
        }
    }

    pub(super) fn reset(self) {
        for value in [
            self.shipping.street,
            self.shipping.suite,
            self.shipping.city,
            self.shipping.zip,
            self.report.title,
            self.report.steps,
            self.feedback.text,
            self.profile.name,
            self.profile.bio,
        ] {
            value.set(String::new());
        }
        for (value, email) in self.invite.emails.into_iter().zip(INVITE_EMAILS) {
            value.set(email.to_owned());
        }
        for selected in [
            self.shipping.state,
            self.shipping.country,
            self.report.severity,
            self.report.component,
            self.feedback.topic,
            self.profile.email,
        ]
        .into_iter()
        .chain(self.invite.roles)
        {
            selected.set(None);
        }
        self.shipping.is_default.set(true);
        self.invite.added.set(false);
        self.report.status.set("");
        self.upload_status.set("");
    }
}

const MAX_PREVIEW_FILE_BYTES: u64 = 10 * 1024 * 1024;
const UPLOAD_EXTENSIONS: [&str; 4] = ["png", "jpg", "jpeg", "pdf"];

#[derive(Clone, Copy)]
enum PreviewPicker {
    Attachment,
    Upload,
}

impl PreviewPicker {
    fn limit(self) -> u32 {
        match self {
            Self::Attachment => 1,
            Self::Upload => 6,
        }
    }

    fn status(self, files: &[PickedFile]) -> &'static str {
        if files.len() > self.limit() as usize {
            return match self {
                Self::Attachment => "Choose one file.",
                Self::Upload => "Choose up to six files.",
            };
        }
        if files.iter().any(|file| file.len > MAX_PREVIEW_FILE_BYTES) {
            return "Each file must be 10 MB or smaller.";
        }
        match self {
            Self::Attachment => "File selected for this preview.",
            Self::Upload => {
                if files.iter().any(|file| !accepts_upload_metadata(file)) {
                    "Choose only PNG, JPG, or PDF files."
                } else {
                    "Files selected for this preview."
                }
            }
        }
    }
}

fn accepts_upload_metadata(file: &PickedFile) -> bool {
    let extension = std::path::Path::new(&file.name)
        .extension()
        .and_then(|extension| extension.to_str())
        .map(str::to_ascii_lowercase);
    let expected = match extension.as_deref() {
        Some("png") => "image/png",
        Some("jpg" | "jpeg") => "image/jpeg",
        Some("pdf") => "application/pdf",
        _ => return false,
    };
    file.mime.is_empty()
        || file.mime.eq_ignore_ascii_case("application/octet-stream")
        || file.mime.eq_ignore_ascii_case(expected)
}

fn file_button(
    style: &ShowcaseStyle<'_>,
    picker: PreviewPicker,
    pending: Signal<bool>,
    result: Signal<&'static str>,
) -> View {
    let limit = picker.limit();
    let (name, variant) = match picker {
        PreviewPicker::Attachment => ("Attach File", ButtonVariant::Outline),
        PreviewPicker::Upload => ("Browse Files", ButtonVariant::Default),
    };
    let scale = style.scale;
    let mut button = style.button(name, variant);
    if matches!(picker, PreviewPicker::Attachment) {
        let fill = if style.dark {
            style.color(style.palette.input).opacity(0.3)
        } else {
            style.color(style.palette.card)
        };
        button = button.style_with(move |button| button.px(px(10.0 * scale)).bg(fill));
    } else {
        button = button.style_with(move |button| {
            button
                .px(px(10.0 * scale))
                .border_color(AdaptiveColor::TRANSPARENT.light)
        });
    }
    button.disabled(pending).on_press(move || {
        if pending.get_untracked() {
            return;
        }
        pending.set(true);
        // Previews need only the chooser's filenames and sizes.
        // Inspect one extra entry to reject oversized batches before truncation.
        let requested = if limit > 1 { limit + 1 } else { limit };
        let mut request = FilePickRequest::new(limit > 1, requested).max_size(0);
        if matches!(picker, PreviewPicker::Upload) {
            request = request.filter(FileFilter::new("Documents and images", UPLOAD_EXTENSIONS));
        }
        let chosen = pick_files(request);
        spawn(async move {
            let files = chosen.await;
            pending.set(false);
            if !files.is_empty() {
                result.set(picker.status(&files));
            }
        });
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn checks_file_metadata_without_requiring_bytes() {
        let file = |name, len| PickedFile::too_large(name, "application/octet-stream", len);
        let image = file("SAMPLE.JPG", MAX_PREVIEW_FILE_BYTES);
        let pdf = file("report.pdf", 128);
        let too_large = file("oversize.png", MAX_PREVIEW_FILE_BYTES + 1);
        let mismatched = PickedFile::too_large("wrong.pdf", "text/plain", 32);
        assert_eq!(
            PreviewPicker::Upload.status(&[mismatched]),
            "Choose only PNG, JPG, or PDF files."
        );
        assert_eq!(
            PreviewPicker::Upload.status(&[image.clone(), pdf.clone()]),
            "Files selected for this preview."
        );
        assert_eq!(
            PreviewPicker::Attachment.status(std::slice::from_ref(&image)),
            "File selected for this preview."
        );
        assert_eq!(
            PreviewPicker::Attachment.status(&[image, pdf]),
            "Choose one file."
        );
        assert_eq!(
            PreviewPicker::Upload.status(std::slice::from_ref(&too_large)),
            "Each file must be 10 MB or smaller."
        );
        assert_eq!(
            PreviewPicker::Attachment.status(&[too_large]),
            "Each file must be 10 MB or smaller."
        );
        assert_eq!(
            PreviewPicker::Upload.status(&[file("wrong.svg", 42)]),
            "Choose only PNG, JPG, or PDF files."
        );
        assert_eq!(
            PreviewPicker::Upload.status(&vec![file("ok.png", 42); 7]),
            "Choose up to six files."
        );
    }
}

fn frame(style: &ShowcaseStyle<'_>, id: &'static str, height: f32) -> View {
    style
        .card_surface(id, 0.0)
        .min_h(px(height * style.scale))
        .overflow_hidden()
}

fn body(style: &ShowcaseStyle<'_>) -> View {
    view()
        .flex_1()
        .w_full()
        .p(px(style.specimen.padding))
        .gap(px(style.specimen.gap))
}

pub(super) fn footer(style: &ShowcaseStyle<'_>) -> View {
    let border = style.color(style.palette.border);
    let background = style.color(style.palette.muted).opacity(0.5);
    view()
        .w_full()
        .flex_row()
        .items_center()
        .justify_between()
        .gap_2()
        .p_4()
        .border_t(px(1.0))
        .border_color(border)
        .bg(background)
}

fn label(style: &ShowcaseStyle<'_>, name: impl Into<SharedString>) -> Text {
    let name: SharedString = name.into();
    text(name)
        .font_family(style.body.to_owned())
        .text_size(px(style.specimen.body_size * style.scale))
}

fn line(style: &ShowcaseStyle<'_>) -> View {
    view()
        .w_full()
        .h(px(1.0))
        .flex_shrink_0()
        .bg(style.color(style.palette.border))
}

fn outline(style: &ShowcaseStyle<'_>) -> View {
    view()
        .rounded(px(style.card_radius.0.min(10.0)))
        .border(px(1.0))
        .border_color(style.color(style.palette.border))
}

fn select_with_surface(
    style: &ShowcaseStyle<'_>,
    name: &'static str,
    fallback: &'static str,
    choices: &[&'static str],
    value: Signal<Option<SharedString>>,
    surface: View,
) -> Select {
    let content = choices.iter().copied().fold(
        SelectContent::new().classes(style.menu.popup_class(), style.menu.select_row_class()),
        |content, option| content.item(SelectItem::new(option, option)),
    );
    Select::new(
        name,
        SelectTrigger::new(SelectValue::new(fallback)).surface(surface),
        content,
    )
    .value(value)
}

fn outlined_select(
    style: &ShowcaseStyle<'_>,
    name: &'static str,
    fallback: &'static str,
    choices: &[&'static str],
    value: Signal<Option<SharedString>>,
) -> Select {
    let scale = style.scale;
    let ring = style.color(style.palette.ring);
    let muted = style.color(style.palette.muted_foreground);
    let surface = view()
        .w_full()
        .h(px(32.0 * scale))
        .flex_row()
        .items_center()
        .px(px(10.0 * scale))
        .gap(px(4.0 * scale))
        .border(px(1.0))
        .style_with(style.input_style())
        .focus_visible(move |style| style.ring(px(2.0)).ring_color(ring))
        .child(
            text(move || value.get().unwrap_or_else(|| fallback.into()))
                .font_family(style.body.to_owned())
                .text_size(px(14.0 * scale))
                .line_height(px(20.0 * scale))
                .flex_1()
                .min_w(px(0.0))
                .truncate(),
        )
        .child(line_icon("m4.5 6.5 3.5 3.5 3.5-3.5").text_color(muted));
    select_with_surface(style, name, fallback, choices, value, surface)
}

fn status(message: Signal<&'static str>) -> impl IntoElement {
    when(
        move || !message.get().is_empty(),
        move || {
            text(move || message.get())
                .text_sm()
                .accessibility_live_region(|| LiveRegion::Polite)
        },
    )
}

fn copy_text(content: &'static str, message: Signal<&'static str>, success: &'static str) {
    let result = set_clipboard(content);
    spawn(async move {
        message.set(if result.await == ClipboardWrite::Failed {
            "Could not copy to clipboard."
        } else {
            success
        });
    });
}

fn action(
    style: &ShowcaseStyle<'_>,
    name: &'static str,
    message: Signal<&'static str>,
    response: &'static str,
) -> View {
    style
        .button(name, ButtonVariant::Default)
        .on_press(move || message.set(response))
}

fn outline_button(style: &ShowcaseStyle<'_>, name: &'static str) -> Button {
    style.button(name, ButtonVariant::Outline)
}

pub(super) fn codespaces(style: &ShowcaseStyle<'_>, compact: bool) -> View {
    let local = signal(false);
    let status_message = signal("");
    let method = signal(0usize);
    const REPOSITORY: [(&str, &str, &str); 3] = [
        (
            "HTTPS",
            "https://github.com/csdog/nsh-foundation.git",
            "Clone using the web URL.",
        ),
        (
            "SSH",
            "git@github.com:csdog/nsh-foundation.git",
            "Use a password-protected SSH key.",
        ),
        (
            "GitHub CLI",
            "csdog/nsh-foundation",
            "Repository identifier for GitHub CLI.",
        ),
    ];

    let scale = style.scale;
    let inline = px(20.0 * scale);
    let fill = style.color(style.palette.muted);
    let card = style.color(style.palette.card);
    let ink = style.color(style.palette.card_foreground);
    let muted = style.color(style.palette.muted_foreground);
    let ring = style.color(style.palette.ring);
    let radius = px((style.button_radius.0 - 2.0).max(0.0));
    let small_height = px((style.specimen.button_height - 4.0).max(24.0));
    let small_text = px(style.specimen.button_size * scale * (12.8 / 14.0));
    let primary = style.color(style.palette.primary);
    let on_primary = style.color(style.palette.primary_foreground);
    let tone = style.menu;
    let border = style.color(style.palette.border);
    let create_codespace = inset_button_fill(
        button()
            .accessibility_label("Create Codespace")
            .size(ButtonSize::Small)
            .style_with(move |button| button.h(small_height).rounded(radius).px(px(10.0 * scale))),
        primary,
        radius,
    )
    .child(
        label(style, "Create Codespace")
            .font_weight(FontWeight::MEDIUM)
            .text_size(small_text)
            .line_height(px(18.2857 * scale))
            .text_color(on_primary),
    );
    let create_codespace = if style.pointer {
        create_codespace.pointer_cursor()
    } else {
        create_codespace
    };
    let divider = || {
        view()
            .self_stretch()
            .h(px(1.0))
            .bg(border)
            .mx(px(-8.0))
            .my_2()
    };

    let list = tabs()
        .orientation(Axis::Horizontal)
        .accessibility_label("Workspace location")
        .flex_row()
        .items_center()
        .w_full()
        .p(px(3.0))
        .h(px(32.0))
        .rounded(style.button_radius)
        .bg(fill)
        .children(
            [("Codespaces", false), ("Local", true)].map(|(name, on_device)| {
                let selected = move || local.get() == on_device;
                tab()
                    .selected(selected)
                    .on_press(move || local.set(on_device))
                    .flex_1()
                    .h(px(25.0))
                    .items_center()
                    .justify_center()
                    .rounded(radius)
                    .text_color(move || if selected() { ink } else { muted })
                    .style_when(selected, move |item| item.bg(card))
                    .focus_visible(move |item| item.ring(px(2.0)).ring_color(ring))
                    .child(
                        label(style, name)
                            .font_weight(FontWeight::MEDIUM)
                            .line_height(inline),
                    )
            }),
        );
    let icon_control = |name, glyph| {
        Button::new(name)
            .variant(ButtonVariant::Ghost)
            .size(ButtonSize::IconSmall)
            .style_with(move |button| button.rounded(radius).border(px(0.0)).text_color(ink))
            .icon_start(line_icon(glyph))
    };
    let menu_action = |label, message| {
        menu_item()
            .accessibility_label(label)
            .min_h(px(32.0))
            .px_2()
            .rounded(radius)
            .text_color(tone.foreground)
            .focus(move |item| item.bg(tone.accent).text_color(tone.accent_foreground))
            .on_select(move || status_message.set(message))
            .child(text(label).text_sm())
    };
    let cloud = view()
        .role(AccessibilityRole::Region)
        .label("Codespaces workspace")
        .accessibility_elements_hidden(local)
        .style_when(local, |panel| panel.hidden())
        .child(
            view()
                .flex_row()
                .items_center()
                .gap_2()
                .px(px(5.0))
                .pt(px(9.0))
                .pb(px(11.0))
                .child(
                    view()
                        .flex_1()
                        .min_w(px(0.0))
                        .gap_1()
                        .child(
                            label(style, "Codespaces")
                                .font_weight(FontWeight::MEDIUM)
                                .line_height(px(19.25 * scale))
                                .when(compact, |title| title.translate_y(px(scale))),
                        )
                        .child(style.muted("Your workspaces in the cloud").line_height(px(21.0 * scale))),
                )
                .child(
                    icon_control("New codespace", "M8 3v10M3 8h10")
                        .on_press(move || status_message.set("Codespace preview created.")),
                )
                .child(
                    menu()
                        .direction(style.direction)
                        .align(Align::End)
                        .offset(px(4.0))
                        .margin(px(8.0))
                        .popup_class(tone.popup_class())
                        .trigger(icon_control("Codespace options", "M3 8h.01m5 0h.01m5 0h.01").surface())
                        .child(menu_action("New with options...", "Codespace options preview selected."))
                        .child(menu_action("Configure container", "Container setup preview selected."))
                        .child(menu_action("Set up prebuilds", "Prebuild setup preview selected."))
                        .child(menu_separator())
                        .child(menu_action("Manage codespaces", "Codespace management preview selected."))
                        .child(menu_action("Share deep link", "Deep link preview selected."))
                        .child(menu_action("What are codespaces?", "Codespaces information preview selected.")),
                ),
        )
        .child(divider())
        .child(
            view()
                .p_4()
                .items_center()
                .translate_y(px(-scale))
                .gap_4()
                .child(
                    view()
                        .items_center()
                        .gap_2()
                        .child(
                            view()
                                .size(px(32.0))
                                .rounded(style.button_radius)
                                .mb_2()
                                .bg(fill)
                                .items_center()
                                .justify_center()
                                .text_color(ink)
                                .child(line_icon("M2 3h12v4H2z M2 9h12v4H2z M4 5h.01M4 11h.01")),
                        )
                        .child(label(style, "No codespaces").font_weight(FontWeight::MEDIUM).line_height(inline))
                        .child(
                            style
                                .muted("You don't have any codespaces with this repository checked out")
                                .text_center()
                                .max_w(px(238.0))
                                .line_height(px(22.75 * scale)),
                        ),
                )
                .child(
                    view()
                        .items_center()
                        .gap(px(10.0))
                        .child(
                            create_codespace
                                .on_press(move || status_message.set("Codespace preview created.")),
                        )
                        .child(
                            view()
                                .role(AccessibilityRole::Button)
                                .label("Learn more about codespaces")
                                .focusable(true)
                                .focus_visible(move |button| button.ring(px(2.0)).ring_color(ring))
                                .on_press(move || status_message.set("Codespaces information preview selected."))
                                .child(
                                    style.muted("Learn more about codespaces")
                                        .text_size(px(12.0 * scale))
                                        .line_height(px(16.0 * scale))
                                        .translate_y(px(-scale))
                                        .underline()
                                        .underline_offset(px(4.0)),
                                ),
                        ),
                ),
        )
        .child(divider())
        .child(
            style.muted("Codespace usage for this repository is paid for by ")
                .p(px(6.0))
                .translate_y(px(-2.0 * scale))
                .text_size(px(12.0 * scale))
                .line_height(px(16.0 * scale))
                .child(text("shadcn").font_weight(FontWeight::MEDIUM))
                .child(text(".")),
        );
    let local_panel = view()
        .role(AccessibilityRole::Region)
        .label("Local workspace")
        .accessibility_elements_hidden(move || !local.get())
        .style_when(move || !local.get(), |panel| panel.hidden())
        .gap_2()
        .child(
            label(style, "Clone repository")
                .font_weight(FontWeight::MEDIUM)
                .line_height(inline),
        )
        .child(
            tabs()
                .orientation(Axis::Horizontal)
                .accessibility_label("Repository address format")
                .flex_row()
                .gap_2()
                .children(
                    REPOSITORY
                        .into_iter()
                        .enumerate()
                        .map(|(index, (name, _, _))| {
                            let selected = move || method.get() == index;
                            let border = style.color(style.palette.border);
                            tab()
                                .selected(selected)
                                .on_press(move || method.set(index))
                                .px_2()
                                .py_1()
                                .border_b(px(1.0))
                                .border_color(move || if selected() { ink } else { border })
                                .focus_visible(move |item| item.ring(px(2.0)).ring_color(ring))
                                .child(label(style, name).line_height(inline))
                        }),
                ),
        )
        .child(
            outline(style)
                .p_2()
                .gap_2()
                .bg(fill.opacity(0.3))
                .child(
                    view()
                        .flex_row()
                        .items_center()
                        .gap_2()
                        .child(
                            input()
                                .label("Repository address or identifier")
                                .value(move || REPOSITORY[method.get()].1.to_owned())
                                .readonly(true)
                                .min_w(px(0.0))
                                .flex_1()
                                .style_with(style.input_style()),
                        )
                        .child(
                            icon_control(
                                "Copy repository address or identifier",
                                "M6 5h7v9H6z M3 11V2h7",
                            )
                            .on_press(move || {
                                copy_text(
                                    REPOSITORY[method.get_untracked()].1,
                                    status_message,
                                    "Repository reference copied.",
                                );
                            }),
                        ),
                )
                .child(
                    text(move || REPOSITORY[method.get()].2)
                        .text_color(muted)
                        .text_size(px(14.0 * scale))
                        .line_height(inline),
                ),
        )
        .child(line(style))
        .children(["Open with GitHub Desktop", "Download ZIP"].map(|name| {
            style
                .button(name, ButtonVariant::Ghost)
                .style_with(|button| button.justify_start())
                .on_press(move || status_message.set("Local repository action preview selected."))
        }));
    let adjustment = if style.is_nova_at_default_zoom() {
        1.0
    } else {
        0.0
    };
    let height = if compact { 439.0 } else { 423.0 };
    frame(style, "create-codespaces-card", height - adjustment).child(
        body(style)
            .gap_2()
            .child(list)
            .child(cloud)
            .child(local_panel)
            .child(status(status_message)),
    )
}

pub(super) fn invoice(style: &ShowcaseStyle<'_>) -> View {
    let message = signal("");
    let rows = [
        ["Design System License", "1", "$499.00", "$499.00"],
        ["Priority Support", "12", "$99.00", "$1,188.00"],
        ["Custom Components", "3", "$250.00", "$750.00"],
        ["", "", "Subtotal", "$2,437.00"],
        ["", "", "Tax", "$0.00"],
        ["", "", "Total Due", "$2,437.00"],
    ];
    let scale = style.scale;
    let widths = [170.19, 39.88, 74.14, 86.98].map(|width| px(width * scale));
    let table_width = px(widths.iter().map(|width| width.0).sum());
    let border = style.color(style.palette.border);
    let rtl = style.direction == super::LayoutDirection::Rtl;
    // Smaller tracks and wider fonts need intrinsic text boxes to keep the end inset.
    let align_in_cell = scale >= 1.0 && style.body == super::Preset::default().preview_font(false);
    let table_text = |copy, column, numeric| {
        label(style, copy)
            .text_size(px(14.0 * scale))
            .line_height(px(20.0 * scale))
            .whitespace_nowrap()
            .when(numeric, |text| text.tabular_nums())
            .when(column != 0 && align_in_cell, |text| {
                text.w_full()
                    .when(rtl, |text| text.text_left())
                    .when(!rtl, |text| text.text_right())
            })
    };
    let header = table_header().child(
        table_row()
            .min_h(px(40.0 * scale))
            .items_center()
            .border_b(px(1.0))
            .border_color(border)
            .children(
                ["Item", "Qty", "Rate", "Amount"]
                    .into_iter()
                    .enumerate()
                    .map(|(column, name)| {
                        table_head()
                            .w(widths[column])
                            .flex_shrink_0()
                            .px_2()
                            .when(column == 0, |cell| cell.flex_grow(1.0))
                            .when(column != 0 && !align_in_cell, |cell| cell.items_end())
                            .child(
                                table_text(name, column, false)
                                    .font_weight(FontWeight::MEDIUM)
                                    .translate_y(px(-scale)),
                            )
                    }),
            ),
    );
    let invoices = table_body().children(rows.into_iter().enumerate().map(|(index, row)| {
        table_row()
            .min_h(px(if index == 5 { 36.5 } else { 37.0 } * scale))
            .items_center()
            .when(index != 5, |row| row.border_b(px(1.0)).border_color(border))
            .children(row.into_iter().enumerate().map(|(column, value)| {
                table_cell()
                    .w(widths[column])
                    .flex_shrink_0()
                    .pr_2()
                    .when(index < 3 || column != 2, |cell| cell.pl_2())
                    .when(column == 0, |cell| cell.flex_grow(1.0))
                    .when(column != 0 && !align_in_cell, |cell| cell.items_end())
                    .child(table_text(
                        value,
                        column,
                        column == 3 || (index < 3 && column != 0),
                    ))
            }))
    }));
    let footer_fill = style.color(style.palette.muted).opacity(0.5);
    let ring = style.color(style.palette.ring);
    let button_height = px((style.specimen.button_height - 4.0).max(24.0));
    let button_radius = px((style.button_radius.0 - 2.0).max(0.0));
    let font = px(style.specimen.button_size * scale * (12.8 / 14.0));
    let invoice_button = |name, variant| {
        let (background, foreground, border) = if variant == ButtonVariant::Default {
            (
                style.color(style.palette.primary),
                style.color(style.palette.primary_foreground),
                AdaptiveColor::TRANSPARENT.light,
            )
        } else {
            let input = style.color(style.palette.input);
            let background = if style.dark {
                input.opacity(0.3)
            } else {
                style.color(style.palette.card)
            };
            (
                background,
                style.color(style.palette.card_foreground),
                input,
            )
        };
        let button = button()
            .accessibility_label(name)
            .variant(variant)
            .size(ButtonSize::Small)
            .style_with(move |button| {
                button
                    .h(button_height)
                    .rounded(button_radius)
                    .px(px(10.0 * scale))
                    .bg(background)
                    .border_color(border)
            })
            .child(
                label(style, name)
                    .font_weight(FontWeight::MEDIUM)
                    .text_size(font)
                    .line_height(px(18.2857 * scale))
                    .text_color(foreground),
            );
        if style.pointer {
            button.pointer_cursor()
        } else {
            button
        }
    };

    frame(style, "create-invoice", 417.0)
        .child(
            body(style)
                .child(
                    view()
                        .flex_row()
                        .items_start()
                        .justify_between()
                        .gap_1()
                        .child(
                            view()
                                .min_w(px(0.0))
                                .flex_1()
                                .gap_1()
                                .child(
                                    style
                                        .heading("Invoice #INV-2847", 16.0)
                                        .line_height(px(22.0 * scale)),
                                )
                                .child(
                                    style
                                        .muted("Due March 30, 2026")
                                        .line_height(px(20.0 * scale))
                                        .translate_y(px(-scale)),
                                ),
                        )
                        .child(Badge::new("Pending").variant(BadgeVariant::Secondary)),
                )
                .child(
                    scroll()
                        .test_id("create-invoice-table-scroll")
                        .role(AccessibilityRole::Region)
                        .label("Invoice line items")
                        .focusable(true)
                        .focus_visible(move |frame| frame.ring(px(2.0)).ring_color(ring))
                        .horizontal()
                        .direction(style.direction)
                        .scrollbar(false)
                        .w_full()
                        .min_h(px(261.5 * scale))
                        .flex_shrink_0()
                        .child(
                            table()
                                .accessibility_label("Invoice items")
                                .w_full()
                                .min_w(table_width)
                                .child(header)
                                .child(invoices),
                        ),
                )
                .child(status(message)),
        )
        .child(
            footer(style)
                .style_with(move |footer| footer.bg(footer_fill))
                .child(
                    invoice_button("Download PDF", ButtonVariant::Outline)
                        .on_press(move || message.set("Invoice export is a preview.")),
                )
                .child(
                    invoice_button("Pay Now", ButtonVariant::Default)
                        .on_press(move || message.set("Payment preview selected.")),
                ),
        )
}

fn line_icon(path: &'static str) -> CanvasView {
    canvas(
        Painter::new()
            .stroke_style_from_view(SvgPaint::CurrentColor)
            .line_width(1.4)
            .line_cap(LineCap::Round)
            .line_join(LineJoin::Round)
            .stroke_svg(path),
    )
    .size(px(16.0))
    .flex_shrink_0()
    .accessibility_elements_hidden(true)
}

pub(super) fn observability(style: &ShowcaseStyle<'_>, compact: bool) -> View {
    let message = signal("");
    let scale = style.scale;
    let wash = style.color(style.palette.muted).opacity(0.5);
    frame(style, "create-observability-card", if compact { 407.0 } else { 398.0 })
        .child(observability_image(style))
        .child(
            body(style)
                .gap_1()
                .child(
                    style
                        .heading("Observability Plus is replacing Monitoring", 16.0)
                        .line_height(px(22.0 * style.scale)),
                )
                .child(
                    style
                        .muted("Switch to the improved way to explore your data, with natural language. Monitoring will no longer be available on the Pro plan in November, 2025")
                        .line_height(px(20.0 * scale))
                        .translate_y(px(-scale)),
                )
                .child(status(message)),
        )
        .child(
            footer(style)
                .bg(wash)
                .child(
                    style
                        .button("Create Query", ButtonVariant::Default)
                        .icon_end(line_icon("M8 3v10M3 8h10"))
                        .style_with(move |button| {
                            button
                                .pl(px(10.0 * scale))
                                .pr(px(8.0 * scale))
                                .gap(px(6.0 * scale))
                        })
                        .on_press(move || message.set("Query preview opened."))
                        .translate_y(px(-1.0 * scale)),
                )
                .child(
                    view()
                        .translate_y(px(-1.0 * scale))
                        .child(Badge::new("Warning").variant(BadgeVariant::Secondary)),
                ),
        )
}

fn observability_image(style: &ShowcaseStyle<'_>) -> View {
    // Photo by mymind. Source: https://images.unsplash.com/photo-1604076850742-4c7221f3101b
    // License: https://unsplash.com/license.
    view()
        .relative()
        .w_full()
        .aspect_ratio(16.0 / 9.0)
        .flex_shrink_0()
        .child(
            image(asset!("create-observability.jpg"))
                .label("Photo by mymind on Unsplash")
                .w_full()
                .h_full()
                .object_fit(ResizeMode::Cover)
                .grayscale(1.0)
                .brightness(0.6),
        )
        .child(
            view()
                .absolute()
                .inset_0()
                .bg(style.color(style.palette.primary))
                .opacity(0.5)
                .mix_blend_mode(BlendMode::Color)
                .pointer_events(PointerEvents::None)
                .accessibility_elements_hidden(true),
        )
}

fn preview_check_mark(style: &ShowcaseStyle<'_>, checked: Signal<bool>) -> View {
    let primary = style.color(style.palette.primary);
    let foreground = style.color(style.palette.primary_foreground);
    let border = style.color(style.palette.input);
    let ring = style.color(style.palette.ring);
    let fill = if style.dark {
        border.opacity(0.3)
    } else {
        AdaptiveColor::TRANSPARENT.light
    };
    view()
        .size(px(16.0))
        .rounded(px(4.0))
        .border(px(1.0))
        .border_color(move || if checked.get() { primary } else { border })
        .bg(move || if checked.get() { primary } else { fill })
        .group_focus_visible(move |mark| mark.ring(px(2.0)).ring_color(ring))
        .accessibility_elements_hidden(true)
        .child(when(
            move || checked.get(),
            move || {
                line_icon("m3 7 3.5 3.5 6-6")
                    .size(px(14.0))
                    .text_color(foreground)
            },
        ))
}

pub(super) fn shipping(style: &ShowcaseStyle<'_>, drafts: Drafts) -> View {
    const DEFAULT_ADDRESS: &str = "Save as default address";

    let draft = drafts.shipping;
    let message = signal("");
    let scale = style.scale;
    let line = px(20.0 * scale);
    let mark = element_ref();
    let footer_fill = style.color(style.palette.muted).opacity(0.5);
    let button_height = px((style.specimen.button_height - 4.0).max(24.0));
    let button_radius = px((style.button_radius.0 - 2.0).max(0.0));
    let button_font = px(style.specimen.button_size * scale * (12.8 / 14.0));
    let small_button = |name, variant| {
        let primary = variant == ButtonVariant::Default;
        let (background, foreground, border) = if primary {
            (
                style.color(style.palette.primary),
                style.color(style.palette.primary_foreground),
                AdaptiveColor::TRANSPARENT.light,
            )
        } else {
            let border = style.color(style.palette.input);
            let background = if style.dark {
                border.opacity(0.3)
            } else {
                style.color(style.palette.card)
            };
            (
                background,
                style.color(style.palette.card_foreground),
                border,
            )
        };
        let control = button()
            .accessibility_label(name)
            .variant(variant)
            .size(ButtonSize::Small)
            .style_with(move |button| {
                button
                    .h(button_height)
                    .rounded(button_radius)
                    .px(px(10.0 * scale))
                    .bg(background)
                    .border_color(border)
            })
            .child(
                label(style, name)
                    .font_weight(FontWeight::MEDIUM)
                    .text_size(button_font)
                    .line_height(px(18.2857 * scale))
                    .text_color(foreground),
            );
        if style.pointer {
            control.pointer_cursor()
        } else {
            control
        }
    };
    let field_label = |name| {
        label(style, name)
            .font_weight(FontWeight::MEDIUM)
            .line_height(px(14.0 * scale))
            .translate_y(px(-scale))
    };
    let address = |name: &'static str, placeholder, value: Signal<String>| {
        let control = element_ref();
        view()
            .flex_1()
            .min_w(px(0.0))
            .gap_2()
            .child(Label::render(field_label(name)).for_control(control))
            .child(
                input()
                    .label(name)
                    .element_ref(&control)
                    .placeholder(placeholder)
                    .value(value)
                    .on_change(move |edit: &str| value.set(edit.to_owned()))
                    .w_full()
                    .style_with(style.input_style()),
            )
    };
    let region = |name, fallback, choices: &[&'static str], value| {
        view()
            .flex_1()
            .min_w(px(0.0))
            .gap_2()
            .child(field_label(name))
            .child(outlined_select(style, name, fallback, choices, value))
    };

    frame(style, "create-shipping-address", 467.0)
        .child(
            body(style)
                .child(
                    view()
                        .gap_1()
                        .child(
                            style
                                .heading("Shipping Address", 16.0)
                                .line_height(px(22.0 * scale)),
                        )
                        .child(
                            style
                                .muted("Where should we deliver?")
                                .line_height(line)
                                .translate_y(px(-scale)),
                        ),
                )
                .child(
                    view()
                        .gap(px(20.0))
                        .child(address("Street address", "123 Main Street", draft.street))
                        .child(address("Apt / Suite", "Apt 4B", draft.suite))
                        .child(
                            view()
                                .flex_row()
                                .gap_4()
                                .child(address("City", "San Francisco", draft.city))
                                .child(region(
                                    "State",
                                    "California",
                                    &["California", "New York", "Texas"],
                                    draft.state,
                                )),
                        )
                        .child(
                            view()
                                .flex_row()
                                .gap_4()
                                .child(address("ZIP Code", "94102", draft.zip))
                                .child(region(
                                    "Country",
                                    "United States",
                                    &["United States", "Canada", "United Kingdom"],
                                    draft.country,
                                )),
                        )
                        .child(
                            view()
                                .flex_row()
                                .items_center()
                                .gap_2()
                                .child(
                                    nsh_base::checkbox()
                                        .accessibility_label(DEFAULT_ADDRESS)
                                        .checked(draft.is_default)
                                        .on_change(move |checked: &bool| {
                                            draft.is_default.set(*checked)
                                        })
                                        .element_ref(&mark)
                                        .group()
                                        .hit_slop(nsh_core::geometry::Edges::all(px(6.0)))
                                        .indicator(preview_check_mark(style, draft.is_default)),
                                )
                                .child(
                                    Label::render(
                                        label(style, DEFAULT_ADDRESS)
                                            .line_height(px(14.0 * scale))
                                            .translate_y(px(-scale))
                                            .selectable(false),
                                    )
                                    .for_control(mark)
                                    .on_activate(move || {
                                        draft.is_default.update(|checked| *checked = !*checked)
                                    }),
                                ),
                        ),
                )
                .child(status(message)),
        )
        .child(
            footer(style)
                .style_with(move |footer| footer.bg(footer_fill))
                .child(
                    small_button("Cancel", ButtonVariant::Outline)
                        .on_press(move || message.set("")),
                )
                .child(
                    small_button("Save Address", ButtonVariant::Default)
                        .on_press(move || message.set("Address saved for this preview.")),
                ),
        )
}

const TRAFFIC: [(&str, f64, f64); 6] = [
    ("January", 186.0, 80.0),
    ("February", 305.0, 200.0),
    ("March", 237.0, 120.0),
    ("April", 73.0, 190.0),
    ("May", 209.0, 130.0),
    ("June", 214.0, 140.0),
];

pub(super) fn traffic(style: &ShowcaseStyle<'_>, compact: bool) -> View {
    let message = signal("");
    let hovered = signal(None::<u32>);
    let width = signal(0.0_f32);
    let scale = style.scale;
    let inset = px(16.0 * scale);
    let direction = style.direction;
    let rtl = direction == super::LayoutDirection::Rtl;
    let desktop = style.color(style.palette.chart_1);
    let mobile = style.color(style.palette.chart_2);
    let border = style.color(style.palette.border);
    let wash = style.color(style.palette.muted).opacity(0.5);
    let ring = style.color(style.palette.ring);
    let series = [
        ChartSeries::new("desktop", "Desktop", desktop),
        ChartSeries::new("mobile", "Mobile", mobile),
    ];
    let chart_height = move || {
        let measured = width.get();
        let measured = if measured > 0.0 {
            measured * 9.0 / 16.0
        } else {
            (if compact { 163.0 } else { 180.0 }) * scale
        };
        measured.clamp(66.0 * scale, 180.0 * scale)
    };
    let plot_height = move || ((chart_height() / scale).floor() - 66.0).max(0.0) * scale;
    let available_bar_width = move || width.get() / TRAFFIC.len() as f32 * (1.0 - BAR_BAND_PADDING);
    let bar_width = move || paired_bar_width_for_band(available_bar_width() / scale) * scale;
    let bar_gap = PAIRED_BAR_GAP * scale;
    // Match the reference's 3px dashes and gaps at 320, 160, and zero.
    let dashed_grid = canvas(move || {
        let width = width.get();
        let height = plot_height();
        let painter = Painter::new()
            .stroke_color(border)
            .line_width(1.0)
            .line_dash(&[px(3.0 * scale), px(3.0 * scale)])
            .begin_path();
        if width <= 0.0 || height < 1.0 {
            return painter;
        }
        let center = (height / 2.0).floor() + 0.5;
        [0.5, center, height - 0.5]
            .into_iter()
            .fold(painter, |painter, y| {
                painter.move_to(0.0, y).line_to(width, y)
            })
            .stroke()
    })
    .absolute()
    .top_0()
    .left_0()
    .w_full()
    .h_full()
    .pointer_events(PointerEvents::None)
    .accessibility_elements_hidden(true);
    let mut corners = BarCornerRadii::default();
    if !matches!(style.style_name, "Lyra" | "Sera") {
        corners.top_left = px(6.0 * scale);
        corners.top_right = px(6.0 * scale);
    }

    let chart = plot()
        .data(Rows::from_columns(
            TRAFFIC.len(),
            [
                (
                    "desktop".into(),
                    TRAFFIC.map(|(_, value, _)| value).to_vec(),
                ),
                ("mobile".into(), TRAFFIC.map(|(_, _, value)| value).to_vec()),
            ],
        ))
        .x_scale(move || {
            let mut bands = BandScale::default();
            bands.padding_inner = percentage(BAR_BAND_PADDING);
            bands.padding_outer = percentage(BAR_BAND_PADDING / 2.0);
            bands.reverse = rtl;
            let bar_width = bar_width();
            if bar_width > 0.0 {
                bands.max_band_width = Some(px(2.0 * bar_width + bar_gap));
                bands.group_padding = percentage(bar_gap / (bar_width + bar_gap));
            } else {
                bands.group_padding = percentage(0.16);
            }
            Scale::Band(bands)
        })
        .y_scale(Scale::Linear {
            domain: Some([0.0, 320.0]),
            reverse: false,
        })
        .accessibility_label("Traffic channels")
        .accessibility_value(move || {
            let (month, desktop, mobile) = TRAFFIC.get(hovered.get()? as usize)?;
            let mut description = PlotAccessibilityValue::default();
            description.text = Some(format!("{month}, Desktop {desktop}, Mobile {mobile}").into());
            Some(description)
        })
        .on_hover_change(move |index: &Option<u32>| hovered.set(*index))
        .w_full()
        .h(move || px(plot_height()))
        .flex_shrink_0()
        .focus_visible(move |style| style.ring(px(2.0)).ring_color(ring))
        .tooltip_placement(TooltipPlacement::Pointer)
        .tooltip_offset(px(8.0 * scale))
        .tooltip_content(dynamic(move || {
            let (month, desktop, mobile) = TRAFFIC.get(hovered.get()? as usize)?;
            Some(
                ChartTooltipContent::new(
                    *month,
                    vec![
                        ChartTooltipRow::new(series[0].clone(), *desktop),
                        ChartTooltipRow::new(series[1].clone(), *mobile),
                    ],
                )
                .indicator(ChartIndicator::Dashed)
                .direction(direction),
            )
        }))
        .child(dashed_grid)
        .child(
            view()
                .absolute()
                .inset(px(0.0))
                .pointer_events(PointerEvents::None)
                .translate_x(move || {
                    let width = bar_width();
                    if width <= 0.0 {
                        return px(0.0);
                    }
                    // Leave the space from rounding after the bars in each band.
                    let offset = (2.0 * width + bar_gap - available_bar_width()) / 2.0;
                    px(if rtl { -offset } else { offset })
                })
                .child(
                    bar()
                        .value(RowAccessor::key("desktop"))
                        .fill_color(desktop)
                        .corner_radii(corners),
                )
                .child(
                    bar()
                        .value(RowAccessor::key("mobile"))
                        .fill_color(mobile)
                        .corner_radii(corners),
                ),
        )
        .child(
            plot_axis()
                .ticks(6)
                .format(TickFormat::from_fn(|value, _| {
                    TRAFFIC
                        .get(value as usize)
                        .map_or_else(SharedString::default, |row| row.0[..3].into())
                }))
                .label_class("pt-2.5 text-xs text-muted-foreground"),
        );
    let chart = view()
        .w_full()
        .flex_shrink_0()
        .h(move || px(chart_height()))
        .pt(px(7.0 * scale))
        .gap(px((if compact { 32.0 } else { 31.0 }) * scale))
        .on_layout(move |bounds: &Bounds<Points>| width.set(bounds.size.width.0))
        .child(chart)
        .child(
            view()
                .flex_row()
                .h(px(28.0 * scale))
                .justify_center()
                .items_end()
                .gap(inset)
                .translate_y(px((if compact { -3.0 } else { -2.0 }) * scale))
                .children(
                    [("Desktop", desktop), ("Mobile", mobile)].map(|(name, color)| {
                        view()
                            .flex_row()
                            .items_center()
                            .gap(px(6.0 * scale))
                            .child(view().size(px(8.0 * scale)).rounded(px(2.0)).bg(color))
                            .child(
                                label(style, name)
                                    .text_size(px(12.0 * scale))
                                    .line_height(px(16.0 * scale)),
                            )
                    }),
                ),
        );
    let desktop_total: f64 = TRAFFIC.iter().map(|(_, value, _)| value).sum();
    let mobile_total: f64 = TRAFFIC.iter().map(|(_, _, value)| value).sum();
    let delta = (100.0 * (desktop_total - mobile_total) / mobile_total).round();
    frame(style, "create-bar-chart-card", if compact { 394.0 } else { 411.0 })
        .child(
            view()
                .w_full()
                .p(inset)
                .pb(px((if compact { 14.0 } else { 15.0 }) * scale))
                .gap(inset)
                .child(
                    view()
                        .gap(px(4.0 * scale))
                        .child(
                            style.heading("Traffic channels", 18.0)
                                .line_height(px(24.75 * scale))
                                .translate_y(px(-scale)),
                        )
                        .child(
                            style
                                .muted("Monthly desktop and mobile traffic for the last six months—compare volume and mix across platforms and devices at a glance.")
                                .line_height(px(19.25 * scale))
                                .number_of_lines(2u32),
                        ),
                )
                .child(chart)
                .child(
                    view().flex_row().children(
                        [
                            ("DESKTOP", format_value(desktop_total)),
                            ("MOBILE", format_value(mobile_total)),
                            ("MIX DELTA", format!("{delta:+}%")),
                        ]
                        .into_iter()
                        .enumerate()
                        .map(|(index, (name, value))| {
                            view()
                                .items_center()
                                .flex_1()
                                .when(index != 0, |summary| {
                                    let summary = summary.border_color(border.opacity(0.6));
                                    if rtl { summary.border_r(px(1.0)) } else { summary.border_l(px(1.0)) }
                                })
                                .child(
                                    style.muted(name)
                                        .text_size(px(10.4 * scale))
                                        .line_height(px(15.0 * scale))
                                        .translate_y(px(-2.0 * scale)),
                                )
                                .child(
                                    label(style, value)
                                        .font_weight(FontWeight::MEDIUM)
                                        .tabular_nums()
                                        .line_height(px(20.0 * scale))
                                        .translate_y(px(-2.0 * scale)),
                                )
                        }),
                    ),
                )
                .child(status(message)),
        )
        .child(
            footer(style)
                .p(inset)
                .bg(wash)
                .child(action(style, "View report", message, "Traffic report preview selected.").w_full()),
        )
}

pub(super) fn invite(style: &ShowcaseStyle<'_>, drafts: Drafts) -> View {
    const INVITE_URL: &str = "https://app.co/invite/x8f2k";
    const COPY: &str = "M10 8h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H10a2 2 0 0 1-2-2V10a2 2 0 0 1 2-2z M4 16a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2";

    let draft = drafts.invite;
    let message = signal("");
    let invite_link = element_ref();
    let scale = style.scale;
    let compact = super::super::create_canvas::preview_is_compact();
    let compact_nova = compact && style.specimen.uses_card_ring && scale == 1.0;
    let line_height = px(20.0 * scale);
    let ring = style.color(style.palette.ring);
    let muted = style.color(style.palette.muted_foreground);
    let footer_fill = style.color(style.palette.muted).opacity(0.5);
    let outline_fill = if style.dark {
        style.color(style.palette.input).opacity(0.3)
    } else {
        style.color(style.palette.card)
    };
    let rtl = style.direction == super::LayoutDirection::Rtl;
    let reviewer = |index: usize, role: &'static str| {
        let email = draft.emails[index];
        let value = draft.roles[index];
        let content = SelectContent::new()
            .classes(style.menu.popup_class(), style.menu.select_row_class())
            .align_item_with_trigger(false)
            .align(Align::End)
            .item(SelectItem::new("Admin", "Admin"))
            .item(SelectItem::new("Editor", "Editor"))
            .item(SelectItem::new("Viewer", "Viewer"));
        let trigger = view()
            .flex_row()
            .w_full()
            .h(px(32.0))
            .items_center()
            .gap(px(6.0))
            .when(rtl, |control| control.pl(px(8.0)).pr(px(10.0)))
            .when(!rtl, |control| control.pl(px(10.0)).pr(px(8.0)))
            .border(px(1.0))
            .focus_visible(move |control| control.ring(px(2.0)).ring_color(ring))
            .style_with(style.input_style())
            .child(
                text(move || value.get().unwrap_or_else(|| role.into()))
                    .flex_1()
                    .min_w(px(0.0))
                    .text_size(px(14.0 * scale))
                    .line_height(line_height)
                    .when(!compact, |label| label.translate_y(px(-scale)))
                    .truncate(),
            )
            .child(line_icon("M4 6.5 8 10l4-3.5").text_color(muted));
        view()
            .flex_row()
            .items_center()
            .gap_2()
            .child(
                input()
                    .label("Email address")
                    .keyboard_type(KeyboardType::Email)
                    .placeholder(if index == 2 { "name@example.com" } else { "" })
                    .value(email)
                    .on_change(move |value: &str| email.set(value.to_owned()))
                    .flex_1()
                    .min_w(px(0.0))
                    .when(compact, |input| input.pt(px(scale)))
                    .style_with(style.input_style()),
            )
            .child(
                view().w(px(96.0)).flex_shrink_0().child(
                    Select::new(
                        "Invite role",
                        SelectTrigger::new(SelectValue::new(role)).surface(trigger),
                        content,
                    )
                    .value(value),
                ),
            )
    };
    frame(style, "create-invite-team", 370.0)
        .child(
            body(style)
                .child(
                    view()
                        .gap_1()
                        .child(
                            style
                                .heading("Invite Team", 16.0)
                                .line_height(px(22.0 * scale))
                                .when(compact, |title| title.translate_y(px(scale))),
                        )
                        .child(
                            style
                                .muted("Add members to your workspace")
                                .line_height(line_height)
                                .when(!compact, |copy| copy.translate_y(px(-scale))),
                        ),
                )
                .child(
                    view()
                        .gap_3()
                        .child(reviewer(0, "Editor"))
                        .child(reviewer(1, "Viewer"))
                        .child(
                            reviewer(2, "Viewer")
                                .accessibility_elements_hidden(move || !draft.added.get())
                                .style_when(move || !draft.added.get(), |style| style.hidden()),
                        ),
                )
                .child(
                    outline_button(style, "Add another")
                        .style_with(move |button| button.bg(outline_fill))
                        .icon_start(line_icon("M8 3v10M3 8h10"))
                        .on_press(move || draft.added.set(true))
                        .w_full(),
                )
                .child(line(style))
                .child(
                    view()
                        .gap_2()
                        .child(
                            Label::render(
                                label(style, "Or share invite link")
                                    .font_weight(FontWeight::MEDIUM)
                                    .line_height(px(14.0 * scale)),
                            )
                            .for_control(invite_link),
                        )
                        .child(
                            outline(style)
                                .h(px(32.0))
                                .flex_row()
                                .items_center()
                                .when(rtl, |field| field.pl_1())
                                .when(!rtl, |field| field.pr_1())
                                .focus_within(move |field| {
                                    field
                                        .border_color(ring)
                                        .ring(px(3.0))
                                        .ring_color(ring.opacity(0.3))
                                })
                                .style_with(style.input_style())
                                .child(
                                    input()
                                        .label("Or share invite link")
                                        .element_ref(&invite_link)
                                        .value(INVITE_URL)
                                        .readonly(true)
                                        .flex_1()
                                        .min_w(px(0.0))
                                        .h_full()
                                        .when(compact, |input| input.pt(px(2.0 * scale)))
                                        .focus_visible(|input| input.ring(px(0.0)))
                                        .style_with(|input| {
                                            input.border(px(0.0)).bg(AdaptiveColor::TRANSPARENT)
                                        }),
                                )
                                .child(
                                    Button::new("Copy invite link")
                                        .variant(ButtonVariant::Ghost)
                                        .size(ButtonSize::IconExtraSmall)
                                        .style_with(|button| button.rounded(px(7.0)))
                                        .icon_start(
                                            canvas(
                                                Painter::new()
                                                    .scale(16.0 / 24.0, 16.0 / 24.0)
                                                    .stroke_style_from_view(SvgPaint::CurrentColor)
                                                    .line_width(2.0)
                                                    .line_cap(LineCap::Round)
                                                    .line_join(LineJoin::Round)
                                                    .stroke_svg(COPY),
                                            )
                                            .size(px(16.0))
                                            .text_color(muted)
                                            .accessibility_elements_hidden(true),
                                        )
                                        .on_press(move || {
                                            copy_text(INVITE_URL, message, "Invite link copied.");
                                        }),
                                ),
                        ),
                )
                .child(status(message)),
        )
        .child(
            footer(style)
                .when(compact_nova, |footer| footer.pb(px(15.0)))
                .style_with(move |footer| footer.bg(footer_fill))
                .child(
                    style
                        .button("Send Invites", ButtonVariant::Default)
                        .style_with(move |button| button.w_full())
                        .on_press(move || message.set("Invitations prepared for this preview.")),
                ),
        )
}

pub(super) fn agent(style: &ShowcaseStyle<'_>, compact: bool) -> View {
    const CHECK_CIRCLE: &str = "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0Z";
    let message = signal("");
    let scale = style.scale;
    let foreground = style.color(style.palette.card_foreground);
    let primary = style.color(style.palette.primary);
    let on_primary = style.color(style.palette.primary_foreground);
    let footer_fill = style.color(style.palette.muted).opacity(0.5);
    let outline_fill = if style.dark {
        style.color(style.palette.input).opacity(0.3)
    } else {
        style.color(style.palette.card)
    };
    let sera = style.style_name == "Sera";
    let term = |copy, name: Option<&'static str>, notice| {
        view()
            .align_text_bottom()
            .focusable(name.is_some())
            .accessibility_elements_hidden(name.is_none())
            .when_some(name, |link, label| {
                link.role(AccessibilityRole::Link).label(label)
            })
            .cursor_pointer()
            .hover(|span| span.underline())
            .focus_visible(|span| span.underline())
            .on_press(move || message.set(notice))
            .child(style.muted(copy).line_height(px(18.0 * style.scale)))
    };
    let strong = |copy| {
        text(copy)
            .font_weight(FontWeight::MEDIUM)
            .text_color(foreground)
    };
    let description = style
        .muted("Your use is subject to Vercel's ")
        .line_height(px(20.0 * style.scale))
        .child(term(
            "Public Beta",
            Some("Public Beta Agreement"),
            "Public Beta Agreement link preview.",
        ))
        // Break between these words while keeping a single keyboard stop.
        .child(text(" "))
        .child(term(
            "Agreement",
            None,
            "Public Beta Agreement link preview.",
        ))
        .child(text(" and "))
        .child(term(
            "AI Product Terms",
            Some("AI Product Terms"),
            "AI Product Terms link preview.",
        ))
        .child(text("."));
    let features = [
        style
            .muted("")
            .child(strong("Code reviews"))
            .child(text(" with full codebase context to catch "))
            .child(strong("hard-to-find"))
            .child(text(" bugs.")),
        style
            .muted("")
            .child(strong("Code suggestions"))
            .child(text(" validated in sandboxes before\u{a0}you\u{a0}merge.")),
        style
            .muted("")
            .child(strong("Root-cause analysis"))
            .child(text(" for production issues with deployment context. "))
            .child(
                Badge::new("Requires Observability Plus")
                    .variant(BadgeVariant::Secondary)
                    .colors(style.palette.chart_1, style.palette.chart_5),
            ),
    ];
    frame(
        style,
        "create-activate-agent-dialog",
        if compact { 467.0 } else { 444.0 },
    )
    .child(
        body(style)
            .pb(px((style.specimen.padding - 3.0).max(0.0)))
            .child(
                view()
                    .gap_1()
                    .child(
                        style
                            .heading("Ship faster & safer with Vercel Agent", 16.0)
                            .when(compact, |heading| heading.translate_y(px(1.0)))
                            .line_height(px(22.0 * style.scale)),
                    )
                    .child(description.translate_y(px((if compact { 1.0 } else { -0.5 }) * scale))),
            )
            .child(view().children(features.into_iter().enumerate().map(|(index, feature)| {
                view()
                    .flex_row()
                    .items_start()
                    .gap_2()
                    .px(px(1.0))
                    .py(px(9.0))
                    .when(index != 0, |row| row.translate_y(px(-1.0)))
                    .child(
                        canvas(
                            Painter::new()
                                .scale(20.0 / 24.0, 20.0 / 24.0)
                                .fill_style(primary)
                                .fill_svg(CHECK_CIRCLE)
                                .stroke_style(on_primary)
                                .line_width(2.0)
                                .line_cap(LineCap::Round)
                                .line_join(LineJoin::Round)
                                .stroke_svg(CHECK_CIRCLE)
                                .stroke_svg("m9 12 2 2 4-4"),
                        )
                        .size(px(20.0))
                        .flex_shrink_0()
                        .accessibility_elements_hidden(true),
                    )
                    .child(
                        feature
                            .flex_1()
                            .min_w(px(0.0))
                            .when(!compact && index != 1, |copy| copy.translate_y(px(-scale)))
                            .line_height(px(22.75 * style.scale)),
                    )
            })))
            .child(
                outline(style)
                    .translate_y(px(-1.0))
                    .px(px(10.0))
                    .py_2()
                    .child(
                        style
                            .muted("Pro teams get $100 in Vercel Agent trial\u{a0}credit for 2 weeks after activation.")
                            .line_height(px(20.0 * style.scale))
                            .translate_y(px(-scale)),
                    ),
            )
            .child(status(message)),
    )
    .child(
        footer(style)
            .style_with(move |footer| footer.bg(footer_fill).pt(px(17.0)).pb(px(16.0)))
            .justify_end()
            .child(
                (!sera).then(|| {
                    outline_button(style, "Cancel")
                        .style_with(move |button| {
                            button.px(px(10.0)).pb(px(2.0 * scale)).bg(outline_fill)
                        })
                        .on_press(move || message.set(""))
                }),
            )
            .child(
                style
                    .button("Enable with $100 credits", ButtonVariant::Default)
                    .style_with(move |button| {
                        button
                            .px(px(10.0))
                            .pb(px(2.0 * scale))
                    })
                    .on_press(move || message.set("Agent activation is a preview."))
                    .when(sera, |button| button.w_full()),
            ),
    )
}

pub(super) fn skeleton(style: &ShowcaseStyle<'_>) -> View {
    let fill = style.color(style.palette.muted);
    let bone = |width: f32, height: f32| {
        view()
            .w(percentage(width))
            .h(px(height))
            .rounded_full()
            .bg(fill)
    };
    frame(style, "create-skeleton-loading", 188.0).child(
        body(style)
            .gap_3()
            .label("Loading")
            .child(
                view()
                    .flex_row()
                    .items_center()
                    .gap_3()
                    .child(view().size(px(38.0)).rounded_full().bg(fill))
                    .child(
                        view()
                            .flex_1()
                            .gap_2()
                            .child(bone(0.80, 16.0))
                            .child(bone(0.55, 12.0)),
                    ),
            )
            .child(
                view()
                    .gap_2()
                    .child(bone(1.00, 12.0))
                    .child(bone(1.00, 12.0))
                    .child(bone(0.80, 12.0)),
            )
            .child(
                view()
                    .flex_row()
                    .gap_2()
                    .child(bone(0.23, 31.0))
                    .child(bone(0.23, 31.0)),
            ),
    )
}

fn chart_heading(style: &ShowcaseStyle<'_>, name: &'static str, detail: &'static str) -> View {
    let scale = style.scale;
    view()
        .w_full()
        .h(px(78.0 * scale))
        .flex_shrink_0()
        .flex_row()
        .justify_between()
        .items_start()
        .px(px(16.0 * scale))
        .pt(px(16.0 * scale))
        .child(
            view()
                .gap(px(4.0 * scale))
                .child(style.heading(name, 16.0).line_height(px(22.0 * scale)))
                .child(style.muted(detail).line_height(px(20.0 * scale))),
        )
}

pub(super) fn browser_share(style: &ShowcaseStyle<'_>) -> View {
    const BROWSERS: [(&str, f32); 4] = [
        ("Chrome", 275.0),
        ("Safari", 200.0),
        ("Firefox", 287.0),
        ("Edge", 173.0),
    ];
    const LEGEND_ORDER: [usize; 4] = [0, 3, 2, 1];

    let scale = style.scale;
    let inline_end = if style.direction == super::LayoutDirection::Rtl {
        -scale
    } else {
        scale
    };
    let colors = [
        style.palette.chart_1,
        style.palette.chart_2,
        style.palette.chart_3,
        style.palette.chart_4,
    ]
    .map(|token| style.color(token));
    let muted = style.color(style.palette.muted);
    let shade = style.color(style.palette.muted_foreground);
    let border = style.color(style.palette.border);
    let ring = style.color(style.palette.ring);
    let total: f32 = BROWSERS.iter().map(|(_, count)| count).sum();
    let selection = signal(Some(SharedString::from("Firefox")));
    let selected = move || {
        selection
            .get()
            .and_then(|value| {
                BROWSERS
                    .iter()
                    .position(|(name, _)| *name == value.as_ref())
            })
            .unwrap_or(2)
    };
    let share = move || (BROWSERS[selected()].1 / total * 100.0).round();
    let badge_label = || {
        text(move || BROWSERS[selected()].0)
            .font_family(style.body.to_owned())
            .font_weight(FontWeight::MEDIUM)
            .text_size(px(12.0 * scale))
            .line_height(px(16.0 * scale))
            .whitespace_nowrap()
    };
    let badge = || {
        view()
            .h(px(20.0 * scale))
            .items_center()
            .justify_center()
            .rounded_full()
            .border(px(1.0))
            .border_color(border)
            .px(px(8.0 * scale))
            .child(badge_label())
    };
    let options = LEGEND_ORDER.into_iter().fold(
        SelectContent::new().classes(style.menu.popup_class(), style.menu.select_row_class()),
        |list, index| list.item(SelectItem::new(BROWSERS[index].0, BROWSERS[index].0)),
    );
    let picker = Select::new(
        "Browser",
        SelectTrigger::new(SelectValue::new("Firefox"))
            .surface(badge().focus_visible(move |style| style.ring(px(2.0)).ring_color(ring))),
        options,
    )
    .value(selection);
    // The Select wrapper fills its parent. Size that parent from the selected label and font.
    let picker = view()
        .relative()
        .flex_shrink_0()
        .translate_x(px(inline_end))
        .child(
            badge()
                .opacity(0.0)
                .pointer_events(PointerEvents::None)
                .accessibility_elements_hidden(true),
        )
        .child(view().absolute().inset_0().child(picker));

    let mut graph = Painter::new().line_width(10.8 * scale);
    let center = 61.0 * scale;
    let mut angle = 0.0;
    for ((_, visitors), color) in BROWSERS.into_iter().zip(colors) {
        let next = angle - visitors / total * std::f32::consts::TAU;
        graph = graph
            .begin_path()
            .stroke_style(color)
            .arc_counterclockwise(center, center, 55.4 * scale, angle, next)
            .stroke();
        angle = next;
    }
    frame(style, "create-pie-chart-card", 345.0)
        .child(chart_heading(style, "Browser Share", "January - June 2026").child(picker))
        .child(
            view()
                .w_full()
                .h(px(206.0 * scale))
                .flex_shrink_0()
                .items_center()
                .pt(px(20.0 * scale))
                .gap(px(28.0 * scale))
                .child(
                    view()
                        .relative()
                        .size(px(122.0 * scale))
                        .items_center()
                        .justify_center()
                        .child(
                            canvas(graph)
                                .absolute()
                                .top_0()
                                .left_0()
                                .size(px(122.0 * scale))
                                .label("Browser share chart"),
                        )
                        .child(
                            view()
                                .items_center()
                                .translate_y(px(4.0 * scale))
                                .child(
                                    style
                                        .heading(format!("{total}"), 24.0)
                                        .font_weight(FontWeight::BOLD)
                                        .line_height(px(24.0 * scale)),
                                )
                                .child(
                                    style
                                        .muted("Visitors")
                                        .text_size(px(12.0 * scale))
                                        .line_height(px(16.0 * scale)),
                                ),
                        ),
                )
                .child(
                    view()
                        .flex_row()
                        .items_center()
                        .justify_center()
                        .gap(px(16.0 * scale))
                        .h(px(28.0 * scale))
                        .children(LEGEND_ORDER.map(|index| {
                            view()
                                .flex_row()
                                .items_center()
                                .gap(px(6.0 * scale))
                                .child(
                                    view()
                                        .size(px(8.0 * scale))
                                        .rounded(px(2.0))
                                        .bg(colors[index]),
                                )
                                .child(
                                    label(style, BROWSERS[index].0)
                                        .text_size(px(12.0 * scale))
                                        .line_height(px(16.0 * scale)),
                                )
                        })),
                ),
        )
        .child(
            view()
                .w_full()
                .p(px(16.0 * scale))
                .gap(px(8.0 * scale))
                .border_t(px(1.0))
                .border_color(border)
                .bg(muted.opacity(0.5))
                .child(
                    view()
                        .w_full()
                        .flex_row()
                        .justify_between()
                        .translate_y(px(-scale))
                        .child(
                            text(move || BROWSERS[selected()].0)
                                .font_family(style.body.to_owned())
                                .text_size(px(12.0 * scale))
                                .font_weight(FontWeight::MEDIUM)
                                .line_height(px(16.0 * scale)),
                        )
                        .child(
                            text(move || format!("{}%", share()))
                                .font_family(style.body.to_owned())
                                .text_size(px(12.0 * scale))
                                .text_color(shade)
                                .line_height(px(16.0 * scale)),
                        ),
                )
                .child(
                    view()
                        .h(px(4.0 * scale))
                        .w_full()
                        .overflow_hidden()
                        .rounded_full()
                        .bg(muted)
                        .child(
                            view()
                                .h_full()
                                .w(move || percentage(share() / 100.0))
                                .bg(move || colors[selected()]),
                        ),
                ),
        )
}

pub(super) fn empty_team(style: &ShowcaseStyle<'_>) -> View {
    let message = signal("");
    let scale = style.scale;
    let backdrop = style.color(style.palette.card);
    let circle = style.color(style.palette.muted);
    let outline_color = style.color(style.palette.border);
    let right_to_left = style.direction == super::LayoutDirection::Rtl;
    let button_radius = px((style.button_radius.0 - 2.0).max(0.0));
    let button_height = px((style.specimen.button_height - 4.0).max(24.0));
    let button_text = px(style.specimen.button_size * scale * (12.8 / 14.0));
    let primary = style.color(style.palette.primary);
    let on_primary = style.color(style.palette.primary_foreground);
    let invite = button()
        .accessibility_label("Invite Members")
        .size(ButtonSize::Small)
        .style_with(move |button| {
            button
                .h(button_height)
                .rounded(button_radius)
                .px(px(10.0 * scale))
                .bg(primary)
                .border_color(AdaptiveColor::TRANSPARENT.light)
        })
        .child(
            label(style, "Invite Members")
                .font_weight(FontWeight::MEDIUM)
                .text_size(button_text)
                .line_height(px(18.2857 * scale))
                .text_color(on_primary),
        );
    let invite = if style.pointer {
        invite.pointer_cursor()
    } else {
        invite
    };
    frame(style, "create-no-team-members", 256.0).child(
        body(style).child(
            outline(style)
                .min_h(px(224.0))
                .flex_1()
                .rounded(style.card_radius)
                .border_dashed()
                .p_3()
                .items_center()
                .justify_center()
                .gap_4()
                .child(
                    view()
                        .items_center()
                        .gap_2()
                        .child(
                            view()
                                .flex_row()
                                .mb_2()
                                .translate_y(px(-scale))
                                .accessibility_elements_hidden(true)
                                .children(["CN", "LR", "ER"].into_iter().enumerate().map(
                                    |(index, name)| {
                                        view()
                                            .size(px(40.0))
                                            .rounded_full()
                                            .flex_shrink_0()
                                            .ring(px(2.0))
                                            .ring_color(backdrop)
                                            .border(px(1.0))
                                            .border_color(outline_color)
                                            .bg(circle)
                                            .items_center()
                                            .justify_center()
                                            .when(index != 0, |avatar| {
                                                if right_to_left {
                                                    avatar.mr(px(-8.0))
                                                } else {
                                                    avatar.ml(px(-8.0))
                                                }
                                            })
                                            .child(
                                                style
                                                    .muted(name)
                                                    .line_height(px(20.0 * style.scale)),
                                            )
                                    },
                                )),
                        )
                        .child(
                            label(style, "No Team Members")
                                .font_weight(FontWeight::MEDIUM)
                                .line_height(px(20.0 * scale))
                                .letter_spacing(px(-0.35 * scale))
                                .translate_y(px(-scale)),
                        )
                        .child(
                            style
                                .muted("Invite your team to collaborate on this project.")
                                .text_center()
                                .line_height(px(22.75 * scale))
                                .translate_y(px(-scale))
                                .max_w(px(190.0)),
                        ),
                )
                .child(invite.on_press(move || message.set("Invitation preview selected.")))
                .child(status(message)),
        ),
    )
}

pub(super) fn report_bug(style: &ShowcaseStyle<'_>, drafts: Drafts) -> View {
    let draft = drafts.report;
    let message = draft.status;
    let scale = style.scale;
    let inset = px(16.0 * scale);
    let field_gap = px(8.0 * scale);
    let control_height = px(32.0 * scale);
    let muted = style.color(style.palette.muted_foreground);
    let footer_fill = style.color(style.palette.muted).opacity(0.5);
    let title = element_ref();
    let steps = element_ref();
    let sera = style.style_name == "Sera";
    let field_label = |name| {
        label(style, name)
            .font_weight(FontWeight::MEDIUM)
            .line_height(px(14.0 * scale))
            .translate_y(px(-scale))
    };
    let choices = |name,
                   default: &'static str,
                   options: &[&'static str],
                   value: Signal<Option<SharedString>>| {
        view()
            .flex_1()
            .min_w(px(0.0))
            .gap(field_gap)
            .child(field_label(name))
            .child(outlined_select(style, name, default, options, value))
    };
    frame(style, "create-report-bug", 425.0)
        .child(chart_heading(
            style,
            "Report Bug",
            "Help us fix issues faster.",
        ))
        .child(
            view()
                .w_full()
                .px(inset)
                .pb(inset)
                .gap(px(20.0 * scale))
                .child(
                    view()
                        .gap(field_gap)
                        .child(Label::render(field_label("Title")).for_control(title))
                        .child(
                            input()
                                .element_ref(&title)
                                .label("Title")
                                .placeholder("Brief description of the issue")
                                .placeholder_color(muted)
                                .value(draft.title)
                                .on_change(move |value: &str| draft.title.set(value.to_owned()))
                                .h(control_height)
                                .style_with(style.input_style()),
                        ),
                )
                .child(
                    view()
                        .flex_row()
                        .gap(px(12.0 * scale))
                        .child(choices(
                            "Severity",
                            "Medium",
                            &["Critical", "High", "Medium", "Low"],
                            draft.severity,
                        ))
                        .child(choices(
                            "Component",
                            "Dashboard",
                            &["Dashboard", "Auth", "API", "Billing"],
                            draft.component,
                        )),
                )
                .child(
                    view()
                        .gap(field_gap)
                        .child(Label::render(field_label("Steps to reproduce")).for_control(steps))
                        .child(
                            textarea()
                                .element_ref(&steps)
                                .label("Steps to reproduce")
                                .placeholder("1. Go to\n2. Click on\n3. Observe...")
                                .placeholder_color(muted)
                                .value(draft.steps)
                                .on_change(move |value: &str| draft.steps.set(value.to_owned()))
                                .h(px(96.0 * scale))
                                .pt(px(8.0 * scale))
                                .pb(px(4.0 * scale))
                                .style_with(style.input_style()),
                        ),
                )
                .child(status(message)),
        )
        .child(
            footer(style)
                .justify_end()
                .style_with(move |footer| footer.p(inset).bg(footer_fill))
                .child(
                    file_button(
                        style,
                        PreviewPicker::Attachment,
                        draft.attachment_pending,
                        message,
                    )
                    .when(sera, |attach| attach.flex_1()),
                )
                .child(
                    style
                        .button("Submit Bug", ButtonVariant::Default)
                        .style_with(move |button| button.px(px(10.0 * scale)).pb(px(2.0 * scale)))
                        .on_press(move || message.set("Bug report saved in this preview."))
                        .when(sera, |submit| submit.flex_1()),
                ),
        )
}

pub(super) fn contributors(style: &ShowcaseStyle<'_>, compact: bool) -> View {
    const CONTRIBUTORS: [&str; 16] = [
        "shadcn",
        "vercel",
        "nextjs",
        "tailwindlabs",
        "typescript-lang",
        "eslint",
        "prettier",
        "babel",
        "webpack",
        "rollup",
        "parcel",
        "vite",
        "react",
        "vue",
        "angular",
        "solid",
    ];
    let expanded = signal(false);
    let scale = style.scale;
    let fill = style.color(style.palette.muted);
    let muted = style.color(style.palette.muted_foreground);
    let border = style.color(style.palette.border);
    let ring = style.color(style.palette.ring);
    let inset = px(16.0 * scale);
    frame(
        style,
        "create-contributors",
        if compact { 236.0 } else { 196.0 },
    )
    .child(
        view()
            .w_full()
            .p(inset)
            .gap(inset)
            .child(
                view()
                    .flex_row()
                    .items_center()
                    .h(px(23.0 * scale))
                    .gap(px(4.0 * scale))
                    .translate_y(px(-scale))
                    .child(
                        style
                            .heading("Contributors", 16.0)
                            .line_height(px(22.0 * scale)),
                    )
                    .child(Badge::new("312").variant(BadgeVariant::Secondary)),
            )
            .child(
                view()
                    .w_full()
                    .flex_row()
                    .flex_wrap()
                    .gap(px(8.0 * scale))
                    .translate_y(px(-scale))
                    .children(CONTRIBUTORS.map(|name| {
                        view()
                            .role(AccessibilityRole::Image)
                            .label(name)
                            .size(px(32.0 * scale))
                            .flex_shrink_0()
                            .rounded_full()
                            .border(px(1.0))
                            .border_color(border)
                            .items_center()
                            .justify_center()
                            .bg(fill)
                            .child(
                                label(style, &name[..1])
                                    .accessibility_elements_hidden(true)
                                    .text_color(muted)
                                    .line_height(px(20.0 * scale)),
                            )
                    })),
            )
            .child(when(
                move || expanded.get(),
                move || {
                    text("More contributors are available on GitHub.")
                        .text_sm()
                        .text_color(muted)
                },
            )),
    )
    .child(
        footer(style).p(inset).bg(fill.opacity(0.5)).child(
            view()
                .role(AccessibilityRole::Button)
                .label("+ 810 contributors")
                .focusable(true)
                .cursor_pointer()
                .accessibility_state(move || AccessibilityState {
                    expanded: Some(expanded.get()),
                    ..Default::default()
                })
                .focus_visible(move |style| style.rounded(px(2.0)).ring(px(2.0)).ring_color(ring))
                .on_press(move || expanded.update(|expanded| *expanded = !*expanded))
                .child(
                    label(style, "+ 810 contributors")
                        .line_height(px(20.0 * scale))
                        .translate_y(px(-scale))
                        .underline()
                        .underline_offset(px(4.0 * scale)),
                ),
        ),
    )
}

pub(super) fn feedback(style: &ShowcaseStyle<'_>, drafts: Drafts) -> View {
    const TOPICS: [&str; 12] = [
        "Select a topic",
        "AI",
        "Accounts and Access Controls",
        "Billing",
        "CDN (Firewall, Caching)",
        "CI/CD (Builds, Deployments, Environment Variables)",
        "Dashboard Interface (Navigation, UI Issues)",
        "Domains",
        "Frameworks",
        "Marketplace and Integrations",
        "Observability (Observability, Logs, Monitoring)",
        "Storage",
    ];

    let draft = drafts.feedback;
    let message = signal("");
    let feedback = element_ref();
    let scale = style.scale;
    let inset = px(style.specimen.padding);
    let muted = style.color(style.palette.muted_foreground);
    let footer_fill = style.color(style.palette.muted).opacity(0.5);
    let field_label = |name| {
        label(style, name)
            .font_weight(FontWeight::MEDIUM)
            .line_height(px(14.0 * scale))
            .translate_y(px(-scale))
    };
    frame(style, "create-feedback-form", 257.0)
        .child(
            view()
                .w_full()
                .p(inset)
                .gap(px(20.0 * scale))
                .child(
                    view()
                        .gap(px(8.0 * scale))
                        .child(field_label("Topic"))
                        .child(outlined_select(
                            style,
                            "Topic",
                            TOPICS[0],
                            &TOPICS,
                            draft.topic,
                        )),
                )
                .child(
                    view()
                        .gap(px(8.0 * scale))
                        .child(Label::render(field_label("Feedback")).for_control(feedback))
                        .child(
                            textarea()
                                .label("Feedback")
                                .element_ref(&feedback)
                                .placeholder("Your feedback helps us improve...")
                                .placeholder_color(muted)
                                .value(draft.text)
                                .on_change(move |value: &str| draft.text.set(value.to_owned()))
                                .h(px(64.0 * scale))
                                .min_h(px(64.0 * scale))
                                .py(px(6.0 * scale))
                                .w_full()
                                .style_with(style.input_style()),
                        ),
                )
                .child(status(message)),
        )
        .child(
            footer(style).p(inset).bg(footer_fill).child(
                action(style, "Submit", message, "Feedback saved in this preview.")
                    .px(px(10.0 * scale))
                    .pb(px(2.0 * scale))
                    .border_color(AdaptiveColor::TRANSPARENT.light)
                    .when(style.style_name == "Sera", |button| button.w_full()),
            ),
        )
}

pub(super) fn appointment(style: &ShowcaseStyle<'_>) -> View {
    const AVAILABLE: &str = "Available on March 18, 2026";

    let message = signal("");
    let slot = signal("9:00 AM");
    let fill = style.color(style.palette.muted);
    let foreground = style.color(style.palette.foreground);
    let footer_fill = fill.opacity(0.5);
    let ring = style.color(style.palette.ring);
    let radius = style.button_radius;
    let scale = style.scale;
    let control_height = px(style.specimen.button_height);
    let line = px(20.0 * scale);
    let times = [
        ("9:00 AM", 77.58),
        ("10:30 AM", 83.34),
        ("11:00 AM", 80.38),
        ("1:30 PM", 73.38),
    ];
    let slots = ToggleGroup::new(AVAILABLE)
        .value(move || vec![slot.get()])
        .on_change(move |selected| {
            if let Some(time) = selected.first() {
                slot.set(*time);
            }
        })
        .items(times.map(|(time, width)| {
            ToggleGroupItem::new(time, time)
                .content(
                    label(style, time)
                        .font_weight(FontWeight::MEDIUM)
                        .line_height(line)
                        .translate_y(px(-scale))
                        .whitespace_nowrap(),
                )
                .style(move |control| {
                    control
                        .w(px(width * scale))
                        .h(control_height)
                        .px(px(8.0))
                        .rounded(radius)
                        .border(px(0.0))
                        .text_color(foreground)
                        .style_when(move || slot.get() == time, move |control| control.bg(fill))
                })
        }))
        .surface()
        .w(px(times
            .into_iter()
            .map(|(_, width)| width * scale)
            .sum::<f32>()
            + 24.0));
    frame(style, "create-book-appointment", 289.0)
        .child(
            body(style)
                .child(
                    view()
                        .gap_1()
                        .child(
                            style
                                .heading("Book Appointment", 16.0)
                                .line_height(px(22.0 * scale)),
                        )
                        .child(
                            style
                                .muted("Dr. Sarah Chen · Cardiology")
                                .line_height(line)
                                .translate_y(px(-scale)),
                        ),
                )
                .child(
                    view()
                        .gap_2()
                        .child(
                            label(style, AVAILABLE)
                                .font_weight(FontWeight::MEDIUM)
                                .line_height(px(14.0 * scale))
                                .translate_y(px(-scale)),
                        )
                        .child(
                            scroll()
                                .test_id("create-appointment-slot-scroll")
                                .role(AccessibilityRole::Region)
                                .label("Appointment times")
                                .focusable(true)
                                .focus_visible(move |scroll| scroll.ring(px(2.0)).ring_color(ring))
                                .horizontal()
                                .direction(style.direction)
                                .scrollbar(false)
                                .w_full()
                                .h(control_height)
                                .child(slots),
                        ),
                )
                .child(
                    outline(style)
                        .px(px(10.0))
                        .py_2()
                        .gap(px(2.0))
                        .child(
                            label(style, "New patient?")
                                .font_weight(FontWeight::MEDIUM)
                                .line_height(line)
                                .translate_y(px(-scale)),
                        )
                        .child(
                            style
                                .muted("Please arrive 15 minutes early.")
                                .line_height(line)
                                .translate_y(px(-scale)),
                        ),
                )
                .child(status(message)),
        )
        .child(
            footer(style)
                .style_with(move |footer| footer.bg(footer_fill))
                .child(
                    style
                        .button("Book Appointment", ButtonVariant::Default)
                        .style_with(move |button| button.w_full().pb(px(scale)))
                        .on_press(move || message.set("Appointment selected in this preview.")),
                ),
        )
}

pub(super) fn sleep_report(style: &ShowcaseStyle<'_>) -> View {
    let message = signal("");
    let scale = style.scale;
    let inset = px(style.specimen.padding);
    let border = style.color(style.palette.input);
    let button_fill = if style.dark {
        border.opacity(0.3)
    } else {
        style.color(style.palette.card)
    };
    let ink = style.color(style.palette.card_foreground);
    let footer_fill = style.color(style.palette.muted).opacity(0.5);
    let button_radius = px((style.button_radius.0 - 2.0).max(0.0));
    let colors = [
        style.palette.chart_1,
        style.palette.chart_2,
        style.palette.chart_3,
    ]
    .map(|token| style.color(token));
    let mut details = button()
        .accessibility_label("Details")
        .variant(ButtonVariant::Outline)
        .size(ButtonSize::Small)
        .style_with(move |button| {
            button
                .h(px(28.0 * scale))
                .px(px(10.0 * scale))
                .rounded(button_radius)
                .border_color(border)
                .bg(button_fill)
        })
        .child(
            label(style, "Details")
                .font_weight(FontWeight::MEDIUM)
                .text_size(px(12.8 * scale))
                .line_height(px(18.2857 * scale))
                .text_color(ink),
        );
    if style.pointer {
        details = details.pointer_cursor();
    }
    frame(style, "create-sleep-report", 331.0)
        .child(chart_heading(style, "Sleep Report", "Last night · 7h 24m"))
        .child(
            view()
                .w_full()
                .px(inset)
                .pb(inset)
                .gap(px(12.0 * scale))
                .child(
                    view()
                        .h(px(128.0 * scale))
                        .flex_row()
                        .items_end()
                        .role(AccessibilityRole::Image)
                        .label("Sleep stages by hour")
                        .children(
                            [
                                [0.0, 30.0, 0.0],
                                [20.0, 10.0, 0.0],
                                [40.0, 0.0, 10.0],
                                [30.0, 5.0, 15.0],
                                [10.0, 20.0, 30.0],
                                [25.0, 10.0, 20.0],
                                [15.0, 25.0, 10.0],
                                [5.0, 35.0, 15.0],
                                [0.0, 20.0, 25.0],
                            ]
                            .into_iter()
                            .map(|stages| {
                                view().flex_1().min_w(px(0.0)).items_center().child(
                                    view().w(px(16.0 * scale)).children(
                                        stages.into_iter().zip(colors).enumerate().rev().map(
                                            |(stage, (minutes, color))| {
                                                view()
                                                    .h(px(minutes * (128.0 / 60.0) * scale))
                                                    .w_full()
                                                    .bg(color)
                                                    .when(stage == 2, |segment| {
                                                        segment.rounded_t(px(2.0 * scale))
                                                    })
                                            },
                                        ),
                                    ),
                                )
                            }),
                        ),
                )
                .child(
                    view()
                        .flex_row()
                        .gap(px(8.0 * scale))
                        .translate_y(px(-scale))
                        .children(
                            [
                                ("2h 10m", "Deep"),
                                ("3h 48m", "Light"),
                                ("1h 26m", "REM"),
                                ("84", "Score"),
                            ]
                            .into_iter()
                            .map(|(value, name)| {
                                view()
                                    .flex_1()
                                    .min_w(px(0.0))
                                    .items_center()
                                    .child(
                                        label(style, value)
                                            .font_weight(FontWeight::MEDIUM)
                                            .line_height(px(20.0 * scale))
                                            .tabular_nums(),
                                    )
                                    .child(
                                        style
                                            .muted(name)
                                            .text_size(px(12.0 * scale))
                                            .line_height(px(16.0 * scale)),
                                    )
                            }),
                        ),
                )
                .child(status(message)),
        )
        .child(
            footer(style)
                .p(inset)
                .bg(footer_fill)
                .child(Badge::new("Good").variant(BadgeVariant::Outline))
                .child(
                    details
                        .on_press(move || message.set("Deep 2h 10m · Light 3h 48m · REM 1h 26m")),
                ),
        )
}

fn profile_bio(style: &ShowcaseStyle<'_>, draft: ProfileDraft, input_ref: &ElementRef) -> View {
    const MIN_HEIGHT: f32 = 64.0;
    const STEP: f32 = 8.0;
    const GRIP: &str = concat!(
        "M6 0h1v1H6z M5 1h1v1H5z M4 2h1v1H4z M3 3h1v1H3z ",
        "M2 4h1v1H2z M1 5h1v1H1z M0 6h1v1H0z M6 4h1v1H6z M5 5h1v1H5z M4 6h1v1H4z",
    );
    let height = signal(MIN_HEIGHT);
    let measured_height = signal(MIN_HEIGHT);
    let drag_start = stored(MIN_HEIGHT);
    let rtl = style.direction == super::LayoutDirection::Rtl;
    let ring = style.color(style.palette.ring);
    let grip = if rtl {
        Painter::new().translate(px(7.0), px(0.0)).scale(-1.0, 1.0)
    } else {
        Painter::new()
    };
    let grip = if style.dark {
        grip.fill_style(rgb(0x0d0d0d))
            .fill_svg(GRIP)
            .translate(px(0.0), px(1.0))
            .fill_style(rgb(0xa6a6a6))
            .fill_svg(GRIP)
    } else {
        grip.fill_style(rgb(0x666666)).fill_svg(GRIP)
    };
    let adjust = move |delta: f32| height.set((measured_height.get() + delta).max(MIN_HEIGHT));
    let keys = KeyCapture::keys(
        ["up", "down", "home"]
            .into_iter()
            .filter_map(|key| Keystroke::parse(key, os()).ok()),
    );
    view()
        .relative()
        .w_full()
        .child(
            textarea()
                .label("Bio")
                .element_ref(input_ref)
                .placeholder("Tell us a little bit about yourself")
                .value(draft.bio)
                .on_change(move |value: &str| draft.bio.set(value.to_owned()))
                .min_h(move || px(height.get()))
                .on_layout(move |bounds: &Bounds<Points>| {
                    measured_height.set(bounds.size.height.0);
                })
                .style_with(style.input_style()),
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
                .test_id("create-profile-bio-resize")
                .role(AccessibilityRole::Adjustable)
                .label("Resize Bio")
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
                            "Home" => height.set(MIN_HEIGHT),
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
                    height.set((drag_start.get() + event.gesture.delta.y.0).max(MIN_HEIGHT));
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

pub(super) fn profile(style: &ShowcaseStyle<'_>, drafts: Drafts) -> View {
    let draft = drafts.profile;
    let message = signal("");
    let scale = style.scale;
    let line = px(20.0 * scale);
    let help_line = px(21.0 * scale);
    let footer_fill = style.color(style.palette.muted).opacity(0.5);
    let sera = style.style_name == "Sera";
    let name_input = element_ref();
    let bio_input = element_ref();
    let field_name = |name| {
        label(style, name)
            .font_weight(FontWeight::MEDIUM)
            .line_height(px(14.0 * scale))
            .translate_y(px(-scale))
    };

    frame(style, "create-github-profile", 564.0)
        .child(
            body(style)
                .child(
                    view()
                        .gap_1()
                        .child(style.heading("Profile", 16.0).line_height(px(22.0 * scale)))
                        .child(
                            style
                                .muted("Manage your profile information.")
                                .line_height(line)
                                .translate_y(px(-scale)),
                        ),
                )
                .child(
                    view()
                        .gap(px(20.0))
                        .child(
                            view()
                                .gap_2()
                                .child(Label::render(field_name("Name")).for_control(name_input))
                                .child(
                                    input()
                                        .label("Name")
                                        .element_ref(&name_input)
                                        .placeholder("shadcn")
                                        .value(draft.name)
                                        .on_change(move |value: &str| draft.name.set(value.to_owned()))
                                        .w_full()
                                        .style_with(style.input_style()),
                                )
                                .child(
                                    style
                                        .muted("Your name may appear around GitHub where you contribute or are mentioned. You can remove it at any time.")
                                        .line_height(help_line),
                                ),
                        )
                        .child(
                            view()
                                .gap_2()
                                .child(field_name("Public Email"))
                                .child(outlined_select(
                                    style,
                                    "Public Email",
                                    "m@shadcn.com",
                                    &["m@shadcn.com", "m@gmail.com", "Keep my email private"],
                                    draft.email,
                                ))
                                .child(
                                    style
                                        .muted("You can manage verified email addresses in your ")
                                        .line_height(help_line)
                                        .child(
                                            text("email settings")
                                                .underline()
                                                .underline_offset(px(4.0))
                                                .on_press(move || message.set("Email settings preview selected.")),
                                        )
                                        .child(text(".")),
                                ),
                        )
                        .child(
                            view()
                                .gap_2()
                                .child(Label::render(field_name("Bio")).for_control(bio_input))
                                .child(profile_bio(style, draft, &bio_input))
                                .child(
                                    style
                                        .muted("You can @mention other users and organizations to link to them.")
                                        .line_height(help_line),
                                ),
                        ),
                )
                .child(status(message)),
        )
        .child(
            footer(style)
                .style_with(move |footer| footer.bg(footer_fill))
                .child(
                    style
                        .button("Save Profile", ButtonVariant::Default)
                        .style_with(move |button| {
                            button.px(px(10.0 * scale)).pb(px(2.0 * scale))
                        })
                        .on_press(move || message.set("Profile saved for this preview."))
                        .when(sera, |button| button.w_full()),
                ),
        )
}

pub(super) fn fitness(style: &ShowcaseStyle<'_>) -> View {
    let message = signal("");
    let scale = style.scale;
    let fill = style.color(style.palette.chart_3);
    let track = style.color(style.palette.muted);
    let border = style.color(style.palette.border);
    let inset = px(16.0 * scale);
    let footer_fill = track.opacity(0.5);
    frame(style, "create-weekly-fitness-summary", 259.0)
        .child(chart_heading(
            style,
            "Weekly Fitness Summary",
            "Calories and workout load by day",
        ))
        .child(
            view()
                .w_full()
                .px(inset)
                .pb(inset)
                .gap(px(4.0 * scale))
                .child(
                    view().w_full().flex_row().gap(px(6.0 * scale)).children(
                        [
                            ("M", 84.0),
                            ("T", 52.0),
                            ("W", 73.0),
                            ("T", 66.0),
                            ("F", 91.0),
                            ("S", 48.0),
                            ("S", 61.0),
                        ]
                        .into_iter()
                        .map(|(day, load)| {
                            view()
                                .flex_1()
                                .min_w(px(0.0))
                                .items_center()
                                .rounded(px(8.0 * scale))
                                .ring(px(1.0))
                                .ring_color(border)
                                .p(px(6.0 * scale))
                                .gap(px(4.0 * scale))
                                .child(style.muted(day).line_height(px(20.0 * scale)))
                                .child(
                                    view()
                                        .w_full()
                                        .h(px(64.0 * scale))
                                        .justify_end()
                                        .overflow_hidden()
                                        .rounded(px(6.0 * scale))
                                        .bg(track)
                                        .child(
                                            view()
                                                .h(percentage(load / 100.0))
                                                .w_full()
                                                .rounded(px(6.0 * scale))
                                                .bg(fill),
                                        ),
                                )
                        }),
                    ),
                )
                .child(status(message)),
        )
        .child(
            footer(style).p(inset).bg(footer_fill).child(
                style
                    .button("View details", ButtonVariant::Default)
                    .style_with(move |button| button.h(px(32.0 * scale)).w_full())
                    .on_press(move || message.set("Weekly summary selected.")),
            ),
        )
}

pub(super) fn file_upload(style: &ShowcaseStyle<'_>, drafts: Drafts) -> View {
    let message = drafts.upload_status;
    let scale = style.scale;
    let fill = style.color(style.palette.muted);
    let ink = style.color(style.palette.card_foreground);
    frame(style, "create-file-upload", 291.0).child(
        body(style)
            .child(
                view()
                    .gap_1()
                    .child(style.heading("File Upload", 16.0).line_height(px(22.0 * scale)))
                    .child(
                        style
                            .muted("Drag and drop or browse")
                            .line_height(px(20.0 * scale))
                            .translate_y(px(-scale)),
                    ),
            )
            .child(
                outline(style)
                    .min_h(px(196.75))
                    .flex_1()
                    .rounded(style.card_radius)
                    .border_dashed()
                    .p_6()
                    .items_center()
                    .justify_center()
                    .gap_4()
                    .child(
                        view()
                            .items_center()
                            .gap_2()
                            .child(
                                view()
                                    .size(px(32.0))
                                    .mb_2()
                                    .rounded(style.button_radius)
                                    .bg(fill)
                                    .items_center()
                                    .justify_center()
                                    .text_color(ink)
                                    .child(line_icon(
                                        "M4.5 10.5a3.2 3.2 0 1 1 .3-6.4A4 4 0 0 1 12 5a2.8 2.8 0 0 1 .2 5.5M8 14V7.5M5.7 9.8 8 7.5l2.3 2.3",
                                    )),
                            )
                            .child(
                                label(style, "Upload files")
                                    .font_weight(FontWeight::MEDIUM)
                                    .line_height(px(20.0 * scale))
                                    .translate_y(px(-scale)),
                            )
                            .child(
                                style
                                    .muted("PNG, JPG, PDF up to 10MB")
                                    .line_height(px(22.75 * scale))
                                    .translate_y(px(-scale)),
                            ),
                    )
                    .child(file_button(
                        style,
                        PreviewPicker::Upload,
                        drafts.upload_pending,
                        message,
                    ))
                    .child(status(message)),
            ),
    )
}

pub(super) fn analytics(style: &ShowcaseStyle<'_>, compact: bool) -> View {
    let message = signal("");
    let hovered = signal(None::<u32>);
    let width = signal(0.0_f32);
    let scale = style.scale;
    let direction = style.direction;
    let ink = style.color(style.palette.chart_1);
    let ring = style.color(style.palette.ring);
    let series = ChartSeries::new("visitors", "Visitors", ink);
    let input_border = style.color(style.palette.input);
    let button_ink = style.color(style.palette.card_foreground);
    let button_radius = px((style.button_radius.0 - 2.0).max(0.0));
    let button_fill = if style.dark {
        input_border.opacity(0.3)
    } else {
        style.color(style.palette.card)
    };
    let view_analytics = button()
        .accessibility_label("View Analytics")
        .variant(ButtonVariant::Outline)
        .size(ButtonSize::Small)
        .style_with(move |button| {
            button
                .h(px(28.0 * scale))
                .px(px(10.0 * scale))
                .rounded(button_radius)
                .border_color(input_border)
                .bg(button_fill)
        })
        .child(
            label(style, "View Analytics")
                .font_weight(FontWeight::MEDIUM)
                .text_size(px(12.8 * scale))
                .line_height(px(18.2857 * scale))
                .text_color(button_ink),
        );
    let view_analytics = if style.pointer {
        view_analytics.pointer_cursor()
    } else {
        view_analytics
    };
    frame(
        style,
        "create-analytics-card",
        if compact { 181.0 } else { 201.5 },
    )
    .on_layout(move |bounds: &Bounds<Points>| width.set(bounds.size.width.0))
    .child(
        view()
            .w_full()
            .flex_shrink_0()
            .p(px(12.0 * scale))
            .child(
                view()
                    .flex_row()
                    .justify_between()
                    .items_start()
                    .child(
                        view()
                            .gap(px(4.0 * scale))
                            .child(
                                style
                                    .heading("Analytics", 14.0)
                                    .line_height(px(19.25 * scale))
                                    .translate_y(px(scale)),
                            )
                            .child(
                                view()
                                    .flex_row()
                                    .h(px(21.0 * scale))
                                    .items_center()
                                    .gap(px(3.0 * scale))
                                    .child(
                                        style
                                            .muted("418.2K Visitors")
                                            .line_height(px(20.0 * scale))
                                            .translate_y(px(-2.0 * scale)),
                                    )
                                    .child(Badge::new("+10%")),
                            ),
                    )
                    .child(
                        view_analytics.on_press(move || message.set("Analytics preview selected.")),
                    ),
            )
            .child(status(message)),
    )
    .child(
        plot()
            .data(Rows::from_columns(
                TRAFFIC.len(),
                [(
                    "visitors".into(),
                    TRAFFIC.map(|(_, visitors, _)| visitors).to_vec(),
                )],
            ))
            .x_scale(Scale::Point {
                reverse: direction == super::LayoutDirection::Rtl,
            })
            .y_scale(Scale::Linear {
                domain: Some([0.0, 320.0]),
                reverse: false,
            })
            .accessibility_label("Monthly visitors")
            .accessibility_value(move || {
                let (month, visitors, _) = TRAFFIC.get(hovered.get()? as usize)?;
                let mut value = PlotAccessibilityValue::default();
                value.text = Some(format!("{month}, {visitors} visitors").into());
                Some(value)
            })
            .on_hover_change(move |index: &Option<u32>| hovered.set(*index))
            .w_full()
            .h(move || px(width.get() * 0.35))
            .flex_shrink_0()
            .focus_visible(move |style| style.ring(px(2.0)).ring_color(ring))
            .tooltip_placement(TooltipPlacement::Pointer)
            .tooltip_offset(px(8.0 * scale))
            .tooltip_content(dynamic(move || {
                let (month, visitors, _) = TRAFFIC.get(hovered.get()? as usize)?;
                Some(
                    ChartTooltipContent::new(
                        *month,
                        vec![ChartTooltipRow::new(series.clone(), *visitors)],
                    )
                    .indicator(ChartIndicator::Line)
                    .hide_label()
                    .direction(direction),
                )
            }))
            .child(
                area_mark()
                    .y1(RowAccessor::key("visitors"))
                    .y0(Some(0.0.into()))
                    .curve(Curve::Linear)
                    .stroke_width(px(1.0))
                    .stroke_color(ink)
                    .fill_color(ink.opacity(0.4)),
            ),
    )
}

pub(super) fn usage(style: &ShowcaseStyle<'_>) -> View {
    let rows = [
        ("Edge Requests", "$1.83K", 0.6734),
        ("Fast Data Transfer", "$952.51", 0.5218),
        ("Monitoring data points", "$901.20", 0.8942),
        ("Web Analytics Events", "$603.71", 0.4567),
        ("ISR Writes", "524.52K / 2M", 0.2623),
        ("Function Duration", "5.11 GB Hrs / 1K GB Hrs", 0.0511),
    ];
    let ink = style.color(style.palette.primary);
    let ring = style.color(style.palette.ring);
    let selected = signal(None::<(&'static str, &'static str)>);
    let scale = style.scale;
    let inline_end = if style.direction == super::LayoutDirection::Rtl {
        -scale
    } else {
        scale
    };
    frame(style, "create-usage-card", 295.25).child(
        body(style)
            .gap_4()
            .child(
                style
                    .heading("5 days remaining in cycle", 14.0)
                    .line_height(px(19.25 * scale))
                    .px_1(),
            )
            .child(
                view().children(rows.into_iter().map(|(name, total, fraction)| {
                    let painter = Painter::new()
                        .line_width(1.92)
                        .line_cap(LineCap::Round)
                        .stroke_style(ink.opacity(0.2))
                        .arc(8.0, 8.0, 6.8, 0.0, std::f32::consts::TAU)
                        .stroke()
                        .begin_path()
                        .stroke_style(ink)
                        .arc(
                            8.0,
                            8.0,
                            6.8,
                            -std::f32::consts::FRAC_PI_2,
                            std::f32::consts::TAU * fraction - std::f32::consts::FRAC_PI_2,
                        )
                        .stroke();
                    view()
                        .min_h(px(38.0 * scale))
                        .role(AccessibilityRole::Button)
                        .label(name)
                        .accessibility_description(total)
                        .focusable(true)
                        .focus_visible(move |item| item.ring(px(2.0)).ring_color(ring))
                        .on_press(move || selected.set(Some((name, total))))
                        .flex_row()
                        .items_center()
                        .gap(px(8.0))
                        .px(px(1.0))
                        .child(
                            canvas(painter)
                                .size(px(16.0))
                                .flex_shrink_0()
                                .accessibility_elements_hidden(true),
                        )
                        .child(
                            label(style, name)
                                .flex_1()
                                .min_w(px(0.0))
                                .truncate()
                                .line_height(px(19.25 * scale))
                                .font_weight(FontWeight::MEDIUM),
                        )
                        .child(
                            style
                                .muted(total)
                                .font_family("Foundation Preview 12")
                                .text_size(px(12.0 * scale))
                                .line_height(px(16.0 * scale))
                                .whitespace_nowrap()
                                .translate_x(px(inline_end))
                                .font_weight(FontWeight::MEDIUM)
                                .tabular_nums()
                                .flex_shrink_0(),
                        )
                })),
            )
            .child(when(
                move || selected.with(Option::is_some),
                move || {
                    text(move || {
                        selected.with(|item| {
                            item.map_or_else(String::new, |(name, value)| {
                                format!("{name}: {value}")
                            })
                        })
                    })
                    .text_sm()
                    .accessibility_live_region(|| LiveRegion::Polite)
                },
            )),
    )
}

pub(super) fn shortcuts(style: &ShowcaseStyle<'_>) -> View {
    let rows = [
        ("Search", "K"),
        ("Quick Actions", "J"),
        ("New File", "N"),
        ("Save", "S"),
        ("Toggle Sidebar", "B"),
    ];
    let scale = style.scale;
    let key_size = px(20.0 * scale);
    let key_radius = px((style.button_radius.0 - 4.0).max(0.0));
    let key_fill = style.color(style.palette.muted);
    let key_color = style.color(style.palette.muted_foreground);
    let keycap = |key: &'static str| {
        view()
            .min_w(key_size)
            .min_h(key_size)
            .px(px(4.0 * scale))
            .flex_shrink_0()
            .items_center()
            .justify_center()
            .rounded(key_radius)
            .bg(key_fill)
            .pointer_events(PointerEvents::None)
            .child(
                label(style, key)
                    .text_size(px(12.0 * scale))
                    .line_height(px(16.0 * scale))
                    .font_weight(FontWeight::MEDIUM)
                    .text_color(key_color)
                    .selectable(false)
                    .when(key == "⌘", |key| {
                        key.optional_label(Reactive::Static(Some("Command".into())))
                    }),
            )
    };
    frame(style, "create-shortcuts", 297.0).child(
        body(style)
            .p(px(style.specimen.padding * scale))
            .gap(px(12.0 * scale))
            .child(
                style
                    .heading("Shortcuts", 14.0)
                    .line_height(px(20.0 * scale)),
            )
            .child(
                view()
                    .gap(px(16.0 * scale))
                    .children(
                        rows.into_iter()
                            .enumerate()
                            .flat_map(|(index, (command, key))| {
                                [
                                    (index > 0).then(|| line(style).h(px(scale))),
                                    Some(
                                        view()
                                            .flex_row()
                                            .items_center()
                                            .justify_between()
                                            .gap(px(8.0 * scale))
                                            .child(
                                                style.muted(command).line_height(px(19.25 * scale)),
                                            )
                                            .child(
                                                view()
                                                    .flex_row()
                                                    .gap(px(4.0 * scale))
                                                    .child(keycap("⌘"))
                                                    .child(keycap(key)),
                                            ),
                                    ),
                                ]
                                .into_iter()
                                .flatten()
                            }),
                    ),
            ),
    )
}

fn empty_body(style: &ShowcaseStyle<'_>) -> View {
    let scale = style.scale;
    view()
        .flex_1()
        .w_full()
        .px(px(40.0 * scale))
        .py(px(24.0 * scale))
        .items_center()
        .justify_center()
        .gap(px(16.0 * scale))
}

fn empty_header(style: &ShowcaseStyle<'_>, heading: Text, description: Text) -> View {
    view()
        .w_full()
        .items_center()
        .gap(px(8.0 * style.scale))
        .child(heading.line_height(px(20.0 * style.scale)).text_center())
        .child(
            description
                .line_height(px(22.75 * style.scale))
                .text_center()
                .text_pretty(),
        )
}

pub(super) fn anomaly(style: &ShowcaseStyle<'_>) -> View {
    let message = signal("");
    let scale = style.scale;
    frame(style, "create-anomaly-alert", 224.0).child(
        empty_body(style)
            .translate_y(px(-scale))
            .child(empty_header(
                style,
                style
                    .heading("Get alerted for anomalies", 14.0)
                    .letter_spacing(px(-0.35 * scale)),
                style
                    .muted("Automatically monitor your projects for anomalies and get notified.")
                    .max_w(px(245.0 * scale)),
            ))
            .child(
                style
                    .button("Upgrade to Observability Plus", ButtonVariant::Default)
                    .style_with(move |button| {
                        button
                            .h(px(32.0 * scale))
                            .px(px(10.0 * scale))
                            .border_color(hsla(0.0, 0.0, 0.0, 0.0))
                    })
                    .on_press(move || message.set("Plan preview selected.")),
            )
            .child(status(message)),
    )
}

fn sample_waveform(width: f32, time: f32, scrolling: bool, offset: f32) -> Painter {
    const STEP: f32 = 5.0;
    const BAR_WIDTH: f32 = 3.0;
    const HEIGHT: f32 = 80.0;
    let count = (width / STEP).floor() as usize;
    if count == 0 {
        return Painter::new();
    }
    let half = if scrolling {
        count as f32 / 2.0
    } else {
        (count / 2).max(1) as f32
    };
    let wave = |index: usize| {
        // The scrolling display places the newest sample at the right edge.
        let sample = if scrolling { count - 1 - index } else { index } as f32;
        let position = (sample - half) / half;
        let (x, wave) = if scrolling {
            (
                width - (index as f32 + 1.0) * STEP,
                (time * 1.5 + sample * 0.15).sin() * 0.25
                    + (time * 0.8 - sample * 0.1).sin() * 0.2
                    + (time * 2.0 + sample * 0.05).cos() * 0.15,
            )
        } else {
            (
                sample * STEP,
                (time * 1.5 + position * 3.0).sin() * 0.25
                    + (time * 0.8 - position * 2.0).sin() * 0.2
                    + (time * 2.0 + position).cos() * 0.15,
            )
        };
        let value = ((0.2 + wave) * (1.0 - position.abs() * 0.4)).clamp(0.05, 1.0);
        let height = (value * HEIGHT * 0.8).max(4.0);
        (x, height, 0.4 + value * 0.6)
    };
    let waveform = (0..count).fold(Painter::new(), |painter, index| {
        let (x, height, opacity) = wave(index);
        painter
            .begin_path()
            .fill_style(rgb(0x808080).opacity(opacity))
            .round_rect(
                Bounds::new(
                    Point::new(px(x + offset), px((HEIGHT - height) / 2.0)),
                    Size::new(px(BAR_WIDTH), px(height)),
                ),
                px(1.5),
            )
            .fill()
    });
    let fade = (24.0 / width).min(0.3);
    let opaque = rgb(0xffffff);
    let clear = opaque.opacity(0.0);
    let mask = CanvasGradient::linear(point(px(0.0), px(0.0)), point(px(width), px(0.0)))
        .add_color_stop(percentage(0.0), opaque)
        .add_color_stop(percentage(fade), clear)
        .add_color_stop(percentage(1.0 - fade), clear)
        .add_color_stop(percentage(1.0), opaque);
    // The reference fades the painted waveform using its last bar's opacity.
    waveform
        .composite(Composite::DestinationOut)
        .global_alpha(wave(count - 1).2)
        .fill_style(mask)
        .fill_rect(px(0.0), px(0.0), px(width), px(HEIGHT))
        .composite(Composite::SourceOver)
        .global_alpha(1.0)
}

pub(super) fn waveform(style: &ShowcaseStyle<'_>) -> View {
    let processing = signal(true);
    let scrolling = signal(false);
    let listening = signal(false);
    let width = signal(0.0);
    let motion_requested = signal(false);
    let elapsed = signal(0.0);
    let animation = stored(None::<Spawned<()>>);
    effect(move || {
        if let Some(task) = animation.replace(None) {
            task.cancel();
        }
        let processing_active = processing.get();
        let active = listening.get() || processing_active;
        elapsed.set(0.0);
        if !motion_requested.get() || !active || reduce_motion() {
            return;
        }
        animation.replace(Some(spawn(async move {
            let start = nsh_core::time::now();
            loop {
                timer(Duration::from_millis(33)).await;
                elapsed.set(start.elapsed().as_secs_f32());
            }
        })));
    });
    // Use fixed phases of the reference waveform for repeatable preview frames.
    let compact = super::super::create_canvas::preview_is_compact();
    let phase = if compact { 3.76 } else { 3.19 };
    // Match the fractional canvas origin in the two reference layouts.
    let offset = if compact { 0.30 } else { 0.25 };
    let primary = style.color(style.palette.primary);
    let primary_text = style.color(style.palette.primary_foreground);
    let card = style.color(style.palette.card);
    let foreground = style.color(style.palette.card_foreground);
    let input_border = style.color(style.palette.input);
    let outline_fill = if style.dark {
        input_border.opacity(0.3)
    } else {
        card
    };
    let idle = style.color(style.palette.muted_foreground).opacity(0.2);
    let footer_fill = style.color(style.palette.muted).opacity(0.5);
    let button_height = px((style.specimen.button_height - 4.0).max(24.0));
    let button_radius = px((style.button_radius.0 - 2.0).max(0.0));
    let button_font = px(style.specimen.button_size * style.scale * (12.8 / 14.0));
    let button_line = px(18.2857 * style.scale);
    let scale = style.scale;
    let right_to_left = style.direction == super::LayoutDirection::Rtl;
    let toggle = |off, on, active: Signal<bool>, highlight: bool| {
        let label = move || if active.get() { on } else { off };
        let filled = move || highlight && active.get();
        let control = button()
            .accessibility_label(label)
            .variant(ButtonVariant::Outline)
            .size(ButtonSize::Small)
            .child(
                text(label)
                    .font_weight(FontWeight::MEDIUM)
                    .text_size(button_font)
                    .line_height(button_line)
                    .translate_y(px(-0.75 * scale))
                    .whitespace_nowrap(),
            )
            .style_with(move |button| {
                button
                    .h(button_height)
                    .rounded(button_radius)
                    .px(px(10.0 * scale))
                    .text_color(move || if filled() { primary_text } else { foreground })
                    .border_color(move || {
                        if filled() {
                            AdaptiveColor::TRANSPARENT.light
                        } else {
                            input_border
                        }
                    })
            });
        if highlight {
            inset_button_fill(
                control,
                move || {
                    if filled() {
                        primary.into()
                    } else {
                        AdaptiveColor::TRANSPARENT
                    }
                },
                button_radius,
            )
            .style_with(move |button| {
                button.bg(move || {
                    if filled() {
                        AdaptiveColor::TRANSPARENT.light
                    } else {
                        outline_fill
                    }
                })
            })
        } else {
            control.style_with(move |button| button.bg(outline_fill))
        }
    };
    frame(style, "create-live-waveform-card", 255.0)
        .child(
            body(style)
                .child(
                    view()
                        .gap_1()
                        .child(style.heading("Live Audio Waveform", 16.0).line_height(px(22.0 * style.scale)))
                        .child(
                            style
                                .muted("Real-time microphone input visualization with audio reactivity")
                                .line_height(px(20.0 * scale))
                                .translate_y(px(-scale)),
                        ),
                )
                .child(
                    view()
                        .test_id("create-sample-waveform")
                        .relative()
                        .h(px(80.0))
                        .w_full()
                        .justify_center()
                        .role(AccessibilityRole::Image)
                        .label(move || {
                            if listening.get() {
                                "Sample input is active."
                            } else if processing.get() {
                                "Processing sample audio"
                            } else {
                                "Audio waveform idle"
                            }
                        })
                        .on_layout(move |bounds: &Bounds<Points>| {
                            width.set(bounds.size.width.0);
                        })
                        .child(when(
                            move || listening.get() || processing.get(),
                            move || {
                                canvas(move || {
                                    let phase = phase + elapsed.get() + if listening.get() { 1.7 } else { 0.0 };
                                    sample_waveform(width.get(), phase, scrolling.get(), offset)
                                })
                                .w_full()
                                .h(px(80.0))
                                .accessibility_elements_hidden(true)
                            },
                        ))
                        .child(when(
                            move || !listening.get() && !processing.get(),
                            move || view().w_full().border_t(px(2.0)).border_dotted().border_color(idle),
                        )),
                ),
        )
        .child(
            footer(style)
                .style_with(move |footer| {
                    let footer = footer.bg(footer_fill);
                    if right_to_left {
                        footer.pl_0()
                    } else {
                        footer.pr_0()
                    }
                })
                .justify_start()
                .flex_wrap()
                .child(
                    toggle("Start Listening", "Stop Listening", listening, true).on_press(move || {
                        motion_requested.set(true);
                        let next = !listening.get_untracked();
                        listening.set(next);
                        if next {
                            processing.set(false);
                        }
                    }),
                )
                .child(
                    toggle("Start Processing", "Stop Processing", processing, true).on_press(move || {
                        motion_requested.set(true);
                        let next = !processing.get_untracked();
                        processing.set(next);
                        if next {
                            listening.set(false);
                        }
                    }),
                )
                .child(
                    toggle("Static", "Scrolling", scrolling, false)
                        .on_press(move || {
                            motion_requested.set(true);
                            scrolling.update(|value| *value = !*value);
                        }),
                ),
        )
}

pub(super) fn visitors(style: &ShowcaseStyle<'_>) -> View {
    const MONTHLY: [(&str, f64); 6] = [
        ("January", 186.0),
        ("February", 305.0),
        ("March", 237.0),
        ("April", 73.0),
        ("May", 209.0),
        ("June", 214.0),
    ];
    let scale = style.scale;
    let ink = style.color(style.palette.chart_1);
    let color = ChartSeries::new("visitors", "Desktop", ink);
    let hovered = signal(None::<u32>);
    let trend = ((MONTHLY[5].1 / MONTHLY[4].1 - 1.0) * 100.0).round() as i32;
    let direction = style.direction;
    let samples = LineInterpolation::Natural.samples(MONTHLY.map(|(_, value)| value));
    frame(style, "create-visitors", 270.0)
        .child(chart_heading(style, "Visitors", "Last 6 months").child(
            Badge::new(format!("{trend:+}% vs last month")).variant(BadgeVariant::Secondary),
        ))
        .child(
            plot()
                .data(Rows::from_columns(
                    MONTHLY.len(),
                    [("visitors".into(), MONTHLY.map(|(_, value)| value).to_vec())],
                ))
                .x_scale(Scale::Linear {
                    domain: Some([0.0, (MONTHLY.len() - 1) as f64]),
                    reverse: direction == super::LayoutDirection::Rtl,
                })
                .y_scale(Scale::Linear {
                    domain: Some([0.0, 320.0]),
                    reverse: false,
                })
                .w_full()
                .mt(px(6.0 * scale))
                .h(px(186.0 * scale))
                .accessibility_label("Monthly visitors")
                .on_hover_change(move |index: &Option<u32>| hovered.set(*index))
                .accessibility_value(move || {
                    let (month, visitors) = MONTHLY.get(hovered.get()? as usize)?;
                    let mut value = PlotAccessibilityValue::default();
                    value.text = Some(format!("{month}, {visitors} visitors").into());
                    Some(value)
                })
                .tooltip_placement(TooltipPlacement::Pointer)
                .tooltip_offset(px(8.0 * scale))
                .tooltip_content(dynamic(move || {
                    let (month, visitors) = MONTHLY.get(hovered.get()? as usize)?;
                    Some(
                        ChartTooltipContent::new(
                            *month,
                            vec![ChartTooltipRow::new(color.clone(), *visitors)],
                        )
                        .indicator(ChartIndicator::Line)
                        .direction(direction),
                    )
                }))
                .child(
                    area_mark()
                        .y1(RowAccessor::key("visitors"))
                        .y0(Some(0.0.into()))
                        .curve(Curve::Linear)
                        .when_some(samples, |area, samples| {
                            area.data(samples)
                                .x(RowAccessor::key("x"))
                                .y1(RowAccessor::key("value"))
                        })
                        .stroke_width(px(2.0 * scale))
                        .stroke_color(ink)
                        .fill_color(ink.opacity(0.15)),
                ),
        )
}

pub(super) fn contributions(style: &ShowcaseStyle<'_>, compact: bool) -> View {
    const PRIVATE_PROFILE: &str = "Make profile private and hide activity";
    const DESCRIPTION: &str = "Enabling this will hide your contributions and activity from your GitHub profile and from social features like followers, stars, feeds, leaderboards and releases.";

    let message = signal("");
    let private = signal(false);
    let checkbox = element_ref();
    let scale = style.scale;
    let wash = style.color(style.palette.muted).opacity(0.5);
    frame(
        style,
        "create-contributions-activity",
        if compact { 279.0 } else { 259.0 },
    )
    .child(
        body(style)
            .child(
                view()
                    .gap_1()
                    .child(
                        style
                            .heading("Contributions & Activity", 16.0)
                            .line_height(px(22.0 * style.scale)),
                    )
                    .child(
                        style
                            .muted("Manage your contributions and activity visibility.")
                            .line_height(px(20.0 * scale))
                            .translate_y(px(-scale)),
                    ),
            )
            .child(
                view()
                    .flex_row()
                    .items_start()
                    .gap_2()
                    .child(
                        nsh_base::checkbox()
                            .accessibility_label(PRIVATE_PROFILE)
                            .accessibility_description(DESCRIPTION)
                            .checked(private)
                            .on_change(move |checked: &bool| private.set(*checked))
                            .element_ref(&checkbox)
                            .mt(px(1.0))
                            .flex_shrink_0()
                            .group()
                            .hit_slop(nsh_core::geometry::Edges::all(px(6.0)))
                            .indicator(preview_check_mark(style, private)),
                    )
                    .child(
                        view()
                            .flex_1()
                            .min_w(px(0.0))
                            .gap(px(2.0))
                            .child(
                                Label::render(
                                    label(style, PRIVATE_PROFILE)
                                        .font_weight(FontWeight::MEDIUM)
                                        .line_height(px(14.0 * scale))
                                        .translate_y(px(-scale))
                                        .selectable(false),
                                )
                                .for_control(checkbox)
                                .on_activate(move || private.update(|value| *value = !*value))
                                .surface()
                                .test_id("create-private-profile-label"),
                            )
                            .child(style.muted(DESCRIPTION).line_height(px(21.0 * style.scale))),
                    ),
            )
            .child(status(message)),
    )
    .child(
        footer(style).bg(wash).child(
            style
                .button("Save Changes", ButtonVariant::Default)
                .style_with(move |button| button.px(px(10.0 * scale)).pb(px(2.0 * scale)))
                .on_press(move || message.set("Activity preferences saved for this preview."))
                .when(style.style_name == "Sera", |button| button.w_full()),
        ),
    )
}

pub(super) fn not_found(style: &ShowcaseStyle<'_>) -> View {
    let message = signal("");
    let term = signal(String::new());
    let search = element_ref();
    let scale = style.scale;
    let compact = super::super::create_canvas::preview_is_compact();
    let border = style.color(style.palette.input);
    let input_fill = if style.dark {
        border.opacity(0.3)
    } else {
        AdaptiveColor::TRANSPARENT.light
    };
    let muted = style.color(style.palette.muted_foreground);
    let chip = style.color(style.palette.muted);
    let primary = style.color(style.palette.primary);
    let ring = style.color(style.palette.ring);
    let text_size = px((if compact {
        16.0
    } else {
        style.specimen.body_size
    }) * scale);
    let description_width = px((if compact { 195.0 } else { 280.0 }) * scale);
    let height = px(32.0 * scale);
    let input_group = view()
        .w(percentage(0.75))
        .h(height)
        .flex_row()
        .items_center()
        .rounded(style.button_radius)
        .border(px(1.0))
        .border_color(border)
        .bg(input_fill)
        .focus_within(move |style| {
            style
                .border_color(ring)
                .ring(px(2.0))
                .ring_color(ring.opacity(0.3))
        })
        .px(px(8.0 * scale))
        .child(line_icon("m14 14-3-3M12 7a5 5 0 1 1-10 0 5 5 0 0 1 10 0Z").text_color(muted))
        .child(
            nsh_core::element::input()
                .element_ref(&search)
                .label("Search for pages")
                .placeholder("Try searching for pages...")
                .placeholder_color(muted)
                .value(term)
                .on_change(move |value: &str| term.set(value.into()))
                .flex_1()
                .min_w(px(0.0))
                .h_full()
                .font_family(style.body.to_owned())
                .text_size(text_size)
                .line_height(px((if compact { 24.0 } else { 20.0 }) * scale)),
        )
        .child(
            view()
                .accessibility_elements_hidden(true)
                .size(px(20.0 * scale))
                .flex_shrink_0()
                .rounded(px(5.0 * scale))
                .bg(chip)
                .items_center()
                .justify_center()
                .child(
                    label(style, "/")
                        .text_color(muted)
                        .text_size(px(12.0 * scale))
                        .line_height(px(16.0 * scale)),
                ),
        );
    let home = style
        .button("Go to homepage", ButtonVariant::Link)
        .style_with(move |button| {
            button
                .h(height)
                .pb(px(scale))
                .text_color(primary)
                .border_color(hsla(0.0, 0.0, 0.0, 0.0))
                .px(px(10.0 * scale))
        })
        .on_press(move || {
            term.set(String::new());
            message.set("Homepage preview selected.");
        })
        .capture_keys(KeyCapture::keys(Keystroke::parse("/", os())))
        .on_key_down(move |event: &KeyEvent| {
            if event.default_prevented && event.key.as_ref() == "/" {
                search.focus();
            }
        });
    frame(style, "create-not-found", 320.0).child(
        empty_body(style)
            .translate_y(px(-scale))
            .child(empty_header(
                style,
                style.heading("404 - Not Found", 14.0).letter_spacing(px(-0.35 * scale)),
                style
                    .muted("The page you're looking for doesn't exist. Try searching for what you need below.")
                    .max_w(description_width),
            ))
            .child(
                view()
                    .w_full()
                    .items_center()
                    .gap(px(10.0 * scale))
                    .child(input_group)
                    .child(home),
            )
            .child(status(message)),
    )
}
