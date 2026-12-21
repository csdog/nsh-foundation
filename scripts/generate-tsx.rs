//! Generate the Native Shell entry's imports from the same tables as the code tabs.

use std::{env, fs, io, path::Path};

include!("../apps/docs/src/gallery_tsx.in");
include!("../apps/docs/src/variant_tsx.in");

fn main() -> io::Result<()> {
    if let Some(site_dir) = env::args_os().nth(1) {
        return write_route_pages(Path::new(&site_dir));
    }
    let output = Path::new(".nsh");
    let wrappers = output.join("gallery-examples");
    fs::create_dir_all(&wrappers)?;

    let mut loader =
        String::from("export async function loadExample(id: string) {\n  switch (id) {\n");

    macro_rules! tsx_examples {
        ($($id:ident => $path:literal, $export:ident;)*) => {{
            $(
                loader.push_str(concat!(
                    "    case '", stringify!($id), "': return (await import('../apps/docs/src/",
                    $path, "')).", stringify!($export), ";\n",
                ));
            )*
        }};
    }

    macro_rules! gallery_examples {
        ($($page:ident $component:ident $factory:ident $label:literal => $render:path, $rsx:literal;)*) => {{
            $(
                fs::write(
                    wrappers.join(concat!(stringify!($component), ".tsx")),
                    gallery_tsx!($component),
                )?;
                loader.push_str(concat!(
                    "    case '", stringify!($component), "': return (await import('./gallery-examples/",
                    stringify!($component), "')).Example;\n",
                ));
            )*
        }};
    }

    include!("../apps/docs/src/tsx_examples.in");
    include!("../apps/docs/src/gallery_examples.in");
    // Variants share one native renderer. Keep its registration and wrappers
    // out of the first run of a standalone example.
    loader.push_str(
        "    default: return (await import('./variants.generated')).examples.get(id);\n  }\n}\n",
    );
    fs::write(output.join("examples.generated.ts"), loader)?;
    let mut imports = String::new();
    let mut entries = String::new();
    macro_rules! gallery_variants {
        ($($page:ident $id:ident $title:literal => $module:path, $file:literal, $body:expr;)*) => {{
            $(
                fs::write(
                    wrappers.join(concat!(stringify!($id), ".tsx")),
                    variant_tsx!($id),
                )?;
                imports.push_str(concat!(
                    "import { Example as ", stringify!($id),
                    " } from \"./gallery-examples/", stringify!($id), "\";\n",
                ));
                entries.push_str(concat!("  ", stringify!($id), ",\n"));
            )*
        }};
    }
    include!("../apps/docs/src/gallery_variants.in");
    fs::write(
        output.join("variants.generated.ts"),
        format!("{imports}\nexport const examples = new Map(Object.entries({{\n{entries}}}));\n"),
    )
}

fn write_route_pages(site: &Path) -> io::Result<()> {
    macro_rules! docs_routes {
        ($($name:ident = $path:literal;)* $(($page:path, $label:literal, $route:literal, $scroll:literal, $article:ident $(,)?),)*) => {
            &[$($path,)* $($route,)*]
        };
    }

    // Optional preview fonts are fetched by the Web host on request. The
    // two gallery fonts are already part of the Rust asset registry.
    let fonts = site.join("preview-fonts");
    fs::create_dir_all(&fonts)?;
    for entry in fs::read_dir("apps/docs/assets/create-fonts")? {
        let path = entry?.path();
        if path.extension().is_some_and(|ext| ext == "woff2")
            && !matches!(
                path.file_stem().and_then(|s| s.to_str()),
                Some("geist" | "geist-mono")
            )
        {
            fs::copy(&path, fonts.join(path.file_name().unwrap()))?;
        }
    }

    let routes = include!("../apps/docs/src/docs_routes.in");
    let index = site.join("index.html");
    let html = fs::read_to_string(&index)?;
    // Use the canonical Site asset URL without an authentication redirect.
    let mut normalized = html.replace(
        "/assets/@docs/nsh-shell-favicon.",
        "/assets/%40docs/nsh-shell-favicon.",
    );
    // The NSH host owns #status and hides it once the runtime is ready.
    // Keep the splash outside the app so it can paint before Wasm starts.
    for asset in ["splash.js", "splash.css", "HeroArches.LICENSE.txt"] {
        fs::copy(Path::new("apps/docs/web").join(asset), site.join(asset))?;
    }
    if !normalized.contains("id=\"foundation-loader\"") {
        normalized = normalized.replacen(
            "</head>",
            r#"<link rel="stylesheet" href="/splash.css">
<script defer id="foundation-loader" src="/splash.js"></script>
</head>"#,
            1,
        );
    }
    write_web_document(&index, &html, normalized)?;
    // TSX previews run in an iframe and cannot inherit styles from the docs.
    let examples = site.join("examples/index.html");
    let example_html = fs::read_to_string(&examples)?;
    write_web_document(&examples, &example_html, example_html.clone())?;
    for route in routes {
        let page = site.join(&route[1..]).with_extension("html");
        if let Some(parent) = page.parent() {
            fs::create_dir_all(parent)?;
        }
        fs::copy(&index, page)?;
    }
    for route in routes {
        let directory = site.join(&route[1..]);
        if directory.is_dir() {
            fs::copy(&index, directory.join("index.html"))?;
        }
    }
    Ok(())
}

fn write_web_document(index: &Path, html: &str, mut normalized: String) -> io::Result<()> {
    if !normalized.contains("id=\"docs-font-smoothing\"") {
        normalized = normalized.replacen(
            "</head>",
            r#"<style id="docs-font-smoothing">
body {
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}
</style>
</head>"#,
            1,
        );
    }
    if html != normalized {
        fs::write(index, &normalized)?;
        for suffix in ["gz", "br"] {
            let compressed = index.with_extension(format!("html.{suffix}"));
            if compressed.exists() {
                fs::remove_file(compressed)?;
            }
        }
    }
    Ok(())
}
