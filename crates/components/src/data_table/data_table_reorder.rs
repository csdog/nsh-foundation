//! Row reordering within the table's current page.

use std::cell::Cell;

use nsh_base::theme;
use nsh_core::{Checked, SvgPaint, TouchEvent, TouchPhase, keymap::Keystroke, prelude::*};

const SHIFT_MS: f32 = 200.0;
const SHIFT_EASING: Easing = Easing::Bezier(0.25, 0.1, 0.25, 1.0);

#[derive(Clone, Copy, PartialEq, Eq)]
struct Move {
    id: usize,
    destination: usize,
    pointer: bool,
}

#[derive(Clone, Copy)]
pub(super) struct RowReorder {
    order: Signal<Vec<usize>>,
    visible: Memo<Vec<usize>>,
    unsorted: Memo<bool>,
    height: f32,
    active: Signal<Option<Move>>,
    revision: Signal<usize>,
}

impl RowReorder {
    pub(super) fn new(
        order: Signal<Vec<usize>>,
        visible: Memo<Vec<usize>>,
        unsorted: Memo<bool>,
        height: f32,
    ) -> Self {
        let active = signal(None::<Move>);
        effect(move || {
            if let Some(drag) = active.get()
                && (!unsorted.get() || !visible.with(|rows| rows.contains(&drag.id)))
            {
                active.set(None);
            }
        });
        Self {
            order,
            visible,
            unsorted,
            height,
            active,
            revision: signal(0),
        }
    }

    pub(super) fn row(self, id: usize) -> RowHandle {
        let handle = RowHandle {
            reorder: self,
            id,
            offset: animated_value(0.0),
            returning: signal(false),
        };
        handle.animate_slot();
        handle
    }

    fn index(self, id: usize) -> Option<usize> {
        self.visible
            .with(|rows| rows.iter().position(|&row| row == id))
    }

    fn destination(self, id: usize, displacement: f32) -> Option<usize> {
        let index = self.index(id)?;
        let last = self.visible.with(Vec::len).saturating_sub(1) as f32;
        let rows = (displacement / self.height).round();
        Some((index as f32 + rows).clamp(0.0, last) as usize)
    }

    fn finish(self, id: usize, destination: Option<usize>) {
        batch(|| {
            self.active.set(None);
            if let Some(destination) = destination {
                self.commit(id, destination);
            }
        });
    }

    fn commit(self, id: usize, destination: usize) {
        if !self.unsorted.get_untracked() {
            return;
        }
        let Some(target) = self.visible.with(|rows| rows.get(destination).copied()) else {
            return;
        };
        if target == id {
            return;
        }
        self.order.update(|order| {
            let from = order.iter().position(|&row| row == id);
            let to = order.iter().position(|&row| row == target);
            if let (Some(from), Some(to)) = (from, to) {
                let row = order.remove(from);
                order.insert(to, row);
            }
        });
        self.revision
            .update(|revision| *revision = revision.wrapping_add(1));
    }
}

#[derive(Clone, Copy)]
struct Slot {
    index: usize,
    revision: usize,
    translation: f32,
    follows_pointer: bool,
}

pub(super) struct RowHandle {
    reorder: RowReorder,
    id: usize,
    offset: AnimatedValue,
    returning: Signal<bool>,
}

impl RowHandle {
    fn animate_slot(&self) {
        let RowHandle {
            reorder,
            id,
            returning,
            ..
        } = *self;
        let offset = self.offset.clone();
        let previous = Cell::new(None::<Slot>);
        effect(move || {
            let Some(index) = reorder.index(id) else {
                return;
            };
            let active = reorder.active.get();
            let follows_pointer = active.is_some_and(|drag| drag.id == id && drag.pointer);
            let translation = active
                .and_then(|drag| reorder.index(drag.id).map(|from| (from, drag.destination)))
                .map_or(0.0, |(from, to)| {
                    let shift = if index == from {
                        to as f32 - from as f32
                    } else if from < index && index <= to {
                        -1.0
                    } else if to <= index && index < from {
                        1.0
                    } else {
                        0.0
                    };
                    shift * reorder.height
                });
            let revision = reorder.revision.get();
            let current = Slot {
                index,
                revision,
                translation,
                follows_pointer,
            };
            let Some(old) = previous.replace(Some(current)) else {
                return;
            };
            if follows_pointer {
                returning.set(false);
                return;
            }
            if reduce_motion() {
                returning.set(false);
                offset.set(translation);
                return;
            }
            if old.index != index {
                returning.set(false);
                if old.revision == revision {
                    offset.set(translation);
                    return;
                }
                // Keep the row at its current screen position when its layout
                // slot changes, then animate the remaining distance to rest.
                offset.set_offset((old.index as f32 - index as f32) * reorder.height);
                offset.flatten_offset();
            } else if old.translation == translation && !old.follows_pointer {
                return;
            }
            let motion = offset.timing(translation, SHIFT_MS, SHIFT_EASING);
            // A cancelled row can overlap the next row on its way back.
            // Keep its moving handle on top until it can be grabbed again.
            let is_returning = old.follows_pointer && old.index == index;
            returning.set(is_returning);
            if is_returning {
                spawn(async move {
                    if motion.await {
                        returning.set(false);
                    }
                });
            }
        });
    }

    pub(super) fn style(&self, row: View) -> View {
        let RowHandle {
            reorder,
            id,
            returning,
            ..
        } = *self;
        let active = move || reorder.active.get().is_some_and(|drag| drag.id == id);
        row.relative()
            .bind_translate_y(&self.offset)
            .style_when(move || returning.get(), |style| style.z_index(10))
            .style_when(active, |style| {
                style.z_index(20).opacity(0.8).bg(theme().background)
            })
    }

