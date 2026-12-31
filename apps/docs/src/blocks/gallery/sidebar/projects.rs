mod page_actions;

use chrono::NaiveDate;
use components::dropdown_menu::{
    DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger, dropdown_menu_label,
    dropdown_menu_separator,
};
use nsh_base::{CalendarEntry, CalendarItemKind, calendar};
use nsh_core::element::palette;
use nsh_core::{
    AccessibilityCurrent, Checked, element::LayoutDirection, keyboard::KeyCapture,
    keymap::Keystroke, prelude::*,
};

use super::{
    CHEVRON, CHEVRON_DOWN, MORE, SidebarPreview, TEAMS, TOGGLE, account_menu, background, border,
    foreground, group_label, highlight, mark, nav_button, placeholder_style, sidebar_fill, sublist,
    text_line,
};
use crate::blocks::gallery::{GEIST, muted, toolbar_icon};

const PROJECT: &str = "Project Management & Task Tracking";

const PLUS: &str = "M12 5v14M5 12h14";
const TEAM_COMMAND: &str =
    "M15 6v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3V6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3";
const TEAM_WAVE: &str = "M2 10v3m4-9v16m4-12v8m4-14v20m4-15v10m4-7v4";
const EMOJI_WIDTH: f32 = 17.0;
const MAIN: [(&str, &str); 4] = [
    (
        "Search",
        "M21 21l-4.35-4.35M19 11a8 8 0 1 1-16 0 8 8 0 0 1 16 0z",
    ),
    (
        "Ask AI",
        "m9.9 3 1.9 5.8 5.8 1.9-5.8 1.9-1.9 5.8L8 12.6l-5.8-1.9L8 8.8 9.9 3ZM19 13v6m-3-3h6M19 3v4m-2-2h4",
    ),
    (
        "Home",
        "m3 10 9-7 9 7v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V10zM9 21v-8h6v8",
    ),
    (
        "Inbox",
        "M4.5 4h15l2.5 8v6a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1v-6l2.5-8z M2 12h5l2 3h6l2-3h5",
    ),
];
const SECONDARY: [(&str, &str); 5] = [
    ("Calendar", "M4 5h16v16H4zM4 10h16M8 3v4m8-4v4"),
    ("Settings", "M3 6h7m4 0h7M3 18h12m4 0h2M10 3v6m5 6v6"),
    (
        "Templates",
        "M3 3h8v8H3zM13 3h8v8h-8zM3 13h8v8H3zM13 13h8v8h-8z",
    ),
    (
        "Trash",
        "M4 6h16 M9 6V4h6v2 M6 6l1 14h10l1-14 M10 10v6m4-6v6",
    ),
    (
        "Help",
        "M21 11a9 9 0 1 1-17 4L3 21l5-1M9 9a3 3 0 1 1 4 3l-1 1m0 3h.01",
    ),
];
const CALENDARS: [(&str, &[&str]); 3] = [
    ("My Calendars", &["Personal", "Work", "Family"]),
    ("Favorites", &["Holidays", "Birthdays"]),
    ("Other", &["Travel", "Reminders", "Deadlines"]),
];

#[derive(Clone, Copy)]
struct Projects {
    sidebar: SidebarPreview,
    title: Signal<&'static str>,
    workspaces: Signal<[bool; 5]>,
    favorites: Signal<[bool; FAVORITES.len()]>,
    calendar_groups: Signal<[bool; 3]>,
    calendars: Signal<[[bool; 3]; 3]>,
    extra_calendar: Signal<bool>,
}

fn row() -> components::button::Button {
    nav_button()
        .radius(8.0)
        .style_with(|style| style.gap_2().px_2())
}

fn select(projects: Projects, label: &'static str) {
    projects.title.set(label);
    projects.sidebar.select("", label);
}

fn nav_item(projects: Projects, label: &'static str, path: &'static str) -> View {
    let active = move || projects.sidebar.current.get() == label;
    row()
        .accessibility_label(label)
        .child(toolbar_icon(path))
        .child(text_line(label))
        .on_press(move || select(projects, label))
        .style_when(active, |style| style.bg(highlight()))
        .accessibility_state(move || AccessibilityState {
            current: active().then_some(AccessibilityCurrent::Page),
            ..Default::default()
        })
}

