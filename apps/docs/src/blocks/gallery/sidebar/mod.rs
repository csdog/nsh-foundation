//! Shared shell for documentation and workspace Sidebar block previews.

mod documentation;
mod file_tree;
mod workspace;

pub(super) mod inbox;
pub(super) mod projects;
pub(super) mod settings_dialog;

use components::{
    button::{Button, ButtonVariant, button},
    dropdown_menu::{
        DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
        dropdown_menu_label, dropdown_menu_separator,
    },
};
use nsh_core::element::palette;
use nsh_core::{
    AccessibilityCurrent,
    element::{ImageSrc, LayoutDirection, StyleRefinement, reactive::Owner},
    keyboard::KeyCapture,
    keymap::Keystroke,
    prelude::*,
};

use super::{GEIST, background, border, foreground, muted, preview_width, toolbar_icon};
use crate::examples::toggle_examples::icon;

const TOGGLE: &str = "M3 2.7h10c.8 0 1.3.5 1.3 1.3v8c0 .8-.5 1.3-1.3 1.3H3c-.8 0-1.3-.5-1.3-1.3V4c0-.8.5-1.3 1.3-1.3Zm3 0v10.6";
const LOGO: &str =
    "M6.2 5 7 3h2l.8 2M4 5h8a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z";
const GALLERY_MARK: &str =
    "M7 2h10 M5 6h14 M5 10h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z";
const WAVE: &str = "M1.5 8h2l1.5-4.5L8 13l2.5-10L12 8h2.5";
const COMMAND: &str = "M5.5 5.5H4a1.5 1.5 0 1 1 1.5-1.5V12a1.5 1.5 0 1 1-1.5-1.5h8a1.5 1.5 0 1 1-1.5 1.5V4A1.5 1.5 0 1 1 12 5.5Z";
const CHEVRON: &str = "M6.5 4.5 10 8l-3.5 3.5";
const CHEVRON_DOWN: &str = "M4.5 6.5 8 10l3.5-3.5";
const CHEVRONS: &str = "m5 6 3-3 3 3m-6 4 3 3 3-3";
const TERMINAL: &str = "M3.3 2.7h9.4c.9 0 1.3.4 1.3 1.3v8c0 .9-.4 1.3-1.3 1.3H3.3c-.9 0-1.3-.4-1.3-1.3V4c0-.9.4-1.3 1.3-1.3ZM5 5.5 7.2 8 5 10.5m4 0h2";
const BOT: &str = "M8 4V2m-1 0h1M4 5h8l1 1v6H3V6l1-1ZM1.5 8.7H3m10 0h1.5m-8.7-.2v1m4.4-1v1";
const BOOK: &str =
    "M8 5c-2-2-4.5-2-6-1.5v8.5c2.3-.4 4.3-.2 6 1V5Zm0 0c2-2 4.5-2 6-1.5v8.5c-2.3-.4-4.3-.2-6 1";
const SETTINGS: &str = "M2 5h5m3 0h4M2 11h8m2 0h2M7 3v4m5 2v4";
const FRAME: &str = "M3.5 1.5v13m9-13v13m-11-11h13m-13 9h13";
const PIE: &str = "M9 1.8v5h5A5.4 5.4 0 0 0 9 1.8Zm-2.1 2A5.5 5.5 0 1 0 12.5 9H7V3.8Z";
const MAP: &str = "m2 4 4-1.5 4 1.5 4-1.5v9l-4 1.5-4-1.5L2 13V4Zm4-1.5v9m4-7.5v9";
const MORE: &str = "M3.5 8h.2m4.2 0h.2m4.2 0h.2";

const DOCS: &[(&str, &[&str])] = &[
    ("Getting Started", &["Installation", "Project Structure"]),
    (
        "Build Your Application",
        &[
            "Routing",
            "Data Fetching",
            "Rendering",
            "Caching",
            "Styling",
            "Optimizing",
            "Configuring",
            "Testing",
            "Authentication",
            "Deploying",
            "Upgrading",
            "Examples",
        ],
    ),
    (
        "API Reference",
        &[
            "Components",
            "File Conventions",
            "Functions",
            "next.config.js Options",
            "CLI",
            "Edge Runtime",
        ],
    ),
    (
        "Architecture",
        &[
            "Accessibility",
            "Fast Refresh",
            "Next.js Compiler",
            "Supported Browsers",
            "Turbopack",
        ],
    ),
    ("Community", &["Contribution Guide"]),
];
const PLATFORM: [(&str, &str, &[&str]); 4] = [
    ("Playground", TERMINAL, &["History", "Starred", "Settings"]),
    ("Models", BOT, &["Genesis", "Explorer", "Quantum"]),
    (
        "Documentation",
        BOOK,
        &["Introduction", "Get Started", "Tutorials", "Changelog"],
    ),
    (
        "Settings",
        SETTINGS,
        &["General", "Team", "Billing", "Limits"],
    ),
];
const PROJECTS: [(&str, &str); 3] = [
    ("Design Engineering", FRAME),
    ("Sales & Marketing", PIE),
    ("Travel", MAP),
];
const TEAMS: [(&str, &str, &str); 3] = [
    ("Acme Inc", "Enterprise", LOGO),
    ("Acme Corp.", "Startup", WAVE),
    ("Evil Corp.", "Free", COMMAND),
];

