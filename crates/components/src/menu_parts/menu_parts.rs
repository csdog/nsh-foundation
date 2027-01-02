//! Shared Rhea menu rows for anchored and context menus.

use nsh_base::{OpenChangeReason, SubmenuEvent, menu_item, menu_separator, submenu, theme};
use nsh_core::{
    element::{LayoutDirection, StyleRefinement},
    platform::{Idiom, Os},
    prelude::*,
};

use crate::{
    button::{Button, ButtonVariant},
    direction::use_direction,
};

pub struct MenuItem {
    label: SharedString,
    disabled: bool,
    destructive: bool,
    icon: Option<AnyElement>,
    shortcut: Option<&'static str>,
    checked: Option<Box<dyn Fn() -> bool>>,
    radio: bool,
    inset: bool,
    leading_check: bool,
    direction: Option<LayoutDirection>,
    close_on_select: bool,
    on_select: Box<dyn Fn()>,
}

impl MenuItem {
    // Never silently drop custom rows, check state or selection behavior
    // when adapting a preview menu to UIContextMenuInteraction.
    pub(crate) fn supports_system_action(&self) -> bool {
        self.checked.is_none()
            && self.icon.is_none()
            && self.shortcut.is_none()
            && !self.inset
            && !self.leading_check
            && self.direction.is_none()
            && self.close_on_select
    }

    pub(crate) fn system_action(self, index: usize) -> (nsh_base::MenuButtonItem, Box<dyn Fn()>) {
        let item = nsh_base::MenuButtonItem::new(index.to_string(), self.label)
            .disabled(self.disabled)
            .destructive(self.destructive);
        (item, self.on_select)
    }

    pub fn new(label: impl Into<SharedString>) -> Self {
        Self {
            label: label.into(),
            disabled: false,
            destructive: false,
            icon: None,
            shortcut: None,
            checked: None,
            radio: false,
            inset: false,
            leading_check: false,
            direction: None,
            close_on_select: true,
            on_select: Box::new(|| {}),
        }
    }

    pub fn disabled(mut self, disabled: bool) -> Self {
        self.disabled = disabled;
        self
    }

    pub fn destructive(mut self) -> Self {
        self.destructive = true;
        self
    }

    pub fn icon(self, icon: &'static str) -> Self {
        self.icon_element(
            text(icon)
                .w(px(16.0))
                .text_sm()
                .accessibility_elements_hidden(true),
        )
    }

    /// Places a decorative element, such as an SVG, before the label.
    pub fn icon_element(mut self, icon: impl IntoElement) -> Self {
        self.icon = Some(icon.into_element());
        self
    }

    pub fn shortcut(mut self, shortcut: &'static str) -> Self {
        self.shortcut = Some(shortcut);
        self
    }

    pub fn checkbox(mut self, checked: impl Fn() -> bool + 'static) -> Self {
        self.checked = Some(Box::new(checked));
        self
    }

    pub fn radio(mut self, checked: impl Fn() -> bool + 'static) -> Self {
        self.radio = true;
        self.checkbox(checked)
    }

    pub fn inset(mut self) -> Self {
        self.inset = true;
        self
    }

    pub fn leading_check(mut self) -> Self {
        self.leading_check = true;
        self
    }

    pub fn direction(mut self, direction: LayoutDirection) -> Self {
        self.direction = Some(direction);
        self
    }

    /// Keeps a menu open when used with false, such as for independent checkboxes.
    pub fn close_on_select(mut self, close: bool) -> Self {
        self.close_on_select = close;
        self
    }

    pub fn on_select(mut self, action: impl Fn() + 'static) -> Self {
        self.on_select = Box::new(action);
        self
    }
}

impl IntoElement for MenuItem {
    fn into_element(self) -> AnyElement {
        self.render().into_element()
    }
}

impl MenuItem {
    pub(crate) fn preview_row(
        mut self,
        open: Signal<bool>,
        focus: Signal<Option<usize>>,
        refs: &mut Vec<ElementRef>,
    ) -> AnyElement {
        let select = self.on_select;
        let close = self.close_on_select;
        let enabled = !self.disabled;
        self.on_select = Box::new(move || {
            if open.get_untracked() {
                select();
                if close {
                    open.set(false);
                }
            }
        });
        let row = self.render();
        if enabled {
            let node = element_ref();
            let index = refs.len();
            node.on_focus_in(move || focus.set(Some(index)));
            refs.push(node);
            return row.element_ref(&node).into_element();
        }
        row.into_element()
    }

    fn render(self) -> impl Element {
        let Self {
            label,
            disabled,
            destructive,
            icon,
            shortcut,
            checked,
            radio,
            inset,
            leading_check,
            direction,
            close_on_select,
            on_select,
        } = self;
        let direction = direction.map_or_else(
            || use_direction().map(LayoutDirection::from),
            Reactive::Static,
        );
        let checked = stored(checked);
        let is_checked = move || checked.with(|value| value.as_ref().map(|read| read()));
        let highlight = move || {
            if destructive {
                theme().destructive.opacity(0.12)
            } else {
                theme().accent
            }
        };
        let check = checked.with(|value| {
            value.as_ref().map(|_| {
                crate::ui::line_icon("M20 6 9 17l-5-5", 16.0).opacity(move || {
                    if is_checked() == Some(true) {
                        1.0_f32
                    } else {
                        0.0
                    }
                })
            })
        });
        let (first_check, last_check) = if leading_check {
            (check, None)
        } else {
            (None, check)
        };
        menu_item()
            .disabled(disabled)
            .role(radio.then_some(AccessibilityRole::MenuItemRadio))
            .checked(is_checked)
            .close_on_select(close_on_select)
            .accessibility_label(label.clone())
            .min_h(px(32.0))
            .px_2()
            .py_1()
            .rounded(px(12.0))
            .opacity(if disabled { 0.5 } else { 1.0 })
            .hover(move |s| s.bg(highlight()))
            .focus(move |s| s.bg(highlight()))
            .on_select(on_select)
            .child(
                view()
                    .flex_row()
                    .direction(direction)
                    .items_center()
                    .gap_2()
                    .text_color(move || {
                        if destructive {
                            theme().destructive
                        } else {
                            theme().popover_foreground
                        }
                    })
                    .child(first_check)
                    .child(inset.then(|| view().w(px(16.0)).accessibility_elements_hidden(true)))
                    .child(icon)
                    .child(text(label).flex_1().text_sm())
                    .child(shortcut.map(hint))
                    .child(last_check),
            )
    }
}

