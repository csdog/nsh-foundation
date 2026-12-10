//! A paginated table for typed Rust records and composable Native Shell cells.

use std::{cmp::Ordering, collections::BTreeSet, rc::Rc};

use nsh_base::{
    input, menu, menu_item, table, table_body, table_cell, table_head, table_header, table_row,
    theme,
};
use nsh_core::{element::LayoutDirection, prelude::*};

use crate::{
    button::{Button, ButtonSize, ButtonVariant},
    checkbox::{Checkbox, CheckboxState},
};

#[path = "data_table_reorder.rs"]
mod reorder;

enum Cell<T> {
    Content(Box<dyn Fn(&T) -> AnyElement>),
    Reorder,
}
type Compare<T> = fn(&T, &T) -> Ordering;

pub struct DataTableColumn<T> {
    label: &'static str,
    width: f32,
    growth: ColumnGrowth,
    end_aligned: bool,
    hideable: bool,
    cell: Cell<T>,
    compare: Option<Compare<T>>,
}

#[derive(Clone, Copy)]
enum ColumnGrowth {
    Fixed,
    Equal,
    Proportional,
}

impl ColumnGrowth {
    fn layout<E: Element>(self, cell: E, width: f32) -> E {
        let cell = cell.min_w(px(width));
        match self {
            Self::Fixed => cell.w(px(width)).flex_shrink_0(),
            Self::Equal => cell.flex_1(),
            Self::Proportional => cell.w(px(width)).flex_shrink_0().flex_grow(width),
        }
    }
}

impl<T> DataTableColumn<T> {
    pub fn new<E: IntoElement>(
        label: &'static str,
        width: f32,
        cell: impl Fn(&T) -> E + 'static,
    ) -> Self {
        Self {
            label,
            width,
            growth: ColumnGrowth::Fixed,
            end_aligned: false,
            hideable: true,
            cell: Cell::Content(Box::new(move |row| cell(row).into_element())),
            compare: None,
        }
    }

    /// Adds a drag handle for moving a row within the current page.
    /// Use uniform row heights and place at most one handle column in a table.
    pub fn reorder_handle() -> Self {
        Self {
            label: "",
            width: 44.0,
            growth: ColumnGrowth::Fixed,
            end_aligned: false,
            hideable: false,
            cell: Cell::Reorder,
            compare: None,
        }
    }

    /// Takes an equal share of any space beyond the columns' minimum widths.
    pub fn flexible(mut self) -> Self {
        self.growth = ColumnGrowth::Equal;
        self
    }

    /// Grows in proportion to its minimum width when the table has spare space.
    pub fn grow_proportionally(mut self) -> Self {
        self.growth = ColumnGrowth::Proportional;
        self
    }

    pub fn align_end(mut self) -> Self {
        self.end_aligned = true;
        self
    }

    pub fn always_visible(mut self) -> Self {
        self.hideable = false;
        self
    }

    pub fn sortable(mut self, compare: Compare<T>) -> Self {
        self.compare = Some(compare);
        self
    }

    fn layout<E: Element>(&self, cell: E) -> E {
        self.growth
            .layout(cell, self.width)
            .when(self.end_aligned, |cell| cell.items_end())
            .when(!self.end_aligned, |cell| cell.items_start())
    }
}

#[derive(Clone, Copy)]
pub struct DataTableLabels {
    pub columns: &'static str,
    pub select_all: &'static str,
    pub select_row: &'static str,
    pub empty: &'static str,
    pub selection_count: fn(usize, usize) -> String,
    pub previous: &'static str,
    pub next: &'static str,
}

