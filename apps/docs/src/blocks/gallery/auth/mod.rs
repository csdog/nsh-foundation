use super::{Button, ButtonVariant, GEIST, background, border, muted, toolbar_icon};
use components::input::input;
use nsh_core::{AutoFill, ResizeMode, SvgPaint, element::StyleRefinement, prelude::*};

#[derive(Clone, Copy, PartialEq)]
pub(super) enum AuthExample {
    LoginCard,
    SignupCard,
    LoginSplit,
    SignupSplit,
    LoginMuted,
    SignupMuted,
    LoginCovered,
    SignupCovered,
    LoginEmail,
    SignupEmail,
}

impl AuthExample {
    pub(super) fn from_id(id: &str) -> Option<Self> {
        match id {
            "login-01" => Some(Self::LoginCard),
            "signup-01" => Some(Self::SignupCard),
            "login-02" => Some(Self::LoginSplit),
            "signup-02" => Some(Self::SignupSplit),
            "login-03" => Some(Self::LoginMuted),
            "signup-03" => Some(Self::SignupMuted),
            "login-04" => Some(Self::LoginCovered),
            "signup-04" => Some(Self::SignupCovered),
            "login-05" => Some(Self::LoginEmail),
            "signup-05" => Some(Self::SignupEmail),
            _ => None,
        }
    }

    pub(super) fn preview(self, width: impl Fn() -> f32 + Copy + 'static) -> View {
        let split = matches!(self, Self::LoginSplit | Self::SignupSplit);
        let muted_card = matches!(self, Self::LoginMuted | Self::SignupMuted);
        let email_only = matches!(self, Self::LoginEmail | Self::SignupEmail);
        let mobile = move || width() < 768.0;
        let padding = move || px(if mobile() { 24.0 } else { 40.0 });
        let status = signal("");
        let align_to_baseline = move || {
            email_only || self == Self::LoginMuted || (self == Self::LoginCovered && !mobile())
        };
        let form = form(self, width, status, align_to_baseline);
        if matches!(self, Self::LoginCovered | Self::SignupCovered) {
            return view()
                .w_full()
                .items_center()
                .justify_center()
                .p(padding)
                .bg(nsh_base::theme().secondary)
                .font_family(GEIST)
                .text_color(crate::gallery_colors::ink())
                .child(
                    view()
                        .w_full()
                        .max_w(move || px(if mobile() { 384.0 } else { 896.0 }))
                        .gap(px(24.0))
                        .child(
                            view()
                                .flex_row()
                                .style_with(card_surface)
                                .overflow_hidden()
                                .child(
                                    view()
                                        .flex_1()
                                        .min_w(px(0.0))
                                        .p(move || px(if mobile() { 24.0 } else { 32.0 }))
                                        .child(form),
                                )
                                .child(when(
                                    move || !mobile(),
                                    move || {
                                        cover(move || ((width() - 80.0).min(896.0) - 2.0) / 2.0)
                                    },
                                )),
                        )
                        .child(terms(status)),
                );
        }
        if muted_card || email_only {
            return view()
                .w_full()
                .items_center()
                .justify_center()
                .p(padding)
                .bg(if muted_card {
                    nsh_base::theme().secondary
                } else {
                    background()
                })
                .font_family(GEIST)
                .text_color(crate::gallery_colors::ink())
                .child(
                    view()
                        .w_full()
                        .max_w(px(384.0))
                        .gap(px(24.0))
                        .child(muted_card.then(|| view().items_center().child(brand())))
                        .child(form)
                        .child(terms(status)),
                );
        }
        if !split {
            return view()
                .w_full()
                .items_center()
                .justify_center()
                .px(padding)
                .bg(background())
                .text_color(crate::gallery_colors::ink())
                .child(form);
        }

        view()
            .w_full()
            .flex_row()
            .bg(background())
            .font_family(GEIST)
            .text_color(crate::gallery_colors::ink())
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
                move || cover(move || width() / 2.0),
            ))
    }
}

