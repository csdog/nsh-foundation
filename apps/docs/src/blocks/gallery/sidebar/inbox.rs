use components::{input::input, switch::switch};
use nsh_core::{AccessibilityCurrent, keyboard::KeyCapture, keymap::Keystroke, prelude::*};

use super::{
    CHEVRON, SidebarPreview, TOGGLE, account_menu, background, border, foreground, highlight, mark,
    nav_button, sidebar_fill, text_line,
};
use crate::blocks::gallery::{GEIST, muted, toolbar_icon};

const BRAND: &str = "M9 7V6a2 2 0 1 0-2 2h10a2 2 0 1 0-2-2v12a2 2 0 1 0 2-2H7a2 2 0 1 0 2 2V7";
const FOLDERS: [(&str, &str); 5] = [
    (
        "Inbox",
        "M4.5 4h15l2.5 8v6a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1v-6l2.5-8z M2 12h5l2 3h6l2-3h5",
    ),
    (
        "Drafts",
        "M6 3h8l4 4v13a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z M14 3v5h4",
    ),
    ("Sent", "m22 2-7 20-4-9-9-4 20-7Z M22 2 11 13"),
    (
        "Junk",
        "M4 9h16v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z M3 4h18v5H3z m7 9 4 4m0-4-4 4",
    ),
    (
        "Trash",
        "M4 6h16 M9 6V4h6v2 M6 6l1 14h10l1-14 M10 10v6m4-6v6",
    ),
];

#[derive(Clone, Copy)]
struct Mail {
    name: &'static str,
    subject: &'static str,
    date: &'static str,
    teaser: &'static str,
}

#[derive(Clone, Copy)]
struct Inbox {
    sidebar: SidebarPreview,
    folder: Signal<&'static str>,
    selected: Signal<Option<usize>>,
    query: Signal<String>,
}

fn mail_row(inbox: Inbox, index: usize, mail: Mail) -> View {
    view()
        .role(AccessibilityRole::Button)
        .label(format!("{}: {}", mail.name, mail.subject))
        .focusable(true)
        .h(px(116.0))
        .p_4()
        .gap_2()
        .border_b(px(if index == MAILS.len() - 1 { 0.0 } else { 1.0 }))
        .border_color(border())
        .hover(|style| style.bg(highlight()))
        .focus_visible(|style| style.ring(px(2.0)).ring_color(muted()))
        .style_when(
            move || inbox.selected.get() == Some(index),
            |style| style.bg(highlight()),
        )
        .on_press(move || inbox.selected.set(Some(index)))
        .child(
            view()
                .flex_row()
                .items_center()
                .justify_between()
                .gap_2()
                .child(text_line(mail.name).line_height(px(17.5)))
                .child(text_line(mail.date).text_xs().line_height(px(16.0))),
        )
        .child(
            text_line(mail.subject)
                .font_weight(FontWeight::MEDIUM)
                .line_height(px(17.5)),
        )
        .child(
            text(mail.teaser)
                .w_full()
                .max_w(px(260.0))
                .text_xs()
                .line_height(px(16.0))
                .number_of_lines(2),
        )
}

fn inbox_panel(inbox: Inbox, mobile: bool) -> View {
    view()
        .test_id("blocks-inbox-message-list")
        .w(move || px(if mobile { 0.0 } else { 300.0 }))
        .flex_1()
        .min_w(px(0.0))
        .child(
            view()
                .p_4()
                .gap(px(14.0))
                .border_b(px(1.0))
                .border_color(border())
                .child(
                    view()
                        .flex_row()
                        .items_center()
                        .justify_between()
                        .child(
                            text(move || inbox.folder.get())
                                .text_base()
                                .line_height(px(24.0))
                                .font_weight(FontWeight::MEDIUM),
                        )
                        .child(
                            view()
                                .flex_row()
                                .items_center()
                                .gap_2()
                                .child(text_line("Unreads"))
                                .child(switch().accessibility_label("Unreads").surface()),
                        ),
                )
                .child(
                    input()
                        .label("Search messages")
                        .placeholder("Type to search...")
                        .value(inbox.query)
                        .on_change(move |value: &str| inbox.query.set(value.into()))
                        .style_with(|style| {
                            style
                                .h(px(32.0))
                                .rounded(px(8.0))
                                .px(px(12.0))
                                .font_family(GEIST)
                                .bg(AdaptiveColor::new(rgb(0xffffff), rgb(0x212121)))
                                .border_color(AdaptiveColor::new(rgb(0xe5e5e5), rgb(0x424242)))
                        }),
                ),
        )
        .child(
            scroll()
                .flex_1()
                .min_h(px(0.0))
                .scrollbar(false)
                .child(dynamic(move || {
                    let query = inbox.query.get().trim().to_lowercase();
                    view().py_2().children(
                        MAILS
                            .iter()
                            .copied()
                            .enumerate()
                            .filter(|(_, mail)| {
                                [mail.name, mail.subject, mail.teaser]
                                    .iter()
                                    .any(|value| value.to_lowercase().contains(&query))
                            })
                            .map(|(index, mail)| mail_row(inbox, index, mail)),
                    )
                })),
        )
}

