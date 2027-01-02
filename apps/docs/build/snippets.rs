//! Compile the gallery registry into standalone, copyable source for each tab.
//! Follow Rust paths, not substrings: a method named `disabled` or a string
//! containing "demo" must not pull in the corresponding sibling example.
use std::{
    collections::{HashMap, HashSet},
    fs, io,
    path::{Path, PathBuf},
};

use syn::{Expr, File, Item, ItemFn, Stmt, UseTree, parse_quote, visit::Visit};

type Names = HashSet<String>;

#[derive(Default)]
struct References {
    names: Names,
    locals: Names,
}

impl References {
    fn reference(&mut self, id: &syn::Ident) {
        if !self.locals.contains(&id.to_string()) {
            self.names.insert(id.to_string());
        }
    }

    fn tokens(&mut self, tokens: proc_macro2::TokenStream) {
        use proc_macro2::TokenTree;
        let mut dot = false;
        for token in tokens {
            match token {
                TokenTree::Ident(id) if !dot => {
                    self.reference(&id);
                }
                TokenTree::Group(group) => self.tokens(group.stream()),
                TokenTree::Punct(p) if p.as_char() == '.' => {
                    dot = true;
                    continue;
                }
                _ => {}
            }
            dot = false;
        }
    }
}

impl<'ast> Visit<'ast> for References {
    fn visit_path(&mut self, path: &'ast syn::Path) {
        self.reference(&path.segments[0].ident);
        syn::visit::visit_path(self, path);
    }

    // A local binding only shadows its namesake after its initializer.
    fn visit_local(&mut self, local: &'ast syn::Local) {
        if let Some(init) = &local.init {
            self.visit_local_init(init);
        }
        self.visit_pat(&local.pat);
    }

    fn visit_block(&mut self, block: &'ast syn::Block) {
        let outer = self.locals.clone();
        syn::visit::visit_block(self, block);
        self.locals = outer;
    }

    fn visit_expr_closure(&mut self, closure: &'ast syn::ExprClosure) {
        let outer = self.locals.clone();
        syn::visit::visit_expr_closure(self, closure);
        self.locals = outer;
    }

    fn visit_pat_ident(&mut self, pat: &'ast syn::PatIdent) {
        self.locals.insert(pat.ident.to_string());
        syn::visit::visit_pat_ident(self, pat);
    }

    fn visit_use_path(&mut self, path: &'ast syn::UsePath) {
        self.names.insert(path.ident.to_string());
        syn::visit::visit_use_path(self, path);
    }

    fn visit_macro(&mut self, mac: &'ast syn::Macro) {
        self.visit_path(&mac.path);
        // Macro arguments are token streams, not expression ASTs.
        self.tokens(mac.tokens.clone());
    }
}

fn item_name(item: &Item) -> Option<String> {
    Some(
        match item {
            Item::Const(i) => &i.ident,
            Item::Enum(i) => &i.ident,
            Item::Fn(i) => &i.sig.ident,
            Item::Macro(i) => i.ident.as_ref()?,
            Item::Static(i) => &i.ident,
            Item::Struct(i) => &i.ident,
            Item::Type(i) => &i.ident,
            Item::Impl(i) => {
                let syn::Type::Path(ty) = &*i.self_ty else {
                    return None;
                };
                ty.path.get_ident()?
            }
            _ => return None,
        }
        .to_string(),
    )
}

fn filter_import(tree: &mut UseTree, names: &mut Names, parent: &str) -> bool {
    match tree {
        UseTree::Name(name) if name.ident == "self" => names.remove(parent),
        // Trait methods such as NaiveDate::year() have no explicit type path.
        UseTree::Name(name) => name.ident == "Datelike" || names.remove(&name.ident.to_string()),
        UseTree::Rename(rename) => names.remove(&rename.rename.to_string()),
        UseTree::Path(path) => filter_import(&mut path.tree, names, &path.ident.to_string()),
        UseTree::Glob(_) => true,
        UseTree::Group(group) => {
            group.items = std::mem::take(&mut group.items)
                .into_iter()
                .filter_map(|mut item| filter_import(&mut item, names, parent).then_some(item))
                .collect();
            !group.items.is_empty()
        }
    }
}

