//! Shared workspace navigation for Sidebar 08 and Sidebar 16.

use components::input::input;

use super::{
    CHEVRON, CHEVRON_DOWN, COMMAND, GEIST, MORE, PLATFORM, PROJECTS, SidebarPreview, TOGGLE,
    account_menu, background, border, foreground, group_label, identity, leaf, mark, muted,
    nav_button, placeholder_style, sidebar_fill, sublist, text_line, tiles,
};
use components::dropdown_menu::{
    DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
    dropdown_menu_separator,
};
use nsh_core::{PointerEvents, keyboard::KeyCapture, keymap::Keystroke, prelude::*};

const SEARCH: &str = "M11.5 7a4.5 4.5 0 1 1-9 0 4.5 4.5 0 0 1 9 0Zm-1.3 3.2 3.3 3.3";
const SUPPORT: &str = "M13.4 8a5.4 5.4 0 1 1-10.8 0 5.4 5.4 0 0 1 10.8 0ZM10 8a2 2 0 1 1-4 0 2 2 0 0 1 4 0ZM4.2 4.2l2.4 2.4m2.8 2.8 2.4 2.4m0-7.6L9.4 6.6M6.6 9.4l-2.4 2.4";
const FEEDBACK: &str = "m2 7 12-5-5 12-1.7-5.3L2 7Zm5.3 1.7L14 2";

#[derive(Clone, Copy)]
struct Workspace {
    sidebar: SidebarPreview,
    projects_visible: Signal<[bool; PROJECTS.len()]>,
}

impl Workspace {
    fn new() -> Self {
        Self {
            sidebar: SidebarPreview::new(),
            projects_visible: signal([true; PROJECTS.len()]),
        }
    }

    fn project(self, index: usize, compact: bool) -> View {
        let (title, path) = PROJECTS[index];
        let hovered = signal(false);
        let focused = signal(false);
        let open = signal(false);
        let more = nav_button()
            .accessibility_label(format!("More actions for {title}"))
            .style_with(|style| style.size(px(20.0)).px_0().justify_center())
            .child(mark(MORE))
            .surface()
            .on_focus(move || focused.set(true))
            .on_blur(move || focused.set(false))
            .opacity(move || {
                if compact || hovered.get() || focused.get() || open.get() {
                    1.0
                } else {
                    0.0_f32
                }
            });
        let actions = DropdownMenu::new(
            DropdownMenuTrigger::render(more),
            DropdownMenuContent::new()
                .width(192)
                .placement(if compact {
                    Placement::Bottom
                } else {
                    Placement::Right
                })
                .child(DropdownMenuItem::new("View Project").on_select(move || {
                    self.sidebar.select("Projects", title);
                }))
                .child(DropdownMenuItem::new("Share Project").on_select(move || {
                    self.sidebar.select(title, "Share Project");
                }))
                .child(dropdown_menu_separator())
                .child(
                    DropdownMenuItem::new("Delete Project")
                        .destructive()
                        .on_select(move || {
                            self.projects_visible
                                .update(|visible| visible[index] = false);
                        }),
                ),
        )
        .open(open);
        view()
            .relative()
            .on_mouse_enter(move |_: &MouseEvent| hovered.set(true))
            .on_mouse_leave(move |_: &MouseEvent| hovered.set(false))
            .child(
                nav_button()
                    .accessibility_label(title)
                    .style_with(|style| style.pr(px(32.0)).rounded(px(8.0)))
                    .child(mark(path))
                    .child(text_line(title))
                    .on_press(move || self.sidebar.select("Projects", title)),
            )
            .child(view().absolute().right(px(5.0)).top(px(6.0)).child(actions))
    }

    fn projects(self, compact: bool) -> View {
        view().p_2().child(group_label("Projects")).child(
            view()
                .gap_1()
                .children((0..PROJECTS.len()).map(move |index| {
                    when(
                        move || self.projects_visible.get()[index],
                        move || self.project(index, compact),
                    )
                }))
                .child(
                    nav_button()
                        .accessibility_label("More projects")
                        .child(mark(MORE))
                        .child(text_line("More"))
                        .on_press(move || self.sidebar.select("Projects", "More")),
                ),
        )
    }
}

fn platform(state: SidebarPreview) -> View {
    view().p_2().child(group_label("Platform")).child(
        view()
            .gap_1()
            .children(PLATFORM.into_iter().enumerate().map(
                move |(index, (label, path, pages))| {
                    let expanded = move || state.expanded.get()[index];
                    view()
                        .child(
                            view()
                                .relative()
                                .child(
                                    nav_button()
                                        .accessibility_label(label)
                                        .style_with(|style| style.pr(px(32.0)).rounded(px(8.0)))
                                        .child(mark(path))
                                        .child(text_line(label))
                                        .on_press(move || state.select("Platform", label)),
                                )
                                .child(
                                    nav_button()
                                        .accessibility_label(format!("Toggle {label}"))
                                        .style_with(|style| {
                                            style
                                                .absolute()
                                                .right(px(5.0))
                                                .top(px(6.0))
                                                .size(px(20.0))
                                                .px_0()
                                                .justify_center()
                                        })
                                        .child(dynamic(move || {
                                            mark(if expanded() { CHEVRON_DOWN } else { CHEVRON })
                                        }))
                                        .on_press(move || {
                                            state
                                                .expanded
                                                .update(|groups| groups[index] = !groups[index])
                                        })
                                        .accessibility_state(move || AccessibilityState {
                                            expanded: Some(expanded()),
                                            ..Default::default()
                                        }),
                                ),
                        )
                        .child(when(expanded, move || {
                            sublist()
                                .mr(px(14.0))
                                .children(pages.iter().map(move |&title| leaf(state, label, title)))
                        }))
                },
            )),
    )
}

