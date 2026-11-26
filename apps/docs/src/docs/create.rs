use super::*;

macro_rules! starters {
    ($($id:literal, $label:literal, $example:ident;)*) => {
        const STARTERS: &[(&str, &str, TsxExample)] = &[
            $(($id, $label, tsx_examples::$example::EXAMPLE),)*
        ];
    };
}

include!("starters.in");

pub(super) fn page() -> View {
    let origin = signal(None::<String>);
    spawn(async move {
        if let Some(url) = app_url().await
            && let Some((scheme, address)) = url.split_once("://")
            && matches!(scheme, "http" | "https")
            && let Some(host) = address.split(['/', '?', '#']).next()
        {
            origin.set(Some(format!("{scheme}://{host}")));
        }
    });

    let mut list = TabsList::new("Starter templates");
    for &(id, label, _) in STARTERS {
        list = list.trigger(TabsTrigger::new(id, label));
    }
    let mut tabs = Tabs::new(list).default_value(STARTERS[0].0);
    for &(id, label, example) in STARTERS {
        tabs = tabs.content(TabsContent::new(id, move || {
            view()
                .gap_4()
                .pt_5()
                .child(
                    view()
                        .flex_row()
                        .flex_wrap()
                        .gap_2()
                        .child(artifact_link(
                            "Download starter",
                            ButtonVariant::Default,
                            format!("/starters/{id}.zip"),
                            origin,
                        ))
                        .child(artifact_link(
                            "Registry item",
                            ButtonVariant::Outline,
                            format!("/r/{id}.json"),
                            origin,
                        )),
                )
                .child(text(format!("{label} example")).font_weight(FontWeight::SEMIBOLD))
                .child(tsx_code_panel(example))
        }));
    }
    let body =
        view()
            .w_full()
            .max_w(px(900.0))
            .px(|| px(if desktop_navigation() { 32.0 } else { 16.0 }))
            .py(|| px(if desktop_navigation() { 56.0 } else { 28.0 }))
            .gap_5()
            .child(
                view()
                    .gap_2()
                    .child(heading("Create a Native Shell app"))
                    .child(muted(
                        "Choose a starter, try the example, and download the complete TSX and Rust project.",
                    )),
            )
            .child(
                view()
                    .min_w(px(0.0))
                    .p_3()
                    .border(px(1.0))
                    .border_color(|| theme().border)
                    .rounded(px(12.0))
                    .child(tabs.surface()),
            )
            .child(
                view()
                    .gap_2()
                    .items_start()
                    .child(text("Component registry").font_weight(FontWeight::SEMIBOLD))
                    .child(muted(
                        "Browse the shadcn-compatible registry for the Rust component workspace and starters.",
                    ))
                    .child(artifact_link(
                        "Open registry",
                        ButtonVariant::Outline,
                        "/r/registry.json".to_owned(),
                        origin,
                    )),
            );
    view().flex_1().min_h(px(0.0)).child(
        scroll()
            .flex_1()
            .test_id("create-scroll")
            .child(view().items_center().child(body)),
    )
}

fn artifact_link(
    label: &'static str,
    variant: ButtonVariant,
    path: String,
    origin: Signal<Option<String>>,
) -> View {
    Button::new(label)
        .variant(variant)
        .disabled(move || origin.get().is_none())
        .on_press(move || {
            if let Some(origin) = origin.get_untracked() {
                let _ = open_url(format!("{origin}{path}"));
            }
        })
        .role(AccessibilityRole::Link)
}