fn sidebar_fill() -> AdaptiveColor {
    crate::gallery_colors::sidebar()
}

fn highlight() -> AdaptiveColor {
    nsh_base::theme().secondary
}

fn text_line(label: impl IntoReactive<SharedString>) -> Text {
    text(label)
        .font_family(GEIST)
        .text_sm()
        .line_height(px(20.0))
        .truncate()
}

fn nav_style(style: StyleRefinement) -> StyleRefinement {
    style
        .w_full()
        .h(px(32.0))
        .min_w(px(0.0))
        .border(px(0.0))
        .px_2()
        .gap_2()
        .rounded(px(6.0))
        .justify_start()
        .text_color(foreground())
}

fn nav_button() -> Button {
    button().variant(ButtonVariant::Ghost).style_with(nav_style)
}

fn mark(path: &'static str) -> CanvasView {
    icon(path, false)
        .flex_shrink_0()
        .accessibility_elements_hidden(true)
}

fn badge(path: &'static str) -> View {
    view()
        .size(px(32.0))
        .flex_shrink_0()
        .rounded(px(8.0))
        .items_center()
        .justify_center()
        .bg(foreground())
        .text_color(background())
        .child(mark(path))
}

fn primary_badge(icon: CanvasView) -> View {
    view()
        .size(px(32.0))
        .flex_shrink_0()
        .rounded(px(8.0))
        .items_center()
        .justify_center()
        .bg(AdaptiveColor::new(
            palette::NEUTRAL.shade(900),
            palette::BLUE.shade(700),
        ))
        .text_color(palette::NEUTRAL.shade(50))
        .child(icon.accessibility_elements_hidden(true))
}

fn identity(name: &'static str, subtitle: &'static str) -> View {
    view()
        .flex_1()
        .min_w(px(0.0))
        .child(
            text_line(name)
                .font_weight(FontWeight::MEDIUM)
                .line_height(px(17.5)),
        )
        .child(text_line(subtitle).text_xs().line_height(px(16.0)))
}

#[derive(Clone, Copy)]
struct SidebarPreview {
    compact_open: Signal<bool>,
    parent: Signal<&'static str>,
    current: Signal<&'static str>,
    desktop_open: Signal<bool>,
    expanded: Signal<[bool; 4]>,
    team: Signal<usize>,
    trigger: ElementRef,
    close: ElementRef,
    owner: Owner,
}

impl SidebarPreview {
    fn new() -> Self {
        Self {
            compact_open: signal(false),
            parent: signal("Build Your Application"),
            current: signal("Data Fetching"),
            desktop_open: signal(true),
            expanded: signal([true, false, false, false]),
            team: signal(0),
            trigger: element_ref(),
            close: element_ref(),
            owner: Owner::current(),
        }
    }

    fn focus(self, reference: ElementRef) {
        self.owner.run(|| {
            spawn(async move {
                next_frame().await;
                reference.focus();
            });
        });
    }

    fn close_compact(self) {
        self.compact_open.set(false);
        self.focus(self.trigger);
    }

    fn select(self, parent: &'static str, current: &'static str) {
        self.parent.set(parent);
        self.current.set(current);
        if self.compact_open.get_untracked() {
            self.close_compact();
        }
    }
}

fn leaf(state: SidebarPreview, parent: &'static str, title: &'static str) -> View {
    let active = move || state.parent.get() == parent && state.current.get() == title;
    nav_button()
        .accessibility_label(title)
        .style_with(|style| style.h(px(28.0)))
        .child(text_line(title))
        .on_press(move || state.select(parent, title))
        .style_when(active, |style| style.bg(highlight()))
        .accessibility_state(move || AccessibilityState {
            current: active().then_some(AccessibilityCurrent::Page),
            ..Default::default()
        })
}

