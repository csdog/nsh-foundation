use super::{
    Button, ButtonVariant, GEIST, background, border, foreground, input, muted, toolbar_icon,
};
use nsh_core::{AutoFill, ResizeMode, SvgPaint, element::StyleRefinement, prelude::*};

#[derive(Clone, Copy, PartialEq)]
pub(super) enum AuthExample {
    LoginCard,
    SignupCard,
    LoginSplit,
    SignupSplit,
}

impl AuthExample {
    pub(super) fn from_id(id: &str) -> Option<Self> {
        match id {
            "login-01" => Some(Self::LoginCard),
            "signup-01" => Some(Self::SignupCard),
            "login-02" => Some(Self::LoginSplit),
            "signup-02" => Some(Self::SignupSplit),
            _ => None,
        }
    }

    pub(super) fn preview(self, width: impl Fn() -> f32 + Copy + 'static) -> View {
        let signup = matches!(self, Self::SignupCard | Self::SignupSplit);
        let split = matches!(self, Self::LoginSplit | Self::SignupSplit);
        let mobile = move || width() < 768.0;
        let padding = move || px(if mobile() { 24.0 } else { 40.0 });
        let form = form(signup, split, mobile);
        if !split {
            return view()
                .w_full()
                .items_center()
                .justify_center()
                .px(padding)
                .bg(background())
                .child(form);
        }

        view()
            .w_full()
            .flex_row()
            .bg(background())
            .font_family(GEIST)
            .text_color(foreground())
            .child(
                view()
                    .flex_1()
                    .min_w(px(0.0))
                    .p(padding)
                    .gap_4()
                    .child(
                        view()
                            .flex_row()
                            .style_when(mobile, |style| style.justify_center())
                            .child(brand()),
                    )
                    .child(view().flex_1().items_center().justify_center().child(form)),
            )
            .child(when(
                move || width() >= 1024.0,
                move || {
                    view()
                        .test_id("blocks-auth-cover")
                        .w(move || px(width() / 2.0))
                        .flex_shrink_0()
                        .relative()
                        .overflow_hidden()
                        .child(
                            image(asset!("blocks/auth-cover.png"))
                                .absolute()
                                .inset_0()
                                .w_full()
                                .h_full()
                                .object_fit(ResizeMode::Cover)
                                .style_when(dark, |style| style.brightness(0.2).grayscale(1.0))
                                .accessibility_elements_hidden(true),
                        )
                },
            ))
    }
}

fn brand() -> View {
    view()
        .test_id("blocks-auth-brand")
        .flex_row()
        .items_center()
        .gap_2()
        .child(
            view()
                .size(px(24.0))
                .rounded(px(6.0))
                .items_center()
                .justify_center()
                .bg(AdaptiveColor::new(rgb(0x171717), rgb(0xe5e5e5)))
                .text_color(AdaptiveColor::new(rgb(0xfafafa), rgb(0x171717)))
                .child(toolbar_icon(
                    "M7 2h10 M5 6h14 M5 10h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z",
                )),
        )
        .child(
            text("Acme Inc.")
                .text_base()
                .font_weight(FontWeight::MEDIUM),
        )
}

fn github_mark() -> CanvasView {
    canvas(
        Painter::new()
            .scale(16.0 / 24.0, 16.0 / 24.0)
            .fill_style_from_view(SvgPaint::CurrentColor)
            .fill_svg(concat!(
                "M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 ",
                "0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 ",
                "3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 ",
                "1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 ",
                "0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 ",
                "1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 ",
                "1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 ",
                "5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57",
                "C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"
            )),
    )
    .size(px(16.0))
}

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

fn form(signup: bool, split: bool, mobile: impl Fn() -> bool + Copy + 'static) -> View {
    let email = signal(String::new());
    let name = signal(String::new());
    let password = signal(String::new());
    let confirm = signal(String::new());
    let status = signal("");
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
    let (title, description) = match (signup, split) {
        (true, true) => (
            "Create your account",
            "Fill in the form below to create your account",
        ),
        (true, false) => (
            "Create an account",
            "Enter your information below to create your account",
        ),
        (false, _) => (
            "Login to your account",
            "Enter your email below to login to your account",
        ),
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
    let provider_button = Button::new(match (signup, split) {
        (true, true) => "Sign up with GitHub",
        (false, true) => "Login with GitHub",
        (true, false) => "Sign up with Google",
        (false, false) => "Login with Google",
    })
    .variant(ButtonVariant::Outline)
    .radius(8.0)
    .style_with(control_style)
    .style_with(|style| style.text_color(foreground()));
    let provider_button = if split {
        provider_button.icon_start(github_mark())
    } else {
        provider_button
    }
    .on_press(move || {
        status.set(if split {
            "This preview does not connect to GitHub."
        } else {
            "This preview does not connect to Google."
        })
    });

    let header = view()
        .gap(px(if split { 4.0 } else { 8.0 }))
        .when(split, |view| view.items_center())
        .child(
            text(title)
                .text_size(px(if split { 24.0 } else { 16.0 }))
                .line_height(px(if split { 32.0 } else { 16.0 }))
                .font_weight(if split {
                    FontWeight::BOLD
                } else {
                    FontWeight::SEMIBOLD
                }),
        )
        .child(
            hint(description)
                .line_height(px(20.0))
                .when(split, |text| text.text_center()),
        );

    let separator = || {
        let line = || view().flex_1().h(px(1.0)).bg(border());
        view()
            .flex_row()
            .items_center()
            .mt(px(-8.0))
            .mb(px(-8.0))
            .gap_2()
            .child(line())
            .child(hint("Or continue with").line_height(px(20.0)))
            .child(line())
    };

    let provider_actions = view()
        .gap_3()
        .child(provider_button)
        .child(
            view()
                .flex_row()
                .flex_wrap()
                .justify_center()
                .items_center()
                .gap_1()
                .child(hint(if signup {
                    "Already have an account?"
                } else {
                    "Don't have an account?"
                }))
                .child(local_action(
                    if signup { "Sign in" } else { "Sign up" },
                    true,
                    "Account navigation is unavailable in this preview.",
                    status,
                )),
        )
        .child(when(
            move || !status.get().is_empty(),
            move || {
                view()
                    .role(AccessibilityRole::Alert)
                    .child(text(move || status.get()).text_sm())
            },
        ));

    let fields = view()
        .gap(px(28.0))
        .child(signup.then(|| field("Full Name", "John Doe", name, false)))
        .child(
            field("Email", "m@example.com", email, false).child(signup.then(|| {
                hint(
                    "We'll use this to contact you. We will not share your email with anyone else.",
                )
            })),
        )
        .child(
            field("Password", "", password, true)
                .child(signup.then(|| hint("Must be at least 8 characters long."))),
        )
        .child(signup.then(|| {
            field("Confirm Password", "", confirm, true)
                .child(hint("Please confirm your password."))
        }));
    let fields = if split {
        fields
            .child(submit_button)
            .child(separator())
            .child(provider_actions)
    } else {
        fields.child(view().gap_3().child(submit_button).child(provider_actions))
    };

    view()
        .test_id("blocks-auth-card")
        .when(split, |form| form.w_full().max_w(px(320.0)).gap(px(28.0)))
        .when(!split, |form| form.style_with(card_style))
        .child(header)
        .child(fields)
}
