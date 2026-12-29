use components::{chart::*, rsx};
use nsh_base::theme;
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let selected = signal(0);
    let config = ChartConfig::new([
        ChartSeries::new("desktop", "Page Views", move || theme().chart_2),
        ChartSeries::new("mobile", "Page Views", move || theme().chart_1),
    ]);
    let daily = [
        [222., 150.],
        [97., 180.],
        [167., 120.],
        [242., 260.],
        [373., 290.],
        [301., 340.],
        [245., 180.],
    ];
    let rows = daily
        .into_iter()
        .enumerate()
        .map(|(i, counts)| {
            ChartRow::new(format!("Apr {}, 2024", i + 1), counts).tick(format!("Apr {}", i + 1))
        })
        .collect();
    rsx! {
        <Div class="w-full gap-3">
            <Text class="font-medium">Bar Chart - Interactive</Text>
            <Div class="flex-row gap-2">
                <Button onPress={move || selected.set(0)}><Text>Desktop</Text></Button>
                <Button onPress={move || selected.set(1)}><Text>Mobile</Text></Button>
            </Div>
            {
                ChartContainer::new("Daily page views", config, rows)
                    .active_series(move || Some(selected.get()))
                    .height(224.0).grid().axis(7).tooltip(ChartIndicator::Dot)
            }
        </Div>
    }
}
