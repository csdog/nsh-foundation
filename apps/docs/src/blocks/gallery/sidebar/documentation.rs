use components::{
    dropdown_menu::DropdownMenuTrigger,
    input::input,
    select::{Select, SelectContent, SelectItem, SelectTrigger, SelectValue},
};

use super::{
    CHEVRON, CHEVRON_DOWN, CHEVRONS, DOCS, DropdownMenu, DropdownMenuContent, DropdownMenuItem,
    Layout, SidebarPreview, border, foreground, group_label, mark, muted, nav_button, sublist,
    text_line,
};
use crate::blocks::gallery::GEIST;
use nsh_core::{AccessibilityCurrent, prelude::*};

const GALLERY: &str = "M4 2h8M3 4.5h10M3 7h10v7H3Z";
const SEARCH: &str = "M11.5 7a4.5 4.5 0 1 1-9 0 4.5 4.5 0 0 1 9 0Zm-1.3 3.2 3.3 3.3";
const PLUS: &str = "M3.5 8h9M8 3.5v9";
const MINUS: &str = "M3.5 8h9";
const VERSIONS: [&str; 3] = ["v1.0.1", "v1.1.0-alpha", "v2.0.0-beta1"];

#[derive(Clone, Copy)]
pub(super) struct Documentation {
    version: Signal<usize>,
    open_sections: Signal<[bool; DOCS.len()]>,
}

impl Documentation {
    pub(super) fn new(layout: Layout) -> Self {
        let mut open_sections = [layout == Layout::Sections; DOCS.len()];
        open_sections[1] = true;
        Self {
            version: signal(0),
            open_sections: signal(open_sections),
        }
    }

    pub(super) fn header(self, layout: Layout, compact: bool) -> View {
        let switchable = matches!(layout, Layout::Basic | Layout::Sections);
        let version = move || {
            if switchable {
                VERSIONS[self.version.get()]
            } else {
                "v1.0.0"
            }
        };
        let logo = view()
            .size(px(32.0))
            .rounded(px(8.0))
            .flex_shrink_0()
            .items_center()
            .justify_center()
            .bg(AdaptiveColor::new(rgb(0x171717), rgb(0x1447e6)))
            .text_color(rgb(0xfafafa))
            .child(mark(GALLERY));
        let title = view()
            .flex_1()
            .min_w(px(0.0))
            .gap(px(2.0))
            .child(
                text_line("Documentation")
                    .line_height(px(14.0))
                    .font_weight(FontWeight::MEDIUM),
            )
            .child(text_line(version).line_height(px(14.0)));
        let version_control =
            if switchable {
                const LABEL: &str = "Switch documentation version";
                let trigger = nav_button()
                    .accessibility_label(LABEL)
                    .style_with(|style| style.h(px(48.0)).rounded(px(8.0)))
                    .child(logo)
                    .child(title)
                    .child(mark(CHEVRONS))
                    .surface();
                if is_desktop() {
                    DropdownMenu::new(
                        DropdownMenuTrigger::render(trigger),
                        DropdownMenuContent::new()
                            .width(if compact { 272 } else { 239 })
                            .children(VERSIONS.into_iter().enumerate().map(
                                move |(index, version)| {
                                    DropdownMenuItem::new(version)
                                        .radio(move || self.version.get() == index)
                                        .on_select(move || self.version.set(index))
                                },
                            )),
                    )
                    .into_element()
                } else {
                    // The touch Select keeps its trigger anchor when presenting a bottom sheet.
                    let content = VERSIONS
                        .into_iter()
                        .fold(SelectContent::new(), |content, version| {
                            content.item(SelectItem::new(version, version))
                        });
                    Select::new(
                        LABEL,
                        SelectTrigger::new(SelectValue::new("Version")).surface(trigger),
                        content,
                    )
                    .default_value(VERSIONS[self.version.get_untracked()])
                    .on_change(move |version| {
                        if let Some(index) = VERSIONS
                            .iter()
                            .position(|candidate| version.as_deref() == Some(*candidate))
                        {
                            self.version.set(index);
                        }
                    })
                    .into_element()
                }
            } else {
                view()
                    .h(px(48.0))
                    .px_2()
                    .gap_2()
                    .flex_row()
                    .items_center()
                    .child(logo)
                    .child(title)
                    .into_element()
            };
        view()
            .p_2()
            .gap_2()
            .child(version_control)
            .child(layout.has_search().then(|| {
                view()
                    .relative()
                    .mx_2()
                    .child(
                        input()
                            .label("Search")
                            .placeholder("Search the docs...")
                            .style_with(|style| {
                                style
                                    .h(px(32.0))
                                    .rounded(px(8.0))
                                    .pl(px(32.0))
                                    .text_sm()
                                    .font_family(GEIST)
                                    .text_color(foreground())
                                    .placeholder_color(muted())
                                    .border_color(border())
                                    .bg(AdaptiveColor::new(rgb(0xffffff), rgb(0x212121)))
                            }),
                    )
                    .child(
                        view()
                            .absolute()
                            .left(px(8.0))
                            .top(px(8.0))
                            .text_color(muted())
                            .pointer_events(nsh_core::PointerEvents::None)
                            .child(mark(SEARCH)),
                    )
            }))
    }

