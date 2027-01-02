"""Build shadcn registry items and downloadable Native Shell starters."""

import json
import re
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
LIBRARY_CRATES = ("crates/components", "crates/foundation-core", "crates/highlight", "crates/rsx-macro")
DOCS = ROOT / "apps/docs/src"
SCHEMA = "https://ui.shadcn.com/schema"
HOMEPAGE = "https://nsh-foundation.r8smtvbm6v.chatgpt.site"
ICON_VERSION = "0.2.4"
# Use the pinned fork revision until the Hugeicons set is released on crates.io.
HUGEICONS_SOURCE = 'git = "https://github.com/csdog/nsh-icon.git", rev = "badf5ff43f564ff81e45f59c79e4fbaf2edb9b4c"'
TSX_README = """# {label} Native Shell starter

Install [Native Shell CLI 0.11.1](https://nsh.dev/docs/installation/).
From this directory:

    nsh check
    nsh run --target web

Edit `Example.tsx` to change the example. The native components are
in `crates/components` and their TSX registration is in `app/src/lib.rs`.

The app uses {icon_label} through `{icon_crate}`. `App.tsx` uses
`<StarterIcon />` from its native module. Change its icon in
`app/src/lib.rs` using `{icon_rust_crate}` and `nsh_icon::icon`.

## Fonts from a Create preset

After applying a preset, read the font family names under
`theme.cssVars.theme` in `nsh.json`. Download the matching original font
files from [Google Fonts](https://fonts.google.com/) or the font publisher.
Keep their licenses with the files. Place the files in `app/assets/fonts`
and reference each one in the `native` function in `app/src/lib.rs` so
Native Shell registers it before the first frame. For example:

    let _ = asset!("fonts/Lora.ttf");

If the heading inherits the body font, add that file once. Run `nsh check`
after adding the assets.
"""


def read_rows(path, pattern):
    lines = path.read_text(encoding="utf-8").splitlines()
    for line in lines[1:-1]:
        match = re.fullmatch(pattern, line.strip())
        if not match:
            raise ValueError(f"Unexpected declaration in {path}: {line}")
        yield match.groups()


def library_files():
    files = {"rust-toolchain.toml": (ROOT / "rust-toolchain.toml").read_text(encoding="utf-8")}
    for crate in LIBRARY_CRATES:
        directory = ROOT / crate
        paths = [directory / "Cargo.toml", *sorted((directory / "src").rglob("*"))]
        for path in paths:
            if path.is_file():
                files[path.relative_to(ROOT).as_posix()] = path.read_text(encoding="utf-8")
    return files


def workspace(app=None):
    manifest = (ROOT / "Cargo.toml").read_text(encoding="utf-8")
    members = list(LIBRARY_CRATES)
    if app:
        members.append(app)
    return re.sub(r"^members = .*", f"members = {json.dumps(members)}", manifest, count=1, flags=re.M)


def starter_files(id, label, source, export, library):
    prefix = f"nsh-foundation-{id}"
    icon_key, icon_label, icon_crate, icon = library
    icon_rust_crate = icon_crate.replace("-", "_")
    # Keep the renderer and set on the same source to share one native module.
    icon_dependency = f"{{ {HUGEICONS_SOURCE} }}" if icon_key == "hugeicons" else f'"={ICON_VERSION}"'
    config = {
        "name": prefix,
        "id": f"com.example.nshfoundation.{id}",
        "version": "1.0.0",
        "build": 1,
        "rust": "app",
        "entry": "App.tsx",
        "appearance": "light",
    }
    return {
        "Cargo.toml": workspace("app"),
        "app/Cargo.toml": f"""[package]
name = "{prefix}"
version.workspace = true
edition.workspace = true
publish = false

[dependencies]
components.workspace = true
nsh-core.workspace = true
nsh-icon = {icon_dependency}
{icon_crate} = {icon_dependency}
""",
        "app/src/lib.rs": f"""use nsh_core::prelude::*;

/// A sample from the selected icon library.
#[component]
fn StarterIcon() -> impl IntoElement {{
    nsh_icon::icon({icon_rust_crate}::{icon})
}}

#[native_module("nsh-foundation/native")]
fn native(registry: &mut Registry) {{
    components::{id}::tsx::register(registry);
    registry.register::<StarterIcon>();
}}
""",
        "nsh.json": json.dumps(config, indent=2) + "\n",
        "tsconfig.json": (ROOT / "tsconfig.json").read_text(encoding="utf-8"),
        "App.tsx": f"""import {{ mount, Text, View }} from "nsh";
import {{ StarterIcon }} from "nsh-foundation/native";
import {{ {export} }} from "./Example";

function App() {{
  return (
    <View class="bg-background text-foreground" style={{{{ flex: 1, padding: 24, alignItems: "center", justifyContent: "center", gap: 16 }}}}>
      <View class="flex-row items-center gap-2">
        <StarterIcon />
        <Text>{{{json.dumps(label)}}}</Text>
      </View>
      <{export} />
    </View>
  );
}}

mount(App);
""",
        "Example.tsx": source,
        "README.md": TSX_README.format(
            label=label, icon_label=icon_label, icon_crate=icon_crate,
            icon_rust_crate=icon_rust_crate,
        ),
    }


