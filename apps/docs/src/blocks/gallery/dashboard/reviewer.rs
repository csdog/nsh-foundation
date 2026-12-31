//! The Dashboard's item-aligned Reviewer list on the Web.

use nsh_core::element::palette;
use std::sync::Arc;

use nsh_core::{AccessibilityValue, element::StyleRefinement, keymap::Keystroke, prelude::*};

use super::{GEIST, document_reviewer_border, foreground, icon, paper};

pub(super) const REVIEWERS: [&str; 2] = ["Eddie Lake", "Jamik Tashpulatov"];
const ITEM_HEIGHT: f32 = 32.0;
const CHECK: &str = "m4 8 2.5 2.5 5-5";

pub(super) fn picker(
    trigger: View,
    value: Signal<Option<SharedString>>,
    save: impl Fn(Option<SharedString>) + Copy + 'static,
) -> View {
    let anchor = element_ref();
    let list = element_ref();
    let options: [ElementRef; REVIEWERS.len()] = std::array::from_fn(|_| element_ref());
    let active = signal(None::<usize>);
    let selected = computed(move || {
        value.with(|value| {
            let value = value.as_deref()?;
            REVIEWERS.iter().position(|&name| name == value)
        })
    });
    let desktop = is_desktop();
    let close = move || {
        active.set(None);
        anchor.focus();
    };
    let choose = move |index: usize| {
        let choice = Some(SharedString::from(REVIEWERS[index]));
        value.set(choice.clone());
        save(choice);
        close();
    };
    let keys = |names: &[&str]| {
        KeyCapture::keys(
            names
                .iter()
                .filter_map(|key| Keystroke::parse(key, os()).ok()),
        )
    };
    let open_keys = keys(&["up", "down", "home", "end", "escape"]);
    let closed_keys = keys(&["up", "down"]);
    view()
        .child(
            trigger
                .role(AccessibilityRole::Combobox)
                .label("Reviewer")
                .focusable(true)
                .style_with(|style| style.shadow_xs())
                .hover(|style| {
                    style.bg(AdaptiveColor::new(
                        transparent_black(),
                        palette::WHITE.opacity(19.0 / 255.0),
                    ))
                })
                .focus_visible(move |style| {
                    let ring = nsh_base::theme().ring;
                    style
                        .border_color(move || {
                            if active.with(Option::is_some) {
                                document_reviewer_border()
                            } else {
                                ring
                            }
                        })
                        .outline(px(3.0))
                        .outline_color(move || {
                            if active.with(Option::is_some) {
                                AdaptiveColor::TRANSPARENT
                            } else {
                                ring.opacity(0.5)
                            }
                        })
                })
                .element_ref(&anchor)
                .accessibility_controls(move || active.get().map(|_| list))
                .accessibility_active_descendant(move || active.get().map(|index| options[index]))
                .accessibility_value(move || {
                    Some(AccessibilityValue {
                        text: Some(value.with(|value| {
                            Arc::from(value.as_deref().unwrap_or("Assign reviewer"))
                        })),
                        ..Default::default()
                    })
                })
                .accessibility_state(move || AccessibilityState {
                    expanded: Some(active.with(Option::is_some)),
                    has_popup: true,
                    ..Default::default()
                })
                .capture_keys(move || {
                    if active.with(Option::is_some) {
                        open_keys.clone()
                    } else {
                        closed_keys.clone()
                    }
                })
                .on_press(move |event: &PressEvent| {
                    if let Some(index) = active.get_untracked() {
                        if event.clicks == 0 {
                            choose(index);
                        } else {
                            close();
                        }
                    } else {
                        active.set(Some(selected.get_untracked().unwrap_or(0)));
                        if desktop {
                            anchor.focus();
                        }
                    }
                })
                .on_key_down(move |event: &KeyEvent| {
                    if event.key.as_ref() == "Tab" && !event.default_prevented {
                        active.set(None);
                        return;
                    }
                    if !event.default_prevented {
                        return;
                    }
                    let last = REVIEWERS.len() - 1;
                    let current = active.get_untracked();
                    let next = match event.key.as_ref() {
                        "ArrowDown" => current.map_or_else(
                            || selected.get_untracked().unwrap_or(0),
                            |index| (index + 1).min(last),
                        ),
                        "ArrowUp" => current.map_or_else(
                            || selected.get_untracked().unwrap_or(last),
                            |index| index.saturating_sub(1),
                        ),
                        "Home" if current.is_some() => 0,
                        "End" if current.is_some() => last,
                        "Escape" => return close(),
                        _ => return,
                    };
                    active.set(Some(next));
                }),
        )
        .child(when(
            move || active.with(Option::is_some),
            move || {
                let cover = selected.get_untracked().unwrap_or(0);
                let laid_out = signal(false);
                let entrance = animated_value(0.0);
                overlay()
                    .test_id("blocks-dashboard-reviewer-popup")
                    .role(AccessibilityRole::Listbox)
                    .label("Reviewer options")
                    .element_ref(&list)
                    .anchor_content(&anchor)
                    .cover(&options[cover], move || laid_out.get())
                    .align(Align::Start)
                    .margin(px(8.0))
                    .style_with(popup_style)
                    .bind_opacity(&entrance)
                    .bind_scale(&entrance.interpolate(&[0.0, 1.0], &[0.95, 1.0]))
                    .on_press_outside(move |_: &Point<Points>| active.set(None))
                    .on_cancel(close)
                    .children(REVIEWERS.iter().copied().enumerate().map(|(index, name)| {
                        view()
                            .role(AccessibilityRole::Option)
                            .label(name)
                            .element_ref(&options[index])
                            .focusable(false)
                            .accessibility_state(move || AccessibilityState {
                                selected: selected.get() == Some(index),
                                ..Default::default()
                            })
                            .style_with(option_style)
                            .style_when(
                                move || active.get() == Some(index),
                                |style| style.bg(nsh_base::theme().accent),
                            )
                            .when(index == cover, |option| {
                                option.on_layout(move |_: &Bounds<Points>| {
                                    if laid_out.get_untracked() {
                                        return;
                                    }
                                    laid_out.set(true);
                                    if reduce_motion() {
                                        entrance.set(1.0);
                                    } else {
                                        let _ = entrance.timing(1.0, 150.0, Easing::EASE);
                                    }
                                })
                            })
                            .on_mouse_move(move |_: &MouseEvent| {
                                if active.get_untracked() != Some(index) {
                                    active.set(Some(index));
                                }
                            })
                            .on_press(move || choose(index))
                            .child(
                                text(name)
                                    .font_family(GEIST)
                                    .text_sm()
                                    .text_color(foreground()),
                            )
                            .child(view().flex_1())
                            .child(when(
                                move || selected.get() == Some(index),
                                || {
                                    icon(CHECK, false)
                                        .text_color(foreground())
                                        .accessibility_elements_hidden(true)
                                },
                            ))
                    }))
            },
        ))
}

fn popup_style(style: StyleRefinement) -> StyleRefinement {
    style
        .w(px(170.0))
        .p_1()
        .rounded(px(8.0))
        .border(px(1.0))
        .border_color(nsh_base::theme().border)
        .bg(paper())
        .shadow_md()
}

fn option_style(style: StyleRefinement) -> StyleRefinement {
    style
        .h(px(ITEM_HEIGHT))
        .px_2()
        .flex_row()
        .items_center()
        .rounded(px(6.0))
}
