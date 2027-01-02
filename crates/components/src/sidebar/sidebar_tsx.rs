//! Native Shell TSX bindings.
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct SidebarProps {
    pub items: Prop<Vec<SharedString>>,
    pub open: Prop<Option<bool>>,
    #[prop(default)]
    pub rtl: Prop<bool>,
    /// Enable Mod+B only for a single app-level sidebar.
    #[prop(default)]
    pub shortcut: Prop<bool>,
    pub children: Prop<Children>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum SidebarEvent {
    #[args(index)]
    Select(u32),
    #[args(open)]
    OpenChange(bool),
}

/// Responsive Foundation sidebar with an icon rail and a mobile sheet.
#[component]
pub fn Sidebar(props: SidebarProps, cx: Scope<SidebarEvent>) -> impl IntoElement {
    use crate::sidebar::{
        Sidebar, SidebarCollapsible, SidebarProvider, SidebarSide, SidebarState, SidebarTrigger,
        sidebar_content, sidebar_inset,
    };
    use nsh_core::element::LayoutDirection;
    let initial = props.open.get();
    SidebarProvider::new(move |state: SidebarState| {
        // Register the opener before even an initially open mobile sheet,
        // so controlled and trigger-driven closes restore the same focus.
        let trigger = SidebarTrigger::new(state);
        if state.is_mobile() && initial == Some(true) {
            state.toggle();
        }
        let previous = stored(None::<(bool, bool)>);
        effect(move || {
            let mobile = state.is_mobile();
            let active = if mobile {
                state.open_mobile
            } else {
                state.open
            };
            let actual = active.get();
            let requested = props.open.get();
            // Only internal actions request a parent update. Initial state,
            // breakpoint changes and prop writes must not echo back to JS.
            let desired = requested.unwrap_or(actual);
            let last = previous.replace(Some((mobile, desired)));
            if last.is_some_and(|(was_mobile, was_open)| was_mobile == mobile && was_open != actual)
            {
                cx.emit(SidebarEvent::OpenChange(actual));
            }
            if actual != desired {
                state.toggle();
            }
        });
        let main = sidebar_inset().child(trigger).child(props.children);
        let rtl = props.rtl.get();
        let sidebar = Sidebar::new(state, move |parts| {
            view().size_full().child(sidebar_content(dynamic(move || {
                view()
                    .gap_1()
                    .children(props.items.get().into_iter().enumerate().map(
                        move |(index, label)| {
                            let icon = label.chars().next().unwrap_or_default().to_string();
                            view()
                                .flex_row()
                                .items_center()
                                .gap_2()
                                .p_2()
                                .role(AccessibilityRole::Button)
                                .focusable(true)
                                .focus_visible(|style| {
                                    style.ring(px(2.)).ring_color(nsh_base::theme().ring)
                                })
                                .label(label.clone())
                                .child(text(icon).text_sm())
                                .child(parts.expanded_only(text(label).text_sm()))
                                .on_press(move || {
                                    if state.is_mobile() && state.open_mobile.get_untracked() {
                                        state.toggle();
                                    }
                                    cx.emit(SidebarEvent::Select(index as u32));
                                })
                        },
                    ))
            })))
        })
        .widths(200., 260., 48.)
        .rail(true)
        .collapsible(SidebarCollapsible::Icon)
        .side(if rtl {
            SidebarSide::Right
        } else {
            SidebarSide::Left
        })
        .direction(if rtl {
            LayoutDirection::Rtl
        } else {
            LayoutDirection::Ltr
        });
        view()
            .w_full()
            .h(px(420.))
            .overflow_hidden()
            .child(sidebar.layout(main))
    })
    .default_open(initial.unwrap_or(true))
    .shortcut(props.shortcut.get())
}

pub fn register(registry: &mut Registry) {
    registry.register::<Sidebar>();
}