fn rail(inbox: Inbox, mobile: bool) -> View {
    view()
        .test_id("blocks-inbox-rail")
        .role(AccessibilityRole::Navigation)
        .label("Mail folders")
        .w(px(49.0))
        .flex_shrink_0()
        .border_r(px(1.0))
        .border_color(border())
        .p_2()
        .child(
            view()
                .size(px(32.0))
                .rounded(px(8.0))
                .items_center()
                .justify_center()
                .bg(rgb(0x1847e6))
                .text_color(rgb(0xffffff))
                .child(toolbar_icon(BRAND)),
        )
        .child(
            view()
                .flex_1()
                .pt_4()
                .gap_1()
                .children(FOLDERS.map(|(folder, icon)| {
                    let selected = move || inbox.folder.get() == folder;
                    nav_button()
                        .accessibility_label(folder)
                        .child(toolbar_icon(icon))
                        .style_with(|style| {
                            style
                                .size(px(32.0))
                                .rounded(px(8.0))
                                .px_0()
                                .justify_center()
                        })
                        .on_press(move || {
                            inbox.folder.set(folder);
                            inbox.selected.set(None);
                            inbox.sidebar.desktop_open.set(true);
                        })
                        .style_when(selected, |style| style.bg(highlight()))
                        .accessibility_state(move || AccessibilityState {
                            current: selected().then_some(AccessibilityCurrent::Page),
                            ..Default::default()
                        })
                })),
        )
        .child(account_menu(inbox.sidebar, true, mobile))
}

fn sidebars(inbox: Inbox, mobile: bool) -> View {
    view()
        .w(move || {
            px(if mobile {
                320.0
            } else if inbox.sidebar.desktop_open.get() {
                350.0
            } else {
                49.0
            })
        })
        .h_full()
        .flex_shrink_0()
        .flex_row()
        .bg(sidebar_fill())
        .border_r(px(1.0))
        .border_color(border())
        .when(mobile, |panel| {
            panel
                .capture_keys(KeyCapture::keys(Keystroke::parse("escape", os())))
                .on_key_down(move |event: &KeyEvent| {
                    if event.key.as_ref() == "Escape" {
                        inbox.sidebar.close_compact();
                    }
                })
        })
        .child(rail(inbox, mobile))
        .child(when(
            move || mobile || inbox.sidebar.desktop_open.get(),
            move || inbox_panel(inbox, mobile),
        ))
}

