use std::rc::Rc;

use nsh_base::theme;
use nsh_core::{element::StyleRefinement, platform::Os, prelude::*};

pub(super) fn preview_width() -> Points {
    let insets = safe_area();
    px((window().width.0 - insets.left.0 - insets.right.0 - 48.0).clamp(1.0, 300.0))
}

fn card_style(style: StyleRefinement) -> StyleRefinement {
    let style = style
        .rounded(px(16.0))
        .overflow_hidden()
        .border(px(1.0))
        .border_color(|| theme().border)
        .bg(|| theme().popover)
        .text_color(|| theme().popover_foreground);
    if os() == Os::Android {
        style.shadow_xs()
    } else {
        style.shadow_lg()
    }
}

fn surface_style(style: StyleRefinement) -> StyleRefinement {
    style
        .w(preview_width)
        .max_h(|| px(window().height.0 * 0.4))
        .flex_shrink(0.)
}

fn actions_style(style: StyleRefinement) -> StyleRefinement {
    style.min_h(px(0.)).flex_shrink(1.)
}

fn preview_group_style(style: StyleRefinement) -> StyleRefinement {
    style.absolute().w(preview_width).max_h(room).gap_2()
}

fn backdrop_style(style: StyleRefinement) -> StyleRefinement {
    style
        .absolute()
        .inset_0()
        .bg(super::preview_scrim(if is_desktop() { 0.18 } else { 0.38 }))
}

type PreviewPress = Box<dyn Fn()>;

const OPEN_MS: u64 = 280;
const CLOSE_MS: u64 = 220;

/// Content and actions for the preview slot. The card animates in place.
#[derive(Default)]
pub struct ContextMenuPreviewProps {
    pub children: Vec<Box<dyn Fn() -> AnyElement>>,
    pub accessibility_label: Option<SharedString>,
    pub test_id: Option<&'static str>,
    pub on_press: Option<Box<dyn Fn()>>,
}

/// A lifted view presented alongside the actions. This slot is not a menu item.
#[derive(Default)]
pub struct ContextMenuPreview {
    props: ContextMenuPreviewProps,
}

impl ContextMenuPreview {
    pub fn new() -> Self {
        Self::from_props(ContextMenuPreviewProps::default())
    }

    pub fn from_props(props: ContextMenuPreviewProps) -> Self {
        Self { props }
    }

    /// Build non-interactive preview content. The same card handles both directions.
    pub fn child<E: IntoElement>(mut self, child: impl Fn() -> E + 'static) -> Self {
        self.props
            .children
            .push(Box::new(move || child().into_element()));
        self
    }

    pub fn test_id(mut self, id: &'static str) -> Self {
        self.props.test_id = Some(id);
        self
    }

    /// An accessible name for the drawn preview action.
    pub fn accessibility_label(mut self, label: impl Into<SharedString>) -> Self {
        self.props.accessibility_label = Some(label.into());
        self
    }

    /// Commit the preview, e.g. open the document it represents.
    pub fn on_press(mut self, press: impl Fn() + 'static) -> Self {
        self.props.on_press = Some(Box::new(press));
        self
    }

    pub(super) fn into_parts(mut self) -> (Rc<Self>, Option<PreviewPress>) {
        let press = self.props.on_press.take();
        (Rc::new(self), press)
    }

    fn card(&self) -> View {
        view()
            .style_with(card_style)
            .children(self.props.children.iter().map(|build| build()))
    }

    pub(super) fn surface(&self) -> View {
        self.label_surface(self.card())
    }

    fn label_surface(&self, card: View) -> View {
        let mut surface = card.style_with(surface_style);
        if let Some(label) = &self.props.accessibility_label {
            surface = surface.label(label.clone());
        }
        if let Some(id) = self.props.test_id {
            surface = surface.test_id(id);
        }
        surface
    }
}

fn measured_bounds(m: nsh_core::Measurement) -> Option<Bounds<Points>> {
    let size = m.frame.size;
    (size.width.0 > 0.0 && size.height.0 > 0.0).then_some(Bounds {
        origin: m.page,
        size,
    })
}

// Project the same slots during both directions. The gate releases the entire
// overlay only after the close completes, including when a close is reversed.
#[derive(Debug, Clone, PartialEq, Props)]
struct PreviewGateProps {
    mounted: Prop<bool>,
    children: Prop<Children>,
}

#[component]
fn PreviewGate(props: PreviewGateProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    when(move || props.mounted.get(), move || props.children)
}

fn room() -> Points {
    px((window().height.0 - safe_area().top.0 - safe_area().bottom.0 - 48.).max(1.))
}

