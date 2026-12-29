use components::{rsx, trace::*};
use nsh_core::prelude::*;
use nsh_icon_lucide::{Icon, Lucide, icon};

pub fn example() -> impl IntoElement {
    let line = |title: &'static str, symbol: Icon| {
        TraceLine::new(TraceTitle::new(title)).icon(TraceIcon::new(icon(symbol)))
    };
    let failed = line(
        "Failed to run pnpm install --frozen-lockfile",
        Lucide::CircleAlert,
    )
    .status(TraceStatus::Error);

    rsx! {
        <Div class="w-full max-w-sm gap-4">
            <Text>Why does pnpm install fail in CI?</Text>
            {Trace::new()
                .child(line("Thought for 5s", Lucide::CircleCheck))
                .child(line("Ran pnpm --version", Lucide::CircleCheck))
                .child(TraceCollapsible::new(
                    TraceCollapsibleTrigger::new(failed),
                    TraceCollapsibleContent::new(text("ERR_PNPM_OUTDATED_LOCKFILE")),
                ))
                .child(line("Used 2 sources", Lucide::Globe))}
            <Text>Run pnpm install locally and commit the lockfile.</Text>
        </Div>
    }
}