    pub(super) fn handle(&self) -> View {
        let RowHandle {
            reorder,
            id,
            returning,
            ..
        } = *self;
        let touch_layout = !is_desktop();
        let can_move = move || {
            reorder.height > 0.0 && reorder.unsorted.get() && reorder.visible.with(Vec::len) > 1
        };
        let keyboard = move || {
            reorder
                .active
                .get()
                .filter(|drag| drag.id == id && !drag.pointer)
                .map(|drag| drag.destination)
        };
        let pan_origin = signal(px(0.0));
        let keys = KeyCapture::keys(
            ["up", "down", "escape"]
                .into_iter()
                .filter_map(|key| Keystroke::parse(key, os()).ok()),
        );
        view()
            .w(px(28.0))
            .h(move || {
                // Reserve the row's bottom border when expanding the target.
                let height = if touch_layout && returning.get() {
                    (reorder.height - 1.0).max(28.0)
                } else {
                    28.0
                };
                px(height)
            })
            .rounded(px(6.0))
            .items_center()
            .justify_center()
            .cursor(Cursor::Grab)
            .active(|style| style.cursor(Cursor::Grabbing))
            .focus_visible(|style| style.ring(px(2.0)).ring_color(theme().ring))
            .role(AccessibilityRole::Button)
            .label("Drag to reorder")
            .accessibility_description(
                "Press Space to pick up or drop, arrow keys to move, and Escape to cancel.",
            )
            .focusable(true)
            .disabled(move || !can_move())
            .accessibility_state(move || AccessibilityState {
                disabled: !can_move(),
                pressed: Some(if keyboard().is_some() {
                    Checked::True
                } else {
                    Checked::False
                }),
                ..Default::default()
            })
            .capture_keys(move || {
                if keyboard().is_some() {
                    keys.clone()
                } else {
                    KeyCapture::None
                }
            })
            .on_key_down(move |event: &KeyEvent| {
                let Some(target) = keyboard() else { return };
                if reorder.index(id).is_none() {
                    return reorder.finish(id, None);
                }
                let last = reorder.visible.with(Vec::len).saturating_sub(1);
                let next = match event.key.as_ref() {
                    "ArrowUp" => target.saturating_sub(1),
                    "ArrowDown" => (target + 1).min(last),
                    "Escape" => return reorder.finish(id, None),
                    _ => return,
                };
                reorder.active.set(Some(Move {
                    id,
                    destination: next,
                    pointer: false,
                }));
            })
            .on_press(move |event: &PressEvent| {
                if event.clicks > 0 || !can_move() {
                    return;
                }
                if let Some(target) = keyboard() {
                    reorder.finish(id, Some(target));
                } else if reorder.active.get_untracked().is_none()
                    && let Some(index) = reorder.index(id)
                {
                    reorder.active.set(Some(Move {
                        id,
                        destination: index,
                        pointer: false,
                    }));
                }
            })
            .on_blur(move || {
                if keyboard().is_some() {
                    reorder.finish(id, None);
                }
            })
            .pan_activation(PanActivation::vertical(px(8.0), px(8.0)))
            .pan_enabled(move || {
                can_move()
                    && reorder
                        .active
                        .get()
                        .is_none_or(|drag| drag.id == id && drag.pointer)
            })
            .pan_values(None, Some(&self.offset))
            .on_pan_start(move |event: &PanEvent| {
                let visual_offset = event.value_y.unwrap_or(event.translation.y.0);
                if let Some(destination) = reorder.destination(id, visual_offset) {
                    pan_origin.set(event.origin.y + event.translation.y - px(visual_offset));
                    reorder.active.set(Some(Move {
                        id,
                        destination,
                        pointer: true,
                    }));
                }
            })
            .on_touch(move |event: &TouchEvent| {
                let Some(drag) = reorder
                    .active
                    .get_untracked()
                    .filter(|drag| drag.id == id && drag.pointer)
                else {
                    return;
                };
                if event.phase == TouchPhase::Move
                    && let [finger] = event.points.as_slice()
                    && finger.changed
                    && let Some(destination) =
                        reorder.destination(id, (finger.page.y - pan_origin.get_untracked()).0)
                    && destination != drag.destination
                {
                    reorder.active.set(Some(Move {
                        destination,
                        ..drag
                    }));
                }
            })
            .on_pan_end(move |event: &PanEvent| {
                if !reorder
                    .active
                    .get_untracked()
                    .is_some_and(|drag| drag.id == id && drag.pointer)
                {
                    return;
                }
                let offset = event.origin.y + event.translation.y - pan_origin.get_untracked();
                let destination = (!event.cancelled)
                    .then(|| reorder.destination(id, offset.0))
                    .flatten();
                reorder.finish(id, destination);
            })
            .child(drag_grip())
    }
}

fn drag_grip() -> CanvasView {
    const DOTS: &str = "M5 2a1 1 0 1 1-2 0 1 1 0 0 1 2 0Zm4 0a1 1 0 1 1-2 0 1 1 0 0 1 2 0ZM5 6a1 1 0 1 1-2 0 1 1 0 0 1 2 0Zm4 0a1 1 0 1 1-2 0 1 1 0 0 1 2 0Zm-4 4a1 1 0 1 1-2 0 1 1 0 0 1 2 0Zm4 0a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z";
    canvas(
        Painter::new()
            .fill_style_from_view(SvgPaint::CurrentColor)
            .fill_svg(DOTS),
    )
    .size(px(12.0))
    .text_color(|| theme().muted_foreground)
    .accessibility_elements_hidden(true)
}
