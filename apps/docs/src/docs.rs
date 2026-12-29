use crate::{
    blocks::gallery::{self as blocks_gallery, Category as BlocksCategory},
    tsx_examples::{self, TsxExample},
};

pub(crate) mod charts;
mod create;
#[cfg(any(target_os = "linux", target_os = "windows"))]
mod desktop;
mod install;
mod typeset;
use nsh_base::{PopoverEvent, link, popover, theme};
use nsh_core::{
    RevealOptions, ScrollAlignment, SvgPaint,
    element::{app_url, next_app_url_change, set_app_url_with, set_color_scheme},
    platform::Appearance,
    prelude::*,
};

use crate::demo_source::DemoSource;
use crate::examples::{
    accordion_examples, alert_dialog_examples, alert_examples, aspect_ratio_examples,
    attachment_examples, avatar_examples, avatar_rsx, avatar_rust, badge_examples,
    breadcrumb_examples, bubble_examples, button_examples, button_group_examples,
    calendar_examples, card_examples, carousel_examples, chart_examples, checkbox_examples,
    code_block_examples, collapsible_examples, combobox_examples, command_examples,
    context_menu_examples, data_table_examples, date_picker_examples, dialog_examples, drawer,
    drawer_rsx, drawer_rust, dropdown_menu_examples, empty_examples, field_examples,
    hover_card_examples, input_examples, input_group_examples, input_otp_examples, item_examples,
    kbd_examples, label_examples, marker_examples, menubar_examples, message_examples,
    message_scroller_examples, native_select_examples, navigation_menu_examples,
    pagination_examples, popover_examples, progress_examples, questionnaire_examples,
    radio_group_examples, resizable_examples, scroll_area_examples, select_examples,
    separator_examples, sheet_examples, sidebar_examples, skeleton_examples, slider_examples,
    spinner_examples, switch_examples, table_examples, tabs_examples, textarea_examples,
    toast_examples, toggle_examples, toggle_group_examples, tooltip_examples, trace_examples,
    typography_examples,
};
use components::{
    button::{Button, ButtonSize, ButtonVariant},
    code_block::{
        CodeBlock, CodeBlockActions, CodeBlockContent, CodeBlockCopyButton, CodeBlockHeader,
    },
    collapsible::{Collapsible, CollapsibleContent, CollapsibleTrigger},
    command::{CommandEntry, CommandItem},
    drawer::Drawer,
    tabs::{Tabs, TabsContent, TabsList, TabsTrigger},
    toast::Toaster,
    ui::{Variant, button, button_surface, muted},
};

const SOURCE: &str = "https://github.com/shadcn-ui/ui/blob/f50887ae68d0fdcbfbe86b57be08af94a4c88a68/apps/v4/registry/bases/base/ui/drawer.tsx";
const REFERENCE: &str = "https://ui.shadcn.com/docs/components/base/drawer";
const GEIST: &str = "Foundation Preview 11";

#[derive(Clone, Copy, Default, PartialEq, Eq)]
pub(crate) enum DocsPage {
    #[default]
    Drawer,
    Blocks(BlocksCategory),
    Relay,
    Charts(charts::Category),
    ChartPreview(charts::Preview),
    Typeset,
    Create,
    Installation,
    Accordion,
    Alert,
    AlertDialog,
    AspectRatio,
    Attachment,
    Avatar,
    Badge,
    Breadcrumb,
    Bubble,
    Button,
    ButtonGroup,
    Calendar,
    Card,
    Carousel,
    Chart,
    Checkbox,
    CodeBlock,
    Collapsible,
    Combobox,
    Command,
    ContextMenu,
    DataTable,
    DatePicker,
    Dialog,
    Direction,
    DropdownMenu,
    Empty,
    Field,
    HoverCard,
    Input,
    InputGroup,
    InputOtp,
    Item,
    Kbd,
    Label,
    Marker,
    Menubar,
    Message,
    MessageScroller,
    NativeSelect,
    NavigationMenu,
    Pagination,
    Popover,
    Progress,
    Questionnaire,
    RadioGroup,
    Resizable,
    ScrollArea,
    Select,
    Separator,
    Sheet,
    Sidebar,
    Skeleton,
    Slider,
    Spinner,
    Switch,
    Table,
    Tabs,
    Textarea,
    Toast,
    Toggle,
    ToggleGroup,
    Tooltip,
    Trace,
    Typography,
}

type ComponentRoute = (DocsPage, &'static str, &'static str, &'static str);

macro_rules! docs_routes {
    ($($name:ident = $path:literal;)* $(($page:path, $label:literal, $route:literal, $scroll:literal, $article:ident $(,)?),)*) => {
        $(const $name: &str = $path;)*
        const COMPONENTS: &[ComponentRoute] = &[
            $(($page, $label, $route, $scroll),)*
        ];
    };
}

include!("docs_routes.in");

impl DocsPage {
    fn label(self) -> &'static str {
        COMPONENTS
            .iter()
            .find(|route| route.0 == self)
            .map_or("Drawer", |route| route.1)
    }

    fn path(self) -> &'static str {
        match self {
            Self::Blocks(BlocksCategory::Featured) => return BLOCKS_PATH,
            Self::Blocks(BlocksCategory::Sidebar) => return BLOCKS_SIDEBAR_PATH,
            Self::Blocks(BlocksCategory::Login) => return BLOCKS_LOGIN_PATH,
            Self::Blocks(BlocksCategory::Signup) => return BLOCKS_SIGNUP_PATH,
            Self::Relay => return BLOCKS_RELAY_PATH,
            Self::Charts(category) => return category.path(),
            Self::ChartPreview(preview) => return preview.category.path(),
            Self::Typeset => return TYPESET_PATH,
            Self::Create => return CREATE_PATH,
            Self::Installation => return INSTALLATION_PATH,
            _ => (),
        }
        COMPONENTS
            .iter()
            .find(|route| route.0 == self)
            .map_or(DRAWER_PATH, |route| route.2)
    }

    fn from_path(path: &str) -> Option<Self> {
        match path.trim_end_matches('/') {
            "" | COMPONENTS_PATH | DRAWER_PATH => Some(Self::Drawer),
            BLOCKS_PATH => Some(Self::Blocks(BlocksCategory::Featured)),
            BLOCKS_SIDEBAR_PATH => Some(Self::Blocks(BlocksCategory::Sidebar)),
            BLOCKS_LOGIN_PATH => Some(Self::Blocks(BlocksCategory::Login)),
            BLOCKS_SIGNUP_PATH => Some(Self::Blocks(BlocksCategory::Signup)),
            BLOCKS_RELAY_PATH => Some(Self::Relay),
            path if CHART_ROUTES.contains(&path) => {
                charts::Category::from_path(path).map(Self::Charts)
            }
            TYPESET_PATH => Some(Self::Typeset),
            CREATE_PATH => Some(Self::Create),
            INSTALLATION_PATH => Some(Self::Installation),
            path => COMPONENTS
                .iter()
                .find(|route| route.2 == path)
                .map(|route| route.0),
        }
    }
}

const CHART_ROUTES: &[&str] = &[
    CHARTS_ROOT_PATH,
    CHARTS_AREA_PATH,
    CHARTS_BAR_PATH,
    CHARTS_LINE_PATH,
    CHARTS_PIE_PATH,
    CHARTS_RADAR_PATH,
    CHARTS_RADIAL_PATH,
    CHARTS_TOOLTIP_PATH,
];

/// Reads both relative addresses and absolute URLs supplied by the Web host.
fn docs_location(url: &str) -> (DocsPage, Option<String>) {
    let address = url
        .strip_prefix("https://")
        .or_else(|| url.strip_prefix("http://"))
        .map_or(url, |rest| {
            rest.find(['/', '?', '#'])
                .map_or("/", |start| &rest[start..])
        });
    let (address, fragment) = address.split_once('#').unwrap_or((address, ""));
    let (path, query) = address.split_once('?').unwrap_or((address, ""));
    if path.is_empty() || path == "/" {
        let legacy_path = if fragment == "blocks" {
            BLOCKS_RELAY_PATH.to_owned()
        } else {
            format!("{COMPONENTS_PATH}/{fragment}")
        };
        if !fragment.is_empty()
            && let Some(page) = DocsPage::from_path(&legacy_path)
        {
            let query = &address[path.len()..];
            return (page, Some(format!("{}{query}", page.path())));
        }
    }
    let page = DocsPage::from_path(path).unwrap_or_default();
    if let DocsPage::Charts(category) = page
        && let Some(preview) = charts::Preview::from_query(category, query)
    {
        return (DocsPage::ChartPreview(preview), None);
    }
    (page, None)
}