fn cover(width: impl Fn() -> f32 + 'static) -> View {
    view()
        .test_id("blocks-auth-cover")
        .w(move || px(width()))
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
}

fn terms(status: Signal<&'static str>) -> View {
    let action = move |label: &'static str, message: &'static str| {
        hint(label)
            .underline()
            .underline_offset(px(4.0))
            .role(AccessibilityRole::Button)
            .label(label)
            .focusable(true)
            .focus_visible(|style| style.text_color(crate::gallery_colors::ink()))
            .on_press(move || status.set(message))
    };
    // Geist's 14px text sits one pixel low in NSH's odd 21px line box.
    // Move the whole paragraph together so the line spacing stays intact.
    view().px(px(24.0)).translate_y(px(-1.0)).child(
        hint("By clicking continue, you agree to our ")
            .text_center()
            .child(action(
                "Terms of Service",
                "Terms of Service is unavailable in this preview.",
            ))
            .child(hint(" and "))
            .child(action(
                "Privacy Policy",
                "Privacy Policy is unavailable in this preview.",
            ))
            .child(hint(".")),
    )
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
                .bg(crate::gallery_colors::action())
                .text_color(nsh_base::theme().primary_foreground)
                .child(toolbar_icon(BRAND_MARK)),
        )
        .child(
            text("Acme Inc.")
                .text_base()
                .font_weight(FontWeight::MEDIUM),
        )
}

const BRAND_MARK: &str =
    "M7 2h10 M5 6h14 M5 10h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z";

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
    card_surface(style)
        .w_full()
        .max_w(px(384.0))
        .p(px(24.0))
        .gap(px(24.0))
}

fn card_surface(style: StyleRefinement) -> StyleRefinement {
    style
        .rounded(px(14.0))
        .border(px(1.0))
        .border_color(nsh_base::theme().border)
        .bg(nsh_base::theme().card)
        .shadow_sm()
        .font_family(GEIST)
        .text_color(crate::gallery_colors::ink())
}

fn control_style(style: StyleRefinement) -> StyleRefinement {
    // The dark input token is white at 15% opacity. Its 30% fill
    // blends with either the card or the page beneath the control.
    let colors = nsh_base::theme();
    style
        .h(px(36.0))
        .rounded(px(8.0))
        .bg(AdaptiveColor::new(
            colors.background.light,
            colors.input.dark.opacity(0.3),
        ))
        .border_color(colors.input)
        .shadow_xs()
}

fn hint(message: &'static str) -> Text {
    text(message)
        .text_sm()
        .line_height(px(21.0))
        .text_color(muted())
}

fn inline_action(
    label: &'static str,
    message: &'static str,
    status: Signal<&'static str>,
    align_to_baseline: impl Fn() -> bool + 'static,
) -> View {
    // The inline view keeps its focus target inside the paragraph.
    view()
        .style_when(move || !align_to_baseline(), |style| style.align_middle())
        .copy_text(label)
        .role(AccessibilityRole::Button)
        .label(label)
        .focusable(true)
        .rounded(px(2.0))
        .focus_visible(|style| style.ring(px(2.0)).ring_color(muted()))
        .on_press(move || status.set(message))
        .child(hint(label).underline().underline_offset(px(4.0)))
}

