use super::DocsPage;
use nsh_core::{
    element::desktop::{MenuItem, current_window, on_reopen, quit, set_tray, tray},
    platform::Os,
    prelude::*,
};

pub(super) fn install(navigate: impl Fn(DocsPage) + Copy + 'static) {
    if !matches!(os(), Os::Linux | Os::Windows) {
        return;
    }
    // Capture this while rendering. A tray callback has no enclosing window.
    let window = current_window();
    let show = move || {
        window.show();
        window.focus();
    };
    on_reopen(show.clone());
    let link = |label: &str, page| {
        let show = show.clone();
        MenuItem::new(label).on_select(move || {
            show();
            navigate(page);
        })
    };
    set_tray(
        tray()
            .icon(asset!("tray.png"))
            .tooltip("NSH Foundation")
            .menu([
                MenuItem::new("Show NSH Foundation").on_select(show.clone()),
                link("Components", DocsPage::Drawer),
                link("Create", DocsPage::Create),
                MenuItem::separator(),
                MenuItem::new("Quit").on_select(quit),
            ])
            .on_click(move |_| show()),
    );
    cleanup(|| set_tray(None));
}