fn sublist() -> View {
    view()
        .ml(px(14.0))
        .mr(px(16.0))
        .px(px(10.0))
        .py(px(2.0))
        .gap_1()
        .border_l(px(1.0))
        .border_color(border())
}

fn docs_sections(state: SidebarPreview) -> View {
    view()
        .p_2()
        .gap_1()
        .children(DOCS.iter().map(move |&(title, pages)| {
            view()
                .child(
                    view()
                        .h(px(32.0))
                        .justify_center()
                        .px_2()
                        .child(text_line(title).font_weight(FontWeight::MEDIUM)),
                )
                .child(sublist().children(pages.iter().map(move |&page| leaf(state, title, page))))
        }))
}

fn group_label(label: &'static str) -> View {
    view().h(px(32.0)).justify_center().px_2().child(
        text_line(label)
            .text_xs()
            .line_height(px(16.0))
            .font_weight(FontWeight::MEDIUM)
            .text_color(muted()),
    )
}

fn platform(state: SidebarPreview, icons_only: bool) -> View {
    view()
        .p_2()
        .child((!icons_only).then(|| group_label("Platform")))
        .child(
            view()
                .gap_1()
                .children(PLATFORM.into_iter().enumerate().map(
                    move |(index, (title, path, pages))| {
                        let expanded =
                            move || !icons_only && state.expanded.with(|groups| groups[index]);
                        let heading = nav_button().accessibility_label(title).child(mark(path));
                        let heading = if icons_only {
                            heading
                        } else {
                            heading
                                .child(text_line(title).flex_1())
                                .child(dynamic(move || {
                                    mark(if expanded() { CHEVRON_DOWN } else { CHEVRON })
                                }))
                        };
                        let heading = heading
                            .on_press(move || {
                                if icons_only {
                                    state.expanded.update(|groups| groups[index] = true);
                                    state.desktop_open.set(true);
                                    state.focus(state.trigger);
                                } else {
                                    state
                                        .expanded
                                        .update(|groups| groups[index] = !groups[index]);
                                }
                            })
                            .accessibility_state(move || AccessibilityState {
                                expanded: Some(expanded()),
                                ..Default::default()
                            });
                        view().child(heading).child(when(expanded, move || {
                            sublist()
                                .children(pages.iter().map(move |&page| leaf(state, title, page)))
                        }))
                    },
                )),
        )
}

fn project_rows(state: SidebarPreview) -> View {
    view().p_2().child(group_label("Projects")).child(
        view()
            .gap_1()
            .children(PROJECTS.into_iter().map(move |(title, path)| {
                nav_button()
                    .accessibility_label(title)
                    .child(mark(path))
                    .child(text_line(title))
                    .on_press(move || state.select("Projects", title))
                    .style_when(
                        move || state.parent.get() == "Projects" && state.current.get() == title,
                        |style| style.bg(highlight()),
                    )
            }))
            .child(
                view()
                    .h(px(32.0))
                    .px_2()
                    .gap_2()
                    .flex_row()
                    .items_center()
                    .text_color(muted())
                    .child(mark(MORE))
                    .child(text_line("More")),
            ),
    )
}

fn team_menu(state: SidebarPreview, icons_only: bool, compact: bool) -> DropdownMenu {
    let trigger = nav_button()
        .accessibility_label("Switch team")
        .style_with(move |style| {
            if icons_only {
                style.h(px(32.0)).px(px(0.0))
            } else {
                style.h(px(48.0))
            }
        })
        .child(dynamic(move || {
            let index = state.team.get();
            primary_badge(if index == 0 {
                toolbar_icon(GALLERY_MARK)
            } else {
                mark(TEAMS[index].2)
            })
        }));
    let trigger = if icons_only {
        trigger
    } else {
        trigger
            .child(dynamic(move || {
                let (name, plan, _) = TEAMS[state.team.get()];
                identity(name, plan)
            }))
            .child(mark(CHEVRONS))
    };
    DropdownMenu::new(
        DropdownMenuTrigger::render(trigger.surface()),
        DropdownMenuContent::new()
            .width(224)
            .placement(if compact {
                Placement::Bottom
            } else {
                Placement::Right
            })
            .child(dropdown_menu_label("Teams", LayoutDirection::Ltr))
            .children(
                TEAMS
                    .into_iter()
                    .enumerate()
                    .map(move |(index, (name, _, _))| {
                        DropdownMenuItem::new(name).on_select(move || state.team.set(index))
                    }),
            ),
    )
}