fn form(
    example: AuthExample,
    width: impl Fn() -> f32 + Copy + 'static,
    status: Signal<&'static str>,
    align_to_baseline: impl Fn() -> bool + Copy + 'static,
) -> View {
    use AuthExample::*;
    let signup = matches!(
        example,
        SignupCard | SignupSplit | SignupMuted | SignupCovered | SignupEmail
    );
    let covered = matches!(example, LoginCovered | SignupCovered);
    let split = matches!(example, LoginSplit | SignupSplit);
    let muted_card = matches!(example, LoginMuted | SignupMuted);
    let email_only = matches!(example, LoginEmail | SignupEmail);
    let mobile = move || width() < 768.0;
    let has_name = signup && !covered && !email_only;
    let email = signal(String::new());
    let name = signal(String::new());
    let password = signal(String::new());
    let confirm = signal(String::new());
    let submit = move || {
        let valid_email = email.with(|value| {
            value.trim().split_once('@').is_some_and(|(local, domain)| {
                !local.is_empty() && !domain.is_empty() && !domain.contains('@')
            })
        });
        let message = if email_only && !valid_email {
            "Enter a valid email address."
        } else if !email_only && (!valid_email || password.with(|value| value.is_empty())) {
            "Enter an email and password."
        } else if has_name && name.with(|value| value.trim().is_empty()) {
            "Enter your full name."
        } else if signup && !email_only && password.with(|value| value.chars().count() < 8) {
            "Use at least 8 characters for the password."
        } else if signup && !email_only && password.get() != confirm.get() {
            "The passwords must match."
        } else {
            password.set(String::new());
            confirm.set(String::new());
            "Demo complete. No credentials were sent."
        };
        status.set(message);
    };
    let fractional_label = email_only || muted_card || matches!(example, SignupCard | SignupSplit);
    let field = |label: &'static str, placeholder: &'static str, value: Signal<String>, masked| {
        let paired_confirmation = example == SignupMuted && label == "Confirm Password";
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
                            // Match the field label's fractional line box. A narrow
                            // paired confirmation label can still wrap onto two lines.
                            .style_when(
                                move || {
                                    fractional_label && (!paired_confirmation || width() >= 384.0)
                                },
                                |style| style.h(px(19.25)),
                            )
                            // Web rounds the fractional label box down but
                            // draws its baseline one pixel below the CSS label.
                            .style_when(
                                move || {
                                    cfg!(target_arch = "wasm32")
                                        && (align_to_baseline() || (has_name && label == "Email"))
                                },
                                |style| style.translate_y(px(-1.0)),
                            )
                            .font_weight(FontWeight::MEDIUM),
                    )
                    .child((!signup && masked).then(|| {
                        text("Forgot your password?")
                            .text_sm()
                            .role(AccessibilityRole::Button)
                            .focusable(true)
                            .rounded(px(2.0))
                            .focus_visible(|style| style.ring(px(2.0)).ring_color(muted()))
                            .on_press(move || {
                                status.set("Password recovery is unavailable in this preview.");
                            })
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
                            .text_color(crate::gallery_colors::ink())
                    }),
            )
    };
    let (title, description) = match example {
        LoginCovered => ("Welcome back", "Login to your Acme Inc account"),
        LoginMuted => ("Welcome back", "Login with your Apple or Google account"),
        SignupCovered | SignupMuted => (
            "Create your account",
            "Enter your email below to create your account",
        ),
        SignupSplit => (
            "Create your account",
            "Fill in the form below to create your account",
        ),
        SignupCard => (
            "Create an account",
            "Enter your information below to create your account",
        ),
        LoginEmail | SignupEmail => ("Welcome to Acme Inc.", ""),
        _ => (
            "Login to your account",
            "Enter your email below to login to your account",
        ),
    };
    let submit_button = Button::new(if signup { "Create Account" } else { "Login" })
        .radius(8.0)
        .style_with(|style| {
            style
                .h(px(36.0))
                .bg(crate::gallery_colors::action())
                .text_color(nsh_base::theme().primary_foreground)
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
    .style_with(|style| style.text_color(crate::gallery_colors::ink()));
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
    let provider_controls = if covered {
        let providers = [
            (
                "Apple",
                "Login with Apple",
                "Sign up with Apple",
                APPLE_MARK,
            ),
            (
                "Google",
                "Login with Google",
                "Sign up with Google",
                GOOGLE_MARK,
            ),
            ("Meta", "Login with Meta", "Sign up with Meta", META_MARK),
        ];
        view().flex_row().gap_4().children(providers.map(
            |(provider, login, signup_label, path)| {
                super::empty_button()
                    .accessibility_label(if signup { signup_label } else { login })
                    .variant(ButtonVariant::Outline)
                    .radius(8.0)
                    .child(
                        canvas(
                            Painter::new()
                                .scale(16.0 / 24.0, 16.0 / 24.0)
                                .fill_style_from_view(SvgPaint::CurrentColor)
                                .fill_svg(path),
                        )
                        .size(px(16.0))
                        .accessibility_elements_hidden(true),
                    )
                    .style_with(|style| {
                        control_style(style)
                            .flex_1()
                            .text_color(crate::gallery_colors::ink())
                    })
                    .on_press(move || {
                        status.set(match provider {
                            "Apple" => "This preview does not connect to Apple.",
                            "Google" => "This preview does not connect to Google.",
                            _ => "This preview does not connect to Meta.",
                        })
                    })
            },
        ))
    } else {
        view().child(provider_button)
    };
    let centered = split || covered || muted_card || email_only;
    let small_title = muted_card || email_only;
    let account = || {
        hint(if signup {
            "Already have an account? "
        } else {
            "Don't have an account? "
        })
        .text_center()
        .child(inline_action(
            if signup { "Sign in" } else { "Sign up" },
            "Account navigation is unavailable in this preview.",
            status,
            align_to_baseline,
        ))
    };

    let header = view()
        .gap(px(if split { 4.0 } else { 8.0 }))
        .when(centered, |view| view.items_center())
        .child(email_only.then(|| {
            view().size(px(32.0)).items_center().justify_center().child(
                canvas(
                    Painter::new()
                        .stroke_style_from_view(SvgPaint::CurrentColor)
                        .line_width(2.0)
                        .line_cap(nsh_core::canvas::LineCap::Round)
                        .line_join(nsh_core::canvas::LineJoin::Round)
                        .stroke_svg(BRAND_MARK),
                )
                .size(px(24.0))
                .accessibility_elements_hidden(true),
            )
        }))
        .child(
            text(title)
                .text_size(px(if small_title {
                    20.0
                } else if centered {
                    24.0
                } else {
                    16.0
                }))
                .line_height(px(if small_title {
                    28.0
                } else if centered {
                    32.0
                } else {
                    16.0
                }))
                .font_weight(if centered && !muted_card {
                    FontWeight::BOLD
                } else {
                    FontWeight::SEMIBOLD
                }),
        )
        .child((!email_only).then(|| {
            hint(description)
                .when(
                    cfg!(target_arch = "wasm32") && matches!(example, LoginCard | LoginSplit),
                    |text| text.translate_y(px(1.0)),
                )
                .text_size(px(if example == LoginCovered { 16.0 } else { 14.0 }))
                .line_height(px(if example == LoginCovered { 24.0 } else { 20.0 }))
                .when(centered, |text| text.text_center())
                // Balance the two clauses when the card cannot fit the
                // description on one line (48px gutters + 50px card inset).
                .style_when(
                    move || example == SignupCovered && width() < 394.0,
                    |style| style.max_w(px(160.0)),
                )
        }))
        .child(email_only.then(account));

    let separator = || {
        let line = || view().flex_1().h(px(1.0)).bg(border());
        view()
            .flex_row()
            .items_center()
            .mt(px(-8.0))
            .mb(px(-8.0))
            .gap_2()
            .child(line())
            .child(hint(if email_only { "Or" } else { "Or continue with" }).line_height(px(20.0)))
            .child(line())
    };
    let alert = || {
        when(
            move || !status.get().is_empty(),
            move || {
                view()
                    .role(AccessibilityRole::Alert)
                    .child(text(move || status.get()).text_sm())
            },
        )
    };
    let pair = move || {
        let row = email_only && width() >= 640.0;
        view()
            .gap(px(if email_only { 16.0 } else { 12.0 }))
            .when(row, |view| view.flex_row())
            .children(
                [
                    (
                        if email_only {
                            "Continue with Apple"
                        } else {
                            "Login with Apple"
                        },
                        APPLE_MARK,
                        "This preview does not connect to Apple.",
                    ),
                    (
                        if email_only {
                            "Continue with Google"
                        } else {
                            "Login with Google"
                        },
                        GOOGLE_MARK,
                        "This preview does not connect to Google.",
                    ),
                ]
                .map(|(label, path, message)| {
                    Button::new(label)
                        .variant(ButtonVariant::Outline)
                        .radius(8.0)
                        .icon_start(
                            canvas(
                                Painter::new()
                                    .scale(16.0 / 24.0, 16.0 / 24.0)
                                    .fill_style_from_view(SvgPaint::CurrentColor)
                                    .fill_svg(path),
                            )
                            .size(px(16.0)),
                        )
                        .style_with(move |style| {
                            let style =
                                control_style(style).text_color(crate::gallery_colors::ink());
                            if row { style.flex_1() } else { style }
                        })
                        .on_press(move || status.set(message))
                }),
            )
    };

    let fields = view()
        .gap(px(28.0))
        .child((example == LoginMuted).then(|| dynamic(pair)))
        .child((example == LoginMuted).then(separator))
        .child(has_name.then(|| field("Full Name", "John Doe", name, false)))
        .child(field("Email", "m@example.com", email, false).child(
            (signup && !muted_card && !email_only).then(|| {
                hint(
                    "We'll use this to contact you. We will not share your email with anyone else.",
                )
            }),
        ));
    let fields = if email_only {
        fields
    } else if signup && (covered || muted_card) {
        fields.child(
            view()
                .gap_3()
                .child(
                    view()
                        .flex_row()
                        .gap_4()
                        .child(
                            field("Password", "", password, true)
                                .flex_1()
                                .min_w(px(0.0)),
                        )
                        .child(
                            field("Confirm Password", "", confirm, true)
                                .flex_1()
                                .min_w(px(0.0)),
                        ),
                )
                .child(hint("Must be at least 8 characters long.")),
        )
    } else {
        fields
            .child(
                field("Password", "", password, true)
                    .child(signup.then(|| hint("Must be at least 8 characters long."))),
            )
            .child(signup.then(|| {
                field("Confirm Password", "", confirm, true)
                    .child(hint("Please confirm your password."))
            }))
    };
    let fields = if email_only {
        fields
            .child(submit_button)
            .child(separator())
            .child(dynamic(pair))
            .child(alert())
    } else if muted_card {
        fields.child(
            view()
                .gap_3()
                .child(submit_button)
                .child(account())
                .child(alert()),
        )
    } else {
        let provider_actions = view()
            .gap(px(if covered { 28.0 } else { 12.0 }))
            .child(provider_controls)
            .child(account())
            .child(alert());
        if split || covered {
            fields
                .child(submit_button)
                .child(separator())
                .child(provider_actions)
        } else {
            fields.child(view().gap_3().child(submit_button).child(provider_actions))
        }
    };

    view()
        .test_id("blocks-auth-card")
        .when(split, |form| form.w_full().max_w(px(320.0)).gap(px(28.0)))
        .when(covered || email_only, |form| form.w_full().gap(px(28.0)))
        .when(!split && !covered && !email_only, |form| {
            form.style_with(card_style)
        })
        .child(header)
        .child(fields)
}

// Provider marks from the upstream Blocks registry.
const APPLE_MARK: &str = concat!(
    "M12.152 6.896c-.948 0-2.415-1.078-3.96-1.04-2.04.027-3.91 1.183-4.961 3.014-2.117 3.675-.546 9.103 ",
    "1.519 12.09 1.013 1.454 2.208 3.09 3.792 3.039 1.52-.065 2.09-.987 3.935-.987 1.831 0 2.35.987 ",
    "3.96.948 1.637-.026 2.676-1.48 3.676-2.948 1.156-1.688 1.636-3.325 ",
    "1.662-3.415-.039-.013-3.182-1.221-3.22-4.857-.026-3.04 2.48-4.494 ",
    "2.597-4.559-1.429-2.09-3.623-2.324-4.39-2.376-2-.156-3.675 1.09-4.61 1.09zM15.53 3.83c.843-1.012 ",
    "1.4-2.427 1.245-3.83-1.207.052-2.662.805-3.532 1.818-.78.896-1.454 2.338-1.273 3.714 1.338.104 ",
    "2.715-.688 3.559-1.701",
);
const GOOGLE_MARK: &str = concat!(
    "M12.48 10.92v3.28h7.84c-.24 1.84-.853 3.187-1.787 4.133-1.147 1.147-2.933 2.4-6.053 2.4-4.827 ",
    "0-8.6-3.893-8.6-8.72s3.773-8.72 8.6-8.72c2.6 0 4.507 1.027 5.907 2.347l2.307-2.307C18.747 1.44 ",
    "16.133 0 12.48 0 5.867 0 .307 5.387.307 12s5.56 12 12.173 12c3.573 0 6.267-1.173 8.373-3.36 ",
    "2.16-2.16 2.84-5.213 2.84-7.667 0-.76-.053-1.467-.173-2.053H12.48z",
);
const META_MARK: &str = concat!(
    "M6.915 4.03c-1.968 0-3.683 1.28-4.871 3.113C.704 9.208 0 11.883 0 14.449c0 .706.07 1.369.21 ",
    "1.973a6.624 6.624 0 0 0 .265.86 5.297 5.297 0 0 0 .371.761c.696 1.159 1.818 1.927 3.593 1.927 1.497 ",
    "0 2.633-.671 3.965-2.444.76-1.012 1.144-1.626 ",
    "2.663-4.32l.756-1.339.186-.325c.061.1.121.196.183.3l2.152 3.595c.724 1.21 1.665 2.556 2.47 3.314 ",
    "1.046.987 1.992 1.22 3.06 1.22 1.075 0 1.876-.355 2.455-.843a3.743 3.743 0 0 0 ",
    ".81-.973c.542-.939.861-2.127.861-3.745 ",
    "0-2.72-.681-5.357-2.084-7.45-1.282-1.912-2.957-2.93-4.716-2.93-1.047 0-2.088.467-3.053 ",
    "1.308-.652.57-1.257 1.29-1.82 ",
    "2.05-.69-.875-1.335-1.547-1.958-2.056-1.182-.966-2.315-1.303-3.454-1.303zm10.16 2.053c1.147 0 ",
    "2.188.758 2.992 1.999 1.132 1.748 1.647 4.195 1.647 6.4 0 1.548-.368 2.9-1.839 2.9-.58 ",
    "0-1.027-.23-1.664-1.004-.496-.601-1.343-1.878-2.832-4.358l-.617-1.028a44.908 44.908 0 0 ",
    "0-1.255-1.98c.07-.109.141-.224.211-.327 1.12-1.667 2.118-2.602 3.358-2.602zm-10.201.553c1.265 0 ",
    "2.058.791 2.675 1.446.307.327.737.871 1.234 1.579l-1.02 1.566c-.757 1.163-1.882 3.017-2.837 ",
    "4.338-1.191 1.649-1.81 1.817-2.486 1.817-.524 0-1.038-.237-1.383-.794-.263-.426-.464-1.13-.464-2.046",
    " 0-2.221.63-4.535 1.66-6.088.454-.687.964-1.226 1.533-1.533a2.264 2.264 0 0 1 1.088-.285z",
);
