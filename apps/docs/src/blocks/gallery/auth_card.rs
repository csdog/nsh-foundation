use super::{Button, ButtonVariant, GEIST, background, foreground, input, muted};
use nsh_core::{AutoFill, element::StyleRefinement, prelude::*};

fn card_style(style: StyleRefinement) -> StyleRefinement {
    style
        .w_full()
        .max_w(px(384.0))
        .p(px(24.0))
        .gap(px(24.0))
        .rounded(px(14.0))
        .border(px(1.0))
        .border_color(AdaptiveColor::new(rgb(0xe5e5e5), rgb(0x2e2e2e)))
        .bg(AdaptiveColor::new(rgb(0xffffff), rgb(0x171717)))
        .font_family(GEIST)
        .text_color(foreground())
}

fn control_style(style: StyleRefinement) -> StyleRefinement {
    style
        .h(px(36.0))
        .rounded(px(8.0))
        .bg(AdaptiveColor::new(rgb(0xffffff), rgb(0x212121)))
        .border_color(AdaptiveColor::new(rgb(0xe5e5e5), rgb(0x424242)))
}

fn hint(message: &'static str) -> Text {
    text(message)
        .text_sm()
        .line_height(px(21.0))
        .text_color(muted())
}

fn local_action(
    label: &'static str,
    underlined: bool,
    message: &'static str,
    status: Signal<&'static str>,
) -> View {
    view()
        .role(AccessibilityRole::Button)
        .label(label)
        .focusable(true)
        .rounded(px(2.0))
        .focus_visible(|style| style.ring(px(2.0)).ring_color(muted()))
        .on_press(move || status.set(message))
        .child(
            text(label)
                .text_sm()
                .line_height(px(20.0))
                .when(underlined, |label| {
                    label.underline().underline_offset(px(4.0))
                }),
        )
}

pub(super) fn preview(signup: bool, width: impl Fn() -> f32 + Copy + 'static) -> View {
    let email = signal(String::new());
    let name = signal(String::new());
    let password = signal(String::new());
    let confirm = signal(String::new());
    let status = signal("");
    let mobile = move || width() < 768.0;
    let submit = move || {
        let valid_email = email.with(|value| {
            value.trim().split_once('@').is_some_and(|(local, domain)| {
                !local.is_empty() && !domain.is_empty() && !domain.contains('@')
            })
        });
        let message = if !valid_email || password.with(|value| value.is_empty()) {
            "Enter an email and password."
        } else if signup && name.with(|value| value.trim().is_empty()) {
            "Enter your full name."
        } else if signup && password.with(|value| value.chars().count() < 8) {
            "Use at least 8 characters for the password."
        } else if signup && password.get() != confirm.get() {
            "The passwords must match."
        } else {
            password.set(String::new());
            confirm.set(String::new());
            "Demo complete. No credentials were sent."
        };
        status.set(message);
    };
    let field = |label: &'static str, placeholder: &'static str, value: Signal<String>, masked| {
        view()
            .gap_3()
            .child(
                view()
                    .flex_row()
                    .flex_wrap()
                    .items_center()
                    .justify_between()
                    .child(
                        text(label)
                            .text_sm()
                            .line_height(px(19.25))
                            .font_weight(FontWeight::MEDIUM),
                    )
                    .child((!signup && masked).then(|| {
                        local_action(
                            "Forgot your password?",
                            false,
                            "Password recovery is unavailable in this preview.",
                            status,
                        )
                    })),
            )
            .child(
                input()
                    .masked(masked)
                    .auto_fill(AutoFill::Off)
                    .auto_correct(false)
                    .auto_capitalize(AutoCapitalize::None)
                    .label(label)
                    .placeholder(placeholder)
                    .value(value)
                    .on_change(move |next: &str| value.set(next.into()))
                    .on_submit(move |_: &str| submit())
                    .style_with(move |style| {
                        control_style(style)
                            .px(px(12.0))
                            .font_family(GEIST)
                            .text_size(move || px(if mobile() { 16.0 } else { 14.0 }))
                            .placeholder_color(muted())
                            .text_color(foreground())
                    }),
            )
    };
    let description = if signup {
        "Enter your information below to create your account"
    } else {
        "Enter your email below to login to your account"
    };
    let submit_button = Button::new(if signup { "Create Account" } else { "Login" })
        .radius(8.0)
        .style_with(|style| {
            style
                .h(px(36.0))
                .bg(AdaptiveColor::new(rgb(0x000000), rgb(0xe5e5e5)))
                .text_color(AdaptiveColor::new(rgb(0xffffff), rgb(0x171717)))
        })
        .on_press(submit);
    let provider_button = Button::new(if signup {
        "Sign up with Google"
    } else {
        "Login with Google"
    })
    .variant(ButtonVariant::Outline)
    .radius(8.0)
    .style_with(control_style)
    .style_with(|style| style.text_color(foreground()))
    .on_press(move || status.set("This preview does not connect to Google."));

    view()
        .w_full()
        .items_center()
        .justify_center()
        .px(move || px(if mobile() { 24.0 } else { 40.0 }))
        .bg(background())
        .child(
            view()
                .test_id("blocks-auth-card")
                .style_with(card_style)
                .child(
                    view().gap_2()
                        .child(text(if signup { "Create an account" } else { "Login to your account" })
                            .text_base().line_height(px(16.0)).font_weight(FontWeight::SEMIBOLD))
                        .child(hint(description).line_height(px(20.0))),
                )
                .child(
                    view()
                        .gap(px(28.0))
                        .child(signup.then(|| field("Full Name", "John Doe", name, false)))
                        .child(field("Email", "m@example.com", email, false)
                            .child(signup.then(|| hint("We'll use this to contact you. We will not share your email with anyone else."))))
                        .child(field("Password", "", password, true)
                            .child(signup.then(|| hint("Must be at least 8 characters long."))))
                        .child(signup.then(|| field("Confirm Password", "", confirm, true)
                            .child(hint("Please confirm your password."))))
                        .child(
                            view()
                                .gap_3()
                                .child(submit_button)
                                .child(provider_button)
                                .child(
                                    view()
                                        .flex_row()
                                        .flex_wrap()
                                        .justify_center()
                                        .items_center()
                                        .gap_1()
                                        .child(hint(if signup { "Already have an account?" } else { "Don't have an account?" }))
                                        .child(local_action(
                                            if signup { "Sign in" } else { "Sign up" },
                                            true,
                                            "Account navigation is unavailable in this preview.",
                                            status,
                                        )),
                                )
                                .child(when(
                                    move || !status.get().is_empty(),
                                    move || view().role(AccessibilityRole::Alert)
                                        .child(text(move || status.get()).text_sm()),
                                )),
                        ),
                ),
        )
}
