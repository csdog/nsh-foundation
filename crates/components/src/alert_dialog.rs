//! Composable confirmation dialogs with Native Shell modal semantics.

use crate::theme::{dark, theme};
use nsh_base::dialog;
use nsh_core::element::palette;
use nsh_core::{
    element::{LayoutDirection, StyleRefinement},
    platform::InputModality,
    prelude::*,
};

use crate::{
    dialog::modal_trigger,
    ui::{Variant, button, button_surface, muted},
};

#[derive(Clone, Copy)]
pub struct AlertDialog {
    pub open: Signal<bool>,
}

impl AlertDialog {
    pub fn new(open: Signal<bool>) -> Self {
        Self { open }
    }
}

pub struct AlertDialogTrigger(View);

impl AlertDialogTrigger {
    pub fn new(dialog: AlertDialog, label: &'static str) -> Self {
        Self::render(dialog, button_surface(label, Variant::Outline))
    }

    pub fn render(dialog: AlertDialog, trigger: View) -> Self {
        Self(modal_trigger(trigger, dialog.open))
    }
}

impl IntoElement for AlertDialogTrigger {
    fn into_element(self) -> AnyElement {
        self.0.into_element()
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum AlertDialogSize {
    #[default]
    Default,
    Small,
}

pub struct AlertDialogContent {
    dialog: AlertDialog,
    header: AlertDialogHeader,
    footer: AlertDialogFooter,
    size: AlertDialogSize,
    direction: LayoutDirection,
    font_family: Option<SharedString>,
}

impl AlertDialogContent {
    pub fn new(dialog: AlertDialog, header: AlertDialogHeader, footer: AlertDialogFooter) -> Self {
        Self {
            dialog,
            header,
            footer,
            size: AlertDialogSize::Default,
            direction: LayoutDirection::Inherit,
            font_family: None,
        }
    }

    /// Set the typography of the modal subtree independently of the trigger.
    pub fn font_family(mut self, family: impl Into<SharedString>) -> Self {
        self.font_family = Some(family.into());
        self
    }

    pub fn size(mut self, size: AlertDialogSize) -> Self {
        self.size = size;
        self
    }

    pub fn direction(mut self, direction: LayoutDirection) -> Self {
        self.direction = direction;
        self
    }
}

const PANEL_RADIUS: f32 = 14.0;

fn footer_style(style: StyleRefinement) -> StyleRefinement {
    style
        .gap_2()
        .p_4()
        .rounded_b(px(PANEL_RADIUS))
        .border_t(px(1.))
        .border_color(theme().border.opacity(0.5))
        .bg(theme().muted.opacity(0.5))
}

impl IntoElement for AlertDialogContent {
    fn into_element(self) -> AnyElement {
        let open = self.dialog.open;
        let size = self.size;
        let direction = self.direction;
        when(open, move || {
            let desktop = move || size == AlertDialogSize::Default && window().width.0 >= 640.0;
            let (cancel, action) = (self.footer.cancel, &self.footer.action);
            dialog()
                .role(AccessibilityRole::AlertDialog)
                .label(self.header.title.0)
                .accessibility_description(self.header.description.0)
                .animation(ModalAnimation::Fade)
                .close_on_backdrop_press(false)
                .close_on_swipe(false)
                .on_cancel(move || open.set(false))
                .child(
                    view()
                        .absolute()
                        .inset_0()
                        .bg(palette::BLACK.opacity(0.10))
                        .backdrop_blur(px(4.0))
                        .test_id("alert-dialog-backdrop"),
                )
                .child(
                    view()
                        .absolute()
                        .inset_0()
                        .items_center()
                        .justify_center()
                        .pointer_events(PointerEvents::BoxNone)
                        .child(
                            view()
                                .direction(direction)
                                .when_some(self.font_family.clone(), |panel, family| {
                                    panel.font_family(family)
                                })
                                .w(move || {
                                    px((window().width.0 - 32.0)
                                        .clamp(0.0, if desktop() { 448.0 } else { 320.0 }))
                                })
                                .max_h(move || px((window().height.0 - 32.0).max(0.0)))
                                // The header scrolls independently. Round the footer fill
                                // itself so the action buttons need no ancestor clip.
                                .rounded(px(PANEL_RADIUS))
                                .outline(px(1.0))
                                .outline_color(|| theme().foreground.opacity(0.10))
                                .bg(move || theme().popover)
                                .text_color(move || theme().popover_foreground)
                                .test_id("alert-dialog-panel")
                                .child(
                                    scroll()
                                        .test_id("alert-dialog-header-scroll")
                                        .min_h(px(0.0))
                                        .flex_shrink(1.0)
                                        .child(self.header.render(desktop, direction).p_4()),
                                )
                                .child(
                                    view()
                                        .style_with(footer_style)
                                        .test_id("alert-dialog-footer")
                                        .flex_shrink_0()
                                        .style_when(
                                            move || size == AlertDialogSize::Small,
                                            |s| s.flex_row(),
                                        )
                                        .style_when(desktop, |s| s.flex_row().justify_end())
                                        .style_when(
                                            move || size == AlertDialogSize::Default && !desktop(),
                                            |s| s.flex_col_reverse(),
                                        )
                                        .child(cancel.render(open, size))
                                        .child(action.render(open, size)),
                                ),
                        ),
                )
        })
        .into_element()
    }
}

pub struct AlertDialogHeader {
    title: AlertDialogTitle,
    description: AlertDialogDescription,
    media: Option<AlertDialogMedia>,
}

impl AlertDialogHeader {
    pub fn new(title: AlertDialogTitle, description: AlertDialogDescription) -> Self {
        Self {
            title,
            description,
            media: None,
        }
    }

    pub fn media(mut self, media: AlertDialogMedia) -> Self {
        self.media = Some(media);
        self
    }

    fn render(
        &self,
        desktop: impl Fn() -> bool + Copy + 'static,
        direction: LayoutDirection,
    ) -> View {
        let rtl = direction == LayoutDirection::Rtl;
        let mut layout = view()
            .gap_3()
            .style_when(move || !desktop(), |s| s.items_center())
            .style_when(desktop, |s| s.flex_row().items_start());
        if let Some(media) = self.media {
            layout = layout.child(media);
        }
        layout.child(
            view()
                .gap_2()
                .min_w(px(0.0))
                .child(
                    text(self.title.0)
                        .text_base()
                        .line_height(px(24.))
                        .font_weight(FontWeight::MEDIUM)
                        .style_when(move || !desktop(), |s| s.text_center())
                        .style_when(move || desktop() && rtl, |s| s.text_right()),
                )
                .child(
                    muted(self.description.0)
                        .line_height(px(20.))
                        .text_pretty()
                        // Limit centered copy to 15 em, shrinking with narrow screens.
                        .style_when(
                            move || !desktop(),
                            |s| {
                                s.text_center()
                                    .max_w(px((window().width.0 - 64.).clamp(0., 210.)))
                                    .self_center()
                            },
                        )
                        .style_when(move || desktop() && rtl, |s| s.text_right()),
                ),
        )
    }
}

pub struct AlertDialogTitle(&'static str);

impl AlertDialogTitle {
    pub fn new(title: &'static str) -> Self {
        Self(title)
    }
}

pub struct AlertDialogDescription(&'static str);

impl AlertDialogDescription {
    pub fn new(description: &'static str) -> Self {
        Self(description)
    }
}

#[derive(Clone, Copy)]
enum MediaContent {
    Symbol(&'static str),
    Element(fn() -> AnyElement),
}

#[derive(Clone, Copy)]
pub struct AlertDialogMedia {
    content: MediaContent,
    destructive: bool,
}

impl AlertDialogMedia {
    pub fn new(symbol: &'static str) -> Self {
        Self {
            content: MediaContent::Symbol(symbol),
            destructive: false,
        }
    }

    /// Build fresh media each time the dialog opens.
    pub fn render(content: fn() -> AnyElement) -> Self {
        Self {
            content: MediaContent::Element(content),
            destructive: false,
        }
    }

    pub fn destructive(mut self, destructive: bool) -> Self {
        self.destructive = destructive;
        self
    }
}

impl IntoElement for AlertDialogMedia {
    fn into_element(self) -> AnyElement {
        view()
            .w(px(64.0))
            .h(px(64.0))
            .flex_shrink_0()
            .rounded_full()
            .bg(move || {
                if self.destructive {
                    theme().destructive.opacity(0.1)
                } else {
                    theme().muted
                }
            })
            .items_center()
            .justify_center()
            .accessibility_elements_hidden(true)
            .text_color(move || {
                if self.destructive {
                    theme().destructive
                } else {
                    theme().foreground
                }
            })
            .child(match self.content {
                MediaContent::Symbol(symbol) => text(symbol).text_size(px(28.0)).into_element(),
                MediaContent::Element(render) => render(),
            })
            .into_element()
    }
}

pub struct AlertDialogFooter {
    cancel: AlertDialogCancel,
    action: AlertDialogAction,
}

impl AlertDialogFooter {
    pub fn new(cancel: AlertDialogCancel, action: AlertDialogAction) -> Self {
        Self { cancel, action }
    }
}

#[derive(Clone, Copy)]
pub struct AlertDialogCancel(&'static str);

impl AlertDialogCancel {
    pub fn new(label: &'static str) -> Self {
        Self(label)
    }

    fn render(self, open: Signal<bool>, size: AlertDialogSize) -> View {
        let cancel = element_ref();
        let focused = stored(false);
        button(self.0, Variant::Outline, move || open.set(false))
            .h(px(32.))
            .rounded(px(10.))
            .bg(|| {
                if dark() {
                    theme().input.opacity(0.3)
                } else {
                    theme().background
                }
            })
            .element_ref(&cancel)
            .on_layout(move |_: &Bounds<Points>| {
                // Touch activation must not synthesize keyboard focus on layout.
                if !focused.replace(true)
                    && (is_desktop() || untracked(input_modality) == Some(InputModality::Keyboard))
                {
                    cancel.focus();
                }
            })
            .when(size == AlertDialogSize::Small, |button| {
                button.flex_1().min_w(px(0.0))
            })
    }
}

pub struct AlertDialogAction {
    label: &'static str,
    destructive: bool,
    confirm: std::rc::Rc<dyn Fn()>,
}

impl AlertDialogAction {
    pub fn new(label: &'static str, confirm: impl Fn() + 'static) -> Self {
        Self {
            label,
            destructive: false,
            confirm: std::rc::Rc::new(confirm),
        }
    }

    pub fn destructive(mut self, destructive: bool) -> Self {
        self.destructive = destructive;
        self
    }

    fn render(&self, open: Signal<bool>, size: AlertDialogSize) -> View {
        let confirm = self.confirm.clone();
        let variant = if self.destructive {
            Variant::Destructive
        } else {
            Variant::Primary
        };
        button(self.label, variant, move || {
            if open.get_untracked() {
                open.set(false);
                confirm();
            }
        })
        .h(px(32.))
        .rounded(px(10.))
        .when(size == AlertDialogSize::Small, |button| {
            button.flex_1().min_w(px(0.0))
        })
    }
}