fn account_menu(state: SidebarPreview, icons_only: bool, compact: bool) -> DropdownMenu {
    let trigger = nav_button()
        .accessibility_label("shadcn account menu")
        .style_with(move |style| {
            if icons_only {
                style.h(px(32.0)).px(px(0.0))
            } else {
                style.h(px(48.0))
            }
        })
        .child(
            image(ImageSrc::from("asset:/@docs/blocks-avatar-shadcn.png"))
                .size(px(32.0))
                .rounded(px(8.0))
                .flex_shrink_0()
                .accessibility_elements_hidden(true),
        );
    let trigger = if icons_only {
        trigger
    } else {
        trigger
            .child(identity("shadcn", "m@example.com"))
            .child(mark(CHEVRONS))
    };
    let action =
        move |title| DropdownMenuItem::new(title).on_select(move || state.select("Account", title));
    DropdownMenu::new(
        DropdownMenuTrigger::render(trigger.surface()),
        DropdownMenuContent::new()
            .width(224)
            .align(Align::End)
            .placement(if compact {
                Placement::Bottom
            } else {
                Placement::Right
            })
            .child(dropdown_menu_label(
                "shadcn · m@example.com",
                LayoutDirection::Ltr,
            ))
            .child(dropdown_menu_separator())
            .child(action("Upgrade to Pro"))
            .child(dropdown_menu_separator())
            .child(action("Account"))
            .child(action("Billing"))
            .child(action("Notifications"))
            .child(dropdown_menu_separator())
            .child(action("Log out")),
    )
}

fn navigation(
    state: SidebarPreview,
    layout: Layout,
    docs: documentation::Documentation,
    files: Option<file_tree::FileTree>,
    icons_only: bool,
    compact: bool,
) -> View {
    let workspace = layout == Layout::Workspace;
    let floating = layout == Layout::Floating && !compact;
    let width = layout.navigation_width(icons_only, compact);
    let panel = view()
        .role(AccessibilityRole::Navigation)
        .label(if workspace {
            "Workspace sidebar"
        } else {
            "Documentation sidebar"
        })
        .test_id("blocks-sidebar-navigation")
        .w(px(if floating { width - 16.0 } else { width }))
        .h_full()
        .flex_shrink_0()
        .min_h(px(0.0))
        .style_with(move |style| {
            if floating {
                style
                    .border(px(1.0))
                    .rounded(px(12.0))
                    .shadow_sm()
                    .border_color(nsh_base::theme().border)
            } else if layout == Layout::Right {
                style.border_l(px(1.0)).border_color(border())
            } else {
                style.border_r(px(1.0)).border_color(border())
            }
        })
        .bg(sidebar_fill())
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
        }));
    if workspace {
        panel
            .child(view().p_2().child(team_menu(state, icons_only, compact)))
            .child(
                scroll().w_full().flex_1().min_h(px(0.0)).child(
                    view()
                        .child(platform(state, icons_only))
                        .child((!icons_only).then(|| project_rows(state))),
                ),
            )
            .child(view().p_2().child(account_menu(state, icons_only, compact)))
    } else if let Some(files) = files {
        panel.child(
            scroll()
                .w_full()
                .flex_1()
                .min_h(px(0.0))
                .scrollbar(false)
                .child(files.navigation(state)),
        )
    } else if layout == Layout::DropdownSections {
        panel
            .child(docs.header(layout, compact))
            .child(
                scroll()
                    .w_full()
                    .flex_1()
                    .min_h(px(0.0))
                    .scrollbar(false)
                    .child(documentation::dropdown_sections(state, compact)),
            )
            .child(documentation::newsletter())
    } else if matches!(layout, Layout::Floating | Layout::Right) {
        let panel = panel
            .child((layout == Layout::Floating).then(|| docs.header(layout, compact)))
            .child(
                scroll()
                    .w_full()
                    .flex_1()
                    .min_h(px(0.0))
                    .scrollbar(false)
                    .child(documentation::table_of_contents(state, layout)),
            );
        if floating {
            view()
                .w(px(width))
                .h_full()
                .p_2()
                .flex_shrink_0()
                .child(panel)
        } else {
            panel
        }
    } else if layout.has_search() {
        panel.child(docs.header(layout, compact)).child(
            scroll()
                .w_full()
                .flex_1()
                .min_h(px(0.0))
                .scrollbar(false)
                .child(docs.sections(state, layout)),
        )
    } else {
        panel
            .child(
                view().p_2().child(
                    view()
                        .h(px(48.0))
                        .px_2()
                        .gap_2()
                        .flex_row()
                        .items_center()
                        .child(badge(LOGO))
                        .child(identity("Documentation", "v1.0.0")),
                ),
            )
            .child(
                scroll()
                    .w_full()
                    .flex_1()
                    .min_h(px(0.0))
                    .child(docs_sections(state)),
            )
    }
}

