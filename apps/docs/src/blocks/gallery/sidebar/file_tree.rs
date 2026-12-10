//! File changes and recursive navigation for the Sidebar 11 preview.

use nsh_core::{AccessibilityCurrent, prelude::*};

use super::{
    CHEVRON, CHEVRON_DOWN, SidebarPreview, group_label, mark, muted, nav_button, sublist, text_line,
};

const FILE: &str =
    "M4 1.5h5l4 4v7.7c0 .8-.5 1.3-1.3 1.3H4a1.5 1.5 0 0 1-1.5-1.5V3c0-.8.7-1.5 1.5-1.5ZM9 1.5v4h4";
const FOLDER: &str = "M2.7 3h3.6l1.5 1.7h5.3c.8 0 1.4.6 1.4 1.4v5.7c0 .8-.6 1.4-1.4 1.4H2.7c-.8 0-1.4-.6-1.4-1.4V4.4c0-.8.6-1.4 1.4-1.4Z";

enum Entry {
    Folder(Folder, &'static [Entry]),
    File(&'static str),
}

#[derive(Clone, Copy)]
#[repr(usize)]
enum Folder {
    App,
    Api,
    Hello,
    Blog,
    Components,
    Ui,
    Lib,
    Public,
}

impl Folder {
    fn name(self) -> &'static str {
        match self {
            Self::App => "app",
            Self::Api => "api",
            Self::Hello => "hello",
            Self::Blog => "blog",
            Self::Components => "components",
            Self::Ui => "ui",
            Self::Lib => "lib",
            Self::Public => "public",
        }
    }

    fn path(self) -> &'static str {
        match self {
            Self::Api => "app/api",
            Self::Hello => "app/api/hello",
            Self::Blog => "app/blog",
            Self::Ui => "components/ui",
            folder => folder.name(),
        }
    }
}

use Entry::{File, Folder as Directory};

const FILES: &[Entry] = &[
    Directory(
        Folder::App,
        &[
            Directory(
                Folder::Api,
                &[Directory(Folder::Hello, &[File("route.ts")])],
            ),
            File("page.tsx"),
            File("layout.tsx"),
            Directory(Folder::Blog, &[File("page.tsx")]),
        ],
    ),
    Directory(
        Folder::Components,
        &[
            Directory(Folder::Ui, &[File("button.tsx"), File("card.tsx")]),
            File("header.tsx"),
            File("footer.tsx"),
        ],
    ),
    Directory(Folder::Lib, &[File("util.ts")]),
    Directory(Folder::Public, &[File("favicon.ico"), File("vercel.svg")]),
    File(".eslintrc.json"),
    File(".gitignore"),
    File("next.config.js"),
    File("tailwind.config.js"),
    File("package.json"),
    File("README.md"),
];

const CHANGES: [(&str, &str, &str, &str); 3] = [
    ("README.md", "", "README.md", "M"),
    ("api/hello/route.ts", "app/api/hello", "route.ts", "U"),
    ("app/layout.tsx", "app", "layout.tsx", "M"),
];

#[derive(Clone, Copy)]
pub(super) struct FileTree {
    expanded: Signal<[bool; Folder::Public as usize + 1]>,
}

impl FileTree {
    pub(super) fn new() -> Self {
        let mut open = [false; Folder::Public as usize + 1];
        open[Folder::Components as usize] = true;
        open[Folder::Ui as usize] = true;
        Self {
            expanded: signal(open),
        }
    }

    pub(super) fn navigation(self, state: SidebarPreview) -> View {
        view()
            .gap_2()
            .child(
                view()
                    .p_2()
                    .child(group_label("Changes"))
                    .child(view().gap_1().children(CHANGES.into_iter().map(
                        move |(label, path, name, change)| {
                            file_button(state, path, name, label, Some(change))
                        },
                    ))),
            )
            .child(
                view().p_2().child(group_label("Files")).child(
                    view()
                        .gap_1()
                        .children(FILES.iter().map(move |entry| self.entry(state, "", entry))),
                ),
            )
    }

    fn entry(self, state: SidebarPreview, parent: &'static str, entry: &'static Entry) -> View {
        match *entry {
            File(name) => file_button(state, parent, name, name, None),
            Directory(folder, children) => {
                let open = move || self.expanded.get()[folder as usize];
                view()
                    .child(
                        nav_button()
                            .accessibility_label(folder.name())
                            .style_with(|style| style.rounded(px(8.0)))
                            .child(dynamic(move || {
                                mark(if open() { CHEVRON_DOWN } else { CHEVRON })
                            }))
                            .child(mark(FOLDER))
                            .child(text_line(folder.name()))
                            .on_press(move || {
                                self.expanded.update(|expanded| {
                                    expanded[folder as usize] = !expanded[folder as usize];
                                })
                            })
                            .accessibility_state(move || AccessibilityState {
                                expanded: Some(open()),
                                ..Default::default()
                            }),
                    )
                    .child(when(open, move || {
                        sublist().mr(px(14.0)).children(
                            children
                                .iter()
                                .map(move |entry| self.entry(state, folder.path(), entry)),
                        )
                    }))
            }
        }
    }
}

fn file_button(
    state: SidebarPreview,
    parent: &'static str,
    name: &'static str,
    label: &'static str,
    change: Option<&'static str>,
) -> View {
    let active = move || state.parent.get() == parent && state.current.get() == name;
    nav_button()
        .accessibility_label(match change {
            Some("M") => format!("{label}, modified"),
            Some("U") => format!("{label}, untracked"),
            _ => label.to_owned(),
        })
        .style_with(move |style| {
            style
                .relative()
                .rounded(px(8.0))
                .pr(px(if change.is_some() { 28.0 } else { 8.0 }))
        })
        .child(mark(FILE))
        .child(
            text_line(label)
                .flex_1()
                .style_when(active, |style| style.font_weight(FontWeight::MEDIUM)),
        )
        .on_press(move || state.select(parent, name))
        .child(change.map(|badge| {
            view()
                .absolute()
                .right_1()
                .top(px(6.0))
                .size(px(20.0))
                .items_center()
                .justify_center()
                .accessibility_elements_hidden(true)
                .pointer_events(nsh_core::PointerEvents::None)
                .child(
                    text_line(badge)
                        .text_xs()
                        .line_height(px(16.0))
                        .font_weight(FontWeight::MEDIUM),
                )
        }))
        .accessibility_state(move || AccessibilityState {
            current: active().then_some(AccessibilityCurrent::Page),
            ..Default::default()
        })
}

pub(super) fn breadcrumb(state: SidebarPreview) -> impl IntoElement {
    dynamic(move || {
        view()
            .flex_row()
            .items_center()
            .gap(px(10.0))
            .min_w(px(0.0))
            .children(
                state
                    .parent
                    .get()
                    .split('/')
                    .filter(|part| !part.is_empty())
                    .map(|part| {
                        view()
                            .flex_row()
                            .items_center()
                            .gap(px(10.0))
                            .child(text_line(part).text_color(muted()))
                            .child(mark(CHEVRON).text_color(muted()))
                    }),
            )
    })
}
