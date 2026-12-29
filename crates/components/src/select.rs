//! Styled select composition over Native Shell's listbox and touch sheet.

use std::rc::Rc;

use nsh_base::{
    SelectEntry, SelectEvent, SelectGroup as NativeGroup, SelectItem as NativeItem, select,
};
use nsh_core::{element::LayoutDirection, prelude::*};

use crate::theme::{dark, theme};

use crate::direction::{Direction, use_direction};

pub struct SelectValue(SharedString);

impl SelectValue {
    pub fn new(placeholder: impl Into<SharedString>) -> Self {
        Self(placeholder.into())
    }
}

#[derive(Clone, Copy, Default, PartialEq, Eq)]
pub enum SelectTriggerSize {
    #[default]
    Default,
    Small,
}

pub struct SelectTrigger {
    value: SelectValue,
    size: SelectTriggerSize,
    surface: Option<View>,
}

impl SelectTrigger {
    pub fn new(value: SelectValue) -> Self {
        Self {
            value,
            size: SelectTriggerSize::Default,
            surface: None,
        }
    }

    pub fn size(mut self, size: SelectTriggerSize) -> Self {
        self.size = size;
        self
    }

    /// Supplies the visible trigger while keeping the Select's input and popup behavior.
    pub fn surface(mut self, surface: View) -> Self {
        self.surface = Some(surface);
        self
    }
}

pub struct SelectItem(NativeItem);

impl SelectItem {
    pub fn new(value: impl Into<SharedString>, title: impl Into<SharedString>) -> Self {
        Self(NativeItem::new(value, title))
    }

    pub fn disabled(mut self, disabled: bool) -> Self {
        self.0.disabled = disabled;
        self
    }
}

pub struct SelectGroup {
    label: SharedString,
    items: Vec<SelectItem>,
}

impl SelectGroup {
    pub fn new(label: impl Into<SharedString>) -> Self {
        Self {
            label: label.into(),
            items: Vec::new(),
        }
    }

    pub fn item(mut self, item: SelectItem) -> Self {
        self.items.push(item);
        self
    }
}

pub struct SelectContent {
    items: Vec<NativeItem>,
    cover: Reactive<bool>,
    align: Align,
    placement: Placement,
    offset: Points,
    max_height: f32,
    popup_class: Option<SharedString>,
    item_class: Option<SharedString>,
    item_content_class: Option<SharedString>,
}

impl Default for SelectContent {
    fn default() -> Self {
        Self {
            items: Vec::new(),
            cover: true.into_reactive(),
            align: Align::Start,
            placement: Placement::Bottom,
            offset: px(4.0),
            max_height: 320.0,
            popup_class: None,
            item_class: None,
            item_content_class: None,
        }
    }
}

impl SelectContent {
    pub fn new() -> Self {
        Self::default()
    }

    /// Supplies the popup and item classes while preserving selection behavior.
    pub fn classes(
        mut self,
        popup: impl Into<SharedString>,
        item: impl Into<SharedString>,
    ) -> Self {
        self.popup_class = Some(popup.into());
        self.item_class = Some(item.into());
        self
    }

    pub fn item(mut self, item: SelectItem) -> Self {
        self.items.push(item.0);
        self
    }

    /// Styles the content that receives item hover events.
    pub fn item_content_class(mut self, class: impl Into<SharedString>) -> Self {
        self.item_content_class = Some(class.into());
        self
    }

    /// Insert an identified group. Groups are separated by a rule.
    pub fn group(mut self, group: SelectGroup) -> Self {
        self.items.extend(
            group
                .items
                .into_iter()
                .map(|item| item.0.group(group.label.clone())),
        );
        self
    }

    pub fn align_item_with_trigger(mut self, align_item: impl IntoReactive<bool>) -> Self {
        self.cover = align_item.into_reactive();
        self
    }

    pub fn align(mut self, align: Align) -> Self {
        self.align = align;
        self
    }

    pub fn placement(mut self, placement: Placement) -> Self {
        self.placement = placement;
        self
    }

    pub fn offset(mut self, offset: Points) -> Self {
        self.offset = offset;
        self
    }

    pub fn max_height(mut self, points: f32) -> Self {
        self.max_height = points;
        self
    }
}

type OnChange = Box<dyn Fn(Option<SharedString>)>;
type OnItemHover = Rc<dyn Fn(Option<&str>)>;

pub struct Select {
    label: SharedString,
    trigger: SelectTrigger,
    content: SelectContent,
    value: Option<Signal<Option<SharedString>>>,
    default_value: Option<SharedString>,
    open: Option<Signal<bool>>,
    disabled: Reactive<bool>,
    invalid: Reactive<bool>,
    on_change: Option<OnChange>,
    on_item_hover: Option<OnItemHover>,
}

