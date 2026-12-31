//! The bounded page actions popover shown by the Sidebar 10 example.

use nsh_core::element::palette;
use nsh_core::{Checked, PointerEvents, keyboard::KeyCapture, keymap::Keystroke, prelude::*};

use super::{Projects, highlight, row, text_line};
use crate::blocks::gallery::{border, muted, toolbar_icon};

const STAR: &str = "m12 3 2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3l-5.5 2.9 1-6.2L3 9.6l6.2-.9z";
const ELLIPSIS: &str = "M5 12h.01m7 0h.01m7 0h.01";
const ACTIONS: [&[(&str, &str)]; 4] = [
    &[
        ("Customize Page", "M3 6h6m4 0h8M3 18h10m4 0h4M9 3v6m4 6v6"),
        ("Turn into wiki", "M5 3h10l4 4v14H5zm9 0v5h5M8 13h8m-8 4h8"),
    ],
    &[
        (
            "Copy Link",
            "M11 13a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-2 2m1 5a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l2-2",
        ),
        ("Duplicate", "M9 9h12v12H9zM15 9V3H3v12h6"),
        ("Move to", "M15 4l5 5-5 5m5-5H8a4 4 0 0 0-4 4v6"),
        (
            "Move to Trash",
            "M4 6h16M9 6V4h6v2M6 6l1 14h10l1-14M10 10v6m4-6v6",
        ),
    ],
    &[
        ("Undo", "M9 5 4 10l5 5m-5-5h10a5 5 0 0 1 5 5v4"),
        ("View analytics", "M3 3v18h18M7 15l5-5 4 2 5-6"),
        ("Version History", "M6 3h12M5 6h14M4 9h16v12H4z"),
        ("Show delete pages", "M4 6h16M9 6V4h6v2M6 6l1 14h10l1-14"),
        (
            "Notifications",
            "M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9m-8 12a2 2 0 0 0 4 0",
        ),
    ],
    &[
        ("Import", "m7 9 5-5 5 5m-5-5v16"),
        ("Export", "m7 15 5 5 5-5m-5-10v15"),
    ],
];

#[derive(Clone, Copy)]
pub(super) struct PageActions {
    pub(super) open: Signal<bool>,
    starred: Signal<bool>,
    initial_focus: Signal<bool>,
    anchor: ElementRef,
    first: ElementRef,
}

impl PageActions {
    pub(super) fn new(open: bool) -> Self {
        Self {
            open: signal(open),
            starred: signal(false),
            initial_focus: signal(open),
            anchor: element_ref(),
            first: element_ref(),
        }
    }

    fn close(self, projects: Projects) {
        self.open.set(false);
        self.initial_focus.set(false);
        projects.sidebar.focus(self.anchor);
    }

    pub(super) fn controls(
        self,
        projects: Projects,
        compact: impl Fn() -> bool + Copy + 'static,
        sidebar_sheet: impl Fn() -> bool + Copy + 'static,
    ) -> View {
        view()
            .flex_row()
            .items_center()
            .gap_2()
            .flex_shrink_0()
            .child(when(
                move || !compact(),
                || {
                    text_line("Edit Oct 08")
                        .font_weight(FontWeight::MEDIUM)
                        .text_color(muted())
                },
            ))
            .child(
                row()
                    .accessibility_label("Favorite page")
                    .style_with(|style| style.size(px(28.0)).px_0().justify_center())
                    .child(toolbar_icon(STAR).accessibility_elements_hidden(true))
                    .on_press(move || self.starred.update(|starred| *starred = !*starred))
                    .focusable(move || !sidebar_sheet())
                    .style_when(move || self.starred.get(), |style| style.bg(highlight()))
                    .accessibility_state(move || AccessibilityState {
                        pressed: Some(if self.starred.get() {
                            Checked::True
                        } else {
                            Checked::False
                        }),
                        ..Default::default()
                    }),
            )
            .child(
                row()
                    .accessibility_label("Page actions")
                    .style_with(|style| style.size(px(28.0)).px_0().justify_center())
                    .child(toolbar_icon(ELLIPSIS).accessibility_elements_hidden(true))
                    .on_press(move || {
                        if self.open.get_untracked() {
                            self.close(projects);
                        } else {
                            self.open.set(true);
                            projects.sidebar.focus(self.first);
                        }
                    })
                    .element_ref(&self.anchor)
                    .focusable(move || !sidebar_sheet())
                    .style_when(move || self.open.get(), |style| style.bg(highlight()))
                    .capture_keys(KeyCapture::keys(Keystroke::parse("escape", os())))
                    .on_key_down(move |event: &KeyEvent| {
                        if event.key.as_ref() == "Escape" && self.open.get_untracked() {
                            self.close(projects);
                        }
                    })
                    .accessibility_state(move || AccessibilityState {
                        expanded: Some(self.open.get()),
                        has_popup: true,
                        ..Default::default()
                    }),
            )
    }

