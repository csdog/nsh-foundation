//! Native Shell component gallery and Web entry point.

mod blocks;
mod demo_source;
mod docs;
mod examples;
pub mod native_examples;
mod native_variants;
mod tsx_examples;

use nsh_core::prelude::*;

macro_rules! web_articles {
    ($($component:ident => $article:ident, $scroll:literal;)*) => {
        #[native_module("nsh-foundation/native")]
        fn native(registry: &mut Registry) {
            registry.register::<App>();
            registry.register::<WebGallery>();
            $(registry.register::<docs::$component>();)*
            registry.register::<docs::WebDesigner>();
            registry.register::<docs::WebTypeset>();
            registry.register::<native_variants::GalleryVariant>();
            components::drawer::tsx::register(registry);
            components::avatar::tsx::register(registry);
            components::badge::tsx::register(registry);
            components::button::tsx::register(registry);
            components::switch::tsx::register(registry);
            components::textarea::tsx::register(registry);
            native_examples::register(registry);
            register_assets(registry);
        }

    };
}

include!(concat!(env!("OUT_DIR"), "/articles.rs"));

fn register_assets(registry: &mut Registry) {
    use nsh_core::platform::Os;
    // The web entry imports the preview fonts with the pages that use them.
    // Geist and Geist Mono are also used by the surrounding gallery.
    let files: &'static [nsh_core::element::AssetFile] = assets!();
    for file in files {
        // The packager reads the app icon from nsh.json. Hugeicons data URIs
        // are already embedded by include_str! in the Create renderer.
        if file.uri == "asset:/@docs/favicon.png"
            || (file.uri.contains("/create-icons/hugeicons/") && file.uri.ends_with(".uri"))
        {
            continue;
        }
        let one = std::slice::from_ref(file);
        if file.uri == "asset:/@docs/tray.png" {
            registry.assets_for(&[Os::Linux, Os::Windows], one);
        } else if file.uri.contains("/create-fonts/")
            && file.uri.ends_with(".woff2")
            && !file.uri.ends_with("/geist.woff2")
            && !file.uri.ends_with("/geist-mono.woff2")
        {
            registry.assets_for(
                &[Os::Ios, Os::Android, Os::MacOs, Os::Linux, Os::Windows],
                one,
            );
        } else {
            registry.assets(one);
        }
    }
}

/// The gallery's Rust entry point.
#[component]
pub fn App() -> impl IntoElement {
    docs::page::<false>(None)
}

#[derive(Clone, PartialEq, Props)]
pub struct WebGalleryProps {
    /// The current page chunk failed to load.
    pub page_failed: Prop<bool>,
    /// The selected example chunk failed to load.
    pub example_failed: Prop<bool>,
    /// The active designer has mounted and reported its initial status.
    pub designer_ready: Prop<bool>,
    /// Whether the Create export dialog is open in the designer chunk.
    pub export_open: Prop<bool>,
    /// The selected example rendered by the Native Shell TSX entry point.
    pub example: Prop<Option<Slot>>,
    /// Route content loaded by the browser on demand.
    pub content: Prop<Option<Slot>>,
}

#[derive(Clone, PartialEq, Event)]
pub enum WebGalleryEvent {
    /// Request the export dialog from the active designer.
    #[args(id)]
    RequestExport(u32),
    /// Selects an example by ID. An empty ID closes the current example.
    #[args(id)]
    RunTsx(SharedString),
    /// Request the content for the active route.
    #[args(kind, path)]
    LoadPage(SharedString, SharedString),
}

/// The gallery with an inline slot for running Native Shell TSX examples.
#[component]
pub fn WebGallery(props: WebGalleryProps, cx: Scope<WebGalleryEvent>) -> impl IntoElement {
    provide_context(tsx_examples::TsxRunner {
        selected: signal(None),
        slot: props.example,
        failed: props.example_failed,
        scope: cx.clone(),
    });
    docs::page::<true>(Some((
        props.content,
        cx,
        props.export_open,
        props.designer_ready,
        props.page_failed,
    )))
}
