//! Composable context menus built on Native Shell's menu, focus and dismissal behavior.

use std::time::Duration;

use nsh_base::{MenuEvent, context_menu as base_context_menu, menu, theme};
use nsh_core::{TouchEvent, TouchPhase, platform::Os, prelude::*};

pub use crate::menu_parts::{
    MenuItem as ContextMenuItem, menu_label as context_menu_label,
    separator as context_menu_separator, sub_menu as context_menu_submenu,
};

macro_rules! popup_class {
    ($shadow:literal) => {
        concat!(
            "min-w-36 p-1 rounded-2xl bg-popover text-popover-foreground border border-border ",
            $shadow
        )
    };
}

const POPUP: &str = concat!(
    popup_class!("shadow-lg"),
    " transition-opacity duration-100"
);

mod context_menu_preview;
#[path = "context_menu_tsx.rs"]
pub mod tsx;
pub use context_menu_preview::{ContextMenuPreview, ContextMenuPreviewProps};

// Use the dark side of the active palette in either color scheme.
fn preview_scrim(opacity: f32) -> impl Fn() -> AdaptiveColor {
    move || {
        let palette = theme();
        let color = if dark() {
            palette.background
        } else {
            palette.foreground
        };
        color.opacity(opacity)
    }
}

enum Entry {
    Action(ContextMenuItem),
    Custom(Box<AnyElement>),
}

impl Entry {
    // Preserve typed menu items until the preview can attach its own
    // dismissal and keyboard handling, even if preview() comes last.
    fn child<T: IntoElement + 'static>(child: T) -> Self {
        let mut child = Some(child);
        if let Some(item) = (&mut child as &mut dyn std::any::Any)
            .downcast_mut::<Option<ContextMenuItem>>()
            .and_then(Option::take)
        {
            return Self::Action(item);
        }
        Self::Custom(Box::new(child.expect("unconverted child").into_element()))
    }
}

impl IntoElement for Entry {
    fn into_element(self) -> AnyElement {
        match self {
            Self::Action(item) => item.into_element(),
            Self::Custom(row) => *row,
        }
    }
}

/// Start a menu with a trigger view, then add an optional sibling preview and actions.
pub fn context_menu() -> ContextMenuRoot {
    ContextMenuRoot
}

pub struct ContextMenuRoot;

impl ContextMenuRoot {
    pub fn trigger(self, trigger: View) -> ContextMenu {
        ContextMenu::new(trigger)
    }
}

pub struct ContextMenu {
    trigger: View,
    preview: Option<ContextMenuPreview>,
    placement: Option<Placement>,
    children: Vec<Entry>,
}

impl ContextMenu {
    pub fn new(trigger: View) -> Self {
        Self {
            trigger,
            preview: None,
            placement: None,
            children: Vec::new(),
        }
    }

    pub fn preview(mut self, preview: ContextMenuPreview) -> Self {
        self.preview = Some(preview);
        self
    }

    /// Simple actions allow iOS to present its system preview. Rich or custom
    /// rows use the same drawn menu as other platforms.
    pub fn item(mut self, item: ContextMenuItem) -> Self {
        self.children.push(Entry::Action(item));
        self
    }

    /// Sets the preferred pointer side for menus without a preview.
    /// With a preview, this selects the in-app overlay on iOS. The preview
    /// always expands from the trigger regardless of the requested side.
    pub fn placement(mut self, placement: Placement) -> Self {
        self.placement = Some(placement);
        self
    }

    pub fn child(mut self, child: impl IntoElement + 'static) -> Self {
        self.children.push(Entry::child(child));
        self
    }

    pub fn children(
        mut self,
        children: impl IntoIterator<Item = impl IntoElement + 'static>,
    ) -> Self {
        self.children.extend(children.into_iter().map(Entry::child));
        self
    }
}

impl IntoElement for ContextMenu {
    fn into_element(self) -> AnyElement {
        let trigger = self
            .trigger
            .focusable(true)
            .focus(|s| s.border_color(theme().ring));
        let mut preview = self.preview;
        if self.placement.is_none()
            && os() == Os::Ios
            && !self.children.is_empty()
            && self
                .children
                .iter()
                .all(|row| matches!(row, Entry::Action(item) if item.supports_system_action()))
            && let Some(preview) = preview.take()
        {
            let (preview, press) = preview.into_parts();
            let (items, actions): (Vec<_>, Vec<_>) = self
                .children
                .into_iter()
                .enumerate()
                .map(|(i, row)| {
                    let Entry::Action(item) = row else {
                        unreachable!()
                    };
                    item.system_action(i)
                })
                .unzip();
            return base_context_menu()
                .trigger(trigger)
                .items(items)
                .preview(preview.surface())
                .on_preview_press(move || {
                    if let Some(press) = &press {
                        press();
                    }
                })
                .on_select(move |id: &SharedString| {
                    if let Some(action) = id.parse::<usize>().ok().and_then(|i| actions.get(i)) {
                        action();
                    }
                })
                .into_element();
        }
        if let Some(preview) = preview {
            return context_menu_preview::present(trigger, preview, self.children);
        }
        let children = self
            .children
            .into_iter()
            .map(IntoElement::into_element)
            .collect::<Vec<_>>();
        if self.placement.is_none() {
            return base_context_menu()
                .offset(px(4.0))
                .margin(px(8.0))
                .popup_class(POPUP)
                .popup_starting_class("opacity-0")
                .popup_ending_class("opacity-0")
                .trigger(trigger)
                .children(children)
                .into_element();
        }
        positioned_menu(trigger, self.placement.unwrap_or_default(), children).into_element()
    }
}

