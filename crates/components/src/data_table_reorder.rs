//! Row reordering within the table's current page.

use nsh_base::theme;
use nsh_core::{Checked, SvgPaint, keymap::Keystroke, prelude::*};

#[derive(Clone, Copy, PartialEq, Eq)]
enum Move {
    Pointer,
    Keyboard(usize),
}

#[derive(Clone, Copy)]
pub(super) struct RowReorder {
    order: Signal<Vec<usize>>,
    visible: Memo<Vec<usize>>,
    unsorted: Memo<bool>,
    height: f32,
    active: Signal<Option<(usize, Move)>>,
}

impl RowReorder {
    pub(super) fn new(
        order: Signal<Vec<usize>>,
        visible: Memo<Vec<usize>>,
        unsorted: Memo<bool>,
        height: f32,
    ) -> Self {
        let active = signal(None::<(usize, Move)>);
        effect(move || {
            if let Some((id, _)) = active.get()
                && (!unsorted.get() || !visible.with(|rows| rows.contains(&id)))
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
        }
    }

    pub(super) fn row(self, id: usize) -> RowHandle {
        RowHandle {
            reorder: self,
            id,
            offset: animated_value(0.0),
        }
    }

    fn index(self, id: usize) -> Option<usize> {
        self.visible
            .with(|rows| rows.iter().position(|&row| row == id))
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
    }
}

pub(super) struct RowHandle {
    reorder: RowReorder,
    id: usize,
    offset: AnimatedValue,
}

impl RowHandle {
    pub(super) fn style(&self, row: View) -> View {
        let RowHandle { reorder, id, .. } = *self;
        row.relative().bind_translate_y(&self.offset).style_when(
            move || reorder.active.get().is_some_and(|(row, _)| row == id),
            |style| style.z_index(10).opacity(0.8).bg(theme().background),
        )
    }

    pub(super) fn handle(&self) -> View {
        let RowHandle { reorder, id, .. } = *self;
        let can_move = move || {
            reorder.height > 0.0 && reorder.unsorted.get() && reorder.visible.with(Vec::len) > 1
        };
        let keyboard = move || match reorder.active.get() {
            Some((row, Move::Keyboard(target))) if row == id => Some(target),
            _ => None,
        };
        let finish = {
            let offset = self.offset.clone();
            move || {
                reorder.active.set(None);
                offset.set(0.0);
            }
        };
        let finish_drop = finish.clone();
        let cancel_on_blur = finish.clone();
        let finish_keyboard = finish.clone();
        let move_offset = self.offset.clone();
        let keys = KeyCapture::keys(
            ["up", "down", "escape"]
                .into_iter()
                .filter_map(|key| Keystroke::parse(key, os()).ok()),
        );
        view()
            .size(px(28.0))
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
                let Some(from) = reorder.index(id) else {
                    return finish_keyboard();
                };
                let last = reorder.visible.with(Vec::len).saturating_sub(1);
                let next = match event.key.as_ref() {
                    "ArrowUp" => target.saturating_sub(1),
                    "ArrowDown" => (target + 1).min(last),
                    "Escape" => return finish_keyboard(),
                    _ => return,
                };
                reorder.active.set(Some((id, Move::Keyboard(next))));
                move_offset.set((next as f32 - from as f32) * reorder.height);
            })
            .on_press(move |event: &PressEvent| {
                if event.clicks > 0 || !can_move() {
                    return;
                }
                if let Some(target) = keyboard() {
                    reorder.commit(id, target);
                    finish();
                } else if reorder.active.get_untracked().is_none()
                    && let Some(index) = reorder.index(id)
                {
                    reorder.active.set(Some((id, Move::Keyboard(index))));
                }
            })
            .on_blur(move || {
                if keyboard().is_some() {
                    cancel_on_blur();
                }
            })
            .pan_activation(PanActivation::vertical(px(8.0), px(8.0)))
            .pan_enabled(move || {
                can_move()
                    && reorder
                        .active
                        .get()
                        .is_none_or(|active| active == (id, Move::Pointer))
            })
            .pan_values(None, Some(&self.offset))
            .on_pan_start(move |_: &PanEvent| reorder.active.set(Some((id, Move::Pointer))))
            .on_pan_end(move |event: &PanEvent| {
                if reorder.active.get_untracked() != Some((id, Move::Pointer)) {
                    return;
                }
                if !event.cancelled
                    && let Some(index) = reorder.index(id)
                {
                    let last = reorder.visible.with(Vec::len).saturating_sub(1) as f32;
                    let distance = (event.translation.y.0 / reorder.height).round();
                    let target = (index as f32 + distance).clamp(0.0, last) as usize;
                    reorder.commit(id, target);
                }
                finish_drop();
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