pub(in crate::blocks::gallery) fn preview(
    width: impl Fn() -> f32 + Copy + 'static,
    height: impl Fn() -> f32 + Copy + 'static,
) -> View {
    let inbox = Inbox {
        sidebar: SidebarPreview::new(),
        folder: signal("Inbox"),
        selected: signal(None),
        query: signal(String::new()),
    };
    let mobile = move || width() < 768.0;
    effect(move || {
        if !mobile() {
            inbox.sidebar.compact_open.set(false);
        }
    });
    let overlay = move || mobile() && inbox.sidebar.compact_open.get();
    view()
        .test_id("blocks-inbox-fixture")
        .w_full()
        .h(move || px(height()))
        .relative()
        .overflow_hidden()
        .flex_row()
        .font_family(GEIST)
        .bg(background())
        .text_color(foreground())
        .child(when(move || !mobile(), move || sidebars(inbox, false)))
        .child(
            view()
                .flex_1()
                .min_w(px(0.0))
                .accessibility_elements_hidden(overlay)
                .child(
                    view()
                        .h(px(61.0))
                        .flex_shrink_0()
                        .flex_row()
                        .items_center()
                        .gap_2()
                        .pl(px(12.0))
                        .pr(px(16.0))
                        .border_b(px(1.0))
                        .border_color(border())
                        .child(
                            nav_button()
                                .accessibility_label("Toggle sidebar")
                                .child(mark(TOGGLE))
                                .style_with(|style| style.size(px(28.0)).px_0().justify_center())
                                .on_press(move || {
                                    if mobile() {
                                        inbox.sidebar.compact_open.set(true);
                                        inbox.sidebar.focus(inbox.sidebar.close);
                                    } else {
                                        inbox.sidebar.desktop_open.update(|open| *open = !*open);
                                    }
                                })
                                .element_ref(&inbox.sidebar.trigger)
                                .focusable(move || !overlay())
                                .accessibility_state(move || AccessibilityState {
                                    expanded: Some(if mobile() {
                                        overlay()
                                    } else {
                                        inbox.sidebar.desktop_open.get()
                                    }),
                                    ..Default::default()
                                }),
                        )
                        .child(view().w(px(1.0)).h(px(16.0)).mr_2().bg(border()))
                        .child(when(
                            move || !mobile(),
                            || {
                                view()
                                    .flex_row()
                                    .items_center()
                                    .gap_2()
                                    .child(text_line("All Inboxes").text_color(muted()))
                                    .child(mark(CHEVRON).text_color(muted()))
                            },
                        ))
                        .child(
                            text_line(move || inbox.folder.get())
                                .test_id("blocks-inbox-current-folder"),
                        ),
                )
                .child(
                    scroll()
                        .flex_1()
                        .min_h(px(0.0))
                        .scrollbar(false)
                        .test_id("blocks-inbox-content")
                        .child(view().p_4().gap_4().children((0..24).map(|_| {
                            view()
                                .w_full()
                                .h(px(48.0))
                                .rounded(px(8.0))
                                .bg(AdaptiveColor::new(rgb(0xfafafa), rgb(0x181818)))
                        }))),
                ),
        )
        .child(when(overlay, move || {
            view()
                .absolute()
                .inset_0()
                .flex_row()
                .child(
                    view()
                        .w(px(320.0))
                        .h_full()
                        .bg(sidebar_fill())
                        .child(
                            nav_button()
                                .accessibility_label("Close sidebar")
                                .child(text_line("Close sidebar"))
                                .on_press(move || inbox.sidebar.close_compact())
                                .element_ref(&inbox.sidebar.close),
                        )
                        .child(view().flex_1().min_h(px(0.0)).child(sidebars(inbox, true))),
                )
                .child(
                    view()
                        .flex_1()
                        .bg(rgb(0x000000).opacity(0.5))
                        .on_press(move || inbox.sidebar.close_compact())
                        .accessibility_elements_hidden(true),
                )
        }))
}

// Sample messages from the upstream Blocks registry.
const MAILS: [Mail; 10] = [
    Mail {
        name: "William Smith",
        subject: "Meeting Tomorrow",
        date: "09:34 AM",
        teaser: "Hi team, just a reminder about our meeting tomorrow at 10 AM.\nPlease come prepared with your project updates.",
    },
    Mail {
        name: "Alice Smith",
        subject: "Re: Project Update",
        date: "Yesterday",
        teaser: "Thanks for the update. The progress looks great so far.\nLet's schedule a call to discuss the next steps.",
    },
    Mail {
        name: "Bob Johnson",
        subject: "Weekend Plans",
        date: "2 days ago",
        teaser: "Hey everyone! I'm thinking of organizing a team outing this weekend.\nWould you be interested in a hiking trip or a beach day?",
    },
    Mail {
        name: "Emily Davis",
        subject: "Re: Question about Budget",
        date: "2 days ago",
        teaser: "I've reviewed the budget numbers you sent over.\nCan we set up a quick call to discuss some potential adjustments?",
    },
    Mail {
        name: "Michael Wilson",
        subject: "Important Announcement",
        date: "1 week ago",
        teaser: "Please join us for an all-hands meeting this Friday at 3 PM.\nWe have some exciting news to share about the company's future.",
    },
    Mail {
        name: "Sarah Brown",
        subject: "Re: Feedback on Proposal",
        date: "1 week ago",
        teaser: "Thank you for sending over the proposal. I've reviewed it and have some thoughts.\nCould we schedule a meeting to discuss my feedback in detail?",
    },
    Mail {
        name: "David Lee",
        subject: "New Project Idea",
        date: "1 week ago",
        teaser: "I've been brainstorming and came up with an interesting project concept.\nDo you have time this week to discuss its potential impact and feasibility?",
    },
    Mail {
        name: "Olivia Wilson",
        subject: "Vacation Plans",
        date: "1 week ago",
        teaser: "Just a heads up that I'll be taking a two-week vacation next month.\nI'll make sure all my projects are up to date before I leave.",
    },
    Mail {
        name: "James Martin",
        subject: "Re: Conference Registration",
        date: "1 week ago",
        teaser: "I've completed the registration for the upcoming tech conference.\nLet me know if you need any additional information from my end.",
    },
    Mail {
        name: "Sophia White",
        subject: "Team Dinner",
        date: "1 week ago",
        teaser: "To celebrate our recent project success, I'd like to organize a team dinner.\nAre you available next Friday evening? Please let me know your preferences.",
    },
];