fn placeholder_style(style: StyleRefinement) -> StyleRefinement {
    style
        .rounded(px(12.0))
        .bg(crate::gallery_colors::placeholder())
}

#[derive(Clone, Copy, PartialEq)]
pub(super) enum Layout {
    Basic,
    Sections,
    Submenus,
    Floating,
    CollapsibleSubmenus,
    DropdownSections,
    Workspace,
    InsetWorkspace,
    FileTree,
    Right,
    WorkspaceHeader,
}

impl Layout {
    pub(super) fn from_id(id: &str) -> Option<Self> {
        match id {
            "sidebar-01" => Some(Self::Basic),
            "sidebar-02" => Some(Self::Sections),
            "sidebar-03" => Some(Self::Submenus),
            "sidebar-04" => Some(Self::Floating),
            "sidebar-05" => Some(Self::CollapsibleSubmenus),
            "sidebar-06" => Some(Self::DropdownSections),
            "sidebar-07" => Some(Self::Workspace),
            "sidebar-08" => Some(Self::InsetWorkspace),
            "sidebar-11" => Some(Self::FileTree),
            "sidebar-14" => Some(Self::Right),
            "sidebar-16" => Some(Self::WorkspaceHeader),
            _ => None,
        }
    }

    fn has_search(self) -> bool {
        matches!(
            self,
            Self::Basic | Self::Sections | Self::CollapsibleSubmenus
        )
    }

    fn navigation_width(self, icons_only: bool, compact: bool) -> f32 {
        if compact
            && (self.has_search()
                || matches!(
                    self,
                    Self::Floating | Self::Right | Self::DropdownSections | Self::FileTree
                ))
        {
            288.0
        } else if icons_only {
            48.0
        } else if self == Self::Floating {
            304.0
        } else {
            256.0
        }
    }
}

fn tiles(
    compact: impl Fn() -> bool + Copy + 'static,
    desktop_height: impl Fn() -> Points + Copy + 'static,
) -> View {
    view()
        .gap_4()
        .style_with(move |style| {
            if compact() {
                style
            } else {
                style.flex_row().h(desktop_height())
            }
        })
        .children((0..3).map(move |_| {
            view()
                .style_with(placeholder_style)
                .style_when(
                    move || !compact(),
                    |style| style.flex_1().min_w(px(0.0)).h_full(),
                )
                .style_when(compact, |style| style.w_full().aspect_ratio(16.0 / 9.0))
        }))
}

pub(super) fn preview(layout: Layout, size: Signal<Option<f32>>) -> View {
    surface(layout, move || preview_width(size), || 930.0)
}

