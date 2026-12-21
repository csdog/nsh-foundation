use super::*;

pub(super) fn section(page: DocsPage) -> View {
    section_anchor("Installation")
        .gap_3()
        .child(section_title("Installation"))
        .child(methods(page))
}

// Both installation commands are single, unstyled shell lines. Match the
// code theme foreground without requesting the grammar pack on first paint.
fn command(value: String) -> View {
    code_panel(value, "", true).text_color(|| rgb(if dark() { 0xc0c5ce } else { 0x323232 }))
}

pub(super) fn methods(page: DocsPage) -> View {
    let origin = site_origin();
    let path = page.path();
    let slug = path.rsplit('/').next().unwrap_or(path);
    Tabs::new(
        TabsList::new("Installation method")
            .trigger(TabsTrigger::new("cli", "CLI"))
            .trigger(TabsTrigger::new("manual", "Manual")),
    )
    .default_value("cli")
    .content(TabsContent::new("cli", move || {
        view()
            .gap_3()
            .pt_3()
            .child(muted("Extract the registry ZIP in a project with shadcn configured. Run this command from the project root to add the Rust components crate and this RSX example."))
            .child(command(
                format!("npx shadcn@latest add ./registry/foundation.json ./registry/components/{slug}.json"),
            ))
            .child(view().flex_row().flex_wrap().gap_2()
                .child(artifact_link("Download registry ZIP", ButtonVariant::Outline, "/r/components-registry.zip".to_owned(), origin))
                .child(artifact_link("Component JSON", ButtonVariant::Ghost, format!("/r/components/{slug}.json"), origin)))
    }))
    .content(TabsContent::new("manual", move || {
        view()
            .gap_3()
            .pt_3()
            .child(muted("Extract the Cargo workspace ZIP. Run the command from the folder containing the extracted nsh-foundation folder to compile this example."))
            .child(command(
                format!("cargo check --manifest-path nsh-foundation/Cargo.toml --example {slug}"),
            ))
            .child(view().items_start().child(artifact_link(
                "Download Cargo workspace",
                ButtonVariant::Outline,
                "/r/components-workspace.zip".to_owned(),
                origin,
            )))
    }))
    .surface()
}
