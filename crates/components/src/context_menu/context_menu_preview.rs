use std::rc::Rc;

use nsh_base::theme;
use nsh_core::{element::StyleRefinement, prelude::*};

pub(super) fn preview_width() -> Points {
    px((window().width.0 - 48.0).clamp(1.0, 300.0))
}

pub static MODE: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
fn mode()->usize{MODE.load(std::sync::atomic::Ordering::Relaxed)}
fn card_style(style: StyleRefinement) -> StyleRefinement {
    let style=style
        .rounded(px(16.0))
        .overflow_hidden()
        .border(px(1.0))
        .border_color(|| theme().border)
        .bg(|| theme().popover)
        .text_color(|| theme().popover_foreground)
        ;
    match mode(){2=>style.shadow_xs(),5=>style,_=>style.shadow_lg()}
}

fn surface_style(style: StyleRefinement) -> StyleRefinement {
    style
        .w(preview_width)
        .max_h(|| px(window().height.0 * 0.4))
        .flex_shrink(0.)
}

fn actions_style(style: StyleRefinement) -> StyleRefinement {
    style.min_h(px(0.)).flex_shrink(1.)
}

fn preview_group_style(style: StyleRefinement) -> StyleRefinement {
    style.absolute().w(preview_width).max_h(room).gap_2()
}

fn backdrop_style(style: StyleRefinement) -> StyleRefinement {
    style
        .absolute()
        .inset_0()
        .bg(super::preview_scrim(if is_desktop() { 0.18 } else { 0.38 }))
}

type PreviewPress = Box<dyn Fn()>;

const OPEN_MS: u64 = 280;
const CLOSE_MS: u64 = 220;

/// Content and actions for the preview slot. The card animates in place.
#[derive(Default)]
pub struct ContextMenuPreviewProps {
    pub children: Vec<Box<dyn Fn() -> AnyElement>>,
    pub accessibility_label: Option<SharedString>,
    pub test_id: Option<&'static str>,
    pub on_press: Option<Box<dyn Fn()>>,
}

/// A lifted view presented alongside the actions. This slot is not a menu item.
#[derive(Default)]
pub struct ContextMenuPreview {
    props: ContextMenuPreviewProps,
}

impl ContextMenuPreview {
    pub fn new() -> Self {
        Self::from_props(ContextMenuPreviewProps::default())
    }

    pub fn from_props(props: ContextMenuPreviewProps) -> Self {
        Self { props }
    }

    /// Build non-interactive preview content. The same card handles both directions.
    pub fn child<E: IntoElement>(mut self, child: impl Fn() -> E + 'static) -> Self {
        self.props
            .children
            .push(Box::new(move || child().into_element()));
        self
    }

    pub fn test_id(mut self, id: &'static str) -> Self {
        self.props.test_id = Some(id);
        self
    }

    /// An accessible name for the drawn preview action.
    pub fn accessibility_label(mut self, label: impl Into<SharedString>) -> Self {
        self.props.accessibility_label = Some(label.into());
        self
    }

    /// Commit the preview, e.g. open the document it represents.
    pub fn on_press(mut self, press: impl Fn() + 'static) -> Self {
        self.props.on_press = Some(Box::new(press));
        self
    }

    pub(super) fn into_parts(mut self) -> (Rc<Self>, Option<PreviewPress>) {
        let press = self.props.on_press.take();
        (Rc::new(self), press)
    }

    fn card(&self) -> View {
        view()
            .style_with(card_style)
            .children(self.props.children.iter().map(|build| build()))
    }

    pub(super) fn surface(&self) -> View {
        let mut surface = self.card().style_with(surface_style);
        if let Some(label) = &self.props.accessibility_label {
            surface = surface.label(label.clone());
        }
        if let Some(id) = self.props.test_id {
            surface = surface.test_id(id);
        }
        surface
    }
}

async fn measure(reference: ElementRef) -> Option<Bounds<Points>> {
    let m = reference.measure().await?;
    let size = m.frame.size;
    (size.width.0 > 0.0 && size.height.0 > 0.0).then_some(Bounds {
        origin: m.page,
        size,
    })
}

// Project the same slots during both directions. The gate releases the entire
// overlay only after the close completes, including when a close is reversed.
#[derive(Debug, Clone, PartialEq, Props)]
struct PreviewGateProps {
    mounted: Prop<bool>,
    children: Prop<Children>,
}

#[component]
fn PreviewGate(props: PreviewGateProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    when(move || props.mounted.get(), move || props.children)
}

fn room() -> Points {
    px((window().height.0 - safe_area().top.0 - safe_area().bottom.0 - 48.).max(1.))
}