impl Default for DataTableLabels {
    fn default() -> Self {
        Self {
            columns: "Columns",
            select_all: "Select all",
            select_row: "Select row",
            empty: "No results.",
            selection_count: |selected, total| format!("{selected} of {total} row(s) selected."),
            previous: "Previous",
            next: "Next",
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
struct Sort {
    column: usize,
    descending: bool,
}

/// The supplied records stay in their original order and keep their identities
/// across sorting, filtering, paging and column changes.
pub struct DataTable<T> {
    name: &'static str,
    rows: Vec<T>,
    columns: Vec<DataTableColumn<T>>,
    filter: Option<(&'static str, fn(&T) -> &str)>,
    page_size: usize,
    row_height: f32,
    overlay_row_dividers: bool,
    selection_column: Option<(usize, f32)>,
    selection_inset: Option<f32>,
    selection_checkbox: fn(Checkbox) -> Checkbox,
    header_background: Option<AdaptiveColor>,
    direction: LayoutDirection,
    labels: DataTableLabels,
    columns_trigger: Option<AnyElement>,
    pagination: Option<Box<dyn FnOnce(DataTablePagination) -> View>>,
}

#[derive(Clone, Copy)]
pub struct DataTablePagination {
    page: Signal<usize>,
    page_size: Signal<usize>,
    row_count: Memo<usize>,
    selected_count: Memo<usize>,
}

impl DataTablePagination {
    pub fn page(self) -> usize {
        self.page.get()
    }

    pub fn page_size(self) -> usize {
        self.page_size.get()
    }

    pub fn row_count(self) -> usize {
        self.row_count.get()
    }

    pub fn selected_count(self) -> usize {
        self.selected_count.get()
    }

    pub fn page_count(self) -> usize {
        self.row_count().div_ceil(self.page_size()).max(1)
    }

    pub fn set_page(self, page: usize) {
        self.page.set(page.min(self.page_count() - 1));
    }

    /// Preserve the first visible row when changing the page size.
    pub fn set_page_size(self, rows: usize) {
        let first = self.page() * self.page_size();
        let rows = rows.max(1);
        self.page_size.set(rows);
        self.set_page(first / rows);
    }
}

/// The rendered parts of one DataTable. Custom layouts can place the controls
/// alongside their own toolbar while retaining the same table state.
pub struct DataTableParts {
    pub filter: Option<AnyElement>,
    pub columns: AnyElement,
    pub table: View,
    pub pagination: View,
}

fn row_divider() -> View {
    view()
        .absolute()
        .left(px(0.0))
        .right(px(0.0))
        .bottom(px(-1.0))
        .h(px(1.0))
        .bg(move || theme().border)
        .pointer_events(PointerEvents::None)
        .accessibility_elements_hidden(true)
}

impl<T> DataTable<T> {
    pub fn new(name: &'static str, rows: Vec<T>, columns: Vec<DataTableColumn<T>>) -> Self {
        Self {
            name,
            rows,
            columns,
            filter: None,
            page_size: 10,
            row_height: 44.0,
            overlay_row_dividers: false,
            selection_column: None,
            selection_inset: None,
            selection_checkbox: |checkbox| checkbox,
            header_background: None,
            direction: LayoutDirection::Ltr,
            labels: DataTableLabels::default(),
            columns_trigger: None,
            pagination: None,
        }
    }

    pub fn filter(mut self, label: &'static str, text: fn(&T) -> &str) -> Self {
        self.filter = Some((label, text));
        self
    }

    pub fn page_size(mut self, rows: usize) -> Self {
        self.page_size = rows.max(1);
        self
    }

    pub fn row_height(mut self, height: f32) -> Self {
        self.row_height = height.max(0.0);
        self
    }

    /// Paints the header and body dividers on the boundary between rows,
    /// leaving the row's entire height available for centering its children.
    pub fn overlay_row_dividers(mut self) -> Self {
        self.overlay_row_dividers = true;
        self
    }

    /// Places the selection column after the given number of data columns.
    /// The selection column shares spare space with proportional columns.
    pub fn selection_column(mut self, after: usize, minimum_width: f32) -> Self {
        self.selection_column = Some((after.min(self.columns.len()), minimum_width.max(0.0)));
        self
    }

    /// Aligns the selection controls to the leading edge with a fixed inset.
    pub fn selection_inset(mut self, inset: f32) -> Self {
        self.selection_inset = Some(inset.max(0.0));
        self
    }

    pub fn selection_checkbox(mut self, style: fn(Checkbox) -> Checkbox) -> Self {
        self.selection_checkbox = style;
        self
    }

    pub fn header_background(mut self, color: AdaptiveColor) -> Self {
        self.header_background = Some(color);
        self
    }

    pub fn pagination(
        mut self,
        render: impl FnOnce(DataTablePagination) -> View + 'static,
    ) -> Self {
        self.pagination = Some(Box::new(render));
        self
    }

    pub fn direction(mut self, direction: LayoutDirection) -> Self {
        self.direction = direction;
        self
    }

    pub fn labels(mut self, labels: DataTableLabels) -> Self {
        self.labels = labels;
        self
    }

    /// Replace the columns menu trigger while keeping the menu and column state.
    pub fn columns_trigger(mut self, trigger: impl IntoElement) -> Self {
        self.columns_trigger = Some(trigger.into_element());
        self
    }
}

impl<T: 'static> DataTable<T> {
    pub fn into_parts(self) -> DataTableParts {
        let Self {
            name,
            rows,
            columns,
            filter,
            page_size,
            row_height,
            overlay_row_dividers,
            selection_column,
            selection_inset,
            selection_checkbox,
            header_background,
            direction,
            labels,
            columns_trigger,
            pagination,
        } = self;
        let rows = Rc::new(rows);
        let columns = Rc::new(columns);
        let (selection_index, selection_width) = selection_column.unwrap_or((0, 40.0));
        let selection_growth = if selection_column.is_some() {
            ColumnGrowth::Proportional
        } else {
            ColumnGrowth::Fixed
        };
        let mut column_order: Vec<_> = (0..columns.len()).map(Some).collect();
        column_order.insert(selection_index, None);
        let column_order = Rc::new(column_order);
        let hidden = signal(BTreeSet::<usize>::new());
        let selected = signal(BTreeSet::<usize>::new());
        let query = signal(String::new());
        let page = signal(0_usize);
        let page_size = signal(page_size);
        let sort = signal(None::<Sort>);
        let order = columns
            .iter()
            .any(|column| matches!(column.cell, Cell::Reorder))
            .then(|| signal((0..rows.len()).collect::<Vec<_>>()));
        let filtered = computed({
            let rows = rows.clone();
            let columns = columns.clone();
            move || {
                let query = query.get().to_lowercase();
                let mut indices =
                    order.map_or_else(|| (0..rows.len()).collect(), |order| order.get());
                if let Some((_, text)) = filter.filter(|_| !query.is_empty()) {
                    indices.retain(|&row| text(&rows[row]).to_lowercase().contains(&query));
                }
                if let Some(Sort { column, descending }) = sort.get()
                    && let Some(compare) = columns[column].compare
                {
                    indices.sort_by(|&left, &right| {
                        let order = compare(&rows[left], &rows[right]);
                        if descending { order.reverse() } else { order }
                    });
                }
                indices
            }
        });
        let visible_rows = computed(move || {
            filtered.with(|indices| {
                indices
                    .iter()
                    .copied()
                    .skip(page.get() * page_size.get())
                    .take(page_size.get())
                    .collect::<Vec<_>>()
            })
        });
        let reorder = order.map(|order| {
            reorder::RowReorder::new(
                order,
                visible_rows,
                computed(move || sort.get().is_none()),
                row_height,
            )
        });
        let mut select_page = Some(
            selection_checkbox(Checkbox::new(labels.select_all))
                .icon_only()
                .disabled(move || visible_rows.with(Vec::is_empty))
                .checked(move || {
                    visible_rows.with(|rows| {
                        let count = selected.with(|selected| {
                            rows.iter().filter(|row| selected.contains(row)).count()
                        });
                        match count {
                            0 => CheckboxState::False,
                            n if n == rows.len() => CheckboxState::True,
                            _ => CheckboxState::Mixed,
                        }
                    })
                })
                .on_change(move |checked| {
                    selected.update(|selected| {
                        for id in visible_rows.get() {
                            set_membership(selected, id, checked);
                        }
                    })
                }),
        );
        let header = table_row()
            .direction(direction)
            .items_center()
            .min_h(px(40.0))
            .when_some(header_background, |row, color| row.bg(color))
            .when(!overlay_row_dividers, |row| row.border_b(px(1.0)))
            .when(overlay_row_dividers, |row| row.relative())
            .border_color(move || theme().border)
            .children(column_order.iter().map(|&index| {
                let Some(index) = index else {
                    return selection_growth.layout(
                        table_head()
                            .items_center()
                            .when_some(selection_inset, |cell, inset| {
                                cell.items_start().ps(px(inset))
                            })
                            .child(select_page.take()),
                        selection_width,
                    );
                };
                let column = &columns[index];
                let label = column.label;
                let sort_button = || {
                    Button::new(label)
                        .size(ButtonSize::Small)
                        .variant(ButtonVariant::Ghost)
                        .icon_end(dynamic(move || {
                            let path = match sort.get() {
                                Some(Sort {
                                    column,
                                    descending: true,
                                }) if column == index => "M12 5v14m-7-7 7 7 7-7",
                                Some(Sort {
                                    column,
                                    descending: false,
                                }) if column == index => "M12 19V5m-7 7 7-7 7 7",
                                _ => "M7 20V4m-4 4 4-4 4 4m6-4v16m-4-4 4 4 4-4",
                            };
                            crate::ui::line_icon(path, 16.0)
                        }))
                        .on_press(move || {
                            sort.update(|value| {
                                let descending = value
                                    .is_some_and(|last| last.column == index && !last.descending);
                                *value = Some(Sort {
                                    column: index,
                                    descending,
                                });
                            });
                            page.set(0);
                        })
                };
                let content = if column.compare.is_some() {
                    Some(sort_button().into_element())
                } else if column.label.is_empty() {
                    None
                } else {
                    Some(
                        text(label)
                            .text_sm()
                            .font_weight(FontWeight::MEDIUM)
                            .into_element(),
                    )
                };
                column
                    .layout(table_head().px_2().child(content))
                    .style_when(
                        move || hidden.with(|hidden| hidden.contains(&index)),
                        |style| style.hidden(),
                    )
            }))
            .child(overlay_row_dividers.then(row_divider));

        let body = table_body()
            .child(each(move || visible_rows.get(), |id| *id, {
                let columns = columns.clone();
                let column_order = column_order.clone();
                move |id, index| {
                    let id = id.get_untracked();
                    let checked = move || selected.with(|selected| selected.contains(&id));
                    let drag = reorder.map(|reorder| reorder.row(id));
                    let has_divider = move || index.get() + 1 < visible_rows.with(Vec::len);
                    view()
                        .role(AccessibilityRole::Row)
                        .flex_row()
                        .direction(direction)
                        .items_center()
                        .min_h(px(row_height))
                        .when(overlay_row_dividers, |row| row.relative())
                        .border_color(move || theme().border)
                        .style_when(
                            move || !overlay_row_dividers && has_divider(),
                            |style| style.border_b(px(1.0)),
                        )
                        .hover(|style| style.bg(theme().muted.opacity(0.5)))
                        .style_when(checked, |style| style.bg(theme().muted))
                        .accessibility_state(move || AccessibilityState {
                            selected: checked(),
                            ..Default::default()
                        })
                        .when_some(drag.as_ref(), |row, drag| drag.style(row))
                        .children(column_order.iter().map(|&index| {
                            let Some(index) = index else {
                                return selection_growth.layout(
                                    table_cell()
                                        .items_center()
                                        .when_some(selection_inset, |cell, inset| {
                                            cell.items_start().ps(px(inset))
                                        })
                                        .child(
                                            selection_checkbox(Checkbox::new(labels.select_row))
                                                .icon_only()
                                                .checked(move || {
                                                    if checked() {
                                                        CheckboxState::True
                                                    } else {
                                                        CheckboxState::False
                                                    }
                                                })
                                                .on_change(move |checked| {
                                                    selected.update(|set| {
                                                        set_membership(set, id, checked)
                                                    })
                                                }),
                                        ),
                                    selection_width,
                                );
                            };
                            let column = &columns[index];
                            let content = match &column.cell {
                                Cell::Content(render) => Some(render(&rows[id])),
                                Cell::Reorder => {
                                    drag.as_ref().map(|drag| drag.handle().into_element())
                                }
                            };
                            column
                                .layout(table_cell().px_2().child(content))
                                .style_when(
                                    move || hidden.with(|hidden| hidden.contains(&index)),
                                    |style| style.hidden(),
                                )
                        }))
                        .child(when(
                            move || overlay_row_dividers && has_divider(),
                            row_divider,
                        ))
                }
            }))
            .child(when(
                move || visible_rows.with(Vec::is_empty),
                move || {
                    table_row()
                        .h_24()
                        .items_center()
                        .justify_center()
                        .child(table_cell().child(text(labels.empty).text_sm()))
                },
            ));

        let width = signal(0.0_f32);
        let table_width = {
            let columns = columns.clone();
            move || {
                let minimum = hidden.with(|hidden| {
                    selection_width
                        + columns
                            .iter()
                            .enumerate()
                            .filter(|(i, _)| !hidden.contains(i))
                            .map(|(_, column)| column.width)
                            .sum::<f32>()
                });
                px(width.get().max(minimum))
            }
        };
        let column_menu = menu()
            .margin(px(8.0))
            .align(Align::End)
            .offset(px(4.0))
            .popup_class("w-44 p-1 rounded-2xl border bg-popover text-popover-foreground shadow-lg")
            .trigger(columns_trigger.unwrap_or_else(|| {
                Button::new(labels.columns)
                    .variant(ButtonVariant::Outline)
                    .icon_end(crate::ui::chevron_down(16.0))
                    .surface()
                    .into_element()
            }))
            .children(
                columns
                    .iter()
                    .enumerate()
                    .filter(|(_, column)| column.hideable)
                    .map(|(index, column)| {
                        let shown = move || hidden.with(|hidden| !hidden.contains(&index));
                        menu_item()
                            .accessibility_label(column.label)
                            .checked(shown)
                            .close_on_select(false)
                            .on_select(move || {
                                let shown = shown();
                                hidden.update(|hidden| set_membership(hidden, index, shown));
                            })
                            .min_h(px(32.0))
                            .rounded(px(10.0))
                            .px_2()
                            .justify_center()
                            .hover(|style| style.bg(theme().accent))
                            .focus(|style| style.bg(theme().accent))
                            .child(
                                view()
                                    .direction(direction)
                                    .flex_row()
                                    .items_center()
                                    .gap_2()
                                    .child(text(column.label).text_sm().flex_1())
                                    .child(
                                        text(move || if shown() { "✓" } else { "" })
                                            .w(px(16.0))
                                            .text_sm()
                                            .accessibility_elements_hidden(true),
                                    ),
                            )
                    }),
            );

        let filter = filter.map(|(label, _)| {
            input()
                .label(label)
                .placeholder(label)
                .value(move || query.get())
                .flex_1()
                .min_w(px(0.0))
                .max_w(px(384.0))
                .h(px(36.0))
                .px_3()
                .rounded(px(10.0))
                .border(px(1.0))
                .border_color(move || theme().input)
                .text_color(move || theme().foreground)
                .on_change(move |value: &str| {
                    query.set(value.to_owned());
                    page.set(0);
                })
                .into_element()
        });
        let table = view()
            .w_full()
            .rounded(px(10.0))
            .border(px(1.0))
            .border_color(move || theme().border)
            .overflow_hidden()
            .test_id("data-table-clip")
            .child(
                scroll()
                    .horizontal()
                    .w_full()
                    .test_id("data-table-viewport")
                    .on_layout(move |bounds: &Bounds<Points>| width.set(bounds.size.width.0))
                    .child(
                        table()
                            .accessibility_label(name)
                            .direction(direction)
                            .w(table_width)
                            .child(table_header().child(header))
                            .child(body),
                    ),
            );
        let pager = DataTablePagination {
            page,
            page_size,
            row_count: computed(move || filtered.with(Vec::len)),
            selected_count: computed(move || {
                filtered.with(|all| {
                    selected.with(|selected| all.iter().filter(|id| selected.contains(id)).count())
                })
            }),
        };
        let pagination = if let Some(render) = pagination {
            render(pager)
        } else {
            view()
                .flex_row()
                .flex_wrap()
                .items_center()
                .justify_between()
                .gap_2()
                .child(
                    text(move || {
                        (labels.selection_count)(pager.selected_count(), pager.row_count())
                    })
                    .text_sm()
                    .text_color(move || theme().muted_foreground),
                )
                .child(
                    view()
                        .flex_row()
                        .gap_2()
                        .child(
                            Button::new(labels.previous)
                                .variant(ButtonVariant::Outline)
                                .size(ButtonSize::Small)
                                .disabled(move || page.get() == 0)
                                .on_press(move || {
                                    page.update(|page| *page = page.saturating_sub(1))
                                }),
                        )
                        .child(
                            Button::new(labels.next)
                                .variant(ButtonVariant::Outline)
                                .size(ButtonSize::Small)
                                .disabled(move || pager.page() + 1 >= pager.page_count())
                                .on_press(move || page.update(|page| *page += 1)),
                        ),
                )
        };
        DataTableParts {
            filter,
            columns: column_menu.into_element(),
            table,
            pagination,
        }
    }
}

impl<T: 'static> IntoElement for DataTable<T> {
    fn into_element(self) -> AnyElement {
        let direction = self.direction;
        let parts = self.into_parts();
        view()
            .w_full()
            .direction(direction)
            .gap_3()
            .child(
                view()
                    .flex_row()
                    .items_center()
                    .justify_between()
                    .gap_2()
                    .child(parts.filter)
                    .child(parts.columns),
            )
            .child(parts.table)
            .child(parts.pagination)
            .into_element()
    }
}

fn set_membership(set: &mut BTreeSet<usize>, id: usize, included: bool) {
    if included {
        set.insert(id);
    } else {
        set.remove(&id);
    }
}