fn emoji_item(
    projects: Projects,
    label: &'static str,
    emoji: &'static str,
    has_actions: bool,
) -> View {
    row()
        .accessibility_label(label)
        .style_with(move |style| {
            if has_actions {
                style.pr(px(32.0))
            } else {
                style
            }
        })
        .child(text(emoji).w(px(EMOJI_WIDTH)).flex_shrink_0().text_sm())
        .child(text_line(label).flex_1().min_w(px(0.0)))
        .on_press(move || select(projects, label))
}

fn teams(projects: Projects) -> DropdownMenu {
    let team = projects.sidebar.team;
    let trigger = row()
        .accessibility_label("Switch team")
        .style_with(|style| style.w(px(150.0)).self_start().px(px(6.0)))
        .child(
            view()
                .size(px(20.0))
                .rounded(px(6.0))
                .items_center()
                .justify_center()
                .bg(AdaptiveColor::new(
                    palette::NEUTRAL.shade(900),
                    palette::BLUE.shade(700),
                ))
                .text_color(palette::WHITE)
                .child(dynamic(move || {
                    toolbar_icon(if team.get() == 1 {
                        TEAM_WAVE
                    } else {
                        TEAM_COMMAND
                    })
                    .scale(0.75)
                })),
        )
        .child(text_line(move || TEAMS[team.get()].0).font_weight(FontWeight::MEDIUM))
        .child(mark(CHEVRON_DOWN).text_color(muted()));
    DropdownMenu::new(
        DropdownMenuTrigger::render(trigger.surface()),
        DropdownMenuContent::new()
            .width(256)
            .placement(Placement::Bottom)
            .child(dropdown_menu_label("Teams", LayoutDirection::Ltr))
            .children(
                TEAMS
                    .into_iter()
                    .enumerate()
                    .map(move |(index, (name, _, _))| {
                        DropdownMenuItem::new(name).on_select(move || team.set(index))
                    }),
            ),
    )
}

fn workspace(projects: Projects, index: usize, workspace: Workspace) -> View {
    let open = move || projects.workspaces.get()[index];
    view()
        .child(
            row()
                .accessibility_label(workspace.label)
                .style_with(|style| style.pr(px(32.0)))
                .child(
                    text(workspace.emoji)
                        .w(px(EMOJI_WIDTH))
                        .flex_shrink_0()
                        .text_sm(),
                )
                .child(text_line(workspace.label).flex_1().min_w(px(0.0)))
                .on_press(move || {
                    projects
                        .workspaces
                        .update(|items| items[index] = !items[index])
                })
                .accessibility_state(move || AccessibilityState {
                    expanded: Some(open()),
                    ..Default::default()
                }),
        )
        .child(when(open, move || {
            sublist().children(
                workspace
                    .pages
                    .map(|(label, emoji)| emoji_item(projects, label, emoji, false)),
            )
        }))
}

fn close_sidebar(state: SidebarPreview) -> View {
    row()
        .accessibility_label("Close sidebar")
        .child(text_line("Close sidebar"))
        .on_press(move || state.close_compact())
        .element_ref(&state.close)
}

fn favorite(projects: Projects, index: usize, compact: bool) -> View {
    let (label, emoji) = FAVORITES[index];
    let hovered = signal(false);
    let focused = signal(false);
    let open = signal(false);
    let more = row()
        .accessibility_label(format!("More actions for {label}"))
        .style_with(|style| style.size(px(20.0)).px_0().justify_center())
        .child(mark(MORE))
        .surface()
        .on_focus(move || focused.set(true))
        .on_blur(move || focused.set(false))
        .opacity(move || {
            if compact || hovered.get() || focused.get() || open.get() {
                1.0_f32
            } else {
                0.0
            }
        });
    let remove = move || projects.favorites.update(|items| items[index] = false);
    let actions = DropdownMenu::new(
        DropdownMenuTrigger::render(more),
        DropdownMenuContent::new()
            .width(224)
            .placement(if compact {
                Placement::Bottom
            } else {
                Placement::Right
            })
            .child(DropdownMenuItem::new("Remove from Favorites").on_select(remove))
            .child(dropdown_menu_separator())
            .child(DropdownMenuItem::new("Copy Link"))
            .child(DropdownMenuItem::new("Open in New Tab"))
            .child(dropdown_menu_separator())
            .child(
                DropdownMenuItem::new("Delete")
                    .destructive()
                    .on_select(remove),
            ),
    )
    .open(open);
    view()
        .relative()
        .on_mouse_enter(move |_: &MouseEvent| hovered.set(true))
        .on_mouse_leave(move |_: &MouseEvent| hovered.set(false))
        .child(emoji_item(projects, label, emoji, true))
        .child(view().absolute().right(px(5.0)).top(px(6.0)).child(actions))
}