    pub(super) fn sections(self, state: SidebarPreview, layout: Layout) -> View {
        let nested = layout == Layout::CollapsibleSubmenus;
        let can_collapse = layout != Layout::Basic;
        let section_count = DOCS.len() - usize::from(layout == Layout::Basic);
        view()
            .when(nested, |list| list.p_2().gap_1())
            .when(!can_collapse, |list| list.gap_2())
            .children(DOCS[..section_count].iter().enumerate().map(
                move |(index, &(title, pages))| {
                    let open = move || self.open_sections.get()[index];
                    let heading = if can_collapse {
                        nav_button()
                            .accessibility_label(title)
                            .style_with(|style| style.rounded(px(8.0)))
                            .child(text_line(title).flex_1())
                            .child(dynamic(move || {
                                mark(match (nested, open()) {
                                    (true, true) => MINUS,
                                    (true, false) => PLUS,
                                    (false, true) => CHEVRON_DOWN,
                                    (false, false) => CHEVRON,
                                })
                            }))
                            .on_press(move || {
                                self.open_sections.update(|open| open[index] = !open[index])
                            })
                            .accessibility_state(move || AccessibilityState {
                                expanded: Some(open()),
                                ..Default::default()
                            })
                    } else {
                        group_label(title)
                    };
                    view()
                        .when(!nested, |section| section.p_2())
                        .child(heading)
                        .child(when(
                            move || !can_collapse || open(),
                            move || {
                                let list = if nested {
                                    sublist().mr(px(14.0))
                                } else {
                                    view().gap_1()
                                };
                                list.children(
                                    pages
                                        .iter()
                                        .map(move |&page| page_link(state, title, page, nested)),
                                )
                            },
                        ))
                },
            ))
    }
}

pub(super) fn table_of_contents(state: SidebarPreview, layout: Layout) -> View {
    let floating = layout == Layout::Floating;
    view()
        .p_2()
        .child((!floating).then(|| group_label("Table of Contents")))
        .child(
            view()
                .gap(px(if floating { 8.0 } else { 4.0 }))
                .children(DOCS.iter().map(move |&(title, pages)| {
                    let list = if floating {
                        view().mr(px(14.0)).px(px(6.0)).py(px(2.0)).gap_1()
                    } else {
                        sublist().mr(px(14.0))
                    };
                    view()
                        .child(
                            nav_button()
                                .accessibility_label(title)
                                .style_with(|style| style.rounded(px(8.0)))
                                .child(text_line(title).font_weight(FontWeight::MEDIUM))
                                .on_press(move || state.select(title, title)),
                        )
                        .child(
                            list.children(
                                pages
                                    .iter()
                                    .map(move |&page| page_link(state, title, page, true)),
                            ),
                        )
                })),
        )
}

fn page_link(
    state: SidebarPreview,
    parent: &'static str,
    page: &'static str,
    nested: bool,
) -> View {
    let active = move || state.parent.get() == parent && state.current.get() == page;
    nav_button()
        .accessibility_label(page)
        .style_with(move |style| {
            style
                .h(px(if nested { 28.0 } else { 32.0 }))
                .rounded(px(8.0))
        })
        .child(text_line(page).style_when(active, |style| style.font_weight(FontWeight::MEDIUM)))
        .on_press(move || state.select(parent, page))
        .style_when(active, |style| {
            style.bg(AdaptiveColor::new(rgb(0xf5f5f5), rgb(0x262626)))
        })
        .accessibility_state(move || AccessibilityState {
            current: active().then_some(AccessibilityCurrent::Page),
            ..Default::default()
        })
}