fn secondary(state: SidebarPreview) -> View {
    view().p_2().gap_1().children(
        [("Support", SUPPORT), ("Feedback", FEEDBACK)]
            .into_iter()
            .map(move |(label, path)| {
                nav_button()
                    .accessibility_label(label)
                    .style_with(|style| style.h(px(28.0)).rounded(px(8.0)))
                    .child(mark(path))
                    .child(text_line(label).text_xs().line_height(px(16.0)))
                    .on_press(move || state.select("Workspace", label))
            }),
    )
}

fn navigation(
    workspace: Workspace,
    top_bar: bool,
    compact: bool,
    height: impl Fn() -> f32 + Copy + 'static,
) -> View {
    let state = workspace.sidebar;
    let inset = !top_bar && !compact;
    let outside_height = if compact {
        160.0
    } else if top_bar {
        184.0
    } else {
        144.0
    };
    view()
        .role(AccessibilityRole::Navigation)
        .label("Workspace sidebar")
        .test_id("blocks-sidebar-navigation")
        .w(px(if compact { 288.0 } else { 256.0 }))
        .h_full()
        .flex_shrink_0()
        .min_h(px(0.0))
        .bg(sidebar_fill())
        .when(inset, |style| style.p_2())
        .when(!inset, |style| {
            style.border_r(px(1.0)).border_color(border())
        })
        .when(compact, |panel| {
            panel.capture_keys(KeyCapture::keys(Keystroke::parse("escape", os())))
        })
        .on_key_down(move |event: &KeyEvent| {
            if compact && event.key.as_ref() == "Escape" {
                state.close_compact();
            }
        })
        .child(compact.then(|| {
            nav_button()
                .accessibility_label("Close sidebar")
                .child(text_line("Close sidebar"))
                .on_press(move || state.close_compact())
                .element_ref(&state.close)
        }))
        .child(
            view()
                .p_2()
                .when(top_bar && !compact, |header| header.pt(px(7.0)))
                .child(
                    view()
                        .h(px(48.0))
                        .px_2()
                        .gap_2()
                        .flex_row()
                        .items_center()
                        .child(
                            view()
                                .size(px(32.0))
                                .rounded(px(8.0))
                                .flex_shrink_0()
                                .items_center()
                                .justify_center()
                                .bg(AdaptiveColor::new(rgb(0x171717), rgb(0x1447e6)))
                                .text_color(rgb(0xfafafa))
                                .child(mark(COMMAND)),
                        )
                        .child(identity("Acme Inc", "Enterprise")),
                ),
        )
        .child(
            scroll()
                .flex_1()
                .w_full()
                .min_h(px(0.0))
                .scrollbar(false)
                .child(
                    view()
                        .min_h(move || px((height() - outside_height).max(0.0)))
                        .gap_2()
                        .child(platform(state))
                        .child(workspace.projects(compact))
                        .child(view().flex_1().min_h(px(0.0)))
                        .child(secondary(state)),
                ),
        )
        .child(view().p_2().child(account_menu(state, false, compact)))
}

fn breadcrumb(state: SidebarPreview) -> View {
    view()
        .flex_row()
        .gap(px(10.0))
        .items_center()
        .min_w(px(0.0))
        .child(text_line(move || state.parent.get()).text_color(muted()))
        .child(mark(CHEVRON).text_color(muted()))
        .child(text_line(move || state.current.get()).test_id("blocks-sidebar-current-page"))
}

fn search(
    narrow: impl Fn() -> bool + Copy + 'static,
    covered: impl Fn() -> bool + Copy + 'static,
) -> View {
    view()
        .relative()
        .w_full()
        .child(
            input()
                .label("Search")
                .placeholder("Type to search...")
                .disabled(covered)
                .style_with(move |style| {
                    style
                        .h(px(32.0))
                        .rounded(px(8.0))
                        .pl(px(28.0))
                        .text_size(move || px(if narrow() { 16.0 } else { 14.0 }))
                        .line_height(move || px(if narrow() { 24.0 } else { 20.0 }))
                        .font_family(GEIST)
                        .text_color(foreground())
                        .placeholder_color(muted())
                        .border_color(AdaptiveColor::new(rgb(0xe5e5e5), rgb(0x383838)))
                        .bg(AdaptiveColor::new(rgb(0xffffff), rgb(0x141414)))
                }),
        )
        .child(
            view()
                .absolute()
                .left(px(8.0))
                .top(px(8.0))
                .pointer_events(PointerEvents::None)
                .text_color(muted())
                .child(mark(SEARCH)),
        )
}

