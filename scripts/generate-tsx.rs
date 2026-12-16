//! Generate the Native Shell entry's imports from the same tables as the code tabs.

use std::{env, fs, io, path::Path};

include!("../apps/docs/src/gallery_tsx.in");
include!("../apps/docs/src/variant_tsx.in");

fn main() -> io::Result<()> {
    if let Some(site_dir) = env::args_os().nth(1) {
        return write_route_pages(Path::new(&site_dir));
    }
    let output = Path::new(".nsh");
    write_web_chunks(output)?;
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

fn write_web_chunks(output: &Path) -> io::Result<()> {
    let chunks = output.join("web");
    fs::create_dir_all(&chunks)?;
    let mut loaders =
        String::from("// Generated from docs_routes.in and the preview font directory.\n");
    loaders.push_str("export function article(path: string) {\n  switch (path) {\n");
    macro_rules! docs_routes {
        ($($name:ident = $path:literal;)* $((DocsPage::$page:ident, $label:literal, $route:literal, $scroll:literal, $article:ident $(,)?),)*) => {{
            $(
                let name = stringify!($page);
                fs::write(chunks.join(format!("article-{name}.ts")),
                    format!("export {{ WebArticle{name} as Content }} from 'nsh-foundation/native';\n"))?;
                loaders.push_str(&format!("    case '{}': return import('./web/article-{name}');\n", $route));
            )*
        }};
    }
    include!("../apps/docs/src/docs_routes.in");
    loaders.push_str("    default: throw new Error('Unknown article: ' + path);\n  }\n}\n");

    let mut all = String::new();
    loaders
        .push_str("export async function loadFont({name}: {name: string}) {\n  switch (name) {\n");
    let mut fonts = fs::read_dir("apps/docs/assets/create-fonts")?
        .map(|file| file.map(|file| file.path()))
        .collect::<io::Result<Vec<_>>>()?;
    fonts.sort();
    for path in fonts {
        if path
            .extension()
            .is_none_or(|extension| extension != "woff2")
        {
            continue;
        }
        let name = path.file_stem().and_then(|n| n.to_str()).unwrap();
        if matches!(name, "geist" | "geist-mono") {
            continue;
        }
        assert!(name.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-'));
        fs::write(
            chunks.join(format!("font-{name}.ts")),
            format!("import '../../apps/docs/assets/create-fonts/{name}.woff2';\nexport {{}};\n"),
        )?;
        loaders.push_str(&format!(
            "    case '{name}': await import('./web/font-{name}'); break;\n"
        ));
        all.push_str(&format!("import './web/font-{name}';\n"));
    }
    loaders.push_str("  }\n}\n");
    fs::write(output.join("fonts.generated.ts"), all)?;
    fs::write(output.join("loaders.generated.ts"), loaders)
}

fn write_route_pages(site: &Path) -> io::Result<()> {
    macro_rules! docs_routes {
        ($($name:ident = $path:literal;)* $(($page:path, $label:literal, $route:literal, $scroll:literal, $article:ident $(,)?),)*) => {
            &[$($path,)* $($route,)*]
        };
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
    // Typeset runs in a worker. Apply shadcn's macOS font smoothing in the host document.
    if !normalized.contains("id=\"typeset-font-smoothing\"") {
        normalized = normalized.replacen(
            "</head>",
            r#"<style id="typeset-font-smoothing">
[data-testid="typeset-page"] {
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}
</style>
</head>"#,
            1,
        );
    }
    if html != normalized {
        fs::write(&index, &normalized)?;
        for suffix in ["gz", "br"] {
            let compressed = index.with_extension(format!("html.{suffix}"));
            if compressed.exists() {
                fs::remove_file(compressed)?;
            }
        }
    }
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