impl Select {
    pub fn new(
        label: impl Into<SharedString>,
        trigger: SelectTrigger,
        content: SelectContent,
    ) -> Self {
        Self {
            label: label.into(),
            trigger,
            content,
            value: None,
            default_value: None,
            open: None,
            disabled: false.into_reactive(),
            invalid: false.into_reactive(),
            on_change: None,
            on_item_hover: None,
        }
    }

    pub fn value(mut self, value: Signal<Option<SharedString>>) -> Self {
        self.value = Some(value);
        self
    }

    pub fn default_value(mut self, value: impl Into<SharedString>) -> Self {
        self.default_value = Some(value.into());
        self
    }

    pub fn open(mut self, open: Signal<bool>) -> Self {
        self.open = Some(open);
        self
    }

    pub fn disabled(mut self, disabled: impl IntoReactive<bool>) -> Self {
        self.disabled = disabled.into_reactive();
        self
    }

    pub fn invalid(mut self, invalid: impl IntoReactive<bool>) -> Self {
        self.invalid = invalid.into_reactive();
        self
    }

    pub fn on_change(mut self, on_change: impl Fn(Option<SharedString>) + 'static) -> Self {
        self.on_change = Some(Box::new(on_change));
        self
    }

    /// Reports an enabled item under the pointer. Leaving the item or closing
    /// the list reports `None`.
    pub fn on_item_hover(mut self, on_hover: impl Fn(Option<&str>) + 'static) -> Self {
        self.on_item_hover = Some(Rc::new(on_hover));
        self
    }
}