pub(super) fn surface(
    layout: Layout,
    width: impl Fn() -> f32 + Copy + 'static,
    height: impl Fn() -> f32 + Copy + 'static,
) -> View {
    if matches!(layout, Layout::InsetWorkspace | Layout::WorkspaceHeader) {
        return workspace::preview(layout == Layout::WorkspaceHeader, width, height);
    }
    let state = SidebarPreview::new();
    let docs = documentation::Documentation::new(layout);
    let files = (layout == Layout::FileTree).then(file_tree::FileTree::new);
    if files.is_some() {
        state.parent.set("components/ui");
        state.current.set("button.tsx");
    }
    let workspace = layout == Layout::Workspace;
    let right = layout == Layout::Right;
    let inset = matches!(layout, Layout::Floating | Layout::Workspace);
    let compact = move || width() < 768.0;
    effect(move || {
        if !compact() {
            state.compact_open.set(false);
        }
    });
    let sheet_open = move || compact() && state.compact_open.get();
    let icons_only = move || workspace && !state.desktop_open.get();
    let header_height = move || {
        if !compact() && icons_only() {
            48.0
        } else {
            64.0
        }
    };
    let desktop_tiles_height = move || {
        let navigation_width = if icons_only() || state.desktop_open.get() {
            layout.navigation_width(icons_only(), false)
        } else {
            0.0
        };
        // Subtract the content padding and the two gaps before sizing the tiles.
        px((width() - navigation_width - 64.0).max(0.0) * 3.0 / 16.0)
    };
    let visible = move || {
        if compact() {
            sheet_open()
        } else {
            state.desktop_open.get()
        }
    };
    let press = move || {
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
    };

    let desktop_navigation = move || {
        when(
            move || !compact() && (workspace || state.desktop_open.get()),
            move || dynamic(move || navigation(state, layout, docs, files, icons_only(), false)),
        )
    };
    let toggle = move || {
        nav_button()
            .accessibility_label("Toggle sidebar")
            .style_with(|style| style.size(px(28.0)).px_0().justify_center())
            .child(mark(TOGGLE).when(right, |icon| icon.rotate(deg(180.0))))
            .on_press(press)
            .element_ref(&state.trigger)
            .focusable(move || !sheet_open())
            .accessibility_state(move || AccessibilityState {
                expanded: Some(visible()),
                ..Default::default()
            })
    };

    view()
        .test_id("blocks-native-sidebar")
        .relative()
        .size_full()
        .flex_row()
        .min_h(px(0.0))
        .bg(background())
        .text_color(foreground())
        .font_family(GEIST)
        .child((!right).then(desktop_navigation))
        .child(
            view()
                .flex_1()
                .min_w(px(0.0))
                .h_full()
                .accessibility_elements_hidden(sheet_open)
                .child(
                    view()
                        .test_id("blocks-sidebar-header")
                        .h(move || px(header_height()))
                        .flex_shrink_0()
                        .flex_row()
                        .items_center()
                        .gap_2()
                        .px_3()
                        .when(right, |style| style.pl_4())
                        .when(!inset, |style| {
                            style.border_b(px(1.0)).border_color(border())
                        })
                        .child((!right).then(toggle))
                        .child((!right).then(|| view().w(px(1.0)).h(px(16.0)).mr_2().bg(border())))
                        .child(when(
                            move || !compact(),
                            move || {
                                if files.is_some() {
                                    file_tree::breadcrumb(state).into_element()
                                } else {
                                    view()
                                        .flex_row()
                                        .items_center()
                                        .gap_2()
                                        .when(right, |row| row.gap(px(10.0)))
                                        .min_w(px(0.0))
                                        .child(
                                            text_line(move || state.parent.get())
                                                .text_color(muted()),
                                        )
                                        .child(mark(CHEVRON).text_color(muted()))
                                        .into_element()
                                }
                            },
                        ))
                        .child(
                            text_line(move || state.current.get())
                                .test_id("blocks-sidebar-current-page"),
                        )
                        .child(right.then(|| view().flex_1()))
                        .child(right.then(toggle)),
                )
                .child(scroll().w_full().flex_1().min_h(px(0.0)).child(
                    if layout == Layout::Sections {
                        view()
                            .test_id("blocks-sidebar-content")
                            .p_4()
                            .gap_4()
                            .children((0..24).map(|_| {
                                view()
                                    .h(px(48.0))
                                    .flex_shrink_0()
                                    .style_with(|style| placeholder_style(style).rounded(px(8.0)))
                            }))
                    } else {
                        view()
                            .test_id("blocks-sidebar-content")
                            .gap_4()
                            .px_4()
                            .pb_4()
                            .when(!inset, |content| content.pt_4())
                            .min_h(move || {
                                px(if compact() {
                                    (width() - 32.0).max(0.0) * 27.0 / 16.0
                                        + if inset { 908.0 } else { 924.0 }
                                } else if workspace
                                    || layout.has_search()
                                    || matches!(
                                        layout,
                                        Layout::Floating
                                            | Layout::Right
                                            | Layout::DropdownSections
                                            | Layout::FileTree
                                    )
                                {
                                    (height() - header_height()).max(0.0)
                                } else {
                                    864.0
                                })
                            })
                            .child(tiles(compact, desktop_tiles_height))
                            .child(
                                view()
                                    .style_with(placeholder_style)
                                    .flex_1()
                                    .min_h(move || if compact() { px(844.0) } else { px(1.0) }),
                            )
                    },
                )),
        )
        .child(right.then(desktop_navigation))
        .child(when(sheet_open, move || {
            view()
                .absolute()
                .inset_0()
                .flex_row()
                .when(right, |overlay| overlay.flex_row_reverse())
                .child(navigation(state, layout, docs, files, false, true))
                .child(
                    view()
                        .flex_1()
                        .bg(palette::BLACK.opacity(0.45))
                        .on_press(move || state.close_compact()),
                )
        }))
}