fn left(projects: Projects, compact: bool, show_actions: bool) -> View {
    view()
        .test_id("blocks-projects-navigation")
        .role(AccessibilityRole::Navigation)
        .label("Workspace navigation")
        .w(px(if compact && show_actions {
            288.0
        } else {
            256.0
        }))
        .h_full()
        .flex_shrink_0()
        .border_r(px(1.0))
        .border_color(border())
        .bg(sidebar_fill())
        .when(compact, |panel| {
            panel
                .capture_keys(KeyCapture::keys(Keystroke::parse("escape", os())))
                .on_key_down(move |event: &KeyEvent| {
                    if event.key.as_ref() == "Escape" {
                        projects.sidebar.close_compact();
                    }
                })
        })
        .child(compact.then(|| close_sidebar(projects.sidebar)))
        .child(
            view()
                .p_2()
                .gap_2()
                .child(teams(projects))
                .child(view().gap_1().children(MAIN.map(|(label, path)| {
                    let item = nav_item(projects, label, path);
                    item.when(show_actions && label == "Inbox", |item| {
                        item.relative().child(
                            view()
                                .absolute()
                                .right_1()
                                .top(px(6.0))
                                .size(px(20.0))
                                .items_center()
                                .justify_center()
                                .child(text_line("10").text_xs().line_height(px(16.0))),
                        )
                    })
                }))),
        )
        .child(
            scroll().flex_1().min_h(px(0.0)).scrollbar(false).child(
                view()
                    .gap_2()
                    .child(
                        view().p_2().child(group_label("Favorites")).child(
                            view()
                                .gap_1()
                                .children(FAVORITES.into_iter().enumerate().map(
                                    move |(index, (label, emoji))| {
                                        if show_actions {
                                            when(
                                                move || projects.favorites.get()[index],
                                                move || favorite(projects, index, compact),
                                            )
                                            .into_element()
                                        } else {
                                            emoji_item(projects, label, emoji, true).into_element()
                                        }
                                    },
                                ))
                                .child(
                                    row()
                                        .accessibility_label("More favorites")
                                        .child(mark(MORE))
                                        .child(text_line("More").text_color(muted()))
                                        .on_press(move || select(projects, "Favorites")),
                                ),
                        ),
                    )
                    .child(
                        view().p_2().child(group_label("Workspaces")).child(
                            view()
                                .gap_1()
                                .children(
                                    WORKSPACES
                                        .into_iter()
                                        .enumerate()
                                        .map(move |(i, item)| workspace(projects, i, item)),
                                )
                                .child(
                                    row()
                                        .accessibility_label("More workspaces")
                                        .child(mark(MORE))
                                        .child(text_line("More").text_color(muted()))
                                        .on_press(move || select(projects, "Workspaces")),
                                ),
                        ),
                    )
                    .child(
                        view().p_2().gap_1().children(
                            SECONDARY.map(|(label, path)| nav_item(projects, label, path)),
                        ),
                    ),
            ),
        )
}