fn menu_trigger(
    trigger: View,
    trigger_ref: ElementRef,
    open: Signal<bool>,
    at: Signal<Point<Points>>,
    preview: Option<(ElementRef, Signal<Option<usize>>)>,
) -> View {
    let actions = preview.map(|(rows, _)| rows);
    let page = actions.is_some();
    let hold = stored(None::<(Spawned<()>, Point<Points>)>);

    let tracking = stored(None::<(u32, Point<Points>, bool)>);
    let held = signal(false);
    let lift = animated_value(0.);
    let trigger = if page {
        trigger
            // Let a scroll win until the hold succeeds. From then on retain
            // the original pointer through the slide and release.
            .claim_touches(TouchClaim::on_move().ask(move |request: &ClaimRequest| {
                if open.get_untracked() && held.get_untracked() {
                    request.claim();
                }
            }))
            .keep_touches(true)
            .bind_scale(&lift.interpolate(&[0., 0.6, 1.], &[1., 0.97, 1.035]))
            .style_with(move |style| {
                let style =
                    style
                        .transition_shadow()
                        .duration(if reduce_motion() { 0. } else { 140. });
                if held.get() { style.shadow_md() } else { style }
            })
    } else {
        trigger
    };
    let show = move |position, keyboard: bool| {
        if let Some((_, focus)) = preview {
            focus.set(keyboard.then_some(0));
        }
        at.set(position);
        open.set(true);
    };
    trigger
        .relative()
        .role(AccessibilityRole::Button)
        .accessibility_state(move || AccessibilityState {
            expanded: Some(open.get()),
            has_popup: true,
            ..Default::default()
        })
        .element_ref(&trigger_ref)
        .on_context_menu(move |e: &ContextMenuEvent| {
            show(
                if page { e.page_position } else { e.position },
                e.pointer_type.is_none(),
            )
        })
        .on_touch(move |e: &TouchEvent| {
            if let [finger] = e.points.as_slice() {
                if let Some(rows) = actions
                    && let Some((id, start, moved)) = tracking.with(|v| *v)
                    && id == finger.id
                    && open.get_untracked()
                {
                    let point = finger.page;
                    if e.phase == TouchPhase::Move {
                        if moved || (point.x.0 - start.x.0).hypot(point.y.0 - start.y.0) > 10. {
                            tracking.replace(Some((id, start, true)));
                            let mut mouse = nsh_core::MouseEvent::default();
                            mouse.page_position = point;
                            drop(rows.hover_at(Some(mouse)));
                        }
                        return;
                    }
                    if e.phase == TouchPhase::End && moved {
                        let press = nsh_core::PressEvent {
                            page_position: point,
                            clicks: 1,
                            ..Default::default()
                        };
                        drop(rows.press_at(press));
                    }
                }
                if e.phase == TouchPhase::Start
                    && (finger.pointer_type != PointerType::Mouse
                        || (page && cfg!(target_arch = "wasm32")))
                    && (!page || !open.get_untracked())
                {
                    let point = if page { finger.page } else { finger.location };
                    if page {
                        held.set(true);
                        tracking.replace(Some((finger.id, point, false)));
                        if !reduce_motion() {
                            lift.set(0.);
                            drop(lift.timing(1., 400., Easing::EaseInOut));
                        }
                    }
                    let task = set_timeout(Duration::from_millis(400), move || {
                        hold.replace(None);
                        trigger_ref.cancel_press();
                        show(point, false);
                    });
                    if let Some((previous, _)) = hold.replace(Some((task, point))) {
                        previous.cancel();
                    }
                    return;
                }
                if e.phase == TouchPhase::Move
                    && hold.with(|pending| {
                        pending.as_ref().is_some_and(|(_, start)| {
                            let current = if page { finger.page } else { finger.location };
                            (start.x.0 - current.x.0).hypot(start.y.0 - current.y.0) <= 10.0
                        })
                    })
                {
                    return;
                }
            }
            if tracking.replace(None).is_some() {
                held.set(false);
                if let Some(rows) = actions {
                    drop(rows.hover_at(None));
                }
                drop(lift.timing(0., 110., Easing::EaseInOut));
            }
            if let Some((task, _)) = hold.replace(None) {
                task.cancel();
            }
        })
}

fn positioned_menu(trigger: View, placement: Placement, children: Vec<AnyElement>) -> View {
    let trigger_ref = element_ref();
    let open = signal(false);
    let at = signal(Point::<Points>::default());
    menu_trigger(trigger, trigger_ref, open, at, None).child(
        view()
            .absolute()
            .left(move || at.get().x)
            .top(move || at.get().y)
            .size(px(1.0))
            .pointer_events(PointerEvents::None)
            .child(
                menu()
                    .open(move || open.get())
                    .placement(placement)
                    .offset(px(4.0))
                    .margin(px(8.0))
                    .popup_class(POPUP)
                    .popup_starting_class("opacity-0")
                    .popup_ending_class("opacity-0")
                    .on_open_change(move |event: &MenuEvent| {
                        if let MenuEvent::OpenChange(false, _) = event {
                            open.set(false);
                        }
                    })
                    .on_close(move || trigger_ref.focus())
                    .trigger(view().size(px(1.0)).focusable(false))
                    .children(children),
            ),
    )
}
