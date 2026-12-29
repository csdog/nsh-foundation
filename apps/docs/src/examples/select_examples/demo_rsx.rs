use components::{rsx, select::*};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let fruits = SelectGroup::new("Fruits")
        .item(SelectItem::new("apple", "Apple"))
        .item(SelectItem::new("banana", "Banana"))
        .item(SelectItem::new("blueberry", "Blueberry"))
        .item(SelectItem::new("grapes", "Grapes"))
        .item(SelectItem::new("pineapple", "Pineapple"));
    rsx! {
        <Div class="w-48">
            {
                Select::new(
                    "Fruit",
                    SelectTrigger::new(SelectValue::new("Select a fruit")),
                    SelectContent::new().group(fruits),
                )
            }
        </Div>
    }
}