fn calendar_panel(agenda: bool) -> View {
    const WEEKDAYS: [&str; 7] = ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"];
    const MONTHS: [&str; 12] = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ];
    // The example uses the same fixed civil date as the visual reference.
    let initial = NaiveDate::from_ymd_opt(2026, 12, 7).unwrap_or_default();
    let selected = if agenda {
        "items-center justify-center rounded-lg text-sm aria-selected:bg-neutral-900 dark:aria-selected:bg-blue-700 aria-selected:text-white focus-visible:ring-2 data-outside:text-muted-foreground"
    } else {
        "items-center justify-center rounded-lg text-sm aria-selected:bg-blue-700 aria-selected:text-white focus-visible:ring-2 data-outside:text-muted-foreground"
    };
    view()
        .test_id("blocks-projects-calendar")
        .w_full()
        .items_center()
        .p_3()
        .bg(background())
        .child(
            calendar()
                .default_value(initial)
                .previous_accessibility_label("Previous month")
                .next_accessibility_label("Next month")
                .header_class("h-[32px] mb-4")
                .month_class("w-[231px] gap-2")
                .row_class("gap-0")
                .item_class(selected)
                .render_item(|entry: &CalendarEntry| {
                    use CalendarItemKind::*;
                    let center = || view().items_center().justify_center();
                    match entry.kind {
                        Weekday => center().h(px(18.28125)).child(
                            text(
                                WEEKDAYS
                                    .get(entry.value as usize)
                                    .copied()
                                    .unwrap_or_default(),
                            )
                            .text_xs()
                            .line_height(px(16.0))
                            .text_color(muted()),
                        ),
                        MonthToggle => view().w(px(99.0)).h(px(32.0)).justify_center().child(
                            text(
                                MONTHS
                                    .get(entry.month.saturating_sub(1) as usize)
                                    .copied()
                                    .unwrap_or_default(),
                            )
                            .text_right()
                            .text_sm()
                            .font_weight(FontWeight::MEDIUM)
                            .whitespace_nowrap(),
                        ),
                        YearToggle => view()
                            .w(px(68.0))
                            .h(px(32.0))
                            .pl_1()
                            .justify_center()
                            .child(
                                text(entry.year.to_string())
                                    .text_sm()
                                    .font_weight(FontWeight::MEDIUM)
                                    .whitespace_nowrap(),
                            ),
                        Previous | Next => {
                            center()
                                .size(px(32.0))
                                .child(toolbar_icon(if entry.kind == Previous {
                                    "m15 18-6-6 6-6"
                                } else {
                                    "m9 18 6-6-6-6"
                                }))
                        }
                        Day => center().h(px(33.0)).child(
                            text(entry.value.to_string())
                                .text_sm()
                                .translate_y(px(-7.0)),
                        ),
                        _ => center()
                            .h(px(33.0))
                            .child(text(entry.value.to_string()).text_sm()),
                    }
                }),
        )
}

fn calendar_group(
    projects: Projects,
    group: usize,
    title: &'static str,
    items: &'static [&'static str],
    agenda: bool,
) -> View {
    let open = move || projects.calendar_groups.get()[group];
    let checked_color = if agenda {
        AdaptiveColor::new(palette::NEUTRAL.shade(900), palette::BLUE.shade(700))
    } else {
        palette::BLUE.shade(700).into()
    };
    view()
        .px_2()
        .child(
            row()
                .accessibility_label(title)
                .child(text_line(title).flex_1())
                .child(dynamic(move || {
                    mark(if open() { CHEVRON_DOWN } else { CHEVRON })
                }))
                .on_press(move || {
                    projects
                        .calendar_groups
                        .update(|groups| groups[group] = !groups[group])
                })
                .accessibility_state(move || AccessibilityState {
                    expanded: Some(open()),
                    ..Default::default()
                }),
        )
        .child(when(open, move || {
            view().gap_1().children(
                items
                    .iter()
                    .copied()
                    .enumerate()
                    .map(move |(index, label)| {
                        let checked = move || projects.calendars.get()[group][index];
                        row()
                            .accessibility_label(label)
                            .child(
                                view()
                                    .size(px(16.0))
                                    .flex_shrink_0()
                                    .rounded(px(3.0))
                                    .border(px(1.0))
                                    .border_color(border())
                                    .items_center()
                                    .justify_center()
                                    .text_color(palette::WHITE)
                                    .style_when(checked, move |style| {
                                        style.bg(checked_color).border_color(checked_color)
                                    })
                                    .child(when(checked, || {
                                        toolbar_icon("m5 12 4 4L19 6").size(px(12.0)).into_element()
                                    })),
                            )
                            .child(text_line(label))
                            .on_press(move || {
                                projects
                                    .calendars
                                    .update(|sets| sets[group][index] = !sets[group][index])
                            })
                            .role(AccessibilityRole::Checkbox)
                            .accessibility_state(move || AccessibilityState {
                                checked: Some(if checked() {
                                    Checked::True
                                } else {
                                    Checked::False
                                }),
                                ..Default::default()
                            })
                    }),
            )
        }))
}

