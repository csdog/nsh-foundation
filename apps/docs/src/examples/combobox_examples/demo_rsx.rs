use components::{
    combobox::{Combobox, ComboboxItem},
    rsx,
};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let items = ["Next.js", "SvelteKit", "Nuxt.js", "Remix", "Astro"]
        .map(|name| ComboboxItem::new(name, name));
    rsx! {
        <Div>
            {Combobox::new("Framework", items).placeholder("Select a framework")}
        </Div>
    }
}