struct Module {
    source: String,
    imports: Vec<syn::ItemUse>,
    items: Vec<(String, Item, Names)>,
}

fn read(path: &Path) -> io::Result<String> {
    println!("cargo:rerun-if-changed={}", path.display());
    fs::read_to_string(path)
}

impl Module {
    fn load(path: &Path) -> io::Result<Self> {
        let source = read(path)?;
        let mut items = syn::parse_file(&source).unwrap().items;
        // Local fixture files and the trace replay module share names via
        // glob imports/re-exports. Flatten these before selecting dependencies.
        for name in ["fixtures", "story", "replay"] {
            if items
                .iter()
                .any(|i| matches!(i, Item::Mod(m) if m.ident == name))
            {
                let part = read(&path.with_file_name(format!("{name}.rs")))?;
                items.extend(
                    syn::parse_file(&part.replace("pub(super) ", ""))
                        .unwrap()
                        .items,
                );
            }
        }
        let mut module = Self {
            source,
            imports: Vec::new(),
            items: Vec::new(),
        };
        for item in items {
            if let Item::Use(import) = item {
                if !matches!(&import.tree, UseTree::Path(p) if p.ident=="story" || p.ident=="fixtures" || p.ident=="replay" || (p.ident=="super" && matches!(&*p.tree, UseTree::Glob(_))))
                {
                    module.imports.push(import);
                }
            } else if let Some(name) = item_name(&item) {
                let mut refs = References::default();
                refs.visit_item(&item);
                module.items.push((name, item, refs.names));
            }
        }
        Ok(module)
    }