fn calendar_navigation(projects: Projects, agenda: bool, compact: bool) -> View {
    view()
        .test_id(if agenda {
            "blocks-agenda-navigation"
        } else {
            "blocks-projects-right"
        })
        .w(px(if compact { 288.0 } else { 256.0 }))
        .h_full()
        .flex_shrink_0()
        .when(agenda, |panel| {
            panel
                .role(AccessibilityRole::Navigation)
                .label("Calendar navigation")
                .border_r(px(1.0))
        })
        .when(!agenda, |panel| panel.border_l(px(1.0)))
        .border_color(border())
        .bg(sidebar_fill())
        .when(compact, |panel| {
            panel
                .capture_keys(KeyCapture::keys(Keystroke::parse("escape", os())))
                .on_key_down(move |event: &KeyEvent| {
                    if event.key.as_ref() == "Escape" {
                        projects.sidebar.close_compact();
                    }
                })
        })
        .child(compact.then(|| close_sidebar(projects.sidebar)))
        .child(
            view()
                .h(px(64.0))
                .flex_shrink_0()
                .p_2()
                .border_b(px(1.0))
                .border_color(border())
                .child(account_menu(projects.sidebar, false, true)),
        )
        .child(
            scroll().flex_1().min_h(px(0.0)).scrollbar(false).child(
                view()
                    .gap_2()
                    .py_2()
                    .child(calendar_panel(agenda).mb(px(8.0)))
                    .children(CALENDARS.into_iter().enumerate().map(
                        move |(index, (title, items))| {
                            view()
                                .border_t(px(1.0))
                                .border_color(border())
                                .pt_2()
                                .child(calendar_group(projects, index, title, items, agenda))
                        },
                    ))
                    .child(agenda.then(|| view().h(px(1.0)).w_full().bg(border())))
                    .child(when(projects.extra_calendar, || {
                        view().px_4().child(text_line("Untitled calendar"))
                    })),
            ),
        )
        .child(
            view().p_2().child(
                row()
                    .accessibility_label("New Calendar")
                    .child(toolbar_icon(PLUS))
                    .child(text_line("New Calendar"))
                    .on_press(move || projects.extra_calendar.set(true)),
            ),
        )
}

#[derive(Clone, Copy, PartialEq)]
pub(in crate::blocks::gallery) enum Layout {
    PageActions,
    Calendar,
    Split,
}

impl Layout {
    pub(in crate::blocks::gallery) fn from_id(id: &str) -> Option<Self> {
        match id {
            "sidebar-10" => Some(Self::PageActions),
            "sidebar-12" => Some(Self::Calendar),
            "sidebar-15" => Some(Self::Split),
            _ => None,
        }
    }
}