fn position(center: Point<Points>, height: Points) -> Point<Points> {
    let w = preview_width().0;
    let h = height.0;
    let insets = safe_area();
    let left = insets.left.0 + 24.;
    let right = (window().width.0 - insets.right.0 - w - 24.).max(left);
    let top = insets.top.0 + 24.;
    let bottom = (top + room().0 - h).max(top);
    // Balance the card and actions around the trigger, shifting the
    // stack only when needed to keep both inside the safe area.
    point(
        px((center.x.0 - w * 0.5).clamp(left, right)),
        px((center.y.0 - h * 0.5).clamp(top, bottom)),
    )
}

pub(super) fn present(
    trigger: View,
    preview: ContextMenuPreview,
    entries: Vec<super::Entry>,
) -> AnyElement {
    let android = os() == Os::Android;
    let open = signal(false);
    let mounted = signal(false);
    let at = signal(Point::<Points>::default());
    let source = element_ref();
    let target = element_ref();
    let actions_ref = element_ref();
    let menu = animated_value(0.);
    let menu_x = animated_value(0.);
    let menu_y = animated_value(0.);
    let expanded = signal(false);
    let height = signal(px(0.));
    let anchor = signal(None);
    let origin = move || position(anchor.get().unwrap_or_else(|| at.get()), height.get());

    let focus = signal(None::<usize>);
    let mut refs = Vec::new();
    let rows: Vec<_> = entries
        .into_iter()
        .map(|entry| match entry {
            super::Entry::Action(item) => item.preview_row(open, focus, &mut refs),
            super::Entry::Custom(row) => *row,
        })
        .enumerate()
        .map(|(index, row)| {
            // The surface unfolds from the trigger. Its rows follow in order.
            let start = 0.12 + 0.08 * index.min(4) as f32;
            let progress = menu.interpolate(&[0., start, start + 0.5, 1.], &[0., 0., 1., 1.]);
            view()
                .flex_shrink(0.)
                .bind_opacity(&progress)
                .bind_translate_y(&progress.mul(12.).sub(12.))
                .child(row)
        })
        .collect();
    let rows_by_index = Rc::new(refs);
    let refs = rows_by_index.clone();
    effect(move || {
        if !open.get() || refs.is_empty() {
            return;
        }
        for key in ["up", "down", "home", "end"] {
            let refs = refs.clone();
            on_key(key, move |_| {
                let len = refs.len();
                let current = focus.get_untracked();
                let i = match key {
                    "home" => 0,
                    "end" => len - 1,
                    "up" => (current.unwrap_or(0) + len - 1) % len,
                    _ => current.map_or(0, |i| (i + 1) % len),
                };
                focus.set(Some(i));
                refs[i].focus();
            });
        }
    });

    let (preview, press) = preview.into_parts();
    let axes = [
        animated_value(0.),
        animated_value(0.),
        animated_value(1.),
        animated_value(1.),
    ];
    let opacity = animated_value(0.);
    let shell = animated_value(0.);
    // Project a non-interactive copy into the same clipped card as the detail.
    // Counter-scale its content around the top left, so glyphs keep their size
    // while the card's bounds spring from the measured trigger to the preview.
    let source_size = signal((px(0.), px(0.)));
    let half_w = animated_value(0.);
    let half_h = animated_value(0.);
    let one = animated_value(1.);
    let sx = one.div(&axes[2]);
    let sy = one.div(&axes[3]);
    let face = view()
        .test_id("context-menu-preview-face")
        .absolute()
        .top(px(0.))
        .left(px(0.))
        .w(move || source_size.get().0)
        .h(move || source_size.get().1)
        .pointer_events(PointerEvents::None)
        .accessibility_elements_hidden(true)
        .bind_translate_x(&sx.sub(1.).mul(&half_w))
        .bind_translate_y(&sy.sub(1.).mul(&half_h))
        .bind_transform(nsh_core::TransformKind::ScaleX, &sx)
        .bind_transform(nsh_core::TransformKind::ScaleY, &sy)
        .bind_opacity(&opacity.interpolate(&[0., 0.025, 0.4, 1.], &[1., 1., 0., 0.]))
        .child(
            trigger
                .clone()
                .test_id("context-menu-preview-source")
                .focusable(false)
                .pointer_events(PointerEvents::None)
                .w_full()
                .h_full()
                .border_x(px(0.))
                .border_y(px(0.))
                .border_color(|| theme().border.opacity(0.))
                .shadow_none()
                .bg(|| theme().popover.opacity(0.)),
        );
    let detail = view()
        .test_id("context-menu-preview-detail")
        .bind_opacity(&opacity)
        .children(preview.props.children.iter().map(|build| build()));
    // Keep style transitions on the inner decoration. A transition on the
    // moving element would interpolate its animated transform a second time.
    let decoration = view()
        .style_with(card_style)
        .child(detail)
        .child(face)
        .style_with(move |s| {
            let s = s
                .transition_all()
                .duration(if reduce_motion() { 0. } else { 180. });
            if expanded.get() {
                if android {
                    s.shadow_xs()
                } else {
                    s.shadow_lg()
                }
            } else {
                s.rounded(px(8.)).shadow_none()
            }
        });
    let mut surface = preview.label_surface(view().child(decoration));
    let committing = stored(false);
    let press = stored(press);
    if press.with(|f| f.is_some()) {
        surface = surface
            .role(AccessibilityRole::Button)
            .focusable(true)
            .on_press(move || {
                if open.get_untracked() {
                    committing.replace(true);
                    open.set(false);
                }
            });
    }
    // A press belongs to the user, not to the cancellable animation task.
    // Consume it exactly once, even if a new opening interrupts the fade.
    let finish_commit = move || {
        if committing.replace(false) {
            press.with(|f| {
                if let Some(f) = f {
                    f();
                }
            });
        }
    };
    let dim = animated_value(0.);
    let task = stored(None::<Spawned<()>>);
    effect(move || {
        let opening = open.get();
        if let Some(previous) = task.replace(None) {
            previous.cancel();
        }
        let fresh = !mounted.get_untracked();
        if fresh && !opening {
            return;
        }
        let reduced = reduce_motion();
        if opening {
            finish_commit();
            mounted.set(true);
        } else {
            source.focus();
        }
        let commit = !opening && committing.with(|pending| *pending);
        let duration = if opening { OPEN_MS } else { CLOSE_MS };
        if !opening || reduced {
            expanded.set(opening);
        }
        let end = if opening { 1. } else { 0. };
        if reduced {
            dim.set(end);
            menu.set(0.);
            menu_x.set(0.);
            menu_y.set(0.);
            opacity.set(end);
            shell.set(0.);
            for (axis, v) in axes.into_iter().zip([0., 0., 1., 1.]) {
                axis.set(v);
            }
            if !opening {
                mounted.set(false);
                finish_commit();
                return;
            }
        } else if !fresh {
            // Reverse a closing backdrop immediately, before measuring again.
            drop(dim.timing(end, 160., Easing::EaseInOut));
            if !opening {
                drop(menu.timing(0., 200., Easing::EaseInOut));
            }
        }
        let rows_by_index = rows_by_index.clone();
        task.replace(Some(spawn(async move {
            // A preview press continues towards the detail view. Defer the
            // callback so a route change cannot tear down the outgoing card.
            if commit {
                if let Some(card) = target.measure().await.and_then(measured_bounds) {
                    let pos = origin();
                    let (w, h) = (card.size.width.0, card.size.height.0);
                    let scale = (window().width.0 / w).min(1.25);
                    let center = [
                        (window().width.0 - w) * 0.5 - pos.x.0,
                        (window().height.0 - h) * 0.5 - pos.y.0,
                        scale,
                        scale,
                    ];
                    for (axis, to) in axes.into_iter().zip(center) {
                        drop(axis.timing(to, 210., Easing::EaseOut));
                    }
                }
                opacity.set(1.);
                shell
                    .timing_with(
                        0.,
                        nsh_core::element::Timing {
                            duration_ms: 115.,
                            delay_ms: 95.,
                            easing: Easing::EaseInOut,
                            ..Default::default()
                        },
                    )
                    .await;
                mounted.set(false);
                finish_commit();
                return;
            }
            // ElementRef queues the host read immediately. Request both bounds
            // together and wait for a frame only if layout is not ready yet.
            let mut geometry = None;
            for attempt in 0..4 {
                if attempt > 0 {
                    next_frame().await;
                }
                let trigger = source.measure();
                let card = target.measure();
                geometry = card
                    .await
                    .and_then(measured_bounds)
                    .zip(trigger.await.and_then(measured_bounds));
                if geometry.is_some() {
                    break;
                }
            }
            if opening {
                anchor.set(geometry.map(|(_, from)| {
                    point(
                        from.origin.x + from.size.width * 0.5,
                        from.origin.y + from.size.height * 0.5,
                    )
                }));
                // Pointer opens start on the menu itself, without a highlighted action.
                focus
                    .get_untracked()
                    .and_then(|i| rows_by_index.get(i).copied())
                    .unwrap_or(actions_ref)
                    .focus();
                if reduced {
                    menu.set(1.);
                    shell.set(1.);
                    return;
                }
            }
            expanded.set(opening);
            let spring = nsh_core::element::Spring {
                stiffness: 460.,
                damping: 36.,
                ..Default::default()
            };
            let normal = [0., 0., 1., 1.];
            let collapsed = if let Some((card, from)) = geometry {
                let pos = origin();
                let (w, h) = (card.size.width.0, card.size.height.0);
                let (tw, th) = (from.size.width.0, from.size.height.0);
                source_size.set((px(tw), px(th)));
                half_w.set(tw * 0.5);
                half_h.set(th * 0.5);
                // Separate centers keep the menu attached even when the group
                // is clamped to a screen edge or the trigger changes on close.
                let offset_x = from.origin.x.0 - pos.x.0 + (tw - w) * 0.5;
                let offset_y = from.origin.y.0 + th * 0.5
                    - pos.y.0
                    - (height.get_untracked().0 + h + 8.) * 0.5;
                for (axis, offset) in [(menu_x, offset_x), (menu_y, offset_y)] {
                    if fresh {
                        axis.set(offset);
                    }
                    if opening {
                        drop(axis.spring(0., spring));
                    } else {
                        drop(axis.timing(offset, duration as f32, Easing::EaseInOut));
                    }
                }
                [
                    offset_x,
                    from.origin.y.0 - pos.y.0 + (th - h) * 0.5,
                    tw / w,
                    th / h,
                ]
            } else {
                normal
            };
            for (index, axis) in axes.into_iter().enumerate() {
                if fresh {
                    axis.set(collapsed[index]);
                }
                let to = if opening {
                    normal[index]
                } else {
                    collapsed[index]
                };
                if opening {
                    drop(axis.spring(to, spring));
                } else {
                    drop(axis.timing(to, duration as f32, Easing::EaseInOut));
                }
            }
            if opening {
                shell.set(1.);
                if fresh {
                    // The first fade starts in the same frame as the measured spring.
                    drop(dim.timing(end, 160., Easing::EaseInOut));
                }
                drop(menu.timing(1., 300., Easing::EaseOut));
            }
            opacity
                .timing(end, duration as f32, Easing::EaseInOut)
                .await;
            if !opening {
                shell.set(0.);
                mounted.set(false);
            }
        })));
    });

    let card = surface
        .z_index(1)
        .element_ref(&target)
        .bind_translate_x(&axes[0])
        .bind_translate_y(&axes[1])
        .bind_transform(nsh_core::TransformKind::ScaleX, &axes[2])
        .bind_transform(nsh_core::TransformKind::ScaleY, &axes[3])
        .bind_opacity(&shell);
    let actions = view()
        .test_id("context-menu-actions")
        .role(AccessibilityRole::Menu)
        .focusable(true)
        .app_class(if android {
            popup_class!("shadow-xs")
        } else {
            popup_class!("shadow-lg")
        })
        .style_with(actions_style)
        .element_ref(&actions_ref)
        .bind_translate_x(&menu_x)
        .bind_translate_y(&menu_y)
        .bind_opacity(&menu.interpolate(&[0., 0.12, 0.78, 1.], &[0., 0., 1., 1.]))
        .bind_scale(&menu.interpolate(&[0., 0.88, 1.], &[0.2, 1.018, 1.]))
        .child(
            scroll()
                .test_id("context-menu-scroll")
                .style_with(actions_style)
                .bounces(false)
                .scrollbar(false)
                .children(rows),
        );
    let group = view()
        .style_with(preview_group_style)
        .left(move || origin().x)
        .top(move || origin().y)
        .on_layout(move |rect: &Bounds<Points>| height.set(rect.size.height))
        .child(card)
        .child(actions);
    let backdrop = view()
        .test_id("context-menu-preview-backdrop")
        .style_with(backdrop_style)
        .style_with(move |s| {
            // Fade a fixed blur with the scrim instead of recomputing its radius.
            if reduce_motion() {
                s
            } else {
                s.backdrop_blur(px(6.))
            }
        })
        .bind_opacity(&dim)
        .focusable(false)
        .on_press(move || open.set(false));
    let layer = overlay()
        .test_id("context-menu-preview-layer")
        .inset_0()
        .pointer_events(move || {
            if open.get() {
                PointerEvents::Auto
            } else {
                PointerEvents::None
            }
        })
        .on_cancel(move || open.set(false))
        .child(backdrop)
        .child(group);
    // The page anchor keeps layout, focus and the original touch stream.
    let trigger = trigger.bind_opacity(&shell.interpolate(&[0., 1.], &[1., 0.]));
    view()
        .child(super::menu_trigger(
            trigger,
            source,
            open,
            at,
            Some((actions_ref, focus)),
        ))
        .child(preview_gate().mounted(move || mounted.get()).child(layer))
        .into_element()
}