    pub(super) fn panel(
        self,
        projects: Projects,
        width: impl Fn() -> f32 + Copy + 'static,
        height: impl Fn() -> f32 + Copy + 'static,
    ) -> View {
        view()
            .absolute()
            .inset_0()
            .pointer_events(PointerEvents::BoxNone)
            .child(
                view()
                    .absolute()
                    .inset_0()
                    .top(px(56.0))
                    .accessibility_elements_hidden(true)
                    .on_press(move || {
                        self.open.set(false);
                        self.initial_focus.set(false);
                    }),
            )
            .child(
                view()
                    .test_id("blocks-project-actions")
                    .absolute()
                    .top(px(46.0))
                    .right_3()
                    .w(move || px((width() - 24.0).clamp(0.0, 224.0)))
                    .h(move || px((height() - 54.0).clamp(0.0, 545.0)))
                    .role(AccessibilityRole::Dialog)
                    .label("Page actions")
                    .rounded(px(8.0))
                    .border(px(1.0))
                    .border_color(nsh_base::theme().border)
                    .bg(nsh_base::theme().popover)
                    .shadow_md()
                    .on_mouse_enter(move |_: &MouseEvent| self.initial_focus.set(false))
                    .capture_keys(KeyCapture::keys(Keystroke::parse("escape", os())))
                    .on_key_down(move |event: &KeyEvent| {
                        if event.key.as_ref() == "Escape" {
                            self.close(projects);
                        }
                    })
                    .child(
                        scroll()
                            .flex_1()
                            .w_full()
                            .min_h(px(0.0))
                            .scrollbar(false)
                            .child(view().gap_2().children(ACTIONS.into_iter().enumerate().map(
                                move |(group, items)| {
                                    view()
                                        .p_2()
                                        .gap_1()
                                        .when(group + 1 != ACTIONS.len(), |view| {
                                            view.border_b(px(1.0)).border_color(border())
                                        })
                                        .children(items.iter().map(move |&(title, path)| {
                                            let first = title == "Customize Page";
                                            let ring = AdaptiveColor::new(
                                                palette::NEUTRAL.shade(400),
                                                palette::NEUTRAL.shade(600),
                                            );
                                            row()
                                                .accessibility_label(title)
                                                .child(toolbar_icon(path))
                                                .child(text_line(title))
                                                .on_press(move || self.close(projects))
                                                .on_focus(move || self.initial_focus.set(false))
                                                .focus_visible(move |style| {
                                                    style.ring(px(2.0)).ring_color(ring)
                                                })
                                                .style_when(
                                                    move || first && self.initial_focus.get(),
                                                    move |style| {
                                                        style.ring(px(2.0)).ring_color(ring)
                                                    },
                                                )
                                                .when(first, |view| view.element_ref(&self.first))
                                        }))
                                },
                            ))),
                    ),
            )
    }
}