impl IntoElement for Select {
    fn into_element(self) -> AnyElement {
        let value = self.value.unwrap_or_else(|| signal(self.default_value));
        let open = self.open;
        let on_item_hover = self.on_item_hover.clone();
        let clear_hover = on_item_hover.clone();
        let hover_state = on_item_hover
            .as_ref()
            .map(|_| (stored(false), stored(None::<SharedString>)));
        let invalid = computed(move || self.invalid.get());
        let direction = use_direction();
        let SelectContent {
            items,
            cover,
            align,
            placement,
            offset,
            max_height,
            popup_class,
            item_class,
            item_content_class,
        } = self.content;
        let placeholder = self.trigger.value.0;
        let labels = items.clone();
        let first_group = items.iter().find_map(|item| item.group.clone());
        let chosen = computed(move || {
            value.with(|value| {
                labels
                    .iter()
                    .find(|item| Some(&item.value) == value.as_ref())
                    .map(|item| item.title.clone())
            })
        });
        let title = {
            let placeholder = placeholder.clone();
            move || chosen.get().unwrap_or_else(|| placeholder.clone())
        };
        let trigger_direction = direction.clone();
        let item_direction = direction.clone();
        let group_direction = direction.clone();
        let popup_direction = direction.clone();
        let trigger_width = signal(px(144.0));
        let desktop = is_desktop();
        let cover_animation = cover.clone();
        let animation = move || {
            if reduce_motion() || cover_animation.get() {
                SharedString::from("")
            } else {
                SharedString::from("opacity-0 scale-95")
            }
        };
        let height = match self.trigger.size {
            SelectTriggerSize::Default => 32.0,
            SelectTriggerSize::Small => 28.0,
        };
        let trigger = view()
            .test_id("select-trigger")
            .direction(trigger_direction.clone().map(LayoutDirection::from))
            .flex_row()
            .items_center()
            .gap_2()
            .h(px(height))
            .w_full()
            .min_w(px(0.0))
            .px(px(12.0))
            .rounded(px(16.0))
            .border(px(1.0))
            .border_color(move || {
                if invalid.get() {
                    theme().destructive.opacity(if dark() { 0.5 } else { 1.0 })
                } else {
                    AdaptiveColor::TRANSPARENT
                }
            })
            .bg(move || theme().input.opacity(0.5))
            .transition_colors()
            .duration(200.0)
            .disabled_style(|style| style.opacity(0.5))
            .focus_visible(move |style| {
                style
                    .border_color(theme().ring)
                    .ring(px(3.0))
                    .ring_color(if invalid.get() {
                        theme().destructive.opacity(if dark() { 0.4 } else { 0.2 })
                    } else {
                        theme().ring.opacity(0.3)
                    })
            })
            .style_when(invalid, |style| {
                style
                    .ring(px(3.0))
                    .ring_color(theme().destructive.opacity(if dark() { 0.4 } else { 0.2 }))
            })
            .child(
                text(title)
                    .test_id("select-value")
                    .min_w(px(0.0))
                    .flex_1()
                    .truncate()
                    .text_sm()
                    .selectable(false)
                    .style_when(
                        move || trigger_direction.get() == Direction::Rtl,
                        |style| style.text_right(),
                    )
                    .text_color(move || {
                        if chosen.get().is_none() {
                            theme().muted_foreground
                        } else {
                            theme().foreground
                        }
                    }),
            )
            .child(
                crate::ui::chevron_down(16.0)
                    .test_id("select-chevron")
                    .text_color(move || theme().muted_foreground)
                    .accessibility_elements_hidden(true),
            );
        let trigger = self
            .trigger
            .surface
            .unwrap_or(trigger)
            .accessibility_state(move || AccessibilityState {
                invalid: invalid.get(),
                ..Default::default()
            });
        view().min_w(px(0.0)).w_full().on_layout(move |bounds: &Bounds<Points>| {
            if bounds.size.width.0 > 0.0 && trigger_width.get_untracked() != bounds.size.width {
                trigger_width.set(bounds.size.width);
            }
        }).child(
            select()
                .direction(direction.map(LayoutDirection::from))
                .accessibility_label(self.label)
                .placeholder(placeholder)
                .value(move || value.get())
                .open(move || open.map(|open| open.get()))
                .on_open_change(move |event: &SelectEvent| {
                    if let SelectEvent::OpenChange(next, _) = event {
                        if let Some(open) = open {
                            open.set(*next);
                        }
                        if let Some((hover_open, hovered)) = hover_state {
                            hover_open.replace(*next);
                            if !next && hovered.replace(None).is_some()
                                && let Some(clear) = &clear_hover
                            {
                                clear(None);
                            }
                        }
                    }
                })
                .disabled(self.disabled)
                .on_change(move |next: &Option<SharedString>| {
                    value.set(next.clone());
                    if let Some(change) = &self.on_change {
                        change(next.clone());
                    }
                })
                .cover(move || Some(cover.get()))
                .align(align)
                .placement(placement)
                .offset(offset)
                .margin(px(8.0))
                .trigger(trigger)
                .items(items)
                .popup_class(popup_class.unwrap_or_else(|| "p-1 bg-popover text-popover-foreground rounded-2xl border border-border shadow-lg transition duration-100".into()))
                .popup_style(move |style| {
                    let style = style.direction(popup_direction.map(LayoutDirection::from));
                    if desktop {
                        style.min_w(move || {
                            trigger_width.get().max(px(144.0)).min(px((window().width.0 - 16.0).max(0.0)))
                        })
                    } else {
                        style
                    }
                })
                .popup_starting_class(animation.clone())
                .popup_ending_class(animation)
                .list_style(move |style| style.max_h(px(max_height)))
                .item_class(item_class.unwrap_or_else(|| "min-h-7 px-2 py-1.5 rounded-xl focus:bg-accent focus:text-accent-foreground disabled:opacity-50".into()))
                .render_item(move |entry: &SelectEntry| {
                    let dir = item_direction.clone();
                    let current = entry.value.clone();
                    let row = view().flex_row().items_center().gap_2().w_full().min_w(px(0.0))
                        .when_some(item_content_class.clone(), |row, class| row.app_class(class))
                        .direction(dir.clone().map(LayoutDirection::from))
                        .child(text(entry.title.clone()).text_sm().min_w(px(0.0)).truncate().flex_1()
                            .style_when(move || dir.get() == Direction::Rtl, |style| style.text_right()))
                        .child(
                            view().w(px(16.0)).flex_shrink_0().items_center().accessibility_elements_hidden(true)
                                .child(crate::ui::line_icon("M4 12l5 5L20 6", 16.0)
                                    .test_id("select-item-mark")
                                    .style_when(
                                        move || value.with(|value| value.as_ref() != Some(&current)),
                                        |icon| icon.opacity(0.0),
                                    )),
                        );
                    let (Some(hover), Some((hover_open, hovered))) =
                        (on_item_hover.clone().filter(|_| !entry.disabled), hover_state)
                    else {
                        return row;
                    };
                    let leave = hover.clone();
                    let key = entry.value.clone();
                    let leaving = key.clone();
                    row.on_mouse_move(move |event: &MouseEvent| {
                        if hover_open.get()
                            && event.pointer_type == PointerType::Mouse
                            && event.pressed_button.is_none()
                            && hovered.get().as_ref() != Some(&key)
                        {
                            hovered.replace(Some(key.clone()));
                            hover(Some(key.as_str()));
                        }
                    })
                    .on_mouse_leave(move |_: &MouseEvent| {
                        if hovered.get().as_ref() == Some(&leaving) {
                            hovered.replace(None);
                            leave(None);
                        }
                    })
                })
                .render_group(move |group: &NativeGroup| {
                    let dir = group_direction.clone();
                    let separator = first_group.as_ref().is_some_and(|first| *first != group.title);
                    view().w_full().px_2().py_1()
                        .when(separator, |label| label.border_t(px(1.0)).border_color(move || theme().border).mt_1())
                        .child(text(group.title.clone()).text_xs().font_weight(FontWeight::MEDIUM)
                            .text_color(move || theme().muted_foreground)
                            .style_when(move || dir.get() == Direction::Rtl, |style| style.text_right()))
                }),
        ).into_element()
    }
}