    fn snippet(&self, mut names: Names, entry: Option<ItemFn>) -> File {
        let mut selected = Vec::new();
        loop {
            let count = names.len();
            for (name, _, refs) in &self.items {
                if names.contains(name) {
                    names.extend(refs.iter().cloned());
                }
            }
            if count == names.len() {
                break;
            }
        }
        let mut helpers = Vec::new();
        // Consume each imported name once, including across fixture files.
        let mut imports = names.clone();
        for mut import in self.imports.clone() {
            if !filter_import(&mut import.tree, &mut imports, "") {
                continue;
            }
            if let UseTree::Path(path) = &import.tree
                && path.ident == "super"
            {
                let UseTree::Path(sibling) = &*path.tree else {
                    panic!("expected a gallery module")
                };
                let ident = &sibling.ident;
                let dep =
                    Module::load(&PathBuf::from(format!("src/examples/{ident}/mod.rs"))).unwrap();
                let mut wanted = Names::new();
                imported_names(&sibling.tree, &mut wanted);
                let items = dep.snippet(wanted, None).items;
                helpers.push(parse_quote!(mod #ident { #(#items)* }));
                import.tree = (*path.tree).clone();
            }
            selected.push(Item::Use(import));
        }
        for (name, item, _) in &self.items {
            if names.contains(name) {
                if matches!(item, Item::Macro(_)) {
                    selected.push(item.clone());
                } else {
                    let mut helper = item.clone();
                    if entry.is_some()
                        && let Item::Fn(f) = &mut helper
                    {
                        f.vis = syn::Visibility::Inherited;
                    }
                    helpers.push(helper);
                }
            }
        }
        if let Some(entry) = entry {
            selected.push(Item::Fn(entry));
        }
        selected.extend(helpers);
        File {
            shebang: None,
            attrs: vec![],
            items: selected,
        }
    }

    fn example(&self, call: &str) -> File {
        let mut entry: ItemFn = syn::parse_str(&format!(
            "pub fn example() -> impl IntoElement {{ {call} }}"
        ))
        .unwrap();
        // Inline the registered zero-argument renderer. For composite examples
        // (e.g. drawer trigger + panel), keep the real setup as the entry.
        if let [Stmt::Expr(Expr::MethodCall(frame), None)] = &entry.block.stmts[..]
            && frame.method == "child"
            && frame.args.len() == 1
            && let Expr::Call(render) = &frame.args[0]
            && matches!(&*render.func, Expr::Path(p) if p.path.is_ident("preview"))
        {
            // Standalone cards may add a width constraint around preview().
            // Keep that layout, with the real builder directly in the slot.
            let Some((_, Item::Fn(f), _)) = self.items.iter().find(|(n, _, _)| n == "preview")
            else {
                panic!("missing preview")
            };
            let mut frame = frame.clone();
            entry.block.clone_from(&f.block);
            let Some(Stmt::Expr(child, None)) = entry.block.stmts.pop() else {
                panic!("expected preview expression")
            };
            frame.args[0] = child;
            entry
                .block
                .stmts
                .push(Stmt::Expr(Expr::MethodCall(frame), None));
        } else if let Some(name) = call.strip_suffix("()") {
            let Some((_, Item::Fn(f), _)) = self.items.iter().find(|(n, _, _)| n == name) else {
                panic!("missing gallery entry {name}");
            };
            entry.block.clone_from(&f.block);
        } else if let [Stmt::Expr(Expr::Block(block), None)] = &entry.block.stmts[..] {
            entry.block = Box::new(block.block.clone());
        }
        let mut refs = References::default();
        refs.visit_item_fn(&entry);
        self.snippet(refs.names, Some(entry))
    }
}

fn imported_names(tree: &UseTree, names: &mut Names) {
    match tree {
        UseTree::Name(n) => {
            names.insert(n.ident.to_string());
        }
        UseTree::Group(g) => g.items.iter().for_each(|i| imported_names(i, names)),
        _ => panic!("import gallery helpers by name"),
    }
}

fn format_file(file: &File) -> String {
    let mut output = String::new();
    let mut was_import = false;
    for item in &file.items {
        let import = matches!(item, Item::Use(_));
        if !output.is_empty() && !(import && was_import) {
            output.push('\n');
        }
        was_import = import;
        output.push_str(&prettyplease::unparse(&File {
            shebang: None,
            attrs: vec![],
            items: vec![item.clone()],
        }));
    }
    output
}

fn expression(expr: &Expr) -> String {
    let wrapper = prettyplease::unparse(&parse_quote!(fn render() { #expr }));
    wrapper
        .strip_prefix("fn render() {\n    ")
        .unwrap()
        .strip_suffix("\n}\n")
        .unwrap()
        .to_owned()
}

// Turn plain view builders into nested Divs. Preserve typed builders, closures
// and arbitrary Rust in expression slots instead of guessing their tag APIs.
fn rsx_child(expr: &Expr, indent: usize) -> String {
    let pad = " ".repeat(indent);
    let mut view = expr;
    let mut children = Vec::new();
    while let Expr::MethodCall(call) = view {
        if call.method != "child" || call.args.len() != 1 {
            break;
        }
        children.push(&call.args[0]);
        view = &call.receiver;
    }
    let mut root = view;
    while let Expr::MethodCall(call) = root {
        if !matches!(
            call.method.to_string().as_str(),
            "flex_row"
                | "flex_col"
                | "items_center"
                | "items_start"
                | "justify_center"
                | "flex_wrap"
                | "w_full"
                | "max_w"
                | "w"
                | "gap_1"
                | "gap_2"
                | "gap_3"
                | "gap_4"
                | "gap_6"
                | "gap_8"
        ) {
            break;
        }
        root = &call.receiver;
    }
    if !children.is_empty()
        && let Expr::Call(call) = root
        && matches!(&*call.func, Expr::Path(p) if p.path.is_ident("view") || p.path.is_ident("div"))
        && call.args.is_empty()
    {
        let style = expression(view);
        let attrs = if let Some((_, chain)) = style.split_once("()")
            && !chain.is_empty()
        {
            format!(" style={{|s| s{chain}}}")
        } else {
            String::new()
        };
        let mut lines = vec![format!("{pad}<Div{attrs}>")];
        lines.extend(
            children
                .into_iter()
                .rev()
                .map(|child| rsx_child(child, indent + 4)),
        );
        lines.push(format!("{pad}</Div>"));
        return lines.join("\n");
    }
    let code = expression(expr);
    if code.contains('\n') {
        format!(
            "{pad}{{\n{pad}    {}\n{pad}}}",
            code.replace('\n', &format!("\n{pad}"))
        )
    } else {
        format!("{pad}{{{code}}}")
    }
}

fn rsx(mut source: File) -> String {
    let entry = source
        .items
        .iter_mut()
        .find_map(|item| match item {
            Item::Fn(f) if f.sig.ident == "example" => Some(f),
            _ => None,
        })
        .unwrap();
    let Some(Stmt::Expr(expr, None)) = entry.block.stmts.pop() else {
        panic!("renderer needs a tail expression")
    };
    // The NSH fragment creates a view. Keep typed component builders in
    // expression slots, exactly as in the handwritten composition examples.
    entry
        .block
        .stmts
        .push(Stmt::Expr(parse_quote!(__gallery_element), None));
    source.items.insert(
        0,
        parse_quote!(
            use components::rsx;
        ),
    );
    let body = rsx_child(&expr, 12);
    format_file(&source).replacen(
        "__gallery_element",
        &format!("rsx! {{\n        <Div>\n{body}\n        </Div>\n    }}"),
        1,
    )
}

pub struct Gallery {
    dir: PathBuf,
    modules: HashMap<String, Module>,
    checks: String,
    written: Names,
}

impl Gallery {
    pub fn new(out: &Path) -> io::Result<Self> {
        let dir = out.join("snippets");
        fs::create_dir_all(&dir)?;
        Ok(Self {
            dir,
            modules: HashMap::new(),
            checks: String::new(),
            written: Names::new(),
        })
    }

    fn write(&mut self, id: &str, language: &str, text: &str) -> io::Result<()> {
        let name = format!("{id}_{language}");
        assert!(
            !text.contains("mod sample {")
                && !text.contains("sample::")
                && !text.contains("use docs::")
                && (text.contains("pub fn example()") || text.contains("pub fn preview()"))
                && (language != "rsx" || text.contains("rsx!")),
            "{name}"
        );
        assert!(self.written.insert(name.clone()), "duplicate {name}");
        fs::write(self.dir.join(format!("{name}.rs")), text)?;
        self.checks
            .push_str(&format!("mod {name} {{ include!(\"{name}.rs\"); }}\n"));
        Ok(())
    }

    fn module(&mut self, path: &str) -> io::Result<&Module> {
        if !self.modules.contains_key(path) {
            self.modules
                .insert(path.into(), Module::load(&Path::new("src").join(path))?);
        }
        Ok(&self.modules[path])
    }

    pub fn demo(&mut self, id: &str, path: &str, render: &str, rsx_path: &str) -> io::Result<()> {
        let name = render.split("::").last().unwrap().trim();
        let module = self.module(path)?;
        let rust = if matches!(name, "preview" | "example") && !path.ends_with("mod.rs") {
            module.source.clone()
        } else {
            format_file(&module.example(&format!("{name}()")))
        };
        self.write(id, "rust", &rust)?;
        self.write(id, "rsx", &read(&Path::new("src").join(rsx_path))?)
    }

    pub fn variant(
        &mut self,
        id: &str,
        path: &str,
        body: &str,
        standalone: Option<&str>,
    ) -> io::Result<()> {
        let module = self.module(path)?;
        let call = body.replace("sample::", "").replace("sample :: ", "");
        if call == "example()"
            && !path.ends_with("mod.rs")
            && let Some(file) = standalone
        {
            let rust = module.source.clone();
            self.write(id, "rust", &rust)?;
            return self.write(id, "rsx", &read(&Path::new("src").join(file))?);
        }
        let example = module.example(&call);
        self.write(id, "rust", &format_file(&example))?;
        match standalone {
            Some(file) => self.write(id, "rsx", &read(&Path::new("src").join(file))?),
            None => self.write(id, "rsx", &rsx(example)),
        }
    }

    pub fn textarea(&mut self, name: &str) -> io::Result<()> {
        let file = self
            .module("examples/textarea_examples/mod.rs")?
            .example(&format!("{name}()"));
        self.write(&format!("textarea_{name}"), "rust", &format_file(&file))
    }

    // A few groups (including Avatar) use dedicated files for both tabs.
    // Check those exact files in the same isolated compilation as the gallery.
    pub fn check_pair(&mut self, id: &str, tsx: &str) -> io::Result<()> {
        for lang in ["rust", "rsx"] {
            if !self.written.contains(&format!("{id}_{lang}")) {
                let stem = tsx.strip_suffix(".tsx").unwrap();
                self.write(
                    id,
                    lang,
                    &read(&Path::new("src").join(format!("{stem}_{lang}.rs")))?,
                )?;
            }
        }
        Ok(())
    }

    // The Charts gallery varies titles, descriptions and enum arguments at
    // runtime. Share the renderer dependencies between its cards, and type
    // check one concrete invocation of each signature.
    pub fn charts(&mut self) -> io::Result<()> {
        let dir = Path::new("src/docs/charts");
        let mut charts = Module::load(&dir.join("mod.rs"))?;
        let detail = Module::load(&dir.join("detail.rs"))?;
        // Copied examples have no docs crate. Include just the color helpers
        // referenced by each renderer, using the same source as the preview.
        charts
            .items
            .extend(Module::load(Path::new("src/gallery_colors.rs"))?.items);
        charts.imports.retain(|import| {
            !matches!(&import.tree, UseTree::Path(p) if p.ident == "crate"
                && matches!(&*p.tree, UseTree::Path(part) if part.ident == "gallery_colors"))
        });
        charts.items.extend(detail.items);
        charts.imports.extend(
            detail
                .imports
                .into_iter()
                .filter(|i| !matches!(&i.tree, UseTree::Path(p) if p.ident == "super")),
        );
        let mut renderers = String::from("match renderer {\n");
        for call in [
            "interactive_area()",
            "area_example(\"Area Chart\", AreaSpec::Natural)",
            "bar_example(\"Bar Chart\", BarSpec::Default)",
            "line_example(\"Line Chart\", LineSpec::Natural)",
            "daily_interactive(\"Bar Chart\", \"Daily views\", ChartKind::Bar)",
            "pie_example(\"Pie Chart\", PieSpec::Simple)",
            "radar_example(\"Radar Chart\", Radar::Standard)",
            "radial_example(\"Radial Chart\", RadialSpec::Simple)",
            "tooltip_example(\"Tooltip\", \"Default tooltip\", Tooltip::Default)",
        ] {
            let (name, _) = call.split_once('(').unwrap();
            let mut file = charts.snippet(Names::from([name.to_owned()]), None);
            // Lead with the selected renderer rather than pages of data.
            file.items.sort_by_key(|item| match item {
                Item::Use(_) | Item::Macro(_) => 0,
                Item::Fn(f) if f.sig.ident == name => 1,
                _ => 2,
            });
            // Separate strings let the linker deduplicate shared plot helpers.
            let parts: Vec<_> = file
                .items
                .into_iter()
                .map(|item| {
                    prettyplease::unparse(&File {
                        shebang: None,
                        attrs: vec![],
                        items: vec![item],
                    })
                    .replace("pub(super) ", "")
                })
                .collect();
            renderers.push_str(&format!("{name:?} => &{parts:?},\n"));
            self.write(
                &format!("chart_{name}"),
                "rust",
                &format!(
                    "pub fn example() -> impl IntoElement {{\n    {call}\n}}\n\n{}",
                    parts.join("\n")
                ),
            )?;
        }
        renderers.push_str("_ => unreachable!(\"unregistered chart renderer\"),\n}");
        fs::write(self.dir.join("charts.in"), renderers)
    }

    pub fn finish(self) -> io::Result<()> {
        fs::write(self.dir.join("check.rs"), self.checks)
    }
}
