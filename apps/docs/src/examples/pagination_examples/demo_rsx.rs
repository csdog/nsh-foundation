use components::{pagination::*, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let page = signal(2);
    let number = move |n: u32| {
        PaginationItem::new(
            PaginationLink::action(n.to_string(), move || page.set(n))
                .label(format!("Page {n}"))
                .current(move || page.get() == n),
        )
    };
    let previous = PaginationLink::action("Previous", move || page.update(|n| *n -= 1))
        .disabled(move || page.get() == 1);
    let next = PaginationLink::action("Next", move || page.update(|n| *n += 1))
        .disabled(move || page.get() == 3);
    rsx! {
        <Div>
            {
                Pagination::new(
                    PaginationContent::new()
                        .item(PaginationItem::new(PaginationPrevious::new(previous)))
                        .item(number(1)).item(number(2)).item(number(3))
                        .item(PaginationItem::new(PaginationNext::new(next))),
                ).label("Page navigation")
            }
        </Div>
    }
}