fn hint(shortcut: &'static str) -> impl IntoElement {
    text(shortcut)
        .text_xs()
        .text_color(move || theme().muted_foreground)
}

pub fn menu_label(label: &'static str, direction: LayoutDirection) -> impl IntoElement {
    view().direction(direction).px_2().py_1().child(
        text(label)
            .text_xs()
            .text_color(move || theme().muted_foreground),
    )
}

pub fn separator() -> impl IntoElement {
    menu_separator()
        .h(px(1.0))
        .my_1()
        .bg(move || theme().border.opacity(0.5))
}

pub fn sub_menu(
    label: &'static str,
    direction: LayoutDirection,
    children: impl IntoIterator<Item = impl IntoElement>,
) -> impl IntoElement {
    MenuSubmenu::new(label)
        .direction(direction)
        .children(children)
}

pub struct MenuSubmenu {
    label: &'static str,
    direction: Option<LayoutDirection>,
    icon: Option<AnyElement>,
    children: Vec<AnyElement>,
}

impl MenuSubmenu {
    pub fn new(label: &'static str) -> Self {
        Self {
            label,
            direction: None,
            icon: None,
            children: Vec::new(),
        }
    }

    pub fn direction(mut self, direction: LayoutDirection) -> Self {
        self.direction = Some(direction);
        self
    }

    pub fn icon(self, icon: &'static str) -> Self {
        self.icon_element(
            text(icon)
                .w(px(16.0))
                .text_sm()
                .accessibility_elements_hidden(true),
        )
    }

    /// Places a decorative element, such as an SVG, before the label.
    pub fn icon_element(mut self, icon: impl IntoElement) -> Self {
        self.icon = Some(icon.into_element());
        self
    }

    pub fn child(mut self, child: impl IntoElement) -> Self {
        self.children.push(child.into_element());
        self
    }

    pub fn children(mut self, children: impl IntoIterator<Item = impl IntoElement>) -> Self {
        self.children
            .extend(children.into_iter().map(IntoElement::into_element));
        self
    }
}

fn submenu_back_style(style: StyleRefinement) -> StyleRefinement {
    style
        .w_full()
        .justify_start()
        .gap_2()
        .rounded(px(12.0))
        .px_2()
}

// Match the pinned nsh-base menu presentation, including split-view iPads.
fn submenu_uses_sheet() -> bool {
    if is_desktop() {
        return false;
    }

    let ipad = os() == Os::Ios && idiom() == Idiom::Pad && !is_catalyst();
    !(ipad && horizontal_size_class() == SizeClass::Regular)
}

impl IntoElement for MenuSubmenu {
    fn into_element(self) -> AnyElement {
        let direction = self.direction.map_or_else(
            || use_direction().map(LayoutDirection::from),
            Reactive::Static,
        );
        let arrow = direction.clone();
        let back_arrow = direction.clone();
        let trigger = element_ref();
        submenu()
            .offset(px(4.0))
            .on_open_change(move |event: &SubmenuEvent| {
                if matches!(
                    event,
                    SubmenuEvent::OpenChange(false, OpenChangeReason::Cancel)
                ) && submenu_uses_sheet()
                {
                    // A touch submenu remounts its parent rows after cancellation.
                    spawn(async move {
                        next_frame().await;
                        trigger.focus();
                    });
                }
            })
            .back(
                Button::new("Back")
                    .variant(ButtonVariant::Ghost)
                    .icon_start(
                        crate::ui::line_icon("M19 12H5m7 7-7-7 7-7", 16.0)
                            .style_when(
                                move || back_arrow.get() == LayoutDirection::Rtl,
                                |style| style.rotate(deg(180.0)),
                            )
                            .text_color(move || theme().muted_foreground),
                    )
                    .surface()
                    .role(AccessibilityRole::Menuitem)
                    .direction(direction.clone())
                    .style_with(submenu_back_style),
            )
            .trigger(
                view()
                    .element_ref(&trigger)
                    .label(self.label)
                    .min_h(px(32.0))
                    .flex_row()
                    .direction(direction)
                    .items_center()
                    .gap_2()
                    .rounded(px(12.0))
                    .px_2()
                    .py_1()
                    .hover(|s| s.bg(theme().accent))
                    .focus(|s| s.bg(theme().accent))
                    .child(self.icon)
                    .child(text(self.label).flex_1().text_sm())
                    .child(
                        crate::ui::chevron_down(14.0)
                            .rotate(move || {
                                deg(if arrow.get() == LayoutDirection::Rtl {
                                    90.0
                                } else {
                                    -90.0
                                })
                            })
                            .text_color(move || theme().muted_foreground)
                            .accessibility_elements_hidden(true),
                    ),
            )
            .children(self.children)
            .into_element()
    }
}