def registry_entry(name, title, description, files, directory):
    return {
        "name": name,
        "type": "registry:item",
        "title": title,
        "description": description,
        "files": [
            {"path": path, "target": f"~/{directory}/{path}", "type": "registry:file", "content": text}
            for path, text in files.items()
        ],
    }


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def write_json(path, value):
    path.write_text(json_text(value), encoding="utf-8")


def write_starter(path, directory, files):
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(f"{directory}/{name}", content)


def component_items(registry, foundation):
    output = registry / "components"
    output.mkdir(exist_ok=True)
    cargo_files = {}
    index = []
    overrides = {
        "avatar": "avatar_examples/featured_rsx.rs",
        "badge": "badge_examples/composition_rsx.rs",
        "button": "button_examples/composition_rsx.rs",
        "card": "card_examples/composition_rsx.rs",
        "carousel": "carousel_examples/composition_rsx.rs",
        "switch": "switch_examples/composition_rsx.rs",
    }
    routes = (DOCS / "docs_routes.in").read_text(encoding="utf-8")
    components = re.findall(r'DocsPage::\w+,\s+"([^"]+)",\s+"/docs/components/([\w-]+)"', routes)
    components.append(("Drawer", "drawer"))
    with ZipFile(registry / "components-registry.zip", "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("registry/foundation.json", json_text(foundation))
        for label, name in sorted(components):
            example = overrides.get(name, f"{name.replace('-', '_')}_examples/demo_rsx.rs")
            source = (DOCS / "examples" / example).read_text(encoding="utf-8")
            files = {f"crates/components/examples/{name}.rs": source.rstrip() + "\n\nfn main() {}\n"}
            cargo_files.update(files)
            item = registry_entry(
                name, label,
                "Native Shell RSX example. Install with the NSH Foundation registry item.",
                files, "nsh-foundation",
            )
            manifest = {"$schema": f"{SCHEMA}/registry-item.json", **item}
            write_json(output / f"{name}.json", manifest)
            archive.writestr(f"registry/components/{name}.json", json_text(manifest))
            index.append({key: value for key, value in item.items() if key != "files"})
    with ZipFile(registry / "components-workspace.zip", "w", compression=ZIP_DEFLATED) as archive:
        for file in foundation["files"]:
            archive.writestr(file["target"].removeprefix("~/"), file["content"])
        for path, source in cargo_files.items():
            archive.writestr(f"nsh-foundation/{path}", source)
    write_json(
        output / "registry.json",
        {"$schema": f"{SCHEMA}/registry.json", "name": "nsh-components", "homepage": HOMEPAGE, "items": index},
    )


def build(site):
    registry = site / "r"
    starters = site / "starters"
    registry.mkdir(parents=True, exist_ok=True)
    starters.mkdir(parents=True, exist_ok=True)
    source = library_files()
    items = [
        registry_entry(
            "foundation",
            "NSH Foundation",
            "Native Shell Rust components and the RSX macro in a Cargo workspace.",
            {**source, "Cargo.toml": workspace()},
            "nsh-foundation",
        )
    ]
    component_items(registry, {"$schema": f"{SCHEMA}/registry-item.json", **items[0]})
    examples = {
        id: ((DOCS / path).read_text(encoding="utf-8"), export)
        for id, path, export in read_rows(DOCS / "tsx_examples.in", r'(\w+) => "([^"]+)", (\w+);')
    }
    create = DOCS / "docs/create"
    icon_libraries = list(read_rows(
        create / "icon_libraries.in",
        r'"([\w-]+)", "([^"]+)", "([\w-]+)", "(\w+::\w+)";',
    ))
    palettes = {
        name: json.loads((create / "themes" / f"{name}.json").read_text(encoding="utf-8"))
        for name, _ in read_rows(create / "palettes.in", r'"([\w-]+)", "([^"]+)";')
    }
    for id, label, example in read_rows(create / "starters.in", r'"([\w-]+)", "([^"]+)", (\w+);'):
        directory = f"nsh-foundation-{id}"
        for library in icon_libraries:
            key, icon_label, _, _ = library
            name = id if key == "lucide" else f"{id}-{key}"
            files = {**source, **starter_files(id, label, *examples[example], library)}
            items.append(registry_entry(
                name, f"{label} starter ({icon_label})",
                f"A Native Shell TSX app with {label} and {icon_label} icons.", files, directory,
            ))
            write_starter(starters / f"{name}.zip", directory, files)
            # The existing palette downloads use the default Lucide set.
            if key == "lucide":
                for palette_name, palette in palettes.items():
                    for appearance in ("light", "dark"):
                        config = json.loads(files["nsh.json"])
                        config.update(theme=palette, appearance=appearance)
                        write_starter(
                            starters / palette_name / appearance / f"{id}.zip",
                            directory,
                            {**files, "nsh.json": json_text(config)},
                        )

    index = []
    for item in items:
        write_json(
            registry / f"{item['name']}.json",
            {"$schema": f"{SCHEMA}/registry-item.json", **item},
        )
        index.append({key: value for key, value in item.items() if key != "files"})
    write_json(
        registry / "registry.json",
        {"$schema": f"{SCHEMA}/registry.json", "name": "nsh-foundation", "homepage": HOMEPAGE, "items": index},
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
