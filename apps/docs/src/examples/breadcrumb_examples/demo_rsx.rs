use components::{breadcrumb::*, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {
                Breadcrumb::new(
                    BreadcrumbList::new()
                        .child(BreadcrumbItem::new(BreadcrumbLink::new(
                            "Home",
                            "https://ui.shadcn.com/",
                        )))
                        .separator(BreadcrumbSeparator::new())
                        .child(BreadcrumbItem::new(BreadcrumbLink::new(
                            "Components",
                            "https://ui.shadcn.com/docs/components",
                        )))
                        .separator(BreadcrumbSeparator::new())
                        .child(BreadcrumbItem::new(BreadcrumbPage::new("Breadcrumb"))),
                )
            }
        </Div>
    }
}