fn position(at: Point<Points>, height: Points, side: Placement) -> Point<Points> {
    let w = preview_width().0;
    let h = height.0;
    let left = 24.;
    let right = (window().width.0 - w - 24.).max(left);
    let top = safe_area().top.0 + 24.;
    let bottom = (top + room().0 - h).max(top);
    if !is_desktop() {
        return point(px((window().width.0 - w) / 2.), px(bottom));
    }
    let (x, y) = (at.x.0, at.y.0);
    let fit = |a: f32, b: f32, lo: f32, hi: f32| {
        if (a - a.clamp(lo, hi)).abs() <= (b - b.clamp(lo, hi)).abs() {
            a
        } else {
            b
        }
    };
    let (x, y) = match side {
        Placement::Top => (x, fit(y - h - 4., y + 4., top, bottom)),
        Placement::Bottom => (x, fit(y + 4., y - h - 4., top, bottom)),
        Placement::Left => (fit(x - w - 4., x + 4., left, right), y),
        Placement::Right => (fit(x + 4., x - w - 4., left, right), y),
    };
    point(px(x.clamp(left, right)), px(y.clamp(top, bottom)))
}

pub(super) fn present(
    trigger: View,
    preview: ContextMenuPreview,
    placement: Option<Placement>,
    entries: Vec<super::Entry>,
) -> AnyElement {
    let mode=mode();let open = signal(false);
    let mounted = signal(false);
    let at = signal(Point::<Points>::default());
    let source = element_ref();
    let target = element_ref();
    let height = signal(px(0.));
    let side = placement.unwrap_or_default();
    let origin = move || position(at.get(), height.get(), side);

    let focus = signal(0usize);
    let mut refs = Vec::new();
    let rows: Vec<_> = entries
        .into_iter()
        .map(|entry| match entry {
            super::Entry::Action(item) => item.preview_row(open, focus, &mut refs),
            super::Entry::Custom(row) => *row,
        })
        .collect();
    let first = refs.first().copied();
    let refs = Rc::new(refs);
    effect(move || {
        if !open.get() || refs.is_empty() {
            return;
        }
        for key in ["up", "down", "home", "end"] {
            let refs = refs.clone();
            on_key(key, move |_| {
                let len = refs.len();
                let i = match key {
                    "home" => 0,
                    "end" => len - 1,
                    "up" => (focus.get_untracked() + len - 1) % len,
                    _ => (focus.get_untracked() + 1) % len,
                };
                focus.set(i);
                refs[i].focus();
            });
        }
    });

    let (preview, press) = preview.into_parts();
    let mut surface = preview.surface();
    if let Some(press) = press {
        surface = surface
            .role(AccessibilityRole::Button)
            .focusable(true)
            .on_press(move || {
                if open.get_untracked() {
                    open.set(false);
                    press();
                }
            });
    }
    let axes = [
        animated_value(0.),
        animated_value(0.),
        animated_value(1.),
        animated_value(1.),
    ];
    let opacity = animated_value(0.);
    let dim = animated_value(0.);
    let menu = animated_value(0.);
    let task = stored(None::<Spawned<()>>);
    effect(move || {
        let opening = open.get();
        if let Some(previous) = task.replace(None) {
            previous.cancel();
        }
        let fresh = !mounted.get_untracked();
        if fresh && !opening {
            return;
        }
        let reduced = reduce_motion();
        if opening {
            mounted.set(true);
            focus.set(0);
        } else {
            source.focus();
        }
        let animation_start=std::time::Instant::now();let duration = if opening { OPEN_MS } else { CLOSE_MS };
        #[cfg(any(target_os="android",target_os="windows",target_os="ios"))]
        {
            let start=std::time::Instant::now();
            let epoch=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_millis();
            drop(spawn(async move {
                use std::io::Write;
                let mut times=Vec::new();
                while start.elapsed().as_millis()<500 {
                    next_frame().await;
                    times.push(start.elapsed().as_micros());
                }
                let dir=if cfg!(target_os="android") {std::path::PathBuf::from(format!("/data/data/{}/files",std::fs::read_to_string("/proc/self/cmdline").unwrap_or_default().split(char::from(0)).next().unwrap()))} else {std::env::temp_dir()};
                for file in [dir.join("preview-app.csv"),std::path::PathBuf::from("/data/local/tmp/preview-app.csv"),std::path::PathBuf::from("/data/data/com.example.nshfoundation/files/preview-app.csv")] {
                    if let Ok(mut f)=std::fs::OpenOptions::new().append(true).create(true).open(file){
                        let _=writeln!(f,"{epoch},{opening},{reduced},{times:?}");break;
                    }
                }
                #[cfg(target_os="android")]
                unsafe {
                    #[link(name="log")]
                    unsafe extern "C" {fn __android_log_write(level:i32,tag:*const std::ffi::c_char,msg:*const std::ffi::c_char)->i32;}
                    let msg=std::ffi::CString::new(format!("{epoch},{opening},{reduced},{times:?}")).unwrap();
                    __android_log_write(4,c"PreviewFrames".as_ptr(),msg.as_ptr());
                }
                eprintln!("PreviewFrames {epoch},{opening},{reduced},{times:?}");
            }));
        }
        let end = if opening { 1. } else { 0. };
        if reduced {
            dim.set(end);
            menu.set(end);
            opacity.set(end);
            for (axis, v) in axes.into_iter().zip([0., 0., 1., 1.]) {
                axis.set(v);
            }
            if !opening {
                mounted.set(false);
                return;
            }
        } else {
            drop(dim.timing(end, 160., Easing::EaseInOut));
            if !opening {
                drop(menu.timing(0., 130., Easing::EaseInOut));
            }
        }
        task.replace(Some(spawn(async move {
            if opening && (mode!=1 && mode!=2 || reduced) {
                next_frame().await;
                if let Some(first) = first {
                    first.focus();
                }
                if reduced {
                    return;
                }
            }
            let pending=if mode==1||mode==2{Some(source.measure())}else{None};
            let mut frame = None;
            for _ in 0..4 {
                if let Some(rect) = measure(target).await {
                    frame = Some(rect);
                    break;
                }
                next_frame().await;
            }
            if opening && (mode==1 || mode==2) {
                if let Some(first)=first{first.focus();}
            }
            let normal = [0., 0., 1., 1.];
            let from=if let Some(answer)=pending{answer.await.map(|m|Bounds{origin:m.page,size:m.frame.size})}else{measure(source).await};
            let elapsed=animation_start.elapsed().as_micros();
            #[cfg(target_os="android")]
            unsafe{
                #[link(name="log")]
                unsafe extern "C" {fn __android_log_write(level:i32,tag:*const std::ffi::c_char,msg:*const std::ffi::c_char)->i32;}
                let msg=std::ffi::CString::new(format!("{mode},{opening},{elapsed}")).unwrap();
                __android_log_write(4,c"PreviewMeasure".as_ptr(),msg.as_ptr());
            }
            let collapsed = if let (Some(card), Some(from)) = (frame, from) {
                let pos = origin();
                let (w, h) = (card.size.width.0, card.size.height.0);
                let (tw, th) = (from.size.width.0, from.size.height.0);
                [
                    from.origin.x.0 - pos.x.0 + (tw - w) * 0.5,
                    from.origin.y.0 - pos.y.0 + (th - h) * 0.5,
                    tw / w,
                    th / h,
                ]
            } else {
                normal
            };
            for (index, axis) in axes.into_iter().enumerate() {
                if fresh {
                    axis.set(collapsed[index]);
                }
                let to = if opening {
                    normal[index]
                } else {
                    collapsed[index]
                };
                drop(axis.timing(to, duration as f32, Easing::EaseInOut));
            }
            if opening {
                drop(menu.timing(1., 180., Easing::EaseInOut));
            }
            opacity
                .timing(end, duration as f32, Easing::EaseInOut)
                .await;
            if !opening {
                mounted.set(false);
            }
        })));
    });

    let card = surface
        .element_ref(&target)
        .bind_translate_x(&axes[0])
        .bind_translate_y(&axes[1])
        .bind_transform(nsh_core::TransformKind::ScaleX, &axes[2])
        .bind_transform(nsh_core::TransformKind::ScaleY, &axes[3])
        .bind_opacity(&opacity);
    let actions = view()
        .test_id("context-menu-actions")
        .role(AccessibilityRole::Menu)
        .app_class(match mode {2=>"min-w-36 p-1 rounded-2xl bg-popover text-popover-foreground border border-border shadow-xs transition-opacity duration-100",5=>"min-w-36 p-1 rounded-2xl bg-popover text-popover-foreground border border-border transition-opacity duration-100",_=>super::POPUP})
        .style_with(actions_style)
        .bind_opacity(&menu)
        .bind_scale(&menu.interpolate(&[0., 1.], &[0.95, 1.]))
        .child(
            scroll()
                .test_id("context-menu-scroll")
                .style_with(actions_style)
                .bounces(false)
                .scrollbar(false)
                .children(rows),
        );
    let card=if mode==3 || mode==4{
        view().test_id("note-preview").element_ref(&target).w(px(300.)).h(px(140.)).bg(||theme().foreground).bind_opacity(&opacity).on_press(move ||open.set(false))
    }else{card};
    let actions=if mode==3||mode==4{view()}else{actions};
    let group = view()
        .style_with(preview_group_style)
        .left(move || origin().x)
        .top(move || origin().y)
        .on_layout(move |rect: &Bounds<Points>| height.set(rect.size.height))
        .child(card)
        .child(actions);
    let backdrop = view()
        .test_id("context-menu-preview-backdrop")
        .style_with(backdrop_style)
        .bind_opacity(&dim)
        .focusable(false)
        .on_press(move || open.set(false));
    let backdrop=if mode==3||mode==6 {view()}else{backdrop};
    let layer = overlay()
        .test_id("context-menu-preview-layer")
        .inset_0()
        .pointer_events(move || {
            if open.get() {
                PointerEvents::Auto
            } else {
                PointerEvents::None
            }
        })
        .on_cancel(move || open.set(false))
        .child(backdrop)
        .child(group);
    view()
        .child(super::menu_trigger(trigger, source, open, at, true))
        .child(preview_gate().mounted(move || mounted.get()).child(layer))
        .into_element()
}