fn project_content(
    variant: Layout,
    nav_visible: impl Fn() -> bool + Copy + 'static,
    compact: impl Fn() -> bool + Copy + 'static,
    width: impl Fn() -> f32 + Copy + 'static,
    height: impl Fn() -> f32 + Copy + 'static,
) -> impl IntoElement {
    if variant == Layout::PageActions {
        return view()
            .test_id("blocks-projects-content")
            .flex_1()
            .min_h(px(0.0))
            .items_center()
            .px_4()
            .py(px(40.0))
            .gap_4()
            .child(
                view()
                    .w_full()
                    .max_w(px(768.0))
                    .flex_shrink_0()
                    .h(move || {
                        let inner = (height() - 136.0).max(0.0);
                        px((inner - 16.0).max(0.0) * 96.0 / (inner + 96.0))
                    })
                    .style_with(placeholder_style),
            )
            .child(
                view()
                    .w_full()
                    .max_w(px(768.0))
                    .flex_1()
                    .style_with(placeholder_style),
            )
            .into_element();
    }
    let scroll = scroll()
        .flex_1()
        .min_h(px(0.0))
        .scrollbar(false)
        .test_id("blocks-projects-content");
    if variant == Layout::Calendar {
        scroll
            .child(view().p_4().gap_4().child(dynamic(move || {
                let columns = if compact() { 1 } else { 5 };
                let available = width() - if nav_visible() { 256.0 } else { 0.0 } - 32.0;
                let tile_size =
                    px(((available - 16.0 * (columns - 1) as f32) / columns as f32).max(0.0));
                view().gap_4().children((0..20 / columns).map(move |_| {
                    view()
                        .flex_row()
                        .gap_4()
                        .children((0..columns).map(move |_| {
                            view()
                                .flex_1()
                                .min_w(px(0.0))
                                .h(tile_size)
                                .style_with(placeholder_style)
                        }))
                }))
            })))
            .into_element()
    } else {
        scroll
            .child(view().items_center().p_4().gap_4().children(
                [view().h(px(96.0)), view().h(move || px(height()))].map(|tile| {
                    tile.w_full()
                        .max_w(px(768.0))
                        .rounded(px(14.0))
                        .bg(crate::gallery_colors::placeholder())
                }),
            ))
            .into_element()
    }
}

pub(in crate::blocks::gallery) fn preview(
    variant: Layout,
    width: impl Fn() -> f32 + Copy + 'static,
    height: impl Fn() -> f32 + Copy + 'static,
) -> View {
    let agenda = variant == Layout::Calendar;
    let show_actions = variant == Layout::PageActions;
    let actions = page_actions::PageActions::new(show_actions);
    let projects = Projects {
        sidebar: SidebarPreview::new(),
        title: signal(if agenda { "October 2024" } else { PROJECT }),
        workspaces: signal([false; 5]),
        favorites: signal([true; FAVORITES.len()]),
        calendar_groups: signal([true, false, false]),
        calendars: signal([[true, true, false]; 3]),
        extra_calendar: signal(false),
    };
    projects.sidebar.current.set("Home");
    let compact = move || width() < 768.0;
    effect(move || {
        if !compact() {
            projects.sidebar.compact_open.set(false);
        }
    });
    let overlay = move || compact() && projects.sidebar.compact_open.get();
    let nav_visible = move || !compact() && projects.sidebar.desktop_open.get();
    let navigation = move |compact| {
        if agenda {
            calendar_navigation(projects, true, compact)
        } else {
            left(projects, compact, show_actions)
        }
    };
    view()
        .test_id("blocks-projects-fixture")
        .w_full()
        .h(move || px(height()))
        .relative()
        .overflow_hidden()
        .flex_row()
        .font_family(GEIST)
        .bg(background())
        .text_color(foreground())
        .child(when(nav_visible, move || navigation(false)))
        .child(
            view()
                .flex_1()
                .min_w(px(0.0))
                .accessibility_elements_hidden(overlay)
                .child(
                    view()
                        .test_id("blocks-projects-header")
                        .h(px(if agenda { 64.0 } else { 56.0 }))
                        .flex_shrink_0()
                        .flex_row()
                        .items_center()
                        .px_3()
                        .gap_2()
                        .when(agenda, |view| view.border_b(px(1.0)).border_color(border()))
                        .child(
                            nav_button()
                                .accessibility_label("Toggle sidebar")
                                .child(mark(TOGGLE))
                                .style_with(|style| style.size(px(28.0)).px_0().justify_center())
                                .on_press(move || {
                                    actions.open.set(false);
                                    if compact() {
                                        projects.sidebar.compact_open.set(true);
                                        projects.sidebar.focus(projects.sidebar.close);
                                    } else {
                                        projects.sidebar.desktop_open.update(|open| *open = !*open);
                                    }
                                })
                                .element_ref(&projects.sidebar.trigger)
                                .focusable(move || !overlay())
                                .accessibility_state(move || AccessibilityState {
                                    expanded: Some(if compact() {
                                        overlay()
                                    } else {
                                        projects.sidebar.desktop_open.get()
                                    }),
                                    ..Default::default()
                                }),
                        )
                        .child(
                            view()
                                .w(px(1.0))
                                .h(px(16.0))
                                .mr_2()
                                .flex_shrink_0()
                                .bg(border()),
                        )
                        .child(if show_actions {
                            view()
                                .flex_1()
                                .min_w(px(0.0))
                                .child(
                                    text_line(move || projects.title.get())
                                        .min_w(px(0.0))
                                        .style_when(compact, move |style| {
                                            style.max_w(px((width() - 173.0).max(0.0)))
                                        })
                                        .test_id("blocks-projects-current-page"),
                                )
                                .into_element()
                        } else {
                            text_line(move || projects.title.get())
                                .min_w(px(0.0))
                                .test_id("blocks-projects-current-page")
                                .into_element()
                        })
                        .child(show_actions.then(|| actions.controls(projects, compact, overlay))),
                )
                .child(project_content(
                    variant,
                    nav_visible,
                    compact,
                    width,
                    height,
                )),
        )
        .child(when(
            move || variant == Layout::Split && width() >= 1024.0,
            move || calendar_navigation(projects, false, false),
        ))
        .child(when(
            move || show_actions && actions.open.get(),
            move || actions.panel(projects, width, height),
        ))
        .child(when(overlay, move || {
            view()
                .absolute()
                .inset_0()
                .flex_row()
                .child(navigation(true))
                .child(
                    view()
                        .flex_1()
                        .bg(palette::BLACK.opacity(0.5))
                        .on_press(move || projects.sidebar.close_compact())
                        .accessibility_elements_hidden(true),
                )
        }))
}