fn site_origin() -> Signal<Option<String>> {
    let origin = signal(None);
    spawn(async move {
        if let Some(address) = app_url().await
            && let Ok(url) = url::Url::parse(&address)
            && matches!(url.scheme(), "http" | "https")
        {
            origin.set(Some(url.origin().ascii_serialization()));
        }
    });
    origin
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

pub(crate) fn project_credits() -> Text {
    let compact = || window().width.0 < 640.0;
    let size = move || px(if compact() { 12.0 } else { 14.0 });
    let credit_link = |label, address| {
        link().href(address).accessibility_label(label).child(
            text(label)
                .font_family(charts::CHART_FONT)
                .text_size(size)
                .line_height(move || px(if compact() { 16.0 } else { 18.0 }))
                .text_color(|| theme().muted_foreground)
                .font_weight(FontWeight::MEDIUM)
                .underline()
                .underline_offset(px(4.0)),
        )
    };
    text("Built with ")
        .font_family(charts::CHART_FONT)
        .text_size(size)
        .line_height(move || px(if compact() { 24.0 } else { 28.0 }))
        .text_center()
        .text_color(|| theme().muted_foreground)
        .child(credit_link("Native Shell", "https://nsh.dev/"))
        .child(" and inspired by ")
        .child(credit_link("shadcn/ui", "https://ui.shadcn.com/"))
        .child(". The source code is on ")
        .child(credit_link(
            "GitHub",
            "https://github.com/csdog/nsh-foundation",
        ))
        .child(".")
}

#[derive(Clone, Copy)]
struct RouteReady(Signal<bool>);

fn route_mounted() {
    if let Some(ready) = use_context::<RouteReady>() {
        ready.0.set(true);
    }
}

#[derive(Clone)]
struct ArticleViewport(ElementRef);

macro_rules! web_screens {
    ($($special:ident => $pattern:pat,)* @ $($component:ident => $page:ident, $article:ident, $scroll:literal;)*) => {
        $(
            #[doc = concat!("Loads the ", stringify!($article), " article on demand.")]
            #[component]
            pub fn $component() -> impl IntoElement {
                route_mounted();
                article_scroll($scroll, $article)
            }
        )*

        // Keep renderers out of the eager route table. NSH loads each registered
        // component on first mount on Web and constructs it directly elsewhere.
        fn screen(page: DocsPage) -> Option<AnyElement> {
            match page {
                $(DocsPage::$page => Some(ComponentElement::<$component>::by_name(()).into_element()),)*
                $($pattern => Some(ComponentElement::<$special>::by_name(()).into_element()),)*
                _ => None,
            }
        }
    };
}

include!(concat!(env!("OUT_DIR"), "/articles.rs"));

fn designer_background(
    style: nsh_core::element::StyleRefinement,
) -> nsh_core::element::StyleRefinement {
    let background = AdaptiveColor::new(rgb(0xffffff), rgb(0x0a0a0a));
    style
        .bg(background)
        .bg_linear_to_b()
        .gradient_from(background)
        .gradient_to(AdaptiveColor::new(
            rgb(0xf8f8f8).opacity(0.4),
            rgb(0x161616).opacity(0.4),
        ))
}

/// The Create workshop is a separate web chunk.
#[component]
pub fn WebDesigner() -> impl IntoElement {
    route_mounted();
    let export = use_context::<CreateExport>().expect("gallery export control");
    export.ready.set(true);
    create::page(export.open)
}

/// Typography samples use the same optional fonts as Create.
#[component]
pub fn WebTypeset() -> impl IntoElement {
    route_mounted();
    create::load_preview_fonts(None);
    if cfg!(target_arch = "wasm32") {
        nsh_core::element::host_post("previewFont", "0:latinmodern-math".into());
    }
    typeset::page()
}

#[derive(Clone, Copy)]
struct CreateExport {
    open: Signal<bool>,
    ready: Signal<bool>,
}

// Only one trigger is mounted. Restore focus to the currently visible one
// even if the viewport crossed a breakpoint while the dialog was open.
fn export_action(control: View, open: Signal<bool>, request: impl Fn() + 'static) -> View {
    let trigger = element_ref();
    let was_open = stored(open.get_untracked());
    effect(move || {
        let active = open.get();
        if was_open.replace(active) && !active {
            spawn(async move {
                next_frame().await;
                if !open.get_untracked() {
                    trigger.focus();
                }
            });
        }
    });
    control
        .role(AccessibilityRole::Button)
        .element_ref(&trigger)
        .accessibility_state(move || AccessibilityState {
            expanded: Some(open.get()),
            has_popup: true,
            ..Default::default()
        })
        .on_press(move || {
            if !open.get_untracked() {
                request();
            }
        })
}

fn export_in_header() -> bool {
    (360.0..768.0).contains(&window().width.0)
}

#[derive(Clone, Copy)]
struct Navigation {
    page: Signal<Option<DocsPage>>,
    block_preview: Signal<Option<blocks_gallery::Preview>>,
}

impl Navigation {
    fn navigate(self, target: DocsPage) {
        use nsh_core::url_scheme::HistoryBehavior;
        let Self {
            page,
            block_preview,
        } = self;
        if page.get_untracked() != Some(target) || block_preview.get_untracked().is_some() {
            block_preview.set(None);
            page.set(Some(target));
            let _ = set_app_url_with(target.path(), HistoryBehavior::Push);
        }
    }
}
fn toggle_theme() {
    set_color_scheme(if dark() {
        Appearance::Light
    } else {
        Appearance::Dark
    });
}

/// Blocks gallery and its standalone previews share one part.
#[component]
pub fn WebBlocks() -> impl IntoElement {
    route_mounted();
    let nav = use_context::<Navigation>().expect("gallery navigation");
    blocks_gallery::page(
        nav.block_preview,
        move || match nav.page.get() {
            Some(DocsPage::Blocks(category)) => category,
            _ => BlocksCategory::Featured,
        },
        move |target| nav.navigate(target),
        toggle_theme,
    )
}

/// Keep chart rendering out of the shell, including direct preview URLs.
#[component]
pub fn WebCharts() -> impl IntoElement {
    route_mounted();
    let nav = use_context::<Navigation>().expect("gallery navigation");
    if let Some(DocsPage::ChartPreview(fixture)) = nav.page.get_untracked() {
        return charts::preview(fixture);
    }
    charts::page(
        move || match nav.page.get() {
            Some(DocsPage::Charts(category)) => category,
            _ => charts::Category::Area,
        },
        move |category| nav.navigate(DocsPage::Charts(category)),
        move || nav.navigate(DocsPage::Chart),
        move || nav.navigate(DocsPage::Trace),
    )
}

fn lazy_route(page: Signal<Option<DocsPage>>, standalone: bool) -> impl IntoElement {
    let retry = signal(0u32);
    dynamic(move || {
        let current = page.get()?;
        if standalone != matches!(current, DocsPage::Blocks(_) | DocsPage::ChartPreview(_)) {
            return None;
        }
        let attempt = retry.get();
        let content = screen(current)?;
        let route_key = match current {
            DocsPage::ChartPreview(fixture) => fixture.route_key(),
            _ => current.path().to_owned(),
        };
        let ready = signal(false);
        let stalled = signal(false);
        provide_context(RouteReady(ready));
        // by_name has no failure callback. Keep a slow mount alive while
        // offering retry, and discard the timer on navigation or retry.
        let timer = set_timeout(std::time::Duration::from_secs(10), move || {
            if !ready.get_untracked() {
                stalled.set(true);
            }
        });
        cleanup(move || timer.cancel());
        // Reusing the waiting component would not request its module again.
        Some(
            view()
                .key(format!("{route_key}-{attempt}"))
                .flex_1()
                .min_h(px(0.))
                .child(content)
                .child(when(
                    move || stalled.get() && !ready.get(),
                    move || {
                        load_failure("Could not load this page", move || {
                            retry.update(|n| *n += 1)
                        })
                    },
                )),
        )
    })
}

// A fixture renders the same preview as the article, without its navigation,
// code tabs or card. Only the requested example is mounted.
#[derive(Clone)]
struct PreviewFixture {
    name: String,
    content: Stored<Option<View>>,
}

fn fixture_canvas(name: &'static str, content: impl IntoElement) -> View {
    let bottom = name == "Align";
    view()
        .flex_1()
        .min_h(px(0.))
        .when(bottom, |v| v.justify_end())
        .child(
            view()
                .test_id("component-fixture")
                .role(AccessibilityRole::Region)
                .label(name)
                .flex_shrink_0()
                .p_6()
                .items_start()
                .child(content),
        )
}

pub(crate) fn page() -> View {
    use nsh_core::url_scheme::HistoryBehavior;

    let page = signal(None::<DocsPage>);
    // A history entry can switch the standalone example without changing
    // the Blocks category. Keep the query in the same URL listener.
    let block_preview = signal(None);
    let fixture = signal(None::<String>);
    let sidebar_offset = stored(Point::<Points>::default());
    spawn(async move {
        let mut previous_appearance = None;
        let mut show = |url: &str| {
            let (target, canonical) = docs_location(url);
            let mut selected = None;
            let mut fixture_dark = false;
            if target.path().starts_with("/docs/components/")
                && let Some((_, query)) = url.split('#').next().unwrap_or_default().split_once('?')
            {
                for field in query.split('&') {
                    if let Some(name) = field.strip_prefix("fixture=") {
                        selected = Some(name.to_owned());
                    }
                    fixture_dark |= field == "theme=dark";
                }
            }
            // Keep the current article and its scroll state on ordinary URL updates.
            if fixture.get_untracked() != selected {
                fixture.set(selected.clone());
            }
            let appearance = match target {
                DocsPage::ChartPreview(preview) => preview.appearance,
                _ if selected.is_some() => Some(if fixture_dark {
                    Appearance::Dark
                } else {
                    Appearance::Light
                }),
                _ => None,
            };
            if let Some(appearance) = appearance {
                previous_appearance.get_or_insert_with(|| {
                    if dark() {
                        Appearance::Dark
                    } else {
                        Appearance::Light
                    }
                });
                set_color_scheme(appearance);
            } else if let Some(appearance) = previous_appearance.take() {
                set_color_scheme(appearance);
            }
            let preview = match target {
                DocsPage::Blocks(_) => blocks_gallery::Preview::from_address(url),
                _ => None,
            };
            if block_preview.get_untracked() != preview {
                block_preview.set(preview);
            }
            page.set(Some(target));
            if let Some(canonical) = canonical {
                let _ = set_app_url_with(canonical, HistoryBehavior::Replace);
            }
        };
        let initial = app_url().await;
        show(initial.as_deref().unwrap_or("/"));
        loop {
            show(&next_app_url_change().await.url);
        }
    });
    let navigation = Navigation {
        page,
        block_preview,
    };
    provide_context(navigation);
    let navigate = move |target| navigation.navigate(target);
    #[cfg(any(target_os = "linux", target_os = "windows"))]
    desktop::install(navigate);
    view()
        .flex_1()
        .child(when(
            move || {
                page.get().is_some_and(|page| {
                    !matches!(
                        page,
                        DocsPage::Blocks(_) | DocsPage::Relay | DocsPage::ChartPreview(_)
                    )
                })
            },
            move || {
                dynamic(move || {
                    if let Some(name) = fixture.get() {
                        provide_context(PreviewFixture {
                            name,
                            content: stored(None),
                        });
                    }
                    docs_layout(page, navigate, toggle_theme, sidebar_offset)
                })
            },
        ))
        .child(when(
            move || page.get() == Some(DocsPage::Relay),
            move || crate::blocks::page(move || navigate(DocsPage::Drawer), toggle_theme),
        ))
        .child(lazy_route(page, true))
}

fn docs_layout(
    page: Signal<Option<DocsPage>>,
    navigate: impl Fn(DocsPage) + Copy + 'static,
    toggle_theme: impl Fn() + Copy + 'static,
    sidebar_offset: Stored<Point<Points>>,
) -> View {
    let sections = ArticleSections {
        scroll_ref: element_ref(),
        entries: stored(Vec::new()),
        names: signal(Vec::new()),
        selected: signal(None),
    };
    provide_context(sections);
    let non_modal = Drawer::new(signal(false));
    let search_open = signal(false);
    let is_drawer = move || page.get() == Some(DocsPage::Drawer);
    let is_create = move || page.get() == Some(DocsPage::Create);
    let open = signal(false);
    let ready = signal(false);
    provide_context(CreateExport { open, ready });
    effect(move || {
        if !is_create() {
            open.set(false);
            ready.set(false);
        }
    });
    let is_editorial = move || {
        matches!(
            page.get(),
            Some(DocsPage::Create | DocsPage::Charts(_) | DocsPage::Typeset)
        )
    };
    let articles = view()
        .flex_1()
        .min_h(px(0.0))
        .min_w(px(0.0))
        .child(when(is_drawer, move || drawer_page(non_modal)))
        .child(when(
            move || page.get() == Some(DocsPage::Installation),
            create::installation,
        ));
    let articles = articles.child(lazy_route(page, false));
    if use_context::<PreviewFixture>().is_some() {
        return articles
            .bg(|| theme().background)
            .text_color(|| theme().foreground);
    }
    view()
        .flex_1()
        .bg(|| theme().background)
        .text_color(|| theme().foreground)
        .child(dynamic(move || {
            let current = page.get().unwrap_or(DocsPage::Drawer);
            if current == DocsPage::Drawer || COMPONENTS.iter().any(|route| route.0 == current) {
                article_header(current, navigate, toggle_theme, sections, search_open)
            } else {
                docs_header(
                    current,
                    move || mobile_navigation(current, navigate, |_| None),
                    || None,
                    move || navigate(DocsPage::Drawer),
                    navigate,
                    toggle_theme,
                    search_open,
                )
            }
        }))
        .child(
            view()
                .flex_1()
                .min_h(px(0.0))
                .flex_row()
                .child(when(
                    move || desktop_navigation() && !is_editorial(),
                    move || sidebar(page, navigate, sidebar_offset),
                ))
                .child(articles),
        )
        .child(when(is_drawer, move || drawer::non_modal_panel(non_modal)))
        .child(search_dialog(search_open, navigate))
}

#[derive(Clone, Copy)]
struct SearchOpen(Signal<bool>);

/// The gallery and Blocks share the same on-demand command palette.
#[component]
pub fn WebSearch() -> impl IntoElement {
    let SearchOpen(open) = use_context::<SearchOpen>().expect("search state");
    let navigation = use_context::<Navigation>().expect("gallery navigation");
    component_search(open, move |target| navigation.navigate(target))
}

pub(crate) fn search_dialog(
    open: Signal<bool>,
    navigate: impl Fn(DocsPage) + Copy + 'static,
) -> AnyElement {
    effect(move || {
        if !open.get() {
            on_key("mod+k", move |_| open.set(true));
        }
    });
    when(open, move || {
        on_key("mod+k", move |_| open.set(false));
        #[cfg(target_arch = "wasm32")]
        {
            let _ = navigate;
            provide_context(SearchOpen(open));
            ComponentElement::<WebSearch>::by_name(())
        }
        #[cfg(not(target_arch = "wasm32"))]
        component_search(open, navigate)
    })
    .into_element()
}

fn component_search(open: Signal<bool>, navigate: impl Fn(DocsPage) + 'static) -> impl IntoElement {
    use crate::examples::toggle_examples::icon;
    let pages = [
        ("Installation", DocsPage::Installation),
        ("Blocks", DocsPage::Blocks(BlocksCategory::Featured)),
        ("Charts", DocsPage::Charts(charts::Category::Area)),
        ("Typeset", DocsPage::Typeset),
        ("Create", DocsPage::Create),
    ];
    let items = pages
        .into_iter()
        .map(|(label, page)| CommandItem::new(page.path(), label).group("Pages"))
        .chain(
            component_pages()
                .map(|page| CommandItem::new(page.path(), page.label()).group("Components")),
        )
        .collect::<Vec<_>>();
    let list = nsh_base::command()
        .items(items)
        .accessibility_label("Search components")
        .search_accessibility_label("Search components")
        .auto_focus(true)
        .placeholder("Search documentation...")
        .search_bar_class(
            "h-9 flex-row items-center gap-2 px-3 rounded-lg bg-muted border border-border",
        )
        .search_class(
            "h-9 min-w-0 flex-1 text-sm text-foreground placeholder:text-muted-foreground",
        )
        .search_prefix(icon(SEARCH_ICON, false).text_color(|| theme().muted_foreground))
        .list_class(|| {
            if window().height.0 < 540. {
                Some(SharedString::from("max-h-40 pt-1"))
            } else {
                Some(SharedString::from("h-80 max-h-80 pt-1"))
            }
        })
        .group_class("px-3 pt-3 pb-1 text-xs font-medium text-muted-foreground")
        .item_class(
            "min-h-9 px-3 rounded-md focus:bg-muted border border-transparent focus:border-border",
        )
        .empty(muted("No results found.").py_6().text_center())
        .render_item(|item: &CommandEntry| {
            let path = if item.group.as_deref() == Some("Components") {
                "M8 1l6 3.5v7L8 15l-6-3.5v-7ZM2 4.5l6 3.5 6-3.5M8 8v7"
            } else {
                "M3 8h10M9 4l4 4-4 4"
            };
            view()
                .flex_row()
                .min_h(px(34.))
                .items_center()
                .gap_2()
                .child(icon(path, false).text_color(|| theme().muted_foreground))
                .child(text(item.label.clone()).font_family(GEIST).text_sm())
        })
        .on_select(move |path: &SharedString| {
            if let Some(page) = DocsPage::from_path(path.as_str()) {
                open.set(false);
                navigate(page);
            }
        })
        .on_cancel(move || open.set(false));
    let footer = view()
        .h(px(40.))
        .flex_row()
        .items_center()
        .gap_1()
        .px_3()
        .border_t(px(1.))
        .border_color(|| theme().border)
        .bg(|| theme().muted)
        .child(shortcut_key("↵"))
        .child(
            muted("Go to Page")
                .text_xs()
                .font_weight(FontWeight::MEDIUM),
        );
    nsh_base::dialog()
        .label("Command Palette")
        .accessibility_description("Search documentation")
        .animation(ModalAnimation::Fade)
        .close_on_escape(false)
        .close_on_swipe(false)
        .on_cancel(move || open.set(false))
        .child(
            view()
                .absolute()
                .inset_0()
                .on_press(move || open.set(false)),
        )
        .child(
            view()
                .absolute()
                .inset_0()
                .items_center()
                .pt(|| px((window().height.0 * 0.145).min((window().height.0 - 432.).max(12.))))
                .pointer_events(PointerEvents::BoxNone)
                .child(
                    view()
                        .test_id("command-dialog-panel")
                        .w(|| px((window().width.0 - 32.).clamp(0., 520.)))
                        .font_family(GEIST)
                        .text_color(|| theme().popover_foreground)
                        .bg(|| theme().popover)
                        .rounded(px(14.))
                        .overflow_hidden()
                        .border(px(4.))
                        .border_color(|| theme().border)
                        .shadow_lg()
                        .child(view().p_2().child(list))
                        .child(footer),
                ),
        )
}

fn component_article(page: DocsPage, description: &'static str) -> View {
    view()
        .w_full()
        .max_w(px(720.0))
        .self_center()
        .px(|| px(if window().width.0 < 760.0 { 24.0 } else { 40.0 }))
        .pt(|| px(if desktop_navigation() { 48.0 } else { 24.0 }))
        .pb_16()
        .gap_6()
        .child(
            view()
                .gap_2()
                .font_family(GEIST)
                .child(
                    text(page.label())
                        .role(AccessibilityRole::Header)
                        .text_size(px(30.))
                        .font_weight(FontWeight::SEMIBOLD),
                )
                .child(muted(description).text_base().max_w(px(380.))),
        )
}

fn reference_link(label: &'static str, url: &'static str) -> View {
    Button::new(label)
        .variant(ButtonVariant::Link)
        .href(url)
        .px_0()
}

fn reference(url: &'static str) -> View {
    section_anchor("Reference")
        .items_start()
        .gap_3()
        .child(section_title("Reference"))
        .child(reference_link("Base UI reference", url))
}

// Resolve both tables at compile time. A runtime lookup links the source and
// render functions for every example into a common WebAssembly module.
macro_rules! example {
    ($page:path, $label:expr, $contents:expr) => {{
        let source = const { crate::native_variants::source($page, $label).unwrap() };
        example_with_rsx(
            $label,
            $contents,
            source.rust,
            Some(source.tsx),
            Some(source.rsx),
        )
    }};
    ($page:path, $label:expr, $contents:expr, $rust:expr, $upstream:expr $(,)?) => {
        example_resolved(
            const { crate::native_variants::source($page, $label) },
            const { crate::native_examples::source($label) },
            $label,
            $contents,
            $rust,
            $upstream,
        )
    };
}

fn accordion_page() -> View {
    let article = component_article(
        DocsPage::Accordion,
        "Interactive headings that expand and collapse sections of content.",
    );
    macro_rules! demo {
        ($name:ident, $title:literal) => {
            example!(
                DocsPage::Accordion,
                $title,
                view()
                    .w_full()
                    .max_w(px(384.0))
                    .child(accordion_examples::$name::preview()),
                include_str!(concat!(
                    "examples/accordion_examples/",
                    stringify!($name),
                    "_rust.rs"
                )),
                include_str!(concat!(
                    "../../../vendors/shadcn/accordion/accordion-",
                    stringify!($name),
                    ".tsx"
                )),
            )
        };
    }
    article
        .child(demo!(demo, "Accordion demo"))
        .child(install::section(DocsPage::Accordion))
        .child(heading("Usage"))
        .child(muted("Create an Accordion with the IDs of the items that start open. Each AccordionItem pairs a trigger and a content panel. Pass a signal with with_value to share the selection with the rest of your app."))
        .child(heading("Basic"))
        .child(demo!(basic, "Basic"))
        .child(heading("Multiple"))
        .child(demo!(multiple, "Multiple"))
        .child(heading("Disabled"))
        .child(demo!(disabled, "Disabled"))
        .child(heading("Borders"))
        .child(demo!(borders, "Borders"))
        .child(heading("Card"))
        .child(demo!(card, "Card"))
        .child(heading("RTL"))
        .child(demo!(rtl, "RTL"))
        .child(heading("API Reference"))
        .child(api_row("Accordion", "Set defaults, share state with a signal, allow multiple open items, or set the layout direction."))
        .child(api_row("AccordionItem", "Assign a stable ID and optionally disable the trigger."))
        .child(api_row("AccordionTrigger / AccordionContent", "Set the trigger label and supply any Native Shell elements as panel content."))
        .child(reference("https://ui.shadcn.com/docs/components/base/accordion"))
}

fn alert_page() -> View {
    macro_rules! demo {
        ($name:ident, $title:literal) => {
            example!(
                DocsPage::Alert,
                $title,
                view()
                    .w_full()
                    .max_w(px(448.0))
                    .child(alert_examples::$name::preview()),
                include_str!(concat!(
                    "examples/alert_examples/",
                    stringify!($name),
                    "_rust.rs"
                )),
                include_str!(concat!(
                    "../../../vendors/shadcn/alert/alert-",
                    stringify!($name),
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Alert,
        "A callout that draws attention to a message or action.",
    )
    .child(demo!(demo, "Alert demo"))
    .child(install::section(DocsPage::Alert))
    .child(heading("Usage"))
    .child(muted(
        "Compose an Alert with a title and description. Add an optional icon or action.",
    ))
    .child(heading("Basic"))
    .child(demo!(basic, "Basic"))
    .child(heading("Destructive"))
    .child(demo!(destructive, "Destructive"))
    .child(heading("Action"))
    .child(demo!(action, "Action"))
    .child(heading("Custom Colors"))
    .child(demo!(colors, "Custom Colors"))
    .child(heading("RTL"))
    .child(demo!(rtl, "RTL"))
    .child(heading("API Reference"))
    .child(api_row(
        "Alert",
        "Set the variant, adaptive colors, or layout direction.",
    ))
    .child(api_row(
        "AlertTitle / AlertDescription",
        "Set the text or render custom description content.",
    ))
    .child(api_row(
        "AlertAction",
        "Add an action control beside the message.",
    ))
    .child(reference(
        "https://ui.shadcn.com/docs/components/base/alert",
    ))
}

fn alert_dialog_page() -> View {
    macro_rules! demo {
        ($module:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::AlertDialog,
                $title,
                alert_dialog_examples::$module::preview(),
                include_str!(concat!(
                    "examples/alert_dialog_examples/",
                    stringify!($module),
                    "_rust.rs"
                )),
                include_str!(concat!(
                    "../../../vendors/shadcn/alert-dialog/alert-dialog-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::AlertDialog,
        "A modal dialog that asks the user to confirm an important action.",
    )
    .child(demo!(demo, "demo", "Alert Dialog demo"))
    .child(install::section(DocsPage::AlertDialog))
    .child(heading("Usage"))
    .child(muted("Share one AlertDialog state between the trigger and content. Compose the header and footer, and pass a callback to AlertDialogAction to handle confirmation."))
    .child(heading("Basic"))
    .child(demo!(basic, "basic", "Basic"))
    .child(heading("Small"))
    .child(demo!(small, "small", "Small"))
    .child(heading("Media"))
    .child(demo!(media, "media", "Media"))
    .child(heading("Small with Media"))
    .child(demo!(small_media, "small-media", "Small with Media"))
    .child(heading("Destructive"))
    .child(demo!(destructive, "destructive", "Destructive"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("AlertDialogContent", "Default and Small sizes. Set direction for right-to-left layouts."))
    .child(api_row("AlertDialogHeader / AlertDialogFooter", "Compose the title, description, optional media, cancel, and confirm actions."))
    .child(reference("https://ui.shadcn.com/docs/components/base/alert-dialog"))
}

fn aspect_ratio_page() -> View {
    macro_rules! demo {
        ($name:ident, $title:literal) => {
            example!(
                DocsPage::AspectRatio,
                $title,
                aspect_ratio_examples::$name::preview(),
                include_str!(concat!(
                    "examples/aspect_ratio_examples/",
                    stringify!($name),
                    "_rust.rs"
                )),
                include_str!(concat!(
                    "../../../vendors/shadcn/aspect-ratio/aspect-ratio-",
                    stringify!($name),
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::AspectRatio,
        "A frame that keeps its proportions as the available width changes.",
    )
    .child(demo!(demo, "Aspect Ratio demo"))
    .child(install::section(DocsPage::AspectRatio))
    .child(heading("Usage"))
    .child(muted("Pass the ratio as width divided by height, then place the frame in a container with a defined width. Use object_fit(ResizeMode::Cover) to fill it with an image while preserving the image’s proportions."))
    .child(heading("Square"))
    .child(demo!(square, "Square"))
    .child(heading("Portrait"))
    .child(demo!(portrait, "Portrait"))
    .child(heading("RTL"))
    .child(demo!(rtl, "RTL"))
    .child(heading("API Reference"))
    .child(api_row("AspectRatio::new(ratio, child)", "Use a positive width-to-height ratio. The ratio can be bound to a signal."))
    .child(reference("https://ui.shadcn.com/docs/components/base/aspect-ratio"))
}

fn attachment_page() -> View {
    macro_rules! demo {
        ($name:ident, $title:literal) => {
            example!(
                DocsPage::Attachment,
                $title,
                attachment_examples::$name::preview(),
                include_str!(concat!(
                    "examples/attachment_examples/",
                    stringify!($name),
                    "_rust.rs"
                )),
                include_str!(concat!(
                    "../../../vendors/shadcn/attachment/attachment-",
                    stringify!($name),
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Attachment,
        "File cards with previews, status, and independent actions.",
    )
    .child(demo!(demo, "Attachment demo"))
    .child(install::section(DocsPage::Attachment))
    .child(heading("Usage"))
    .child(muted("Compose AttachmentMedia, AttachmentContent, and optional AttachmentActions. Set the state, size, and orientation on Attachment."))
    .child(heading("Image"))
    .child(demo!(image, "Image"))
    .child(heading("States"))
    .child(demo!(states, "States"))
    .child(heading("Sizes"))
    .child(demo!(sizes, "Sizes"))
    .child(heading("Group"))
    .child(demo!(group, "Group"))
    .child(heading("Trigger"))
    .child(demo!(trigger, "Trigger"))
    .child(heading("Accessibility"))
    .child(muted("Label the card trigger and each icon-only action. Use Left and Right to scroll a focused group. Describe failures in text."))
    .child(heading("API Reference"))
    .child(api_row("Attachment", "Set idle, uploading, processing, error, or done. Use default, small, or extra-small sizes."))
    .child(api_row("AttachmentGroup", "Arrange equal-width cards in a horizontal scrolling group."))
    .child(reference("https://ui.shadcn.com/docs/components/base/attachment"))
}

fn avatar_page() -> View {
    macro_rules! demo {
        ($rust:ident, $rsx:ident, $tsx:ident, $title:literal) => {
            example_with_rsx(
                $title,
                avatar_examples::$rust::example(),
                avatar_examples::$rust::CODE,
                Some(tsx_examples::$tsx::EXAMPLE),
                Some(avatar_examples::$rsx::CODE),
            )
        };
    }
    component_article(
        DocsPage::Avatar,
        "A profile image with a fallback, optional badge, and grouping.",
    )
    .child(example_with_rsx(
        "Avatar demo",
        avatar_rsx::example(),
        avatar_rust::CODE,
        Some(tsx_examples::avatar::EXAMPLE),
        Some(avatar_rsx::CODE),
    ))
    .child(install::section(DocsPage::Avatar))
    .child(demo!(demo_rust, demo, avatar_demo, "Avatar group preview"))
    .child(heading("Usage"))
    .child(muted("Compose AvatarImage and AvatarFallback inside Avatar. Set the accessible name on Avatar and add an optional AvatarBadge."))
    .child(heading("Basic"))
    .child(demo!(basic_rust, basic, avatar_basic, "Basic"))
    .child(heading("Badge"))
    .child(demo!(badge_rust, badge, avatar_badge, "Badge"))
    .child(heading("Badge with Icon"))
    .child(demo!(badge_icon_rust, badge_icon, avatar_badge_icon, "Badge with Icon"))
    .child(heading("Avatar Group"))
    .child(demo!(group_rust, group, avatar_group, "Avatar Group"))
    .child(heading("Avatar Group Count"))
    .child(demo!(group_count_rust, group_count, avatar_group_count, "Avatar Group Count"))
    .child(heading("Avatar Group with Icon"))
    .child(demo!(group_count_icon_rust, group_count_icon, avatar_group_count_icon, "Avatar Group with Icon"))
    .child(heading("Sizes"))
    .child(demo!(size_rust, size, avatar_size, "Sizes"))
    .child(heading("Dropdown"))
    .child(demo!(dropdown_rust, dropdown, avatar_dropdown, "Dropdown"))
    .child(heading("RTL"))
    .child(demo!(rtl_rust, rtl, avatar_rtl, "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Avatar", "Use a name with an optional image, fallback, and status badge."))
    .child(api_row("AvatarGroup", "Overlap avatars and supply an accessible count or icon for additional members."))
    .child(reference("https://ui.shadcn.com/docs/components/base/avatar"))
}

fn badge_page() -> View {
    macro_rules! demo {
        ($module:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::Badge,
                $title,
                badge_examples::$module::preview(),
                include_str!(concat!(
                    "examples/badge_examples/",
                    stringify!($module),
                    "_rust.rs"
                )),
                include_str!(concat!(
                    "../../../vendors/shadcn/badge/badge-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Badge,
        "A compact label for a status, category, or link.",
    )
    .child(example_with_rsx(
        "Badge composition",
        badge_examples::composition_rsx::example(),
        badge_examples::composition_rust::CODE,
        Some(tsx_examples::badge::EXAMPLE),
        Some(badge_examples::composition_rsx::CODE),
    ))
    .child(install::section(DocsPage::Badge))
    .child(heading("Usage"))
    .child(muted("Use badge().child(...) to supply visible content. Set the variant or add an optional leading or trailing icon."))
    .child(muted("To use this TSX example, call components::badge::tsx::register in your nsh-foundation/native module."))
    .child(demo!(demo, "demo", "Badge demo"))
    .child(heading("Variants"))
    .child(demo!(variants, "variants", "Variants"))
    .child(heading("With Icon"))
    .child(demo!(icon, "icon", "With Icon"))
    .child(heading("With Spinner"))
    .child(demo!(spinner, "spinner", "With Spinner"))
    .child(heading("Link"))
    .child(demo!(link, "link", "Link"))
    .child(heading("Custom Colors"))
    .child(demo!(colors, "colors", "Custom Colors"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Badge", "Set the variant or adaptive colors. Add icon_start or icon_end, or set href to make the badge a link."))
    .child(reference("https://ui.shadcn.com/docs/components/base/badge"))
}

fn breadcrumb_page() -> View {
    macro_rules! demo {
        ($module:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::Breadcrumb,
                $title,
                breadcrumb_examples::$module::preview(),
                include_str!(concat!(
                    "examples/breadcrumb_examples/",
                    stringify!($module),
                    "_rust.rs"
                )),
                include_str!(concat!(
                    "../../../vendors/shadcn/breadcrumb/breadcrumb-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Breadcrumb,
        "A navigation trail that shows the current page and its parent pages.",
    )
    .child(demo!(demo, "demo", "Breadcrumb demo"))
    .child(install::section(DocsPage::Breadcrumb))
    .child(heading("Usage"))
    .child(muted("Build a BreadcrumbList from BreadcrumbItem entries and mark the current location with BreadcrumbPage. Add separators between entries."))
    .child(heading("Basic"))
    .child(demo!(basic, "basic", "Basic"))
    .child(heading("Custom separator"))
    .child(demo!(separator, "separator", "Custom separator"))
    .child(heading("Dropdown"))
    .child(demo!(dropdown, "dropdown", "Dropdown"))
    .child(heading("Collapsed"))
    .child(demo!(ellipsis, "ellipsis", "Collapsed"))
    .child(heading("Link component"))
    .child(demo!(link, "link", "Link component"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("BreadcrumbLink", "Open a URL or supply a custom surface and navigation callback."))
    .child(api_row("BreadcrumbSeparator / BreadcrumbEllipsis", "Customize the separator or represent hidden levels."))
    .child(reference("https://ui.shadcn.com/docs/components/base/breadcrumb"))
}

fn bubble_page() -> View {
    macro_rules! demo {
        ($module:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::Bubble,
                $title,
                bubble_examples::$module::preview(),
                include_str!(concat!(
                    "examples/bubble_examples/",
                    stringify!($module),
                    "_rust.rs"
                )),
                include_str!(concat!(
                    "../../../vendors/shadcn/bubble/bubble-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Bubble,
        "A conversational surface for messages, actions, and reactions.",
    )
    .child(demo!(demo, "demo", "Bubble demo"))
    .child(install::section(DocsPage::Bubble))
    .child(heading("Usage"))
    .child(muted("Wrap a message or control in BubbleContent. Set its variant and alignment on Bubble. Use BubbleGroup for consecutive messages."))
    .child(heading("Variants"))
    .child(demo!(variants, "variants", "Variants"))
    .child(heading("Alignment"))
    .child(demo!(alignment, "alignment", "Alignment"))
    .child(heading("Bubble Group"))
    .child(demo!(group_demo, "group-demo", "Bubble Group"))
    .child(heading("Links and Buttons"))
    .child(demo!(link_button, "link-button", "Links and Buttons"))
    .child(heading("Reactions"))
    .child(demo!(reactions, "reactions", "Reactions"))
    .child(heading("Show More / Collapsible"))
    .child(demo!(collapsible, "collapsible", "Show More / Collapsible"))
    .child(heading("Tooltip"))
    .child(demo!(tooltip, "tooltip", "Tooltip"))
    .child(heading("Popover"))
    .child(demo!(popover, "popover", "Popover"))
    .child(heading("API Reference"))
    .child(api_row("Bubble / BubbleContent", "Set the appearance and alignment. Use text, a button, a link, or a custom surface."))
    .child(api_row("BubbleReactions", "Position reactions at the top or bottom. Give an emoji-only row a descriptive label."))
    .child(reference("https://ui.shadcn.com/docs/components/base/bubble"))
}

fn button_page() -> View {
    macro_rules! demo {
        ($module:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::Button,
                $title,
                button_examples::$module::preview(),
                include_str!(concat!(
                    "examples/button_examples/",
                    stringify!($module),
                    "_rust.rs"
                )),
                include_str!(concat!(
                    "../../../vendors/shadcn/button/button-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Button,
        "A control that runs an action or opens a destination.",
    )
    .child(example_with_rsx(
        "Button composition",
        button_examples::composition_rsx::example(),
        button_examples::composition_rust::CODE,
        Some(tsx_examples::button::EXAMPLE),
        Some(button_examples::composition_rsx::CODE),
    ))
    .child(install::section(DocsPage::Button))
    .child(heading("Usage"))
    .child(muted("Use button().child(...) for visible content. Set accessibility_label for icon-only buttons. Apply style_with before attaching an on_press callback or href."))
    .child(muted("To use this TSX example, call components::button::tsx::register in your nsh-foundation/native module."))
    .child(demo!(demo, "demo", "Button demo"))
    .child(heading("Cursor"))
    .child(muted("Buttons use the default cursor. Call pointer_cursor to show a pointer on hover."))
    .child(heading("Size"))
    .child(demo!(size, "size", "Size"))
    .child(heading("Default"))
    .child(demo!(default, "default", "Default"))
    .child(heading("Outline"))
    .child(demo!(outline, "outline", "Outline"))
    .child(heading("Secondary"))
    .child(demo!(secondary, "secondary", "Secondary"))
    .child(heading("Ghost"))
    .child(demo!(ghost, "ghost", "Ghost"))
    .child(heading("Destructive"))
    .child(demo!(destructive, "destructive", "Destructive"))
    .child(heading("Link"))
    .child(demo!(link, "link", "Link"))
    .child(heading("Icon"))
    .child(demo!(icon, "icon", "Icon"))
    .child(heading("With Icon"))
    .child(demo!(with_icon, "with-icon", "With Icon"))
    .child(heading("Rounded"))
    .child(demo!(rounded, "rounded", "Rounded"))
    .child(heading("Spinner"))
    .child(demo!(spinner, "spinner", "Spinner"))
    .child(heading("Button Group"))
    .child(demo!(group_demo, "group-demo", "Button Group"))
    .child(heading("As Link"))
    .child(demo!(render, "render", "As Link"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Button", "Set a variant or size, customize the radius, or supply leading and trailing icons."))
    .child(api_row("disabled / loading", "Set either state with a bool or bind it to a signal. Loading adds a spinner and blocks activation."))
    .child(reference("https://ui.shadcn.com/docs/components/base/button"))
}

fn button_group_page() -> View {
    macro_rules! demo {
        ($module:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::ButtonGroup,
                $title,
                button_group_examples::$module::preview(),
                include_str!(concat!(
                    "examples/button_group_examples/",
                    stringify!($module),
                    "_rust.rs"
                )),
                include_str!(concat!(
                    "../../../vendors/shadcn/button-group/button-group-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::ButtonGroup,
        "Join related buttons, inputs, and menu triggers in one labelled control group.",
    )
    .child(example!(DocsPage::ButtonGroup,
        "Button Group demo",
        button_examples::group_demo::preview(),
        include_str!("examples/button_examples/group_demo_rust.rs"),
        include_str!("../../../vendors/shadcn/button-group/button-group-demo.tsx"),
    ))
    .child(install::section(DocsPage::ButtonGroup))
    .child(heading("Usage"))
    .child(muted("Pass an accessible label to ButtonGroup. Add native controls with child and use control to style the visible trigger of a compound control. Tab moves between individually focusable controls."))
    .child(heading("Orientation"))
    .child(demo!(orientation, "orientation", "Orientation"))
    .child(heading("Size"))
    .child(demo!(size, "size", "Size"))
    .child(heading("Nested"))
    .child(demo!(nested, "nested", "Nested"))
    .child(heading("Separator"))
    .child(demo!(separator, "separator", "Separator"))
    .child(heading("Split"))
    .child(demo!(split, "split", "Split"))
    .child(heading("Input"))
    .child(demo!(input, "input", "Input"))
    .child(heading("Input Group"))
    .child(demo!(input_group, "input-group", "Input Group"))
    .child(heading("Dropdown Menu"))
    .child(demo!(dropdown, "dropdown", "Dropdown Menu"))
    .child(heading("Select"))
    .child(demo!(select, "select", "Select"))
    .child(heading("Popover"))
    .child(demo!(popover, "popover", "Popover"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("ButtonGroup", "Join controls horizontally or vertically. Use separate to leave space between subgroups."))
    .child(api_row("ButtonGroupSeparator / ButtonGroupText", "Add a divider or styled label among a group's controls."))
    .child(reference("https://ui.shadcn.com/docs/components/base/button-group"))
}

fn calendar_page() -> View {
    macro_rules! demo {
        ($module:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::Calendar,
                $title,
                calendar_examples::$module::preview(),
                include_str!(concat!(
                    "examples/calendar_examples/",
                    stringify!($module),
                    "_rust.rs"
                )),
                include_str!(concat!(
                    "../../../vendors/shadcn/calendar/calendar-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Calendar,
        "An interactive calendar for selecting dates and date ranges.",
    )
    .child(demo!(demo, "demo", "Calendar demo"))
    .child(install::section(DocsPage::Calendar))
    .child(heading("Usage"))
    .child(muted("Use Calendar::new for a single date or range(true) for a date range. Bind a signal to value to share the selection."))
    .child(heading("Persian / Hijri / Jalali Calendar"))
    .child(demo!(hijri, "hijri", "Persian / Hijri / Jalali Calendar"))
    .child(heading("Selected Date (With TimeZone)"))
    .child(demo!(timezone, "timezone", "Selected Date (With TimeZone)"))
    .child(heading("Basic"))
    .child(demo!(basic, "basic", "Basic"))
    .child(heading("Range Calendar"))
    .child(demo!(range, "range", "Range Calendar"))
    .child(heading("Month and Year Selector"))
    .child(demo!(caption, "caption", "Month and Year Selector"))
    .child(heading("Presets"))
    .child(demo!(presets, "presets", "Presets"))
    .child(heading("Date and Time Picker"))
    .child(demo!(time, "time", "Date and Time Picker"))
    .child(heading("Booked dates"))
    .child(demo!(booked_dates, "booked-dates", "Booked dates"))
    .child(heading("Custom Cell Size"))
    .child(demo!(custom_days, "custom-days", "Custom Cell Size"))
    .child(heading("Week Numbers"))
    .child(demo!(week_numbers, "week-numbers", "Week Numbers"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Calendar", "Select single dates or ranges. Configure months, cell size, unavailable dates, RTL, Persian display and week numbers."))
    .child(api_row("local_today / date_at_offset", "Read the device's local calendar date or interpret a timestamp at a fixed offset."))
    .child(reference("https://ui.shadcn.com/docs/components/base/calendar"))
}

fn card_page() -> View {
    macro_rules! demo {
        ($module:ident, $function:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::Card,
                $title,
                card_examples::$module::$function(),
                include_str!(concat!(
                    "examples/card_examples/",
                    stringify!($module),
                    "_rust.rs"
                )),
                include_str!(concat!("../../../vendors/shadcn/card/card-", $name, ".tsx")),
            )
        };
    }
    component_article(
        DocsPage::Card,
        "Group a title, description, content, and actions in a surface.",
    )
    .child(example_with_rsx(
        "Card composition",
        card_examples::composition_rsx::example(),
        card_examples::composition_rust::CODE,
        Some(const { crate::native_examples::source("Card composition").unwrap().tsx }),
        Some(card_examples::composition_rsx::CODE),
    ))
    .child(install::section(DocsPage::Card))
    .child(heading("Composition"))
    .child(muted("Use CardHeader for CardTitle, CardDescription, and CardAction. Put the main body in CardContent and the actions in CardFooter."))
    .child(demo!(login, preview, "demo", "Card demo"))
    .child(heading("Size"))
    .child(demo!(small, preview, "small", "Small"))
    .child(heading("Spacing"))
    .child(demo!(login, spacing, "spacing", "Spacing"))
    .child(demo!(edge_to_edge, preview, "edge-to-edge", "Edge to Edge"))
    .child(heading("Image"))
    .child(demo!(image, preview, "image", "Image"))
    .child(heading("RTL"))
    .child(demo!(login, rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Card", "Set a size, direction, or shared spacing signal. Use media to place a full-width cover before the header."))
    .child(api_row("CardHeader / CardTitle / CardDescription / CardAction", "Compose the card heading. The optional action sits at the end of the header."))
    .child(api_row("CardContent", "Add a main section. Use edge_to_edge to span the card and flush_footer to remove the gap above the footer."))
    .child(api_row("CardFooter", "Add an action row or a stack of controls."))
    .child(reference("https://ui.shadcn.com/docs/components/base/card"))
}

fn carousel_page() -> View {
    macro_rules! demo {
        ($example:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::Carousel,
                $title,
                carousel_examples::$example(),
                include_str!("examples/carousel_examples/variants_rust.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/carousel/carousel-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Carousel,
        "Drag or swipe to change slides. You can also scroll along the carousel, use the arrow keys, or press the navigation buttons.",
    )
    .child(example_with_rsx(
        "Carousel composition",
        view().max_w(px(360.0)).w_full().child(carousel_examples::composition_rsx::example()),
        carousel_examples::composition_rust::CODE,
        Some(const { crate::native_examples::source("Carousel composition").unwrap().tsx }),
        Some(carousel_examples::composition_rsx::CODE),
    ))
    .child(install::section(DocsPage::Carousel))
    .child(heading("Composition"))
    .child(muted("Use carousel_root().accessibility_label(...) to name the carousel. Add CarouselItem slides to CarouselContent, and place CarouselPrevious and CarouselNext around the viewport."))
    .child(demo!(demo, "demo", "Carousel demo"))
    .child(heading("Sizes"))
    .child(demo!(sizes, "size", "Sizes"))
    .child(heading("Spacing"))
    .child(demo!(spacing, "spacing", "Spacing"))
    .child(heading("Orientation"))
    .child(demo!(orientation, "orientation", "Orientation"))
    .child(heading("Options"))
    .child(muted("Use looping(true) to wrap the slides. Slides snap to the start of the viewport."))
    .child(heading("API"))
    .child(demo!(api, "api", "API"))
    .child(heading("Events"))
    .child(muted("Use on_change for selections made with the carousel. Set or read a bound index signal for programmatic navigation and the current slide."))
    .child(heading("Plugins"))
    .child(demo!(autoplay, "plugin", "Autoplay"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Carousel", "Set orientation, direction, looping, a controlled index, or an autoplay delay."))
    .child(api_row("CarouselContent / CarouselItem", "Set the track spacing, vertical viewport height, and each slide's share of the viewport."))
    .child(api_row("CarouselPrevious / CarouselNext", "The controls disable automatically at the ends and accept localized labels."))
    .child(reference("https://ui.shadcn.com/docs/components/base/carousel"))
}

fn chart_page() -> View {
    macro_rules! demo {
        ($example:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::Chart,
                $title,
                chart_examples::$example(),
                include_str!("examples/chart_examples/variants_rust.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/chart/chart-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Chart,
        "Build accessible, themed charts with Native Shell plots.",
    )
    .child(demo!(demo, "demo", "Interactive Bar Chart"))
    .child(install::section(DocsPage::Chart))
    .child(heading("Line Chart"))
    .child(example!(DocsPage::Chart,
        "Line Chart",
        chart_examples::trends::line(),
        include_str!("examples/chart_examples/trends_rust.rs"),
        include_str!("../../../vendors/shadcn/chart/chart-line-default.tsx"),
    ))
    .child(heading("Area Chart"))
    .child(example!(DocsPage::Chart,
        "Area Chart",
        chart_examples::trends::area(),
        include_str!("examples/chart_examples/trends_rust.rs"),
        include_str!("../../../vendors/shadcn/chart/chart-area-default.tsx"),
    ))
    .child(heading("Your First Chart"))
    .child(demo!(basic, "example", "Basic"))
    .child(heading("Add a Grid"))
    .child(demo!(with_grid, "example-grid", "Grid"))
    .child(heading("Add an Axis"))
    .child(demo!(with_axis, "example-axis", "Axis"))
    .child(heading("Add Tooltip"))
    .child(demo!(with_tooltip, "example-tooltip", "Add Tooltip"))
    .child(heading("Add Legend"))
    .child(demo!(with_legend, "example-legend", "Legend"))
    .child(heading("Chart Config"))
    .child(muted("ChartConfig maps each series key to a label and color. Pass values in series order and use tick to shorten the axis label. Choose Bar, Line, or Area with ChartContainer::kind."))
    .child(heading("Theming"))
    .child(muted("Use reactive theme colors such as theme().chart_1 or pass a custom color. The series color also supplies the legend and tooltip marker."))
    .child(heading("Tooltip"))
    .child(demo!(tooltip_styles, "tooltip", "Tooltip styles"))
    .child(api_row("ChartTooltipContent / ChartLegendContent", "Display series names and values with dot, line, dashed, or hidden indicators. Use formatted to supply display text for a tooltip value."))
    .child(heading("Accessibility"))
    .child(muted("Tab to the plot. The arrow keys move between points, Home and End go to either edge, and Escape clears the selected point."))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(reference("https://ui.shadcn.com/docs/components/base/chart"))
}

fn checkbox_page() -> View {
    macro_rules! demo {
        ($example:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::Checkbox,
                $title,
                checkbox_examples::$example(),
                include_str!("examples/checkbox_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/checkbox/checkbox-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Checkbox,
        "Select an option or indicate a partial selection.",
    )
    .child(demo!(demo, "demo", "Checkbox demo"))
    .child(install::section(DocsPage::Checkbox))
    .child(heading("Checked State"))
    .child(muted("Use default_checked to set the initial value. To control a checkbox, pass checked and update the state in on_change. Pressing a mixed checkbox requests a checked value."))
    .child(heading("Invalid State"))
    .child(demo!(invalid, "invalid", "Invalid State"))
    .child(heading("Basic"))
    .child(demo!(basic, "basic", "Basic"))
    .child(heading("Description"))
    .child(demo!(description, "description", "Description"))
    .child(heading("Disabled"))
    .child(demo!(disabled, "disabled", "Disabled"))
    .child(heading("Group"))
    .child(demo!(group, "group", "Group"))
    .child(heading("Table"))
    .child(demo!(table, "table", "Table"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Checkbox", "An accessible toggle with a label, optional description, and a checked, unchecked, or mixed value. Use icon_only for a labeled box inside a table or another compact layout."))
    .child(reference("https://ui.shadcn.com/docs/components/base/checkbox"))
}

fn code_block_page() -> View {
    macro_rules! demos {
        ($page:expr; $(($function:ident, $name:literal, $title:literal)),+ $(,)?) => {
            $page$(.child(heading($title)).child(example!(DocsPage::CodeBlock,
                $title,
                code_block_examples::$function(),
                include_str!("examples/code_block_examples/mod.rs"),
                include_str!(concat!("../../../vendors/shadcn/code-block/code-block-", $name, ".tsx")),
            )))+
        };
    }
    let page = component_article(
        DocsPage::CodeBlock,
        "Display source code, terminal output, and diffs.",
    )
    .child(example!(DocsPage::CodeBlock,
        "Code Block demo",
        code_block_examples::demo(),
        include_str!("examples/code_block_examples/mod.rs"),
        include_str!("../../../vendors/shadcn/code-block/code-block-demo.tsx"),
    ))
    .child(install::section(DocsPage::CodeBlock))
    .child(heading("Composition"))
    .child(muted("Put the source in CodeBlockContent. Add a CodeBlockHeader with a title and actions, place the actions directly on the block to float them, or add a CodeBlockFooter for an expansion button."));
    demos!(page;
        (basic, "basic", "Basic"),
        (header, "header", "Header"),
        (actions, "actions", "Actions"),
        (floating, "floating-actions", "Floating Actions"),
        (line_numbers, "line-numbers", "Line Numbers"),
        (start_line, "start-line", "Start Line"),
        (wrap, "wrap", "Wrap"),
        (highlighted, "highlighted-lines", "Highlighted Lines"),
        (diff, "diff", "Diff"),
        (height, "height", "Height"),
        (show_more, "show-more", "Show More"),
        (show_more_scroll, "show-more-scroll", "Max Height"),
        (size, "size", "Size"),
        (destructive, "destructive", "Destructive"),
        (trace, "trace", "Trace"),
        (tabs, "tabs", "Tabs"),
        (chat, "chat", "Message"),
        (typeset, "typeset", "Typeset"),
        (rtl, "rtl", "RTL"),
        (highlighting, "highlighting", "Syntax Highlighting"),
        (languages, "languages", "Languages"),
        (ansi, "ansi", "Terminal Output"),
        (streaming, "streaming", "Streaming"),
        (markdown, "markdown", "Markdown"),
    )
    .child(heading("API Reference"))
    .child(api_row("CodeBlock / CodeBlockHeader / CodeBlockTitle", "Compose the surface and header. Choose a default or compact size and a default or destructive appearance."))
    .child(api_row("CodeBlockContent / CodeBlockLine", "Set wrapping, start line, syntax language, and height. Supply individual lines for diff markers and emphasis."))
    .child(api_row("CodeBlockActions / CodeBlockCopyButton / CodeBlockFooter", "Add actions, copy source text, or place controls under the content."))
    .child(muted("Syntax highlighting uses bundled Syntect grammars. The Terminal Output example understands basic ANSI text colors and removes escape codes when copying."))
    .child(reference("https://ui.shadcn.com/docs/components/base/code-block"))
}

fn collapsible_page() -> View {
    macro_rules! demo {
        ($example:ident, $name:literal, $title:literal) => {
            example!(
                DocsPage::Collapsible,
                $title,
                collapsible_examples::$example(),
                include_str!("examples/collapsible_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/collapsible/collapsible-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Collapsible,
        "Reveal or hide a section of content.",
    )
    .child(demo!(demo, "demo", "Collapsible demo"))
    .child(install::section(DocsPage::Collapsible))
    .child(heading("Composition"))
    .child(muted("Pair a CollapsibleTrigger with CollapsibleContent. Use header to place the trigger beside a title or a persistent summary."))
    .child(heading("Controlled State"))
    .child(muted("Set default_open for an initial value. Bind open to a signal and update it in on_open_change to control the panel."))
    .child(heading("Basic"))
    .child(demo!(basic, "basic", "Basic"))
    .child(heading("Settings Panel"))
    .child(demo!(settings, "settings", "Settings Panel"))
    .child(heading("File Tree"))
    .child(demo!(file_tree, "file-tree", "File Tree"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Collapsible / CollapsibleTrigger / CollapsibleContent", "Compose a disclosure, style the trigger using its open state, and provide the content that expands. Use disabled to block activation or reveal(false) to switch instantly."))
    .child(reference("https://ui.shadcn.com/docs/components/base/collapsible"))
}

fn combobox_page() -> View {
    macro_rules! demos {
        ($page:expr; $(($function:ident, $name:literal, $title:literal)),+ $(,)?) => {
            $page$(.child(heading($title)).child(example!(DocsPage::Combobox,
                $title,
                combobox_examples::$function(),
                include_str!("examples/combobox_examples/mod.rs"),
                include_str!(concat!("../../../vendors/shadcn/combobox/combobox-", $name, ".tsx")),
            )))+
        };
    }
    let page = component_article(
        DocsPage::Combobox,
        "Filter a list and select one or more options.",
    )
    .child(example!(DocsPage::Combobox,
        "Combobox demo",
        combobox_examples::demo(),
        include_str!("examples/combobox_examples/mod.rs"),
        include_str!("../../../vendors/shadcn/combobox/combobox-demo.tsx"),
    ))
    .child(install::section(DocsPage::Combobox))
    .child(heading("Usage"))
    .child(muted("Supply options as ComboboxItem values. Use group to add section labels and render_item to show additional information."))
    .child(heading("Multiple Selection"))
    .child(muted("Set multiple(true) to keep several items. Each chosen item has a remove button. Bind a value signal to read or update the selection from Rust."));
    demos!(page;
        (basic, "basic", "Basic"),
        (multiple, "multiple", "Multiple"),
        (clear, "clear", "Clear Button"),
        (groups, "groups", "Groups"),
        (custom, "custom", "Custom Items"),
        (invalid, "invalid", "Invalid"),
        (disabled, "disabled", "Disabled"),
        (auto_highlight, "auto-highlight", "Auto Highlight"),
        (popup, "popup", "Popup"),
        (input_group, "input-group", "Input Group"),
        (rtl, "rtl", "RTL"),
    )
    .child(heading("API Reference"))
    .child(api_row("Combobox", "Type to filter and highlight the first result. Use the arrow keys to move among results, Enter to select, and Escape to close."))
    .child(api_row("ComboboxItem", "Give each option a unique value and a label. Items can be grouped or disabled."))
    .child(api_row("Popup and input addons", "Use popup() for a searchable list behind a button, or prefix() to add content before the editable input."))
    .child(reference("https://ui.shadcn.com/docs/components/base/combobox"))
}

fn command_page() -> View {
    macro_rules! demo {
        ($example:ident, $title:literal) => {
            example!(
                DocsPage::Command,
                $title,
                command_examples::$example(),
                include_str!("examples/command_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/command/command-",
                    stringify!($example),
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Command,
        "Search and run commands from a palette.",
    )
    .child(demo!(demo, "Command demo"))
    .child(install::section(DocsPage::Command))
    .child(heading("Composition"))
    .child(muted("Create a Command with a list of CommandItem values. Set group, keywords, disabled, and shortcut on each item. Use on_select to run the action for the selected id."))
    .child(heading("Dialog"))
    .child(demo!(dialog, "Dialog"))
    .child(heading("Basic"))
    .child(demo!(basic, "Basic"))
    .child(heading("Shortcuts"))
    .child(demo!(shortcuts, "Shortcuts"))
    .child(heading("Groups"))
    .child(demo!(groups, "Groups"))
    .child(heading("Scrollable"))
    .child(demo!(scrollable, "Scrollable"))
    .child(heading("RTL"))
    .child(demo!(rtl, "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Command", "Use the arrows to navigate and Enter to select. Escape clears the search before dismissing an open dialog."))
    .child(api_row("CommandDialog", "Open the palette from a button or bind a shortcut such as mod+j."))
    .child(api_row("CommandItem", "Supply labels, grouping, keywords, disabled state and shortcut hints. Bind any item shortcuts in the application that owns the actions."))
    .child(reference("https://ui.shadcn.com/docs/components/base/command"))
}

fn context_menu_page() -> View {
    // Move the actual layout anchor, not just the browser's painted node.
    if let Some(fixture) = use_context::<PreviewFixture>()
        && let Some(edge) = fixture.name.strip_prefix("preview-")
    {
        let x = if edge.contains("left") {
            0.
        } else if edge.contains("right") {
            1.
        } else {
            0.5
        };
        let y = if edge.contains("top") {
            0.
        } else if edge.contains("bottom") {
            1.
        } else {
            0.5
        };
        let canvas = view().flex_1().child(
            view()
                .absolute()
                .test_id("component-fixture")
                .left(move || px((window().width.0 - 176.) * x))
                .top(move || px((window().height.0 - 42.) * y))
                .w(px(176.))
                .child(context_menu_examples::preview::example()),
        );
        fixture.content.replace(Some(canvas));
        return view();
    }

    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::ContextMenu,
                $title,
                context_menu_examples::$example(),
                include_str!("examples/context_menu_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/context-menu/context-menu-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::ContextMenu,
        "Show actions for an area with a right click or a touch hold.",
    )
    .child(demo!(demo, "demo", "Context Menu demo"))
    .child(install::section(DocsPage::ContextMenu))
    .child(heading("Usage"))
    .child(muted("Right click or hold the trigger on a touchscreen. With the trigger focused, use Shift+F10 or the Menu key. Use the arrow keys to navigate and Escape to dismiss."))
    .child(heading("Composition"))
    .child(muted("Create a ContextMenu with a trigger view. Add ContextMenuItem rows, labels, separators, and submenus as children. Keep checkbox and radio values in Rust signals."))
    .child(heading("Basic"))
    .child(demo!(basic, "basic", "Basic"))
    .child(heading("Submenu"))
    .child(demo!(submenu, "submenu", "Submenu"))
    .child(heading("Shortcuts"))
    .child(demo!(shortcuts, "shortcuts", "Shortcuts"))
    .child(heading("Groups"))
    .child(demo!(groups, "groups", "Groups"))
    .child(heading("Icons"))
    .child(demo!(icons, "icons", "Icons"))
    .child(heading("Checkboxes"))
    .child(demo!(checkboxes, "checkboxes", "Checkboxes"))
    .child(heading("Radio"))
    .child(demo!(radio_items, "radio", "Radio"))
    .child(heading("Destructive"))
    .child(demo!(destructive, "destructive", "Destructive"))
    .child(heading("Sides"))
    .child(demo!(sides, "sides", "Sides"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("Preview"))
    .child(muted("Long press or right click the note. Press the preview to open it, or choose an action below."))
    .child(example!(
        DocsPage::ContextMenu,
        "Context Menu preview",
        context_menu_examples::preview::example(),
        include_str!("examples/context_menu_examples/preview_rust.rs"),
        "",
    ))
    .child(heading("API Reference"))
    .child(api_row("ContextMenuPreview", "Place a preview beside the trigger. Press it to run on_press. Use item for simple system actions on iOS. Custom rows and explicit placement use the in-app preview."))
    .child(api_row("ContextMenu", "Pass in a trigger view. An optional placement chooses the preferred popup side. Native Shell may flip the popup to fit or show it as a sheet on compact touch devices."))
    .child(api_row("ContextMenuItem", "Attach an on_select callback. Use checkbox or radio for checked state. Shortcut labels describe application key bindings."))
    .child(api_row("Labels, separators and submenus", "Use these parts to compose groups or reveal additional actions without leaving the current context."))
    .child(reference("https://ui.shadcn.com/docs/components/base/context-menu"))
}

fn data_table_page() -> View {
    const RUST: &str = include_str!("examples/data_table_examples/mod.rs");
    component_article(
        DocsPage::DataTable,
        "Build interactive tables with typed rows, sorting, filtering, and pagination.",
    )
    .child(example!(DocsPage::DataTable,
        "Data Table demo",
        data_table_examples::demo(),
        RUST,
        include_str!("../../../vendors/shadcn/data-table/data-table-demo.tsx"),
    ))
    .child(install::section(DocsPage::DataTable))
    .child(heading("Set up Table Features"))
    .child(muted("Pass your Rust records and column definitions to DataTable::new. The table keeps page, filter, sort, visibility, and selection state."))
    .child(heading("Basic Table"))
    .child(code_block("let columns = vec![\n    DataTableColumn::new(\"Email\", 224.0, |row: &Payment| {\n        text(row.email.to_ascii_lowercase()).text_sm()\n    }).flexible(),\n];\nlet table = DataTable::new(\"Payments\", payments, columns);"))
    .child(heading("Cell Formatting"))
    .child(muted("Give each column a renderer. The payments example lowercases emails and formats amounts as US dollars. Call align_end() to align a column's header and cells."))
    .child(heading("Row Actions"))
    .child(muted("Render an action menu in a column. The sample menu copies the payment ID and displays customer or payment details inline."))
    .child(heading("Pagination"))
    .child(muted("This preview uses two rows per page so you can try Previous, Next, and page-level selection."))
    .child(example!(DocsPage::DataTable,
        "Pagination",
        data_table_examples::pagination(),
        RUST,
        include_str!("../../../vendors/shadcn/data-table/data-table-pagination.tsx"),
    ))
    .child(heading("Sorting"))
    .child(muted("Attach a comparator with sortable(). Clicking the Email header switches between ascending and descending order."))
    .child(heading("Filtering"))
    .child(muted("Call filter() with a field accessor. The input matches text without regard to case and returns to the first page on each edit."))
    .child(heading("Visibility"))
    .child(muted("The Columns menu controls which fields are shown. Use always_visible() for controls that should stay available."))
    .child(heading("Row Selection"))
    .child(muted("The header checkbox controls the current page. The footer counts selected rows across all matching pages."))
    .child(heading("Reusable Components"))
    .child(muted("Use the same typed column definitions in multiple tables. Each table keeps its own sort order, pagination, and column visibility."))
    .child(heading("RTL"))
    .child(example!(DocsPage::DataTable,
        "RTL",
        data_table_examples::rtl(),
        RUST,
        include_str!("../../../vendors/shadcn/data-table/data-table-rtl.tsx"),
    ))
    .child(reference("https://ui.shadcn.com/docs/components/base/data-table"))
}

fn date_picker_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::DatePicker,
                $title,
                date_picker_examples::$example(),
                include_str!("examples/date_picker_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/date-picker/date-picker-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::DatePicker,
        "Select a date or a range with a calendar popover.",
    )
    .child(demo!(demo, "demo", "Date Picker demo"))
    .child(install::section(DocsPage::DatePicker))
    .child(heading("Usage"))
    .child(code_block("let date = signal(Date::default());\nlet picker = DatePicker::new(\"Pick a date\").value(date);"))
    .child(heading("Composition"))
    .child(muted("DatePicker combines a trigger, Native Shell Popover, and Calendar. Supply a Rust signal to use the selection elsewhere."))
    .child(heading("Basic"))
    .child(demo!(basic, "basic", "Basic"))
    .child(heading("Range Picker"))
    .child(demo!(range, "range", "Range Picker"))
    .child(heading("Date of Birth"))
    .child(demo!(dob, "dob", "Date of Birth"))
    .child(heading("Input"))
    .child(muted("Enter an ISO date, a US numeric date, or an English month name. Press Down Arrow to open the calendar."))
    .child(demo!(input, "input", "Input"))
    .child(heading("Time Picker"))
    .child(demo!(time, "time", "Time Picker"))
    .child(heading("Natural Language Picker"))
    .child(muted("Try tomorrow, next week, next Friday, or in 2 days. Relative phrases use today's date on your device."))
    .child(demo!(natural_language, "natural-language", "Natural Language Picker"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(reference("https://ui.shadcn.com/docs/components/base/date-picker"))
}

fn dialog_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::Dialog,
                $title,
                dialog_examples::$example(),
                include_str!("examples/dialog_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/dialog/dialog-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Dialog,
        "Open a modal window for a focused task.",
    )
    .child(demo!(demo, "demo", "Dialog demo"))
    .child(install::section(DocsPage::Dialog))
    .child(heading("Usage"))
    .child(code_block("let state = Dialog::new(signal(false));\nlet trigger = DialogTrigger::new(state, \"Open Dialog\");\nlet title = DialogTitle::new(\"Edit profile\");\nlet content = DialogContent::new(state, DialogHeader::new(title));"))
    .child(heading("Composition"))
    .child(muted("Share the same Dialog state between DialogTrigger, DialogContent, and DialogClose. Compose a header from DialogTitle and DialogDescription."))
    .child(heading("Custom Close Button"))
    .child(demo!(close_button, "close-button", "Custom Close Button"))
    .child(heading("No Close Button"))
    .child(demo!(no_close_button, "no-close-button", "No Close Button"))
    .child(heading("Sticky Footer"))
    .child(demo!(sticky_footer, "sticky-footer", "Sticky Footer"))
    .child(heading("Scrollable Content"))
    .child(demo!(scrollable_content, "scrollable-content", "Scrollable Content"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("DialogContent", "Mounts the modal, backdrop, and optional corner action. Configure Escape and outside-click dismissal independently."))
    .child(api_row("DialogFooter", "Keeps actions visible while the body scrolls. On narrow screens the actions stack."))
    .child(api_row("DialogClose", "Use render() to give an existing button the close action."))
    .child(reference("https://ui.shadcn.com/docs/components/base/dialog"))
}

fn direction_page() -> View {
    component_article(
        DocsPage::Direction,
        "Set the layout direction for an application or a section.",
    )
    .child(example!(
        DocsPage::Direction,
        "Direction demo",
        card_examples::login::direction(),
        include_str!("examples/card_examples/login_rust.rs"),
        include_str!("../../../vendors/shadcn/card/card-rtl.tsx"),
    ))
    .child(install::section(DocsPage::Direction))
    .child(heading("Usage"))
    .child(muted("Wrap a view in DirectionProvider. Supply Direction::Ltr, Direction::Rtl, or a Rust signal to switch direction at runtime. An inner provider can override direction for its own children."))
    .child(code_block("let direction = signal(Direction::Rtl);\n\nDirectionProvider::new(direction, || {\n    view().child(text(\"Content in this direction scope\"))\n})"))
    .child(heading("use_direction"))
    .child(muted("Read the nearest provider from a component inside the scope. Without a provider the value follows the Native Shell surface."))
    .child(code_block("let direction = use_direction();\ntext(move || format!(\"Current direction: {}\", direction.get().as_str()))"))
    .child(reference("https://ui.shadcn.com/docs/components/base/direction"))
}

fn dropdown_menu_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::DropdownMenu,
                $title,
                dropdown_menu_examples::$example(),
                include_str!("examples/dropdown_menu_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/dropdown-menu/dropdown-menu-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::DropdownMenu,
        "Open a menu of actions from a button.",
    )
    .child(demo!(demo, "demo", "Dropdown Menu demo"))
    .child(install::section(DocsPage::DropdownMenu))
    .child(heading("Usage"))
    .child(code_block("DropdownMenu::new(\n    DropdownMenuTrigger::new(\"Open\"),\n    DropdownMenuContent::new().child(\n        DropdownMenuItem::new(\"Profile\").on_select(open_profile),\n    ),\n)"))
    .child(heading("Composition"))
    .child(muted("Use a button or custom trigger with one content surface. Compose labels, groups, separators, nested submenus, and checked items."))
    .child(heading("Basic"))
    .child(demo!(basic, "basic", "Basic"))
    .child(heading("Submenu"))
    .child(demo!(submenu, "submenu", "Submenu"))
    .child(heading("Shortcuts"))
    .child(demo!(shortcuts, "shortcuts", "Shortcuts"))
    .child(heading("Icons"))
    .child(demo!(icons, "icons", "Icons"))
    .child(heading("Checkboxes"))
    .child(demo!(checkboxes, "checkboxes", "Checkboxes"))
    .child(heading("Checkboxes Icons"))
    .child(demo!(checkboxes_icons, "checkboxes-icons", "Checkboxes Icons"))
    .child(heading("Radio Group"))
    .child(demo!(radio_group, "radio-group", "Radio Group"))
    .child(heading("Radio Icons"))
    .child(demo!(radio_icons, "radio-icons", "Radio Icons"))
    .child(heading("Destructive"))
    .child(demo!(destructive, "destructive", "Destructive"))
    .child(heading("Avatar"))
    .child(demo!(avatar, "avatar", "Avatar"))
    .child(heading("Complex"))
    .child(demo!(complex, "complex", "Complex"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("DropdownMenuContent", "Choose placement, alignment, and width. The native menu keeps the popup within available space and can show a sheet on touch devices."))
    .child(api_row("DropdownMenuItem", "Use on_select to run an action. A Rust signal can supply checked or radio state. Set close_on_select(false) to keep the menu open while editing settings."))
    .child(api_row("DropdownMenuSubmenu", "Add nested items or another submenu. Use the arrow keys to navigate, Enter to select, and Escape to go back or dismiss."))
    .child(reference("https://ui.shadcn.com/docs/components/base/dropdown-menu"))
}

fn empty_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::Empty,
                $title,
                empty_examples::$example(),
                include_str!("examples/empty_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/empty/empty-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Empty,
        "Display an empty state and guide users to their next action.",
    )
    .child(demo!(demo, "demo", "Empty demo"))
    .child(install::section(DocsPage::Empty))
    .child(heading("Usage"))
    .child(code_block("Empty::new()\n    .child(EmptyHeader::new()\n        .child(EmptyTitle::new(\"No data\"))\n        .child(EmptyDescription::new(\"No data found\")))\n    .child(EmptyContent::new().child(Button::new(\"Add data\")))"))
    .child(heading("Composition"))
    .child(muted("Group the media, title, and description in EmptyHeader. Add buttons, inputs, or links to EmptyContent."))
    .child(heading("Outline"))
    .child(demo!(outline, "outline", "Outline"))
    .child(heading("Background"))
    .child(demo!(background, "background", "Background"))
    .child(heading("Avatar"))
    .child(demo!(avatar, "avatar", "Avatar"))
    .child(heading("Avatar Group"))
    .child(demo!(avatar_group, "avatar-group", "Avatar Group"))
    .child(heading("InputGroup"))
    .child(demo!(input_group, "input-group", "InputGroup"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Empty", "Centers the empty state. Use Native Shell style methods to set the border, background, and padding."))
    .child(api_row("EmptyHeader", "Groups centered media, title, and description."))
    .child(api_row("EmptyMedia", "Holds arbitrary media. EmptyMediaVariant::Icon adds a muted 40-point tile."))
    .child(api_row("EmptyTitle", "Displays a centered title from static or reactive text."))
    .child(api_row("EmptyDescription", "Displays centered muted text. Use render to compose links or richer content."))
    .child(api_row("EmptyContent", "Holds actions and fields. Apply flex_row and flex_wrap for a responsive row."))
    .child(reference("https://ui.shadcn.com/docs/components/base/empty"))
}

fn field_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::Field,
                $title,
                field_examples::$example(),
                include_str!("examples/field_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/field/field-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Field,
        "Combine controls with labels, descriptions, and validation messages.",
    )
    .child(demo!(demo, "demo", "Field demo"))
    .child(install::section(DocsPage::Field))
    .child(heading("Usage"))
    .child(code_block(r#"let control = element_ref();
Field::new()
    .child(FieldLabel::new("Email").for_control(control))
    .child(input().label("Email").element_ref(&control))
    .child(FieldDescription::new("Use your work email."))"#))
    .child(heading("Composition"))
    .child(muted("Start with a FieldSet and FieldLegend for named sections. Use FieldGroup to space related fields and FieldContent to group text next to a control."))
    .child(heading("Input"))
    .child(demo!(input_example, "input", "Input"))
    .child(heading("Textarea"))
    .child(demo!(textarea, "textarea", "Textarea"))
    .child(heading("Select"))
    .child(demo!(select_example, "select", "Select"))
    .child(heading("Slider"))
    .child(demo!(slider_example, "slider", "Slider"))
    .child(heading("Fieldset"))
    .child(demo!(fieldset, "fieldset", "Fieldset"))
    .child(heading("Checkbox"))
    .child(demo!(checkbox, "checkbox", "Checkbox"))
    .child(heading("Radio"))
    .child(demo!(radio_example, "radio", "Radio"))
    .child(heading("Switch"))
    .child(demo!(switch_example, "switch", "Switch"))
    .child(heading("Choice Card"))
    .child(demo!(choice_card, "choice-card", "Choice Card"))
    .child(heading("Field Group"))
    .child(demo!(group, "group", "Field Group"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("Responsive Layout"))
    .child(demo!(responsive, "responsive", "Responsive Layout"))
    .child(heading("Validation and Errors"))
    .child(muted("Submit the checkout or profile preview with a blank field to see the validation state. Set the invalid state on both the Field and its control. Associate the control with its help or error text using accessibility_described_by."))
    .child(code_block(r#"FieldError::messages(move || validate(email.get()))"#))
    .child(heading("API Reference"))
    .child(api_row("Field", "Choose Vertical, Horizontal, or Responsive orientation. Responsive fields switch at 448 points of available field width."))
    .child(api_row("FieldSet / FieldLegend / FieldGroup", "Name sections and lay out related fields. FieldLegend supports Legend and Label variants."))
    .child(api_row("FieldLabel / FieldTitle", "Display a field label or title. FieldLabel::for_control focuses the matching control when pressed."))
    .child(api_row("FieldContent / FieldDescription", "Group secondary content and provide help text or links."))
    .child(api_row("FieldSeparator", "Separate sections with an optional visible label."))
    .child(api_row("FieldError", "Render a validation alert, or use messages to show a deduplicated list."))
    .child(reference("https://ui.shadcn.com/docs/components/base/field"))
}

fn hover_card_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::HoverCard,
                $title,
                hover_card_examples::$example(),
                include_str!("examples/hover_card_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/hover-card/hover-card-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::HoverCard,
        "Preview content from a trigger without leaving the page.",
    )
    .child(demo!(demo, "demo", "Hover Card demo"))
    .child(install::section(DocsPage::HoverCard))
    .child(heading("Usage"))
    .child(code_block(r#"HoverCard::new(
    HoverCardTrigger::new("Hover Here"),
    HoverCardContent::new().child(text("Preview content")),
)"#))
    .child(heading("Composition"))
    .child(muted("Pass one HoverCardTrigger and one HoverCardContent to HoverCard. Put essential information in the trigger or linked content so keyboard users can reach it."))
    .child(heading("Trigger Delays"))
    .child(code_block("HoverCardTrigger::new(\"Hover Here\").delay(100.0).close_delay(200.0)"))
    .child(heading("Positioning"))
    .child(code_block("HoverCardContent::new().side(HoverCardSide::Top).align(Align::Start)"))
    .child(heading("Basic"))
    .child(demo!(demo, "demo", "Basic"))
    .child(heading("Sides"))
    .child(demo!(sides, "sides", "Sides"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("HoverCard", "Use open(signal) to control the card or default_open(true) to start open. Escape and an outside press dismiss it."))
    .child(api_row("HoverCardTrigger", "Set open and close delays in milliseconds. Desktop uses pointer hover. A tap toggles the preview on touch layouts."))
    .child(api_row("HoverCardContent", "Choose physical or logical side, alignment, offsets, and width. Native Shell flips placement when available space requires it."))
    .child(reference("https://ui.shadcn.com/docs/components/base/hover-card"))
}

fn input_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::Input,
                $title,
                input_examples::$example(),
                include_str!("examples/input_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/input/input-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Input,
        "Enter text, passwords, and contact details in a native control.",
    )
    .child(demo!(demo, "demo", "Input demo"))
    .child(install::section(DocsPage::Input))
    .child(heading("Usage"))
    .child(code_block(r#"use components::input::input;

input()
    .label("Email")
    .placeholder("name@example.com")
    .keyboard_type(KeyboardType::Email)"#))
    .child(heading("Basic"))
    .child(demo!(basic, "basic", "Basic"))
    .child(heading("Field"))
    .child(demo!(field, "field", "Field"))
    .child(heading("Field Group"))
    .child(demo!(field_group, "fieldgroup", "Field Group"))
    .child(heading("Disabled"))
    .child(demo!(disabled, "disabled", "Disabled"))
    .child(heading("Invalid"))
    .child(demo!(invalid, "invalid", "Invalid"))
    .child(heading("File"))
    .child(demo!(file, "file", "File"))
    .child(heading("Inline"))
    .child(demo!(inline, "inline", "Inline"))
    .child(heading("Grid"))
    .child(demo!(grid, "grid", "Grid"))
    .child(heading("Required"))
    .child(demo!(required, "required", "Required"))
    .child(heading("Badge"))
    .child(demo!(badge, "badge", "Badge"))
    .child(heading("Input Group"))
    .child(demo!(input_group, "input-group", "Input Group"))
    .child(heading("Button Group"))
    .child(demo!(button_group, "button-group", "Button Group"))
    .child(heading("Form"))
    .child(demo!(form, "form", "Form"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("input", "Configure the native control with label, placeholder, value, masked, disabled, keyboard_type and input events."))
    .child(api_row("invalid_input", "Pass a reactive boolean to bind error styling and the accessible invalid state. Use Field to place labels, descriptions and errors."))
    .child(api_row("file_input", "Open the system picker with a FilePickRequest. Receive selected files in a callback. The preview displays the selected filename."))
    .child(reference("https://ui.shadcn.com/docs/components/base/input"))
}

fn input_group_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::InputGroup,
                $title,
                input_group_examples::$example(),
                include_str!("examples/input_group_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/input-group/input-group-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::InputGroup,
        "Add labels, actions, and status to inputs and textareas.",
    )
    .child(demo!(demo, "demo", "Input Group demo"))
    .child(install::section(DocsPage::InputGroup))
    .child(heading("Usage"))
    .child(code_block(r#"InputGroup::new(input_group_input().label("Website").placeholder("example.com"))
    .addon(InputGroupAddon::new(InputGroupAlign::InlineStart)
        .child(input_group_text("https://")))"#))
    .child(heading("Composition"))
    .child(muted("Pass a native input or textarea to InputGroup, then add text, icons, or buttons with InputGroupAddon. Use action for a child that should receive focus itself."))
    .child(heading("Align"))
    .child(demo!(inline_start, "inline-start", "Inline Start"))
    .child(demo!(inline_end, "inline-end", "Inline End"))
    .child(demo!(block_start, "block-start", "Block Start"))
    .child(demo!(block_end, "block-end", "Block End"))
    .child(heading("Icon"))
    .child(demo!(icons, "icon", "Icon"))
    .child(heading("Text"))
    .child(demo!(text_addons, "text", "Text"))
    .child(heading("Button"))
    .child(demo!(buttons, "button", "Button"))
    .child(heading("Kbd"))
    .child(demo!(kbd, "kbd", "Kbd"))
    .child(heading("Dropdown"))
    .child(demo!(dropdown, "dropdown", "Dropdown"))
    .child(heading("Spinner"))
    .child(demo!(spinners, "spinner", "Spinner"))
    .child(heading("Textarea"))
    .child(demo!(textarea, "textarea", "Textarea"))
    .child(heading("Custom Input"))
    .child(demo!(custom, "custom", "Custom Input"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("InputGroup", "Group a native Input with addons, set disabled or invalid state, and share its focus handle with a FieldLabel."))
    .child(api_row("InputGroupAddon", "Choose InlineStart, InlineEnd, BlockStart, or BlockEnd. The inline sides follow the layout direction. Press a text addon to focus the field."))
    .child(api_row("input_group_input / input_group_textarea", "Create a native control styled for the group. Configure labels, values, keyboard and events on the returned control."))
    .child(api_row("input_group_text / input_group_button", "Use the supplied text and button styles for adornments and interactive actions."))
    .child(reference("https://ui.shadcn.com/docs/components/base/input-group"))
}

fn input_otp_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::InputOtp,
                $title,
                input_otp_examples::$example(),
                include_str!("examples/input_otp_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/input-otp/input-otp-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::InputOtp,
        "Enter a one-time verification code with one keyboard field and visible slots.",
    )
    .child(demo!(demo, "demo", "Input OTP demo"))
    .child(install::section(DocsPage::InputOtp))
    .child(heading("Usage"))
    .child(code_block(r#"InputOtp::new("Verification code", 6)
    .group(InputOtpGroup::slots(0..3))
    .separator(InputOtpSeparator::new())
    .group(InputOtpGroup::slots(3..6))"#))
    .child(heading("Composition"))
    .child(muted("Use InputOtpGroup to lay out adjacent cells. Add indexed InputOtpSlot values or use slots with a range. InputOtpSeparator divides groups."))
    .child(heading("Pattern"))
    .child(demo!(pattern, "pattern", "Pattern"))
    .child(heading("Separator"))
    .child(demo!(separator, "separator", "Separator"))
    .child(heading("Disabled"))
    .child(demo!(disabled, "disabled", "Disabled"))
    .child(heading("Controlled"))
    .child(demo!(controlled, "controlled", "Controlled"))
    .child(heading("Invalid"))
    .child(demo!(invalid, "invalid", "Invalid"))
    .child(heading("Four Digits"))
    .child(demo!(four_digits, "four-digits", "Four Digits"))
    .child(heading("Alphanumeric"))
    .child(demo!(alphanumeric, "alphanumeric", "Alphanumeric"))
    .child(heading("Form"))
    .child(demo!(form, "form", "Form"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("InputOtp", "Choose the number of slots and bind a Rust signal with value. Use on_change, on_complete, or on_submit to respond to edits."))
    .child(api_row("InputOtpPattern", "Choose Digits, Alphanumeric, or a custom character predicate. The built-in patterns normalize supported localized digits and strip separators from pasted codes."))
    .child(api_row("InputOtpSlot", "Index the character the slot shows. Set invalid on a slot or the complete input to display validation styling."))
    .child(reference("https://ui.shadcn.com/docs/components/base/input-otp"))
}

fn item_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::Item,
                $title,
                item_examples::$example(),
                include_str!("examples/item_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/item/item-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Item,
        "Compose a row with optional media, details, and actions.",
    )
    .child(demo!(demo, "demo", "Item demo"))
    .child(install::section(DocsPage::Item))
    .child(heading("Usage"))
    .child(code_block(r#"Item::new()
    .variant(ItemVariant::Outline)
    .content(ItemContent::new()
        .title(ItemTitle::new("Title"))
        .description(ItemDescription::new("Details")))
    .actions(ItemActions::new().child(Button::new("Action")))"#))
    .child(heading("Composition"))
    .child(muted("Use ItemMedia, ItemContent, and ItemActions for the row. Add a full-width ItemHeader or ItemFooter, and use ItemGroup with ItemSeparator to organize related rows."))
    .child(heading("Item and Field"))
    .child(muted("Use Item to present content and actions. Use Field to connect a form control to its label, description, and validation feedback."))
    .child(heading("Variant"))
    .child(demo!(variant, "variant", "Variant"))
    .child(heading("Size"))
    .child(demo!(size, "size", "Size"))
    .child(heading("Icon"))
    .child(demo!(icon_example, "icon", "Icon"))
    .child(heading("Avatar"))
    .child(demo!(avatar, "avatar", "Avatar"))
    .child(heading("Image"))
    .child(demo!(image_example, "image", "Image"))
    .child(heading("Group"))
    .child(demo!(group, "group", "Group"))
    .child(heading("Header"))
    .child(demo!(header, "header", "Header"))
    .child(heading("Link"))
    .child(demo!(link_example, "link", "Link"))
    .child(heading("Dropdown"))
    .child(demo!(dropdown, "dropdown", "Dropdown"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Item", "Choose Default, Outline, or Muted and one of three sizes. Use href to make the whole row a native link."))
    .child(api_row("ItemGroup / ItemSeparator", "Group related rows and add optional divider lines."))
    .child(api_row("ItemMedia", "Render an avatar, an icon, or an image. The image frame scales with ItemSize."))
    .child(api_row("ItemContent / ItemTitle / ItemDescription", "Compose the main text. Add another content block for trailing metadata."))
    .child(api_row("ItemActions / ItemHeader / ItemFooter", "Place controls in the row, or use a full-width section above or below it."))
    .child(reference("https://ui.shadcn.com/docs/components/base/item"))
}

fn kbd_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::Kbd,
                $title,
                kbd_examples::$example(),
                include_str!("examples/kbd_examples/mod.rs"),
                include_str!(concat!("../../../vendors/shadcn/kbd/kbd-", $source, ".tsx")),
            )
        };
    }
    component_article(
        DocsPage::Kbd,
        "Display a keyboard key or a combination of keys.",
    )
    .child(demo!(demo, "demo", "Kbd demo"))
    .child(install::section(DocsPage::Kbd))
    .child(heading("Usage"))
    .child(code_block(r#"Kbd::new("Ctrl").named("Control")"#))
    .child(heading("Composition"))
    .child(code_block(r#"KbdGroup::new()
    .child(Kbd::new("Ctrl"))
    .child(Kbd::new("B"))"#))
    .child(heading("Group"))
    .child(demo!(group, "group", "Group"))
    .child(heading("Button"))
    .child(demo!(button_example, "button", "Button"))
    .child(heading("Tooltip"))
    .child(demo!(tooltip_example, "tooltip", "Tooltip"))
    .child(heading("Input Group"))
    .child(demo!(input_group, "input-group", "Input Group"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Kbd", "Display a key label. Use named for a spoken name and tone to match its surrounding tooltip or input group."))
    .child(api_row("KbdGroup", "Lay out several keys together. Add text separators as needed. The group follows the surrounding layout direction."))
    .child(reference("https://ui.shadcn.com/docs/components/base/kbd"))
}

fn label_page() -> View {
    component_article(
        DocsPage::Label,
        "Name a control and let users focus or activate it through its visible label.",
    )
    .child(example!(DocsPage::Label,
        "Label demo",
        label_examples::demo(),
        include_str!("examples/label_examples/mod.rs"),
        include_str!("../../../vendors/shadcn/label/label-demo.tsx"),
    ))
    .child(install::section(DocsPage::Label))
    .child(heading("Usage"))
    .child(code_block(r#"let target = element_ref();
view()
    .child(Label::new("Email").for_control(target))
    .child(input().label("Email").element_ref(&target))"#))
    .child(heading("Label in Field"))
    .child(muted("Use FieldLabel with FieldDescription and FieldError when a form control needs help or validation messages."))
    .child(example!(DocsPage::Label,
        "Label in Field",
        field_examples::demo(),
        include_str!("examples/field_examples/mod.rs"),
        include_str!("../../../vendors/shadcn/field/field-demo.tsx"),
    ))
    .child(heading("RTL"))
    .child(example!(DocsPage::Label,
        "RTL",
        label_examples::rtl(),
        include_str!("examples/label_examples/mod.rs"),
        include_str!("../../../vendors/shadcn/label/label-rtl.tsx"),
    ))
    .child(heading("API Reference"))
    .child(api_row("Label", "Create a text label with new or supply formatted content with render."))
    .child(api_row("for_control", "Focus the native control when its label is pressed. Supply the same accessible name on the control."))
    .child(api_row("on_activate / disabled", "Attach a secondary action for controls such as checkboxes. Share the control's disabled state to suppress label activation."))
    .child(reference("https://ui.shadcn.com/docs/components/base/label"))
}

fn marker_page() -> View {
    macro_rules! demo {
        ($name:ident, $source:literal, $label:literal) => {
            example!(
                DocsPage::Marker,
                $label,
                marker_examples::$name(),
                include_str!("examples/marker_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/marker/marker-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Marker,
        "Display an inline status, bordered row, or labeled separator in a conversation.",
    )
    .child(demo!(demo, "demo", "Marker demo"))
    .child(install::section(DocsPage::Marker))
    .child(heading("Usage"))
    .child(code_block(r#"Marker::new(MarkerContent::new("Explored 4 files"))
    .icon(MarkerIcon::new(text("✓")))"#))
    .child(heading("Variants"))
    .child(demo!(variants, "variants", "Variants"))
    .child(heading("Status"))
    .child(demo!(status, "status", "Status"))
    .child(heading("Shimmer"))
    .child(demo!(shimmer, "shimmer", "Shimmer"))
    .child(heading("Separator"))
    .child(demo!(separator, "separator", "Separator"))
    .child(heading("Border"))
    .child(demo!(border, "border", "Border"))
    .child(heading("With Icon"))
    .child(demo!(with_icon, "icon", "With Icon"))
    .child(heading("Links and Buttons"))
    .child(demo!(link_button, "link-button", "Links and Buttons"))
    .child(heading("API Reference"))
    .child(api_row("Marker", "Choose a layout variant. Use stacked for a vertical icon and label, href for a link, and on_press for a button."))
    .child(api_row("MarkerIcon", "Add a decorative icon. Assistive technologies read the adjacent content."))
    .child(api_row("MarkerContent", "Display static or reactive text. Use shimmer for a moving highlight and status on Marker to announce text changes."))
    .child(reference("https://ui.shadcn.com/docs/components/base/marker"))
}

fn menubar_page() -> View {
    macro_rules! demo {
        ($name:ident, $source:literal, $label:literal) => {
            example!(
                DocsPage::Menubar,
                $label,
                menubar_examples::$name(),
                include_str!("examples/menubar_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/menubar/menubar-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Menubar,
        "Organize application commands in a persistent row of menus.",
    )
    .child(demo!(demo, "demo", "Menubar demo"))
    .child(install::section(DocsPage::Menubar))
    .child(heading("Usage"))
    .child(code_block(r#"Menubar::new("Application menu").menu(MenubarMenu::new(
    MenubarTrigger::new("File"),
    MenubarContent::new().child(
        MenubarItem::new("New Tab").on_select(open_tab),
    ),
))"#))
    .child(heading("Checkbox"))
    .child(demo!(checkboxes, "checkbox", "Checkbox"))
    .child(heading("Radio"))
    .child(demo!(radio, "radio", "Radio"))
    .child(heading("Submenu"))
    .child(demo!(submenu, "submenu", "Submenu"))
    .child(heading("With Icons"))
    .child(demo!(icons, "icons", "With Icons"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Menubar", "Group application menus in one keyboard stop. Use the arrow keys to move between menus."))
    .child(api_row("MenubarMenu / MenubarTrigger / MenubarContent", "Pair each top-level label with one menu. Its popup anchors to the trigger or uses the native sheet on touch screens."))
    .child(api_row("MenubarItem / MenubarSub", "Use ordinary actions, separators, nested menus, checkboxes, or radio choices. Store checked values in Rust signals and define actual keyboard shortcuts in the application."))
    .child(reference("https://ui.shadcn.com/docs/components/base/menubar"))
}

fn message_page() -> View {
    macro_rules! demo {
        ($name:ident, $source:literal, $label:literal) => {
            example!(
                DocsPage::Message,
                $label,
                message_examples::$name(),
                include_str!("examples/message_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/message/message-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Message,
        "Lay out a conversation message with its avatar, sender, and actions.",
    )
    .child(demo!(demo, "demo", "Message demo"))
    .child(install::section(DocsPage::Message))
    .child(heading("Usage"))
    .child(code_block(r#"Message::new(
    MessageContent::new()
        .child(Bubble::new(BubbleContent::text("How can I help you today?")))
        .footer(MessageFooter::text("Delivered")),
)
.avatar(MessageAvatar::new(Avatar::new("Assistant")))
.align(MessageAlign::End)"#))
    .child(heading("Avatar"))
    .child(demo!(avatars, "avatar", "Avatar"))
    .child(heading("Group"))
    .child(demo!(group, "group", "Group"))
    .child(heading("Header and Footer"))
    .child(demo!(header_footer, "header-footer", "Header and Footer"))
    .child(heading("Actions"))
    .child(demo!(actions, "actions", "Actions"))
    .child(heading("Attachment"))
    .child(demo!(attachment, "attachment", "Attachment"))
    .child(heading("Accessibility"))
    .child(muted("Name icon-only actions and use a status Marker to announce changing progress."))
    .child(heading("API Reference"))
    .child(api_row("Message / MessageGroup", "Choose start or end alignment. Group consecutive rows with the same sender."))
    .child(api_row("MessageAvatar", "Attach an avatar or reserve its gutter with empty. The avatar sits at the bottom of the message surface above its footer."))
    .child(api_row("MessageContent / MessageHeader / MessageFooter", "Compose one or more surfaces with optional sender metadata and actions. Use flush for a ghost bubble."))
    .child(reference("https://ui.shadcn.com/docs/components/base/message"))
}

fn message_scroller_page() -> View {
    macro_rules! demo {
        ($name:ident, $source:literal, $label:literal) => {
            example!(
                DocsPage::MessageScroller,
                $label,
                message_scroller_examples::$name(),
                include_str!("examples/message_scroller_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/message-scroller/message-scroller-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::MessageScroller,
        "Keep a conversation readable as messages stream in, history loads, or the reader jumps between turns.",
    )
    .child(demo!(demo, "demo", "Message Scroller demo"))
    .child(install::section(DocsPage::MessageScroller))
    .child(heading("Usage"))
    .child(code_block(r#"let handle = MessageScrollerHandle::new();
MessageScroller::new(handle, messages)
    .auto_scroll(true)
    .render(|item| {
        text(move || item.with(|item| item.value.clone())).into_element()
    })"#))
    .child(heading("Anchoring Turns"))
    .child(demo!(anchoring, "anchoring", "Anchoring Turns"))
    .child(heading("Group Chat"))
    .child(demo!(group_chat, "group-chat", "Group Chat"))
    .child(heading("Keeping Context Visible"))
    .child(demo!(previous_context, "previous-context", "Keeping Context Visible"))
    .child(heading("Following the Live Edge"))
    .child(demo!(streaming, "streaming", "Following the Live Edge"))
    .child(heading("Opening Saved Threads"))
    .child(demo!(opening_position, "opening-position", "Opening Saved Threads"))
    .child(heading("Loading Earlier Messages"))
    .child(demo!(load_history, "load-history", "Loading Earlier Messages"))
    .child(heading("Animating New Messages"))
    .child(demo!(animation, "animation", "Animating New Messages"))
    .child(heading("Jumping to Messages"))
    .child(demo!(commands, "commands", "Jumping to Messages"))
    .child(heading("Tracking the Reader’s Position"))
    .child(demo!(visibility, "visibility", "Tracking the Reader’s Position"))
    .child(heading("Reading Scroll State"))
    .child(demo!(scrollable, "scrollable", "Reading Scroll State"))
    .child(heading("API Reference"))
    .child(api_row("MessageScroller", "Provide a keyed transcript, opening position, previous-item peek and optional follow-output. Native scrolling stays available via touch, wheel and keyboard."))
    .child(api_row("MessageScrollerItem", "Give each row a stable ID. Set anchor on any message or marker that begins a turn."))
    .child(api_row("MessageScrollerHandle", "Scroll to the start, end or a named row. Read the visible messages, current anchor and available scroll directions."))
    .child(reference("https://ui.shadcn.com/docs/components/base/message-scroller"))
}

fn native_select_page() -> View {
    macro_rules! demo {
        ($name:ident, $source:literal, $label:literal) => {
            example!(
                DocsPage::NativeSelect,
                $label,
                native_select_examples::$name(),
                include_str!("examples/native_select_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/native-select/native-select-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::NativeSelect,
        "Choose one value from a compact, keyboard-accessible list.",
    )
    .child(demo!(demo, "demo", "Native Select demo"))
    .child(install::section(DocsPage::NativeSelect))
    .child(heading("Usage"))
    .child(code_block(r#"NativeSelect::new("Status")
    .option(NativeSelectOption::new("", "Select status"))
    .option(NativeSelectOption::new("todo", "Todo"))
    .option(NativeSelectOption::new("done", "Done"))"#))
    .child(muted("The Rust control uses Native Shell’s Select API. Desktop opens an anchored list, and touch devices use a bottom sheet."))
    .child(heading("Groups"))
    .child(demo!(groups, "groups", "Groups"))
    .child(heading("Disabled"))
    .child(demo!(disabled, "disabled", "Disabled"))
    .child(heading("Invalid"))
    .child(demo!(invalid, "invalid", "Invalid"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("NativeSelect", "Set a default value or bind a Rust signal. Use disabled or invalid for field state, and size to choose the control height."))
    .child(api_row("NativeSelectOption", "Provide a unique value and visible label. Disabled options are skipped during selection."))
    .child(api_row("NativeSelectOptGroup", "Group related options under a heading. Disabling a group disables each of its options."))
    .child(reference("https://ui.shadcn.com/docs/components/base/native-select"))
}

fn navigation_menu_page() -> View {
    component_article(
        DocsPage::NavigationMenu,
        "Group direct links and dropdown link collections in a site navigation bar.",
    )
    .child(example!(DocsPage::NavigationMenu,
        "Navigation Menu demo",
        navigation_menu_examples::demo(),
        include_str!("examples/navigation_menu_examples/mod.rs"),
        include_str!("../../../vendors/shadcn/navigation-menu/navigation-menu-demo.tsx"),
    ))
    .child(install::section(DocsPage::NavigationMenu))
    .child(heading("Usage"))
    .child(code_block(r#"NavigationMenu::new(
    "Site navigation",
    NavigationMenuList::new()
        .item(NavigationMenuItem::new(
            NavigationMenuTrigger::new("Getting started"),
            NavigationMenuContent::new()
                .link(NavigationMenuLink::new("Installation", "https://ui.shadcn.com/docs/installation")),
        ))
        .item(NavigationMenuItem::link(
            NavigationMenuLink::new("Docs", "https://ui.shadcn.com/docs"),
        )),
)"#))
    .child(heading("Link Component"))
    .child(muted("Direct links and links inside a panel both accept a destination, optional icon, description, and current-page state."))
    .child(heading("RTL"))
    .child(example!(DocsPage::NavigationMenu,
        "RTL",
        navigation_menu_examples::rtl(),
        include_str!("examples/navigation_menu_examples/mod.rs"),
        include_str!("../../../vendors/shadcn/navigation-menu/navigation-menu-rtl.tsx"),
    ))
    .child(heading("API Reference"))
    .child(api_row("NavigationMenu / NavigationMenuList", "Group top-level links and triggers under a named navigation landmark. Enable indicator to mark the open trigger."))
    .child(api_row("NavigationMenuItem / NavigationMenuTrigger", "Add a direct link, or pair a trigger with a panel. Arrow keys navigate the bar, and Escape closes the panel."))
    .child(api_row("NavigationMenuContent / NavigationMenuLink", "Compose an anchored list or grid of links. Set columns and width for larger panels."))
    .child(reference("https://ui.shadcn.com/docs/components/base/navigation-menu"))
}

fn pagination_page() -> View {
    macro_rules! demo {
        ($function:ident, $reference:literal, $name:literal) => {
            example!(
                DocsPage::Pagination,
                $name,
                pagination_examples::$function(),
                include_str!("examples/pagination_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/pagination/pagination-",
                    $reference,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Pagination,
        "Navigate a series of pages with numbered links and previous or next controls.",
    )
    .child(demo!(demo, "demo", "Pagination demo"))
    .child(install::section(DocsPage::Pagination))
    .child(heading("Usage"))
    .child(code_block(r#"let page = signal(2);
Pagination::new(
    PaginationContent::new().item(PaginationItem::new(
        PaginationLink::action("1", move || page.set(1))
            .label("Page 1")
            .current(move || page.get() == 1),
    )),
)"#))
    .child(heading("Simple"))
    .child(demo!(simple, "simple", "Simple"))
    .child(heading("Icons Only"))
    .child(demo!(icons_only, "icons-only", "Icons Only"))
    .child(heading("Page Links"))
    .child(muted("Use PaginationLink::new(label, href) for a destination or PaginationLink::action(label, handler) when the page changes in place. Bind current to mark the active page for assistive technology."))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Pagination / PaginationContent / PaginationItem", "Group page controls in a named navigation landmark."))
    .child(api_row("PaginationLink", "Set the current page and an accessible label. Disable unavailable actions or destinations."))
    .child(api_row("PaginationPrevious / PaginationNext / PaginationEllipsis", "Add directional controls and a visual marker for omitted pages. Previous and next collapse to chevrons below 640 points."))
    .child(reference("https://ui.shadcn.com/docs/components/base/pagination"))
}

fn popover_page() -> View {
    macro_rules! demo {
        ($function:ident, $reference:literal, $name:literal) => {
            example!(
                DocsPage::Popover,
                $name,
                popover_examples::$function(),
                include_str!("examples/popover_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/popover/popover-",
                    $reference,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Popover,
        "Show contextual information or a small form next to a trigger.",
    )
    .child(demo!(demo, "demo", "Popover demo"))
    .child(install::section(DocsPage::Popover))
    .child(heading("Usage"))
    .child(code_block(r#"Popover::new(
    PopoverTrigger::new("Open Popover"),
    PopoverContent::new()
        .label("Dimensions")
        .align(Align::Start)
        .child(PopoverHeader::new()
            .child(PopoverTitle::new("Dimensions"))
            .child(PopoverDescription::new("Set the dimensions for the layer."))),
)"#))
    .child(heading("Basic"))
    .child(demo!(basic, "basic", "Basic"))
    .child(heading("Align"))
    .child(demo!(alignments, "alignments", "Align"))
    .child(heading("With Form"))
    .child(demo!(form, "form", "With Form"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Popover / PopoverTrigger", "Pair an overlay with a trigger. Use open to share state, or set default_open for the initial state."))
    .child(api_row("PopoverContent", "Set a side, alignment, offsets and preferred width. Native Shell keeps the overlay within the viewport and flips sides when space is limited."))
    .child(api_row("PopoverHeader / PopoverTitle / PopoverDescription", "Compose the popup text. Give the content an accessible label and set initial_focus for a desktop form."))
    .child(reference("https://ui.shadcn.com/docs/components/base/popover"))
}

fn progress_page() -> View {
    macro_rules! demo {
        ($function:ident, $reference:literal, $name:literal) => {
            example!(
                DocsPage::Progress,
                $name,
                progress_examples::$function(),
                include_str!("examples/progress_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/progress/progress-",
                    $reference,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Progress,
        "Show how much of a task is complete.",
    )
    .child(demo!(demo, "demo", "Progress demo"))
    .child(install::section(DocsPage::Progress))
    .child(heading("Usage"))
    .child(code_block(r#"Progress::new(56.0)
    .label(ProgressLabel::new("Upload progress"))
    .display(ProgressValue::new())"#))
    .child(heading("Label"))
    .child(demo!(label, "label", "Label"))
    .child(heading("Controlled"))
    .child(demo!(controlled, "controlled", "Controlled"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Progress", "Pass a number or Rust signal. The default range is 0–100. Indeterminate progress leaves the current value unset and the track empty."))
    .child(api_row("ProgressLabel / ProgressValue", "Add a visible label or percentage. A formatter can provide localized text for the display and assistive technology."))
    .child(api_row("ProgressTrack / ProgressIndicator", "Customize the track height and indicator color."))
    .child(reference("https://ui.shadcn.com/docs/components/base/progress"))
}

fn questionnaire_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $name:literal) => {
            example!(
                DocsPage::Questionnaire,
                $name,
                questionnaire_examples::$function(),
                include_str!("examples/questionnaire_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/questionnaire/questionnaire-",
                    $file,
                    ".tsx"
                )),
            )
        };
        ($function:ident, $file:literal, $name:literal, section) => {
            section_anchor($name)
                .gap_3()
                .child(section_title($name))
                .child(demo!($function, $file, $name))
        };
    }
    component_article(
        DocsPage::Questionnaire,
        "Guide users through a sequence of questions with choices or custom answers.",
    )
    .child(demo!(demo, "demo", "Questionnaire demo"))
    .child(install::section(DocsPage::Questionnaire))
    .child(heading("Usage"))
    .child(code_block(r#"const ITEMS: &[QuestionnaireItem] = &[
    QuestionnaireItem::new("direction", "What should we build?")
        .choices(&[QuestionnaireChoice::new("plan", "A plan")])
        .input(QuestionnaireInput::new("Another idea", "Describe your idea…")),
];
Questionnaire::new(ITEMS).on_submit(move |answers| {
    let direction = answers.first("direction");
    // Use the answer in the host application.
})"#))
    .child(demo!(multiple, "multiple", "Multiple Selection", section))
    .child(demo!(freeform, "freeform", "Freeform Answer", section))
    .child(demo!(skip, "skip", "Explicit Skip", section))
    .child(demo!(shortcuts, "shortcuts", "Shortcuts", section))
    .child(demo!(validation, "validation", "Custom Validation", section))
    .child(demo!(controlled, "controlled", "Controlled", section))
    .child(demo!(resume, "resume", "Resume", section))
    .child(demo!(conditional, "conditional", "Conditional Items", section))
    .child(demo!(navigation_state, "navigation-state", "Navigation State", section))
    .child(demo!(progress, "progress", "Custom Progress", section))
    .child(demo!(animated, "animated", "Animated Items", section))
    .child(demo!(card, "card", "Card", section))
    .child(demo!(dialog, "dialog", "Dialog", section))
    .child(heading("API Reference"))
    .child(api_row("QuestionnaireItem / QuestionnaireChoice / QuestionnaireInput", "Declare named items and fixed answers, and optionally add a named text field. Items can be required, accept multiple answers, or depend on earlier answers."))
    .child(api_row("Questionnaire / QuestionnaireAnswers", "Provide defaults, share the active item with a Rust signal, and receive the answers from enabled items in the submission handler."))
    .child(api_row("QuestionnaireProgress / QuestionnaireError", "Render the current step and total, or report a validation error on a specific item."))
    .child(reference("https://ui.shadcn.com/docs/components/base/questionnaire"))
}

fn radio_group_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $name:literal) => {
            example!(
                DocsPage::RadioGroup,
                $name,
                radio_group_examples::$function(),
                include_str!("examples/radio_group_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/radio-group/radio-group-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::RadioGroup,
        "Choose one option from a set with a visible selection and keyboard navigation.",
    )
    .child(demo!(demo, "demo", "Radio Group demo"))
    .child(install::section(DocsPage::RadioGroup))
    .child(heading("Usage"))
    .child(code_block(r#"RadioGroup::new("Display density")
    .default_value("comfortable")
    .item(RadioGroupItem::new("default", "Default"))
    .item(RadioGroupItem::new("comfortable", "Comfortable"))
    .item(RadioGroupItem::new("compact", "Compact"))"#))
    .child(heading("Description"))
    .child(demo!(description, "description", "Description"))
    .child(heading("Choice Card"))
    .child(demo!(choice_card, "choice-card", "Choice Card"))
    .child(heading("Fieldset"))
    .child(demo!(fieldset, "fieldset", "Fieldset"))
    .child(heading("Disabled"))
    .child(demo!(disabled, "disabled", "Disabled"))
    .child(heading("Invalid"))
    .child(demo!(invalid, "invalid", "Invalid"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("RadioGroup", "Set a default value or bind a Rust signal. Use on_change to receive user selections, and invalid to expose an invalid group."))
    .child(api_row("RadioGroupItem", "Give each item a unique value and a label. Add a description, disable an option, or use card for a full-width choice."))
    .child(api_row("Keyboard", "Tab enters at the selected item or first enabled item. Arrow keys wrap and skip disabled options, and Space selects the focused one."))
    .child(reference("https://ui.shadcn.com/docs/components/base/radio-group"))
}

fn resizable_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $name:literal) => {
            example!(
                DocsPage::Resizable,
                $name,
                resizable_examples::$function(),
                include_str!("examples/resizable_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/resizable/resizable-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Resizable,
        "Divide a layout into panels that resize with a pointer, touch, or the keyboard.",
    )
    .child(demo!(demo, "demo", "Resizable demo"))
    .child(install::section(DocsPage::Resizable))
    .child(heading("Usage"))
    .child(code_block(r#"ResizablePanelGroup::new(ResizableOrientation::Horizontal)
    .panel(ResizablePanel::new(text("One")).default_size(50.0))
    .handle(ResizableHandle::new().with_handle(true))
    .panel(ResizablePanel::new(text("Two")).default_size(50.0))"#))
    .child(heading("Vertical"))
    .child(demo!(vertical, "vertical", "Vertical"))
    .child(heading("Handle"))
    .child(demo!(handle, "handle", "Handle"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("ResizablePanelGroup", "Set an orientation or nest groups on different axes. Bind layout to share percentages with the host, and use on_resize for completed changes."))
    .child(api_row("ResizablePanel", "Set a default size and optional minimum and maximum percentages. Percentages exclude the space occupied by dividers."))
    .child(api_row("ResizableHandle", "Set a label, show a grip or disable resizing. Focus a divider and press an arrow key to resize by one percentage point. Home and End move to the limits."))
    .child(reference("https://ui.shadcn.com/docs/components/base/resizable"))
}

fn scroll_area_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $name:literal) => {
            example!(
                DocsPage::ScrollArea,
                $name,
                scroll_area_examples::$function(),
                include_str!("examples/scroll_area_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/scroll-area/scroll-area-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::ScrollArea,
        "Scroll clipped content within a fixed viewport with a draggable indicator.",
    )
    .child(demo!(demo, "demo", "Scroll Area demo"))
    .child(install::section(DocsPage::ScrollArea))
    .child(heading("Usage"))
    .child(code_block(r#"ScrollArea::new("Release tags", tags)
    .width(192.0)
    .height(288.0)
    .scroll_bar(ScrollBar::new(ScrollAreaOrientation::Vertical))"#))
    .child(heading("Horizontal"))
    .child(demo!(horizontal, "horizontal-demo", "Horizontal"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("ScrollArea", "Name and size a viewport. Give it an optional reference for programmatic scrolling."))
    .child(api_row("ScrollBar", "Choose the viewport's scrolling axis and when to show the draggable indicator. Each viewport scrolls on one axis."))
    .child(api_row("Keyboard", "Focus the viewport. Use arrow keys along the scrolling axis, Page Up and Page Down for larger steps, or Home and End for the boundaries."))
    .child(reference("https://ui.shadcn.com/docs/components/base/scroll-area"))
}

fn select_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $name:literal) => {
            example!(
                DocsPage::Select,
                $name,
                select_examples::$function(),
                include_str!("examples/select_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/select/select-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Select,
        "Choose a value from a styled list of options.",
    )
    .child(demo!(demo, "demo", "Select demo"))
    .child(install::section(DocsPage::Select))
    .child(heading("Usage"))
    .child(code_block(r#"Select::new(
    "Theme",
    SelectTrigger::new(SelectValue::new("Choose a theme")),
    SelectContent::new()
        .item(SelectItem::new("light", "Light"))
        .item(SelectItem::new("dark", "Dark"))
        .item(SelectItem::new("system", "System")),
)"#))
    .child(heading("Align Item With Trigger"))
    .child(demo!(align_item, "align-item", "Align Item With Trigger"))
    .child(heading("Groups"))
    .child(demo!(groups, "groups", "Groups"))
    .child(heading("Scrollable"))
    .child(demo!(scrollable, "scrollable", "Scrollable"))
    .child(heading("Disabled"))
    .child(demo!(disabled, "disabled", "Disabled"))
    .child(heading("Invalid"))
    .child(demo!(invalid, "invalid", "Invalid"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Select", "Use default_value for the initial selection or bind a Rust signal with value. Bind open to share the popup state with the host."))
    .child(api_row("SelectTrigger / SelectValue", "Set the trigger size and the placeholder shown before a choice is made."))
    .child(api_row("SelectContent / SelectGroup / SelectItem", "Add labeled groups and options. Set the maximum list height or choose whether a selected item overlaps the desktop trigger."))
    .child(muted("On touch devices, Native Shell displays the list in a bottom sheet. Longer lists use the Native Shell scrollbar and keyboard navigation."))
    .child(reference("https://ui.shadcn.com/docs/components/base/select"))
}

fn separator_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $name:literal) => {
            example!(
                DocsPage::Separator,
                $name,
                separator_examples::$function(),
                include_str!("examples/separator_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/separator/separator-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Separator,
        "Visually divide sections, controls, or rows.",
    )
    .child(demo!(demo, "demo", "Separator demo"))
    .child(install::section(DocsPage::Separator))
    .child(heading("Usage"))
    .child(code_block(r#"Separator::new()

Separator::new().orientation(SeparatorOrientation::Vertical)"#))
    .child(heading("Vertical"))
    .child(demo!(vertical, "vertical", "Vertical"))
    .child(heading("Menu"))
    .child(demo!(menu, "menu", "Menu"))
    .child(heading("List"))
    .child(demo!(list, "list", "List"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Separator", "Horizontal lines fill their container width. Vertical lines stretch to the height of their row."))
    .child(api_row("Accessibility", "A line is decorative by default. Use label to expose a named break as static text in Native Shell."))
    .child(reference("https://ui.shadcn.com/docs/components/base/separator"))
}

fn sheet_page() -> View {
    macro_rules! demo {
        ($example:ident, $source:literal, $title:literal) => {
            example!(
                DocsPage::Sheet,
                $title,
                sheet_examples::$example(),
                include_str!("examples/sheet_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/sheet/sheet-",
                    $source,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Sheet,
        "Open a modal panel along an edge to show content related to the current screen.",
    )
    .child(demo!(demo, "demo", "Sheet demo"))
    .child(install::section(DocsPage::Sheet))
    .child(heading("Usage"))
    .child(code_block(r#"let sheet = Sheet::new(signal(false));
view()
    .child(SheetTrigger::new(sheet, "Open"))
    .child(
        SheetContent::new(sheet, SheetHeader::new(SheetTitle::new("Edit profile")))
            .side(SheetSide::Right)
            .footer(move || SheetFooter::new().child(SheetClose::new(sheet, "Close"))),
    )"#))
    .child(heading("Composition"))
    .child(muted("Use a trigger and a content panel with a title. Add a description, scrollable body, and footer actions as needed."))
    .child(heading("Side"))
    .child(demo!(sides, "side", "Side"))
    .child(heading("No Close Button"))
    .child(demo!(no_close_button, "no-close-button", "No Close Button"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Sheet / SheetTrigger / SheetClose", "Use a Rust signal for open state and open or close the same panel from separate controls."))
    .child(api_row("SheetContent", "Choose a physical edge, set text direction, and pass None to close_button to hide the corner control."))
    .child(api_row("SheetHeader / SheetTitle / SheetDescription / SheetFooter", "Name and describe the modal, with footer actions visible while the body scrolls."))
    .child(reference("https://ui.shadcn.com/docs/components/base/sheet"))
}

fn sidebar_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $label:literal) => {
            example!(
                DocsPage::Sidebar,
                $label,
                sidebar_examples::$function(),
                include_str!("examples/sidebar_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/sidebar/sidebar-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Sidebar,
        "Build a navigation sidebar that adapts to the available screen width.",
    )
    .child(demo!(demo, "demo", "Sidebar demo"))
    .child(install::section(DocsPage::Sidebar))
    .child(heading("Usage"))
    .child(code_block(r#"SidebarProvider::new(|state: SidebarState| {
    Sidebar::new(state, |parts| {
        sidebar_header().child(
            SidebarMenuButton::new(parts, "Home").icon(text("⌂")).surface(),
        )
    })
    .collapsible(SidebarCollapsible::Icon)
    .layout(sidebar_inset().child(SidebarTrigger::new(state)))
})"#))
    .child(heading("Composition"))
    .child(muted("Add a header and footer around scrollable content. Organize navigation into groups with menu buttons, submenus, actions, and badges."))
    .child(heading("Controlled Sidebar"))
    .child(demo!(controlled, "controlled", "Controlled Sidebar"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("SidebarProvider / SidebarState", "Own desktop and mobile state independently. Bind a desktop signal or persist the internal state. Command+B or Ctrl+B toggles the active layout."))
    .child(api_row("Sidebar / SidebarInset", "Choose a left or right edge, Sidebar/Floating/Inset appearance, and Offcanvas/Icon/None collapse mode. Resizable viewports switch to a modal below 768 points."))
    .child(api_row("SidebarTrigger / sidebar_rail", "Use the focusable trigger in main content and a pointer-operated rail along the desktop edge."))
    .child(api_row("SidebarMenuButton / SidebarParts", "Compose compact or expanded menu buttons with icons, detail text, active state, and links. Place secondary content in expanded_only."))
    .child(reference("https://ui.shadcn.com/docs/components/base/sidebar"))
}

fn skeleton_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $label:literal) => {
            example!(
                DocsPage::Skeleton,
                $label,
                skeleton_examples::$function(),
                include_str!("examples/skeleton_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/skeleton/skeleton-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Skeleton,
        "Reserve space for content while it loads.",
    )
    .child(demo!(demo, "demo", "Skeleton demo"))
    .child(install::section(DocsPage::Skeleton))
    .child(heading("Usage"))
    .child(code_block(r#"Skeleton::new()
    .surface()
    .w(px(100.0))
    .h(px(20.0))
    .rounded_full()"#))
    .child(heading("Avatar"))
    .child(demo!(avatar, "avatar", "Avatar"))
    .child(heading("Card"))
    .child(demo!(card, "card", "Card"))
    .child(heading("Text"))
    .child(demo!(text_lines, "text", "Text"))
    .child(heading("Form"))
    .child(demo!(form, "form", "Form"))
    .child(heading("Table"))
    .child(demo!(table, "table", "Table"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Skeleton", "Set the size and shape on the surface. Pass animated(false) to disable the pulse. Reduced-motion settings also disable it."))
    .child(api_row("Accessibility", "The shape is decorative. Set the loading region's busy state while waiting for data, then clear it when the content is ready."))
    .child(reference("https://ui.shadcn.com/docs/components/base/skeleton"))
}

fn slider_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $label:literal) => {
            example!(
                DocsPage::Slider,
                $label,
                slider_examples::$function(),
                include_str!("examples/slider_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/slider/slider-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Slider,
        "Select one or more values along a track.",
    )
    .child(demo!(demo, "demo", "Slider demo"))
    .child(install::section(DocsPage::Slider))
    .child(heading("Usage"))
    .child(code_block(r#"Slider::new([33.0]).range(0.0, 100.0).step(1.0)

Slider::new([25.0, 50.0]).step(5.0).labels(["Minimum", "Maximum"])"#))
    .child(heading("Range"))
    .child(demo!(range, "range", "Range"))
    .child(heading("Multiple Thumbs"))
    .child(demo!(multiple, "multiple", "Multiple Thumbs"))
    .child(heading("Vertical"))
    .child(demo!(vertical, "vertical", "Vertical"))
    .child(heading("Controlled"))
    .child(demo!(controlled, "controlled", "Controlled"))
    .child(heading("Disabled"))
    .child(demo!(disabled, "disabled", "Disabled"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Slider", "Provide one value per thumb in a fixed-size array. Choose bounds, step, accessible labels, orientation, and disabled state. Dragging a thumb can push adjacent thumbs."))
    .child(api_row("Value and commit", "Bind a caller-owned signal with value. Listen for updates using on_value_change and for completed changes using on_value_commit."))
    .child(api_row("Keyboard", "Arrow keys move one step. Use Page Up, Page Down, or Shift with an arrow for the larger increment. Home and End move to the available endpoints."))
    .child(reference("https://ui.shadcn.com/docs/components/base/slider"))
}

fn spinner_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $label:literal) => {
            example!(
                DocsPage::Spinner,
                $label,
                spinner_examples::$function(),
                include_str!("examples/spinner_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/spinner/spinner-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Spinner,
        "Indicate that a task is still running.",
    )
    .child(demo!(demo, "demo", "Spinner demo"))
    .child(install::section(DocsPage::Spinner))
    .child(heading("Usage"))
    .child(code_block(r#"Spinner::new()

Spinner::new().size(24.0).label("Loading messages")"#))
    .child(heading("Customization"))
    .child(demo!(custom, "custom", "Customization"))
    .child(heading("Size"))
    .child(demo!(size, "size", "Size"))
    .child(heading("Button"))
    .child(demo!(button, "button", "Button"))
    .child(heading("Badge"))
    .child(demo!(badge, "badge", "Badge"))
    .child(heading("Input Group"))
    .child(demo!(input_group, "input-group", "Input Group"))
    .child(heading("Empty"))
    .child(demo!(empty, "empty", "Empty"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Spinner", "Choose a size, an inherited or custom color, and an optional replacement icon. Rotation follows the reduced-motion setting."))
    .child(api_row("Accessibility", "A named spinner exposes an indeterminate progress indicator. Use decorative inside a control or message with its own loading description."))
    .child(reference("https://ui.shadcn.com/docs/components/base/spinner"))
}

fn switch_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $label:literal) => {
            example!(
                DocsPage::Switch,
                $label,
                switch_examples::$function(),
                include_str!("examples/switch_examples/variants_rust.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/switch/switch-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Switch,
        "Turn a setting on or off.",
    )
    .child(example_with_rsx(
        "Switch composition",
        switch_examples::composition_rsx::example(),
        switch_examples::composition_rust::CODE,
        Some(tsx_examples::switch::EXAMPLE),
        Some(switch_examples::composition_rsx::CODE),
    ))
    .child(install::section(DocsPage::Switch))
    .child(heading("Usage"))
    .child(muted("Use switch().accessibility_label(...) to name the setting. For Rust-owned state, use default_checked. When you bind checked, update it from on_change in Rust or onChange in Native Shell TSX."))
    .child(muted("To use the TSX example, call components::switch::tsx::register in your nsh-foundation/native module."))
    .child(demo!(demo, "demo", "Switch demo"))
    .child(heading("Description"))
    .child(demo!(description, "description", "Description"))
    .child(heading("Choice Card"))
    .child(demo!(choice_card, "choice-card", "Choice Card"))
    .child(heading("Disabled"))
    .child(demo!(disabled, "disabled", "Disabled"))
    .child(heading("Invalid"))
    .child(demo!(invalid, "invalid", "Invalid"))
    .child(heading("Size"))
    .child(demo!(sizes, "sizes", "Size"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Switch", "Set the accessible name and optional description, initial or controlled value, size, disabled state, and validation state."))
    .child(api_row("Control reference", "Use control_ref to connect a visible label to the switch and apply label activation to the shared value."))
    .child(reference("https://ui.shadcn.com/docs/components/base/switch"))
}

fn table_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $label:literal) => {
            example!(
                DocsPage::Table,
                $label,
                table_examples::$function(),
                include_str!("examples/table_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/table/table-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }
    component_article(
        DocsPage::Table,
        "Display structured data in aligned rows and columns.",
    )
    .child(demo!(demo, "demo", "Table demo"))
    .child(install::section(DocsPage::Table))
    .child(heading("Usage"))
    .child(code_block(r#"Table::new("Invoices", [TableColumn::fixed(100.0), TableColumn::flexible(100.0)])
    .header(TableHeader::new().row(
        TableRow::new().head(TableHead::new("Invoice")).head(TableHead::new("Amount").align_end()),
    ))
    .body(TableBody::new().row(
        TableRow::new().cell(TableCell::text("INV001")).cell(TableCell::text("$250.00").align_end()),
    ))
    .caption(TableCaption::new("Recent invoices"))"#))
    .child(heading("Composition"))
    .child(muted("Give header, body, and footer rows the same column layout. Use span to merge cells across adjacent columns."))
    .child(heading("Footer"))
    .child(demo!(footer, "footer", "Footer"))
    .child(heading("Actions"))
    .child(demo!(actions, "actions", "Actions"))
    .child(heading("Data Table"))
    .child(muted("Open Data Table from the component index for examples with sorting, filtering, and pagination."))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Table / TableColumn", "Set fixed and minimum widths. When the viewport is wider, flexible columns share the extra space. When it is narrower, the table scrolls horizontally."))
    .child(api_row("TableRow / TableHead / TableCell", "Use native table semantics, logical alignment, and optional selection styles. Cells can hold text or interactive elements."))
    .child(reference("https://ui.shadcn.com/docs/components/base/table"))
}

fn tabs_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $label:literal) => {
            example!(
                DocsPage::Tabs,
                $label,
                tabs_examples::$function(),
                include_str!("examples/tabs_examples/mod.rs"),
                include_str!(concat!("../../../vendors/shadcn/tabs/tabs-", $file, ".tsx")),
            )
        };
    }
    component_article(
        DocsPage::Tabs,
        "Switch between related sections of content.",
    )
    .child(demo!(demo, "demo", "Tabs demo"))
    .child(install::section(DocsPage::Tabs))
    .child(heading("Usage"))
    .child(code_block(r#"Tabs::new(TabsList::new("Account")
    .trigger(TabsTrigger::new("account", "Account"))
    .trigger(TabsTrigger::new("password", "Password")))
    .default_value("account")
    .content(TabsContent::new("account", || text("Make changes to your account.")))
    .content(TabsContent::new("password", || text("Change your password.")))"#))
    .child(heading("Composition"))
    .child(muted("Give each trigger a distinct value. A content panel with the same value appears when its trigger is selected."))
    .child(heading("Line"))
    .child(demo!(line, "line", "Line"))
    .child(heading("Vertical"))
    .child(demo!(vertical, "vertical", "Vertical"))
    .child(heading("Disabled"))
    .child(demo!(disabled, "disabled", "Disabled"))
    .child(heading("Icons"))
    .child(demo!(icons, "icons", "Icons"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Tabs", "Set the initial or bound value. Read changes with on_change. Use vertical orientation for a stacked list."))
    .child(api_row("TabsList / TabsTrigger", "Arrow keys, Home, and End move focus. Enter or Space selects the focused tab. Enable activate_on_focus to select as arrow keys move focus."))
    .child(api_row("TabsContent", "The active panel is exposed as a named, focusable Native Shell region."))
    .child(reference("https://ui.shadcn.com/docs/components/base/tabs"))
}

fn textarea_page() -> View {
    macro_rules! demo {
        ($function:ident, $rsx:ident, $tsx:ident, $title:literal) => {
            example_with_rsx(
                $title,
                textarea_examples::$function(),
                DemoSource::compiled(include_str!("examples/textarea_examples/mod.rs"), || {
                    textarea_examples::$function().into_element()
                }),
                Some(tsx_examples::$tsx::EXAMPLE),
                Some(crate::examples::$rsx::CODE),
            )
        };
    }

    component_article(
        DocsPage::Textarea,
        "Collect and edit multiline text.",
    )
    .child(demo!(demo, textarea_demo_rsx, textarea_demo, "Textarea demo"))
    .child(install::section(DocsPage::Textarea))
    .child(heading("Usage"))
    .child(code_block(r#"textarea().label("Message").placeholder("Type your message here.")"#))
    .child(heading("Field"))
    .child(demo!(field, textarea_field_rsx, textarea_field, "Field"))
    .child(heading("Disabled"))
    .child(demo!(disabled, textarea_disabled_rsx, textarea_disabled, "Disabled"))
    .child(heading("Invalid"))
    .child(demo!(invalid, textarea_invalid_rsx, textarea_invalid, "Invalid"))
    .child(heading("Button"))
    .child(demo!(button, textarea_button_rsx, textarea_button, "Button"))
    .child(heading("RTL"))
    .child(demo!(rtl, textarea_rtl_rsx, textarea_rtl, "RTL"))
    .child(heading("API Reference"))
    .child(api_row("textarea()", "Use Native Shell's Input methods to set a placeholder, initial or bound text, and change events. Enter inserts a new line and the textarea grows with its content."))
    .child(api_row("invalid_textarea(invalid)", "Bind a validation condition to both the focus ring and the accessible invalid state. Use FieldDescription to associate instructions or error text."))
    .child(reference("https://ui.shadcn.com/docs/components/base/textarea"))
}

fn toast_page() -> View {
    let toaster = Toaster::new();
    macro_rules! demo {
        ($function:ident, $file:literal, $label:literal) => {
            example!(
                DocsPage::Toast,
                $label,
                toast_examples::$function(toaster),
                include_str!("examples/toast_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/toast/toast-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }

    component_article(
        DocsPage::Toast,
        "Show a temporary notification without interrupting the page.",
    )
    .child(demo!(demo, "demo", "Toast demo"))
    .child(install::section(DocsPage::Toast))
    .child(heading("Usage"))
    .child(muted("Create a Toaster in your screen, mount its viewport once, and pass the handle to controls that show notifications."))
    .child(code_block(r#"let toaster = Toaster::new();
view()
    .child(Button::new("Show Toast").on_press(move || {
        toaster.show(Toast::new("Event created").description("Sunday, December 3 at 9:00 AM"));
    }))
    .child(toaster.viewport())"#))
    .child(heading("Types"))
    .child(demo!(types, "types", "Types"))
    .child(heading("Action"))
    .child(muted("Attach an action with a label and callback. The Undo action in the main example closes its notification."))
    .child(code_block(r#"Toast::new("Event created").action("Undo", move || undo_event())"#))
    .child(heading("Promise"))
    .child(demo!(promise, "promise", "Promise"))
    .child(heading("API Reference"))
    .child(api_row("Toast", "Set a title, description, type, timeout, or action. Use timeout(None) for a notification that stays open until closed."))
    .child(api_row("Toaster", "Show or close a toast by its ID. Use promise to update a pending toast from a Rust future."))
    .child(toaster.viewport())
    .child(reference("https://ui.shadcn.com/docs/components/base/toast"))
}

fn toggle_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $label:literal) => {
            example!(
                DocsPage::Toggle,
                $label,
                toggle_examples::$function(),
                include_str!("examples/toggle_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/toggle/toggle-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }

    component_article(
        DocsPage::Toggle,
        "Turn a setting or formatting option on and off.",
    )
    .child(demo!(demo, "demo", "Toggle demo"))
    .child(install::section(DocsPage::Toggle))
    .child(heading("Usage"))
    .child(code_block(r#"Toggle::new("Bookmark")
    .label("Toggle bookmark")
    .variant(ToggleVariant::Outline)
    .size(ToggleSize::Small)"#))
    .child(heading("Outline"))
    .child(demo!(outline, "outline", "Outline"))
    .child(heading("With Text"))
    .child(demo!(with_text, "text", "With Text"))
    .child(heading("Size"))
    .child(demo!(sizes, "sizes", "Size"))
    .child(heading("Disabled"))
    .child(demo!(disabled, "disabled", "Disabled"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("Toggle", "Use default_pressed for local state, or bind pressed and apply changes in on_change. Enter and Space toggle the focused button."))
    .child(api_row("ToggleVariant / ToggleSize", "Choose a transparent or outlined surface and a small, default, or large size."))
    .child(api_row("icon", "Render a decorative icon with access to the current pressed state."))
    .child(reference("https://ui.shadcn.com/docs/components/base/toggle"))
}

fn toggle_group_page() -> View {
    macro_rules! demo {
        ($function:ident, $file:literal, $label:literal) => {
            example!(
                DocsPage::ToggleGroup,
                $label,
                toggle_group_examples::$function(),
                include_str!("examples/toggle_group_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/toggle-group/toggle-group-",
                    $file,
                    ".tsx"
                )),
            )
        };
    }

    component_article(
        DocsPage::ToggleGroup,
        "Group related toggle buttons with single or multiple selection.",
    )
    .child(demo!(demo, "demo", "Toggle Group demo"))
    .child(install::section(DocsPage::ToggleGroup))
    .child(heading("Usage"))
    .child(code_block(r#"ToggleGroup::new("Call filter")
    .default_value(["all"])
    .variant(ToggleVariant::Outline)
    .spacing(0.0)
    .items([
        ToggleGroupItem::new("all", "All"),
        ToggleGroupItem::new("missed", "Missed"),
    ])"#))
    .child(heading("Composition"))
    .child(muted("Give each item a distinct value and an accessible label. Use item content to render an icon or a custom layout."))
    .child(heading("Outline"))
    .child(demo!(outline, "outline", "Outline"))
    .child(heading("Size"))
    .child(demo!(sizes, "sizes", "Size"))
    .child(heading("Spacing"))
    .child(demo!(spacing, "spacing", "Spacing"))
    .child(heading("Vertical"))
    .child(demo!(vertical, "vertical", "Vertical"))
    .child(heading("Disabled"))
    .child(demo!(disabled, "disabled", "Disabled"))
    .child(heading("Custom"))
    .child(demo!(custom, "font-weight-selector", "Custom"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(heading("API Reference"))
    .child(api_row("ToggleGroup", "Set the default or bound values, optional multiple selection, size, spacing, and orientation. Arrow keys move focus along the group and Enter or Space changes selection."))
    .child(api_row("ToggleGroupItem", "Set a stable value and label. Optionally disable the item or replace its text with custom content."))
    .child(reference("https://ui.shadcn.com/docs/components/base/toggle-group"))
}

fn tooltip_page() -> View {
    macro_rules! demo {
        ($function:ident, $label:literal) => {
            example!(
                DocsPage::Tooltip,
                $label,
                tooltip_examples::$function(),
                include_str!("examples/tooltip_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/tooltip/tooltip-",
                    stringify!($function),
                    ".tsx"
                )),
            )
        };
    }

    component_article(
        DocsPage::Tooltip,
        "Describe a control when the pointer rests on it or the keyboard focuses it.",
    )
    .child(demo!(demo, "Tooltip demo"))
    .child(install::section(DocsPage::Tooltip))
    .child(heading("Usage"))
    .child(code_block(r#"TooltipContent::new("Add to library")
    .attach(Button::new("Hover").variant(ButtonVariant::Outline).surface())"#))
    .child(heading("Composition"))
    .child(muted("Attach tooltip content to an interactive surface. The same control handles pointer and keyboard focus."))
    .child(heading("Side"))
    .child(demo!(sides, "Side"))
    .child(heading("With Keyboard Shortcut"))
    .child(demo!(keyboard, "With Keyboard Shortcut"))
    .child(heading("Disabled Button"))
    .child(demo!(disabled, "Disabled Button"))
    .child(heading("RTL"))
    .child(demo!(rtl, "RTL"))
    .child(heading("API Reference"))
    .child(api_row("TooltipContent", "Set the side, alignment, offset, or pointer delay. Use render for custom content."))
    .child(api_row("attach", "Attach the tooltip to a control or a focusable wrapper around a disabled control. Escape dismisses it. Touch alone follows Native Shell’s hint behavior."))
    .child(reference("https://ui.shadcn.com/docs/components/base/tooltip"))
}

fn trace_page() -> View {
    macro_rules! demo {
        ($function:ident, $name:literal, $label:literal, $file:literal) => {
            example!(
                DocsPage::Trace,
                $label,
                trace_examples::$function(),
                include_str!($file),
                include_str!(concat!(
                    "../../../vendors/shadcn/trace/trace-",
                    $name,
                    ".tsx"
                )),
            )
        };
        ($function:ident, $name:literal, $label:literal) => {
            demo!($function, $name, $label, "examples/trace_examples/mod.rs")
        };
    }

    component_article(
        DocsPage::Trace,
        "Show what happened in a process, with expandable output and related resources.",
    )
    .child(demo!(demo, "demo", "Trace demo", "examples/trace_examples/replay.rs"))
    .child(install::section(DocsPage::Trace))
    .child(heading("Usage"))
    .child(code_block(r#"Trace::new().child(
    TraceLine::new(TraceTitle::new("Ran pnpm test"))
        .description(TraceDescription::new("14s")),
)"#))
    .child(heading("Composition"))
    .child(muted("Compose each row with a title, optional icon, and description. Wrap the row in a disclosure, link, or modal trigger to add an action."))
    .child(heading("Trace Line"))
    .child(demo!(static_line, "static", "Trace Line"))
    .child(heading("Status"))
    .child(demo!(status, "status", "Status"))
    .child(heading("Description"))
    .child(demo!(description, "description", "Description"))
    .child(heading("Collapsible"))
    .child(demo!(collapsible, "collapsible", "Collapsible"))
    .child(heading("Open State"))
    .child(demo!(open, "open", "Open State"))
    .child(heading("Link"))
    .child(demo!(link, "link", "Link"))
    .child(heading("Dialog"))
    .child(demo!(dialog, "dialog", "Dialog"))
    .child(heading("Sheet"))
    .child(demo!(sheet, "sheet", "Sheet"))
    .child(heading("Group"))
    .child(demo!(group, "group", "Group"))
    .child(heading("Sources"))
    .child(demo!(sources, "sources", "Sources"))
    .child(heading("Chain of Thought"))
    .child(demo!(steps, "steps", "Chain of Thought"))
    .child(heading("Commit"))
    .child(demo!(commit, "commit", "Commit"))
    .child(heading("Whole Turn"))
    .child(demo!(turn, "turn", "Whole Turn"))
    .child(heading("Reasoning"))
    .child(demo!(thinking, "thinking", "Reasoning", "examples/trace_examples/replay.rs"))
    .child(heading("Tool"))
    .child(demo!(tool_calls, "tool-calls", "Tool", "examples/trace_examples/replay.rs"))
    .child(heading("API Reference"))
    .child(api_row("TraceLine", "Compose a title, icon, indicator, and description. Running titles respect reduced motion."))
    .child(api_row("TraceCollapsible", "Set a default or bound open state and compose a trigger and detail content."))
    .child(muted("The Rust chat, reasoning and tool previews play prerecorded examples. The TSX versions use the shadcn docs chat fixture helper."))
    .child(reference("https://ui.shadcn.com/docs/components/base/trace"))
}

fn typography_page() -> View {
    macro_rules! demo {
        ($function:ident, $name:literal, $label:literal) => {
            example!(
                DocsPage::Typography,
                $label,
                typography_examples::$function(),
                include_str!("examples/typography_examples/mod.rs"),
                include_str!(concat!(
                    "../../../vendors/shadcn/typography/typography-",
                    $name,
                    ".tsx"
                )),
            )
        };
    }

    component_article(
        DocsPage::Typography,
        "Set the hierarchy and rhythm of headings, paragraphs, and other article content.",
    )
    .child(demo!(demo, "demo", "Typography demo"))
    .child(install::section(DocsPage::Typography))
    .child(heading("h1"))
    .child(demo!(h1, "h1", "h1"))
    .child(heading("h2"))
    .child(demo!(h2, "h2", "h2"))
    .child(heading("h3"))
    .child(demo!(h3, "h3", "h3"))
    .child(heading("h4"))
    .child(demo!(h4, "h4", "h4"))
    .child(heading("p"))
    .child(demo!(p, "p", "p"))
    .child(heading("blockquote"))
    .child(demo!(blockquote, "blockquote", "blockquote"))
    .child(heading("table"))
    .child(demo!(table, "table", "table"))
    .child(heading("list"))
    .child(demo!(list, "list", "list"))
    .child(heading("Inline code"))
    .child(demo!(inline_code, "inline-code", "Inline code"))
    .child(heading("Lead"))
    .child(demo!(lead, "lead", "Lead"))
    .child(heading("Large"))
    .child(demo!(large, "large", "Large"))
    .child(heading("Small"))
    .child(demo!(small, "small", "Small"))
    .child(heading("Muted"))
    .child(demo!(muted, "muted", "Muted"))
    .child(heading("RTL"))
    .child(demo!(rtl, "rtl", "RTL"))
    .child(reference(
        "https://ui.shadcn.com/docs/components/base/typography",
    ))
}

fn desktop_navigation() -> bool {
    window().width.0 >= 940.0
}

fn labeled_mobile_header(page: DocsPage) -> bool {
    page != DocsPage::Create && window().width.0 >= 390.0 && !desktop_navigation()
}

fn header_height() -> f32 {
    if desktop_navigation() { 64. } else { 58. }
}

// At 1440px shadcn leaves equal 288px rails around a 640px article.
fn rail_width() -> Points {
    px(((window().width.0 - 864.) / 2.).clamp(212., 288.))
}

const WIDE_DOCS_WIDTH: f32 = 1220.0;
const SEARCH_ICON: &str = "M11 11l3 3M12 7a5 5 0 1 1-10 0 5 5 0 0 1 10 0Z";
const PLUS_ICON: &str = "M8 3v10M3 8h10";
pub(crate) const GITHUB_ICON: &str = "M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.65 7.65 0 0 1 4 0c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8 8 0 0 0 16 8c0-4.42-3.58-8-8-8Z";

fn header_icon(label: &'static str, icon: impl IntoElement) -> Button {
    Button::new(label)
        .variant(ButtonVariant::Ghost)
        .size(ButtonSize::Icon)
        .icon_start(icon)
}

fn nav_item(label: &'static str, action: impl Fn() + 'static) -> View {
    button(label, Variant::Ghost, action)
        .h(px(32.))
        .px(px(10.))
        .rounded(px(16.))
        .hover(|style| style.bg(|| theme().muted))
}

fn shortcut_key(key: &'static str) -> View {
    view()
        .h(px(20.))
        .min_w(px(20.))
        .px_1()
        .items_center()
        .justify_center()
        .rounded(px(4.))
        .bg(|| theme().background)
        .border(px(1.))
        .border_color(|| theme().border)
        .child(
            text(key)
                .font_family(GEIST)
                .text_size(px(11.))
                .font_weight(FontWeight::MEDIUM)
                .text_color(|| theme().muted_foreground),
        )
}

fn docs_header(
    page: DocsPage,
    mobile_menu: impl Fn() -> AnyElement + Copy + 'static,
    desktop_sections: impl Fn() -> Option<AnyElement> + Copy + 'static,
    open_components: impl Fn() + Copy + 'static,
    navigate: impl Fn(DocsPage) + Copy + 'static,
    toggle_theme: impl Fn() + 'static,
    search_open: Signal<bool>,
) -> View {
    use crate::examples::toggle_examples::icon;

    let open_create = move || navigate(DocsPage::Create);
    let export = use_context::<CreateExport>().expect("gallery context");
    let labeled = move || labeled_mobile_header(page);
    let action_size = || px(if desktop_navigation() { 32. } else { 44. });
    view()
        .font_family(GEIST)
        .test_id("docs-header")
        .flex_row()
        .items_center()
        .justify_between()
        .flex_shrink_0()
        .h(|| px(header_height()))
        .px(move || {
            px(if desktop_navigation() || labeled() {
                24.0
            } else {
                12.0
            })
        })
        .gap_1()
        .child(
            view()
                .flex_row()
                .items_center()
                .gap_2()
                .min_w(px(0.0))
                .child(when(|| !desktop_navigation(), mobile_menu))
                .child(when(
                    || window().width.0 >= 560.0,
                    || {
                        text("nsh-foundation")
                            .font_weight(FontWeight::SEMIBOLD)
                            .truncate()
                    },
                ))
                .child(when(desktop_navigation, move || {
                    view()
                        .flex_row()
                        .gap(px(0.))
                        .child(nav_item("Components", open_components))
                        .child(nav_item("Blocks", move || {
                            navigate(DocsPage::Blocks(BlocksCategory::Featured))
                        }))
                        .child(nav_item("Charts", move || {
                            navigate(DocsPage::Charts(charts::Category::Area))
                        }))
                        .child(nav_item("Typeset", move || navigate(DocsPage::Typeset)))
                        .child(nav_item("Create", open_create))
                })),
        )
        .child(
            view()
                .flex_row()
                .items_center()
                .flex_shrink_0()
                .gap_1()
                .child(when(desktop_navigation, move || dynamic(desktop_sections)))
                .child(dynamic(move || {
                    if window().width.0 >= 1100.0 {
                        let wide = window().width.0 >= 1280.;
                        components::button::button()
                            .accessibility_label("Search components")
                            .variant(ButtonVariant::Secondary)
                            .child(
                                text(if wide {
                                    "Search documentation..."
                                } else {
                                    "Search..."
                                })
                                .text_size(px(13.))
                                .font_family(GEIST)
                                .text_color(|| theme().muted_foreground),
                            )
                            .child(
                                view()
                                    .flex_row()
                                    .gap_1()
                                    .child(shortcut_key(if nsh_core::element::apple_keys() {
                                        "⌘"
                                    } else {
                                        "Ctrl"
                                    }))
                                    .child(shortcut_key("K")),
                            )
                            .radius(10.)
                            .style_with(move |style| {
                                style
                                    .w(px(if wide { 256. } else { 160. }))
                                    .h(px(32.))
                                    .pl_3()
                                    .pr_2()
                                    .justify_between()
                                    .bg(|| theme().muted)
                            })
                            .on_press(move || search_open.set(true))
                    } else {
                        header_icon("Search components", icon(SEARCH_ICON, false))
                            .on_press(move || search_open.set(true))
                            .size(px(44.0))
                    }
                }))
                .child(when(desktop_navigation, || {
                    view().mx_1().w(px(1.)).h(px(16.)).bg(|| theme().border)
                }))
                .child(
                    header_icon(
                        "NSH Shell",
                        image(nsh_core::element::ImageSrc::from(
                            "asset:/@docs/nsh-shell-favicon.png",
                        ))
                        .size(px(18.0))
                        .accessibility_elements_hidden(true),
                    )
                    .href("https://nsh.dev/")
                    .size(action_size),
                )
                .child(
                    header_icon(
                        "GitHub",
                        canvas(
                            Painter::new()
                                .fill_style_from_view(SvgPaint::CurrentColor)
                                .fill_svg(GITHUB_ICON),
                        )
                        .size(px(16.0)),
                    )
                    .href("https://github.com/csdog/nsh-foundation")
                    .size(action_size),
                )
                .child(view().w(px(1.0)).h(px(16.0)).bg(|| theme().border))
                .child(
                    header_icon("Theme", blocks_gallery::theme_icon())
                        .on_press(toggle_theme)
                        .size(action_size),
                )
                .child(when(
                    move || page == DocsPage::Create && export_in_header() && export.ready.get(),
                    move || {
                        export_action(
                            header_icon(
                                "Get code",
                                icon("M5 4L1 8L5 12M11 4L15 8L11 12M9 2L7 14", false),
                            )
                            .surface()
                            .size(px(44.0)),
                            export.open,
                            move || export.open.set(true),
                        )
                    },
                ))
                .child(when(desktop_navigation, || {
                    view().mx_1().w(px(1.)).h(px(16.)).bg(|| theme().border)
                }))
                .child(dynamic(move || {
                    if desktop_navigation() {
                        Button::new("New")
                            .radius(10.)
                            .style_with(|style| style.h(px(32.)).px_3().gap_1())
                            .icon_start(icon(PLUS_ICON, false))
                            .on_press(open_create)
                    } else if labeled() {
                        components::button::button()
                            .accessibility_label("New")
                            .icon_start(icon("M6 2v8M2 6h8", false).size(px(12.0)))
                            .child(
                                text("New")
                                    .text_size(px(12.8))
                                    .font_weight(FontWeight::MEDIUM),
                            )
                            .style_with(|style| {
                                style
                                    .w(px(67.0))
                                    .h(px(31.0))
                                    .px(px(0.0))
                                    .gap(px(4.0))
                                    .rounded(px(10.0))
                                    .border(px(0.0))
                                    .font_family(charts::CHART_FONT)
                                    .bg(AdaptiveColor::new(rgb(0x000000), rgb(0xfafafa)))
                                    .text_color(AdaptiveColor::new(rgb(0xfafafa), rgb(0x000000)))
                            })
                            .on_press(open_create)
                            .hit_slop(nsh_core::geometry::Edges {
                                top: px(6.5),
                                bottom: px(6.5),
                                left: px(0.0),
                                right: px(0.0),
                            })
                    } else {
                        header_icon("New", icon(PLUS_ICON, false))
                            .on_press(open_create)
                            .size(px(44.0))
                    }
                })),
        )
}

fn docs_menu(
    label: &'static str,
    labeled_menu: impl Fn() -> bool + Copy + 'static,
    content: impl Fn(Signal<bool>) -> View + 'static,
) -> AnyElement {
    let open = signal(false);
    let panel = element_ref();
    let class = "transition duration-100";
    popover()
        .open(move || Some(open.get()))
        .on_open_change(move |event: &PopoverEvent| {
            if let PopoverEvent::OpenChange(next, _) = event {
                open.set(*next);
            }
        })
        .on_open(move || panel.focus())
        // The panel fills the space below the header. Keep the header controls reachable.
        .close_on_press_outside(false)
        .placement(Placement::Bottom)
        .align(Align::Start)
        .margin(px(0.0))
        .offset(px(7.0))
        .popup_class(move || (!reduce_motion()).then(|| SharedString::from(class)))
        .popup_ending_class(move || (!reduce_motion()).then(|| SharedString::from("opacity-0")))
        .popup_style(|style| {
            style
                .w(|| window().width)
                .bg(|| theme().background.opacity(0.94))
                .backdrop_blur(px(12.0))
        })
        .trigger(
            Button::new(label)
                .variant(ButtonVariant::Ghost)
                .size(if label == "Menu" {
                    ButtonSize::Icon
                } else {
                    ButtonSize::Default
                })
                .icon_start(dynamic(move || {
                    if label != "Menu" {
                        components::ui::chevron_down(14.).into_element()
                    } else {
                        canvas(move || {
                            Painter::new()
                                .stroke_style_from_view(SvgPaint::CurrentColor)
                                .line_width(1.5)
                                .stroke_svg(if open.get() {
                                    "M3 3l10 10m0-10L3 13"
                                } else {
                                    "M0 5h16M0 11h16"
                                })
                        })
                        .size(px(16.0))
                        .into_element()
                    }
                }))
                .child(when(labeled_menu, || {
                    text("Menu").text_lg().font_weight(FontWeight::MEDIUM)
                }))
                .surface()
                .h(px(44.0))
                .when(label == "Menu", |trigger| trigger.w(px(44.0)))
                .style_when(labeled_menu, |style| {
                    style
                        .w(px(73.0))
                        .px(px(0.0))
                        .gap(px(10.0))
                        .justify_start()
                        .border(px(0.0))
                        .font_family(charts::CHART_FONT)
                })
                .test_id("docs-menu-trigger"),
        )
        .child(dynamic(move || {
            scroll()
                .h(|| px((window().height.0 - header_height()).max(0.0)))
                .scrollbar(false)
                .role(AccessibilityRole::Dialog)
                .label(label)
                .focusable(true)
                .element_ref(&panel)
                .test_id("docs-menu-panel")
                .child(content(open).p_4().gap_4())
        }))
        .into_element()
}

fn mobile_navigation(
    page: DocsPage,
    navigate: impl Fn(DocsPage) + Copy + 'static,
    local_sections: impl Fn(Signal<bool>) -> Option<View> + 'static,
) -> AnyElement {
    let labeled = move || labeled_mobile_header(page);
    docs_menu("Menu", labeled, move |open| {
        view()
            .child(
                view()
                    .role(AccessibilityRole::Navigation)
                    .label("Sections")
                    .child(sidebar_title("Sections", SidebarLayout::Mobile))
                    .children(
                        [
                            ("Blocks", DocsPage::Blocks(BlocksCategory::Featured)),
                            ("Charts", DocsPage::Charts(charts::Category::Area)),
                            ("Typeset", DocsPage::Typeset),
                            ("Create", DocsPage::Create),
                        ]
                        .into_iter()
                        .map(move |(label, target)| {
                            sidebar_item(label, SidebarLayout::Mobile, move || {
                                open.set(false);
                                navigate(target);
                            })
                        }),
                    )
                    .child(installation_link(
                        move || Some(page),
                        SidebarLayout::Mobile,
                        move || {
                            open.set(false);
                            navigate(DocsPage::Installation);
                        },
                    )),
            )
            .child(local_sections(open))
            .child(component_links(
                move || Some(page),
                move |target| {
                    open.set(false);
                    navigate(target);
                },
                SidebarLayout::Mobile,
                None,
            ))
    })
}

#[derive(Clone, Copy)]
enum SidebarLayout {
    Desktop,
    Mobile,
}

fn sidebar_title(label: &'static str, layout: SidebarLayout) -> Text {
    let (size, line) = match layout {
        SidebarLayout::Desktop => (12., 16.),
        SidebarLayout::Mobile => (14., 20.),
    };
    text(label)
        .font_family(GEIST)
        .text_size(px(size))
        .line_height(px(line))
        .font_weight(FontWeight::MEDIUM)
        .text_color(|| theme().muted_foreground)
        .px_2()
        .pb_2()
}

fn sidebar_item(label: &'static str, layout: SidebarLayout, action: impl Fn() + 'static) -> View {
    let (height, size, line) = match layout {
        // shadcn uses text-[0.8rem] with the text-sm line-height ratio.
        SidebarLayout::Desktop => (30., 12.8, 12.8 * 20. / 14.),
        SidebarLayout::Mobile => (44., 24., 32.),
    };
    view()
        .role(AccessibilityRole::Button)
        .label(label)
        .cursor_pointer()
        .focusable(true)
        .focus_visible(|s| s.outline(px(2.)).outline_color(|| theme().ring))
        .min_h(px(height))
        .justify_center()
        .items_start()
        .flex_shrink_0()
        .self_start()
        .px_2()
        .rounded(px(7.))
        .hover(|style| style.bg(|| theme().muted))
        .on_press(action)
        .child(
            text(label)
                .font_family(GEIST)
                .text_size(px(size))
                .line_height(px(line))
                .font_weight(FontWeight::MEDIUM),
        )
}

fn component_pages() -> impl Iterator<Item = DocsPage> {
    COMPONENTS.iter().map(|route| route.0).flat_map(|target| {
        std::iter::once(target).chain((target == DocsPage::Direction).then_some(DocsPage::Drawer))
    })
}

fn component_links(
    page: impl Fn() -> Option<DocsPage> + Copy + 'static,
    navigate: impl Fn(DocsPage) + Copy + 'static,
    layout: SidebarLayout,
    sidebar_ready: Option<Signal<bool>>,
) -> View {
    let mut links = view()
        .role(AccessibilityRole::Navigation)
        .label("Components")
        .gap(px(match layout {
            SidebarLayout::Desktop => 2.,
            SidebarLayout::Mobile => 0.,
        }))
        .child(sidebar_title("Components", layout));
    for target in component_pages() {
        let current = move || page() == Some(target);
        let mut link = sidebar_item(target.label(), layout, move || navigate(target))
            .style_when(current, |style| style.bg(|| theme().secondary))
            .accessibility_state(move || AccessibilityState {
                selected: current(),
                ..Default::default()
            });
        if let Some(ready) = sidebar_ready {
            let row = element_ref();
            effect(move || {
                if ready.get() && current() {
                    row.reveal(
                        RevealOptions::default()
                            .vertical(ScrollAlignment::Nearest)
                            .animated(false),
                    );
                }
            });
            link = link.element_ref(&row);
        }
        links = links.child(link);
    }
    links
}

#[derive(Clone, Copy)]
struct ArticleSections {
    scroll_ref: ElementRef,
    entries: Stored<Vec<(&'static str, f32)>>,
    names: Signal<Vec<&'static str>>,
    selected: Signal<Option<usize>>,
}

impl ArticleSections {
    fn go(self, index: usize) {
        let Some(y) = self
            .entries
            .with(|items| items.get(index).map(|item| item.1))
        else {
            return;
        };
        self.selected.set(Some(index));
        self.scroll_ref.scroll_to(
            Point {
                x: px(0.),
                y: px((y - 20.).max(0.)),
            },
            false,
        );
    }

    fn track(self, event: &ScrollEvent) {
        let y = event.offset.y.0;
        let at_end = y > 0. && y + event.size.height.0 >= event.content_size.height.0 - 1.;
        let next = self.entries.with(|items| {
            items
                .iter()
                .rposition(|&(_, top)| top > 0. && (at_end || top <= y + 28.))
        });
        if self.selected.get_untracked() != next {
            self.selected.set(next);
        }
    }
}

// Collect anchors as each lazy article builds. Positions are local to the
// article, so nested groups register their outer View, not their title.
fn section_anchor(name: &'static str) -> View {
    let sections = use_context::<ArticleSections>().expect("component article");
    let index = sections.entries.with(|items| {
        items.push((name, 0.));
        items.len() - 1
    });
    view().on_layout(move |bounds: &Bounds<Points>| {
        sections.entries.with(|items| {
            if let Some(item) = items.get_mut(index) {
                item.1 = bounds.origin.y.0;
            }
        });
    })
}

fn section_title(name: &'static str) -> Text {
    components::ui::heading(name).font_family(GEIST)
}

fn heading(name: &'static str) -> View {
    section_anchor(name).child(section_title(name))
}

fn article_scroll(id: &'static str, build: impl FnOnce() -> View) -> View {
    let sections = use_context::<ArticleSections>().expect("component article");
    provide_context(ArticleViewport(sections.scroll_ref));
    sections.entries.replace(Vec::new());
    sections.selected.set(None);
    let article = build();
    if let Some(fixture) = use_context::<PreviewFixture>() {
        return fixture.content.replace(None).unwrap_or_else(view);
    }
    sections.names.set(
        sections
            .entries
            .with(|items| items.iter().map(|item| item.0).collect()),
    );
    view()
        .flex_1()
        .min_h(px(0.))
        .flex_row()
        .child(
            scroll()
                .element_ref(&sections.scroll_ref)
                .flex_1()
                .min_w(px(0.))
                .test_id(id)
                .on_scroll(move |event: &ScrollEvent| sections.track(event))
                .child(article),
        )
        .child(when(
            || window().width.0 >= WIDE_DOCS_WIDTH,
            move || {
                scroll()
                    .w(rail_width)
                    .flex_shrink_0()
                    .min_h(px(0.))
                    .scrollbar(false)
                    .child(
                        view()
                            .pt(px(32.))
                            .pl(px(40.))
                            .pr_5()
                            .pb_8()
                            .gap_2()
                            .font_family(GEIST)
                            .child(
                                text("On This Page")
                                    .text_color(|| theme().muted_foreground)
                                    .text_size(px(12.8))
                                    .font_weight(FontWeight::MEDIUM),
                            )
                            .child(section_links(sections, None, 26.)),
                    )
            },
        ))
}

fn drawer_page(non_modal: Drawer) -> View {
    non_modal.close();
    let status = signal(None::<SharedString>);

    if let Some(fixture) = use_context::<PreviewFixture>() {
        // Drawer panels normally live alongside the preview or the article.
        // Mount the selected panel with its own trigger on the isolated canvas.
        fn with_panel(
            label: &'static str,
            (trigger, panel): (impl IntoElement, impl IntoElement),
        ) -> View {
            fixture_canvas(label, trigger).child(panel)
        }
        return match fixture.name.as_str() {
            "first" | "deliverytime" => fixture_canvas("Delivery time", drawer::delivery(status)),
            "customsizes" => with_panel("Custom Sizes", drawer::custom_size()),
            "styling" => with_panel("Styling", drawer::floating()),
            "position" => with_panel("Position", drawer::positions()),
            "swipehandle" => with_panel("Swipe Handle", drawer::swipe()),
            "nested" => with_panel("Nested", drawer::nested()),
            "nonmodal" => with_panel(
                "Non Modal",
                (
                    drawer::non_modal_trigger(non_modal),
                    drawer::non_modal_panel(non_modal),
                ),
            ),
            "snappoints" => with_panel("Snap Points", drawer::snap()),
            "responsive" => with_panel("Responsive", drawer::responsive(status)),
            _ => view(),
        };
    }
    let delivery = drawer::delivery(status);
    let (custom_size, custom_size_panel) = drawer::custom_size();
    let (floating, floating_panel) = drawer::floating();
    let (positions, position_panels) = drawer::positions();
    let (swipe, swipe_panel) = drawer::swipe();
    let (nested, nested_panel) = drawer::nested();
    let non_modal = drawer::non_modal_trigger(non_modal);
    let (snap, snap_panel) = drawer::snap();
    let (responsive, responsive_panel) = drawer::responsive(status);

    let article = article_scroll("drawer-docs-scroll", || {
        component_article(
        DocsPage::Drawer, "A swipeable panel that opens from an edge of the screen.",
    )
        .child(example_with_rsx("Delivery time", delivery, drawer_rust::CODE, Some(tsx_examples::drawer::EXAMPLE), Some(drawer_rsx::CODE)))
        .child(
            section("Installation")
                .child(install::methods(DocsPage::Drawer)),
        )
        .child(
            section("Usage")
                .child(muted("Pass the Drawer state to DrawerRoot once. In Rust, compose the parts with .child(...). Pass the drawer_content body as a closure so it builds when the drawer opens."))
                .child(runnable_code_panel(drawer_rust::CODE))
                .child(muted("The TSX example imports Drawer parts from this app’s Native Shell module."))

        )
        .child(section("Composition")
            .child(muted("The trigger can sit anywhere in the layout. DrawerContent supplies the window layer and backdrop, and mounts its children when the drawer opens."))
            .child(code_panel("DrawerRoot\n├── DrawerTrigger\n└── DrawerContent\n    ├── DrawerPortal + DrawerOverlay\n    ├── DrawerHeader\n    │   ├── DrawerTitle\n    │   └── DrawerDescription\n    └── DrawerFooter\n        └── DrawerClose", "", false)))
        .child(section("Custom Sizes")
            .child(muted("Use height for vertical drawers and width for side drawers. Put long content in a scroll view."))
            .child(example!(DocsPage::Drawer, "Custom Sizes", custom_size))
            .child(custom_size_panel))
        .child(section("Styling")
            .child(muted("Edge drawers sit 8 points from the viewport by default. Set inset to override the gap. The header and footer add 16 points of padding at the panel edges. Use p_4() on the body for matching spacing or set its own padding for edge-to-edge content."))
            .child(example!(DocsPage::Drawer, "Styling", floating))
            .child(floating_panel))
        .child(section("Examples"))
        .child(section("Position")
            .child(muted("Open the drawer from any of the four screen edges."))
            .child(example!(DocsPage::Drawer, "Position", positions))
            .child(position_panels))
        .child(section("Swipe Handle")
            .child(muted("Drag the handle toward the edge to dismiss the drawer."))
            .child(example!(DocsPage::Drawer, "Swipe Handle", swipe))
            .child(swipe_panel))
        .child(section("Nested")
            .child(muted("Open up to four drawers. Close the topmost drawer to return to the previous one."))
            .child(example!(DocsPage::Drawer, "Nested", nested))
            .child(nested_panel))
        .child(section("Non Modal")
            .child(muted("Scroll and interact with this page while the drawer stays open."))
            .child(example!(DocsPage::Drawer, "Non Modal", non_modal)))
        .child(section("Snap Points")
            .child(muted("Drag the drawer between a compact peek and its full height."))
            .child(example!(DocsPage::Drawer, "Snap Points", snap))
            .child(snap_panel))
        .child(section("Responsive")
            .child(muted("Edit the profile in a desktop dialog or a mobile drawer."))
            .child(example!(DocsPage::Drawer, "Responsive", responsive))
            .child(responsive_panel))
        .child(section("API Reference")
            .child(muted("Use Drawer::new with an open signal. Drawer::nested links a child to a parent that remains mounted."))
            .child(api_row("DrawerTrigger / DrawerClose", "Use drawer_trigger().child(...) and drawer_close().child(...) in Rust. Use render to attach drawer behavior to your own control."))
            .child(api_row("DrawerContent", "Use drawer_content().child(|| ...) to build the panel when it opens. Set placement, size, and behavior with options."))
            .child(api_row("DrawerHeader / DrawerTitle / DrawerDescription / DrawerFooter", "Compose the heading with drawer_header().child(...) and group actions with drawer_footer().child(...)."))
            .child(api_row("DrawerPortal / DrawerOverlay / DrawerSwipeHandle", "Customize the window layer or backdrop, or style the generated drag handle."))
            .child(api_row("direction", "Edge of the viewport. Defaults to Down."))
            .child(api_row("modality", "Modal traps focus. NonModal leaves the page interactive."))
            .child(api_row("disable_outside_dismissal", "Keeps the drawer open on outside presses."))
            .child(api_row("height / width / inset", "Panel dimensions and distance from the viewport edges, in points."))
            .child(api_row("snap_points / snap_index", "Vertical detents and the active detent signal."))
            .child(api_row("centered", "Displays a centered dialog for the responsive example.")))
        .child(section("Reference")
            .child(view().flex_row().gap_4()
                .child(reference_link("Base UI reference", REFERENCE))
                .child(reference_link("Source", SOURCE))))
    });

    view().flex_1().min_h(px(0.0)).child(article).child(when(
        move || status.get().is_some(),
        move || {
            view()
                .absolute()
                .right_4()
                .bottom_4()
                .flex_row()
                .items_center()
                .gap_3()
                .p_3()
                .rounded(px(10.0))
                .border(px(1.0))
                .border_color(move || theme().border)
                .bg(move || theme().popover)
                .shadow_lg()
                .role(AccessibilityRole::Alert)
                .child(text(move || status.get().unwrap_or_default()).text_sm())
                .child(button("Dismiss", Variant::Ghost, move || status.set(None)))
        },
    ))
}

fn article_header(
    page: DocsPage,
    navigate: impl Fn(DocsPage) + Copy + 'static,
    toggle_theme: impl Fn() + 'static,
    sections: ArticleSections,
    search_open: Signal<bool>,
) -> View {
    docs_header(
        page,
        move || {
            mobile_navigation(page, navigate, move |open| {
                Some(
                    Collapsible::new(
                        CollapsibleTrigger::render(|_| {
                            button_surface("On this page", Variant::Ghost)
                                .items_start()
                                .h(px(44.0))
                        }),
                        CollapsibleContent::new(section_links(sections, Some(open), 44.0)),
                    )
                    .surface(),
                )
            })
        },
        move || {
            (window().width.0 < WIDE_DOCS_WIDTH).then(|| {
                docs_menu(
                    "On this page",
                    || false,
                    move |open| section_links(sections, Some(open), 40.0),
                )
            })
        },
        move || {
            if page == DocsPage::Drawer {
                if let Some(index) = sections
                    .names
                    .get_untracked()
                    .iter()
                    .position(|&n| n == "Examples")
                {
                    sections.go(index);
                }
            } else {
                navigate(DocsPage::Drawer);
            }
        },
        navigate,
        toggle_theme,
        search_open,
    )
}

fn section(name: &'static str) -> View {
    section_anchor(name)
        .gap_3()
        .pt_5()
        .border_t(px(1.0))
        .border_color(move || theme().border)
        .child(section_title(name))
}

fn section_links(sections: ArticleSections, menu: Option<Signal<bool>>, height: f32) -> View {
    view()
        .role(AccessibilityRole::Navigation)
        .label("On this page")
        .test_id("article-toc")
        .font_family(GEIST)
        .child(dynamic(move || {
            let mut links = view();
            for (index, name) in sections.names.get().into_iter().enumerate() {
                let active = move || sections.selected.get() == Some(index);
                links = links.child(
                    view()
                        .role(AccessibilityRole::Link)
                        .label(name)
                        .cursor_pointer()
                        .min_h(px(height))
                        .justify_center()
                        .when(menu.is_some(), |v| v.px_3())
                        .accessibility_state(move || AccessibilityState {
                            selected: active(),
                            ..Default::default()
                        })
                        .on_press(move || {
                            if let Some(open) = menu {
                                open.set(false);
                            }
                            sections.go(index);
                        })
                        .child(
                            text(name)
                                .text_size(px(if menu.is_some() { 14. } else { 12.8 }))
                                .text_color(move || {
                                    if active() {
                                        theme().foreground
                                    } else {
                                        theme().muted_foreground
                                    }
                                })
                                .hover(|style| style.text_color(|| theme().foreground)),
                        ),
                );
            }
            links
        }))
}

fn installation_link(
    page: impl Fn() -> Option<DocsPage> + Copy + 'static,
    layout: SidebarLayout,
    open: impl Fn() + 'static,
) -> View {
    let selected = move || page() == Some(DocsPage::Installation);
    sidebar_item("Installation", layout, open)
        .style_when(selected, |style| style.bg(|| theme().secondary))
        .accessibility_state(move || AccessibilityState {
            selected: selected(),
            ..Default::default()
        })
}

fn sidebar(
    page: Signal<Option<DocsPage>>,
    navigate: impl Fn(DocsPage) + Copy + 'static,
    offset: Stored<Point<Points>>,
) -> impl IntoElement {
    let ready = signal(false);
    view()
        .w(rail_width)
        .flex_shrink_0()
        .min_h(px(0.0))
        .border_r(px(1.0))
        .border_color(|| theme().border)
        .child(
            view()
                .role(AccessibilityRole::Navigation)
                .label("Getting Started")
                .child(sidebar_title("Getting Started", SidebarLayout::Desktop))
                .child(installation_link(
                    move || page.get(),
                    SidebarLayout::Desktop,
                    move || {
                        navigate(DocsPage::Installation);
                    },
                ))
                .pl(px(26.))
                .pr_3()
                .pt(px(64.))
                .pb_2(),
        )
        .child(
            scroll()
                .flex_1()
                .min_h(px(0.0))
                .scrollbar(false)
                .test_id("docs-sidebar")
                .content_offset(offset.get())
                .on_layout(move |_: &Bounds<Points>| ready.set(true))
                .on_scroll(move |event: &ScrollEvent| {
                    offset.replace(event.offset);
                })
                .child(
                    component_links(
                        move || page.get(),
                        navigate,
                        SidebarLayout::Desktop,
                        Some(ready),
                    )
                    .pl(px(26.))
                    .pr_3()
                    .pt_6()
                    .pb_5(),
                ),
        )
}

fn example_resolved(
    variant: Option<crate::native_variants::VariantSource>,
    source: Option<crate::native_examples::ExampleSource>,
    label: &'static str,
    contents: impl IntoElement,
    rust: &'static str,
    _upstream: &'static str,
) -> View {
    if let Some(source) = variant {
        return example_with_rsx(
            label,
            contents,
            source.rust,
            Some(source.tsx),
            Some(source.rsx),
        );
    }
    example_with_rsx(
        label,
        contents,
        source.as_ref().map_or(DemoSource::text(rust), |source| {
            DemoSource::compiled(rust, source.render_rust)
        }),
        source.as_ref().map(|source| source.tsx),
        source.map(|source| source.rsx),
    )
}

fn example_with_rsx(
    label: &'static str,
    contents: impl IntoElement,
    rust: DemoSource,
    tsx: Option<TsxExample>,
    rsx: Option<DemoSource>,
) -> View {
    if let Some(fixture) = use_context::<PreviewFixture>() {
        if fixture.content.with(|slot| slot.is_none())
            && (fixture.name == "first"
                || label
                    .chars()
                    .filter(char::is_ascii_alphanumeric)
                    .map(|ch| ch.to_ascii_lowercase())
                    .eq(fixture.name.chars()))
        {
            fixture
                .content
                .replace(Some(fixture_canvas(label, contents)));
        }
        return view();
    }
    let preview = stored(Some(contents.into_element()));
    let mut list = TabsList::new(format!("{label} views"))
        .trigger(TabsTrigger::new("preview", "Preview"))
        .trigger(TabsTrigger::new("rust", "Rust"));
    if rsx.is_some() {
        list = list.trigger(TabsTrigger::new("rsx", "RSX"));
    }
    if tsx.is_some() {
        list = list.trigger(TabsTrigger::new("tsx", "TSX"));
    }
    let mut tabs = Tabs::new(list)
        .default_value("preview")
        .content(
            TabsContent::new("preview", move || {
                view()
                    .min_h(px(248.0))
                    .p_4()
                    .items_center()
                    .justify_center()
                    .child(preview.replace(None))
            })
            .keep_mounted(),
        )
        .content(TabsContent::new("rust", move || runnable_code_panel(rust)));
    if let Some(tsx) = tsx {
        tabs = tabs.content(TabsContent::new("tsx", move || tsx_code_panel(tsx)));
    }
    if let Some(rsx) = rsx {
        tabs = tabs.content(TabsContent::new("rsx", move || runnable_code_panel(rsx)));
    }
    view()
        .role(AccessibilityRole::Region)
        .label(label)
        .border(px(1.0))
        .border_color(move || theme().border)
        .rounded(px(12.0))
        .overflow_hidden()
        .child(tabs.surface().p_2())
}

fn load_failure(title: &'static str, retry: impl Fn() + 'static) -> View {
    use components::empty::{Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle};
    view()
        .w_full()
        .justify_center()
        .items_center()
        .test_id("load-error")
        .child(
            Empty::new()
                .child(EmptyHeader::new().child(EmptyTitle::new(title)).child(
                    EmptyDescription::new("Check your connection and try again."),
                ))
                .child(
                    EmptyContent::new()
                        .child(Button::new("Try again").on_press(retry))
                        .child(
                            Button::new("Reload page")
                                .variant(ButtonVariant::Outline)
                                .on_press(|| {
                                    nsh_core::element::host_post(
                                        "reloadPage",
                                        nsh_core::JsonValue::Null,
                                    )
                                }),
                        ),
                ),
        )
}

fn tsx_code_panel(example: TsxExample) -> View {
    let panel = view()
        .gap_2()
        .child(view().px_3().py_2().child(muted(example.byline)))
        .child(code_panel(example.source, "tsx", true));
    if !cfg!(target_arch = "wasm32") {
        return panel;
    }
    let running = signal(false);
    panel
        .child(
            view().items_start().child(
                Button::new(move || {
                    if running.get() {
                        "Hide example"
                    } else {
                        "Run example"
                    }
                })
                .variant(ButtonVariant::Outline)
                .on_press(move || running.update(|v| *v = !*v)),
            ),
        )
        .child(when(
            move || running.get(),
            move || {
                // Release the inline player before its slot is removed. The
                // host keeps at most one idle player for the next example.
                cleanup(move || {
                    nsh_core::element::host_post("releaseExample", example.id.into());
                });
                view()
                    .test_id(&format!("tsx-example-{}", example.id))
                    .w_full()
                    .h(px(360.))
                    .on_layout(move |_: &Bounds<Points>| {
                        nsh_core::element::host_post("runExample", example.id.into());
                    })
            },
        ))
}

fn runnable_code_panel(source: DemoSource) -> View {
    let mut panel = view().gap_2().child(code_panel(source.text, "rust", true));
    if let Some(render) = source.render {
        let running = signal(false);
        panel = panel
            .child(
                view().items_start().child(
                    Button::new(move || {
                        if running.get() {
                            "Hide example"
                        } else {
                            "Run example"
                        }
                    })
                    .variant(ButtonVariant::Outline)
                    .on_press(move || running.update(|running| *running = !*running)),
                ),
            )
            .child(when(running, move || {
                view().p_4().items_center().child(render())
            }));
    }
    panel
}

fn code_block(value: &'static str) -> View {
    code_panel(value, "rust", false)
}

fn code_panel(value: impl Into<SharedString>, language: &'static str, scrollable: bool) -> View {
    let value = value.into();
    let mut content = CodeBlockContent::lazy(value.clone())
        .language(language)
        .wrap(!scrollable)
        .focusable(scrollable);
    if let Some(ArticleViewport(viewport)) = use_context::<ArticleViewport>() {
        content = content.highlight_in(viewport);
    }
    if scrollable {
        content = content.max_height(340.0);
    }
    CodeBlock::new(content)
        .header(CodeBlockHeader::actions_only(
            CodeBlockActions::new().child(CodeBlockCopyButton::new(value)),
        ))
        .surface()
}

fn api_row(name: &'static str, description: &'static str) -> View {
    view()
        .gap_1()
        .p_3()
        .rounded(px(8.0))
        .bg(move || theme().muted)
        .child(text(name).text_sm().font_family("monospace"))
        .child(muted(description))
}

#[cfg(test)]
mod language_coverage {
    use super::*;
    use nsh_core::element::Root;
    use nsh_engine::EngineConfig;
    use nsh_testing::Headless;

    #[test]
    fn all_component_examples_offer_rust_rsx_and_native_tsx() {
        for route in std::iter::once(DRAWER_PATH).chain(COMPONENTS.iter().map(|route| route.2)) {
            let mut config = EngineConfig::new(Root::of::<crate::App>());
            config.viewport = Size::new(px(390.0), px(844.0));
            let mut app =
                Headless::start_at_page(config, &format!("https://foundation.test{route}"))
                    .unwrap();
            app.first_render().unwrap();
            assert_eq!(app.screen().count("role:tab[CLI]"), Ok(1), "{route}");
            assert_eq!(app.screen().count("role:tab[Manual]"), Ok(1), "{route}");
            let tree = app.screen().accessibility(None).unwrap().unwrap();
            let mut nodes = vec![&tree];
            let mut cards = Vec::new();
            let mut references = 0;
            while let Some(node) = nodes.pop() {
                if node.role == Some(AccessibilityRole::Link) && node.name == "Base UI reference" {
                    references += 1;
                }
                if node.role == Some(AccessibilityRole::Tablist) && node.name.ends_with(" views") {
                    let tabs: Vec<_> = node.children.iter().map(|tab| tab.name.as_str()).collect();
                    assert_eq!(
                        tabs,
                        ["Preview", "Rust", "RSX", "TSX"],
                        "{route} {}",
                        node.name
                    );
                    assert_eq!(references, 0, "{route} has a reference before a demo");
                    cards.push(node);
                }
                nodes.extend(node.children.iter().rev());
            }
            assert_eq!(references, 1, "{route}");
            let tabs = cards
                .first()
                .unwrap_or_else(|| panic!("{route} has no example tabs"));
            assert_eq!(app.screen().count("role:tab[shadcn/ui]"), Ok(0), "{route}");
            let label = tabs.name.strip_suffix(" views").unwrap();
            let region = format!("role:region[{label}]");
            app.press(&format!("{region} >> TSX")).unwrap();
            app.press(&format!("{region} >> Copy")).unwrap();
            let code = app.screen().clipboard().unwrap();
            assert!(
                code.contains("export function")
                    && !code.contains("GalleryVariant")
                    && !code.contains("Example />"),
                "{route} hides the TSX composition: {code}"
            );
            app.press(&format!("{region} >> RSX")).unwrap();
            app.press(&format!("{region} >> Copy")).unwrap();
            let code = app.screen().clipboard().unwrap();
            assert!(code.contains("rsx!"), "{route} has no RSX source");
            assert!(
                !code.contains("docs::") && !code.contains("Example />"),
                "{route} hides the component implementation: {code}"
            );
        }
    }
}