pub(super) fn preview(
    top_bar: bool,
    width: impl Fn() -> f32 + Copy + 'static,
    height: impl Fn() -> f32 + Copy + 'static,
) -> View {
    let workspace = Workspace::new();
    let state = workspace.sidebar;
    let compact = move || width() < 768.0;
    let bordered = move || !top_bar && !compact();
    effect(move || {
        if !compact() {
            state.compact_open.set(false);
        }
    });
    let sheet_open = move || compact() && state.compact_open.get();
    let sidebar_open = move || {
        if compact() {
            sheet_open()
        } else {
            state.desktop_open.get()
        }
    };
    let toggle = move || {
        nav_button()
            .accessibility_label("Toggle sidebar")
            .style_with(move |style| {
                style
                    .size(px(if top_bar { 32.0 } else { 28.0 }))
                    .px_0()
                    .justify_center()
            })
            .child(mark(TOGGLE))
            .on_press(move || {
                if compact() {
                    if sheet_open() {
                        state.close_compact();
                    } else {
                        state.compact_open.set(true);
                        state.focus(state.close);
                    }
                } else {
                    state.desktop_open.update(|open| *open = !*open);
                }
            })
            .element_ref(&state.trigger)
            .focusable(move || !sheet_open())
            .accessibility_state(move || AccessibilityState {
                expanded: Some(sidebar_open()),
                ..Default::default()
            })
    };
    let header = move || {
        view()
            .test_id("blocks-sidebar-header")
            .h(px(if top_bar { 57.0 } else { 64.0 }))
            .flex_shrink_0()
            .flex_row()
            .items_center()
            .gap_2()
            .px(px(if top_bar { 16.0 } else { 12.0 }))
            .when(top_bar, |style| {
                style.border_b(px(1.0)).border_color(border())
            })
            .accessibility_elements_hidden(sheet_open)
            .child(toggle())
            .child(
                view()
                    .w(px(1.0))
                    .h(px(16.0))
                    .mr_2()
                    .flex_shrink_0()
                    .bg(border()),
            )
            .child(when(
                move || width() >= if top_bar { 640.0 } else { 768.0 },
                move || breadcrumb(state),
            ))
            .child((!top_bar).then(|| {
                when(compact, move || {
                    text_line(move || state.current.get()).test_id("blocks-sidebar-current-page")
                })
            }))
            .child(top_bar.then(|| {
                view()
                    .style_with(move |style| {
                        if width() >= 640.0 {
                            style.w(px(233.0)).flex_shrink_0().ml(auto())
                        } else {
                            style.flex_1().min_w(px(0.0))
                        }
                    })
                    .child(search(move || width() < 768.0, sheet_open))
            }))
    };
    let desktop_tiles_height = move || {
        let nav = if sidebar_open() { 256.0 } else { 0.0 };
        let gap = if bordered() { 8.0 } else { 0.0 };
        px((width() - nav - gap - 64.0).max(0.0) * 3.0 / 16.0)
    };

    view()
        .test_id("blocks-native-sidebar")
        .relative()
        .size_full()
        .bg(background())
        .text_color(foreground())
        .font_family(GEIST)
        .child(top_bar.then(header))
        .child(
            view()
                .flex_row()
                .flex_1()
                .min_h(px(0.0))
                .style_when(bordered, |style| style.bg(sidebar_fill()))
                .child(when(
                    move || !compact() && state.desktop_open.get(),
                    move || navigation(workspace, top_bar, false, height),
                ))
                .child(
                    view()
                        .flex_1()
                        .min_w(px(0.0))
                        .bg(background())
                        .style_when(bordered, |style| {
                            style.my_2().mr_2().rounded(px(12.0)).shadow_sm()
                        })
                        .accessibility_elements_hidden(sheet_open)
                        .child((!top_bar).then(header))
                        .child(
                            scroll().flex_1().min_h(px(0.0)).w_full().child(
                                view()
                                    .test_id("blocks-sidebar-content")
                                    .gap_4()
                                    .px_4()
                                    .pb_4()
                                    .when(top_bar, |content| content.pt_4())
                                    .min_h(move || {
                                        px(if compact() {
                                            (width() - 32.0).max(0.0) * 27.0 / 16.0
                                                + if top_bar { 924.0 } else { 908.0 }
                                        } else {
                                            (height() - if top_bar { 57.0 } else { 80.0 }).max(0.0)
                                        })
                                    })
                                    .child(tiles(compact, desktop_tiles_height))
                                    .child(view().style_with(placeholder_style).flex_1().min_h(
                                        move || if compact() { px(844.0) } else { px(1.0) },
                                    )),
                            ),
                        ),
                ),
        )
        .child(when(sheet_open, move || {
            view()
                .absolute()
                .inset_0()
                .flex_row()
                .child(navigation(workspace, top_bar, true, height))
                .child(
                    view()
                        .flex_1()
                        .bg(rgb(0).opacity(0.45))
                        .on_press(move || state.close_compact()),
                )
        }))
}