// Sample project names and emoji from the upstream Blocks registry.
const FAVORITES: [(&str, &str); 10] = [
    ("Project Management & Task Tracking", "📊"),
    ("Family Recipe Collection & Meal Planning", "🍳"),
    ("Fitness Tracker & Workout Routines", "💪"),
    ("Book Notes & Reading List", "📚"),
    ("Sustainable Gardening Tips & Plant Care", "🌱"),
    ("Language Learning Progress & Resources", "🗣️"),
    ("Home Renovation Ideas & Budget Tracker", "🏠"),
    ("Personal Finance & Investment Portfolio", "💰"),
    ("Movie & TV Show Watchlist with Reviews", "🎬"),
    ("Daily Habit Tracker & Goal Setting", "✅"),
];

#[derive(Clone, Copy)]
struct Workspace {
    label: &'static str,
    emoji: &'static str,
    pages: [(&'static str, &'static str); 3],
}

const WORKSPACES: [Workspace; 5] = [
    Workspace {
        label: "Personal Life Management",
        emoji: "🏠",
        pages: [
            ("Daily Journal & Reflection", "📔"),
            ("Health & Wellness Tracker", "🍏"),
            ("Personal Growth & Learning Goals", "🌟"),
        ],
    },
    Workspace {
        label: "Professional Development",
        emoji: "💼",
        pages: [
            ("Career Objectives & Milestones", "🎯"),
            ("Skill Acquisition & Training Log", "🧠"),
            ("Networking Contacts & Events", "🤝"),
        ],
    },
    Workspace {
        label: "Creative Projects",
        emoji: "🎨",
        pages: [
            ("Writing Ideas & Story Outlines", "✍️"),
            ("Art & Design Portfolio", "🖼️"),
            ("Music Composition & Practice Log", "🎵"),
        ],
    },
    Workspace {
        label: "Home Management",
        emoji: "🏡",
        pages: [
            ("Household Budget & Expense Tracking", "💰"),
            ("Home Maintenance Schedule & Tasks", "🔧"),
            ("Family Calendar & Event Planning", "📅"),
        ],
    },
    Workspace {
        label: "Travel & Adventure",
        emoji: "🧳",
        pages: [
            ("Trip Planning & Itineraries", "🗺️"),
            ("Travel Bucket List & Inspiration", "🌎"),
            ("Travel Journal & Photo Gallery", "📸"),
        ],
    },
];
