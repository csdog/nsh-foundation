use nsh_core::element::Svg;
use nsh_icon::{Icon, icon};
use nsh_icon_lucide::Lucide;
use nsh_icon_phosphor::Phosphor;
use nsh_icon_remix::Remix;
use nsh_icon_tabler::Tabler;

#[derive(Clone, Copy)]
pub(super) struct PreviewIcon(pub &'static str, [Icon; 5]);

impl PreviewIcon {
    pub(super) fn render(self, library: &str) -> Svg {
        let [lucide, tabler, phosphor, remix, hugeicons] = self.1;
        icon(match library {
            "tabler" => tabler,
            "phosphor" => phosphor,
            "remixicon" => remix,
            "hugeicons" => hugeicons,
            _ => lucide,
        })
    }
}

// The Hugeicons Free 4.5.0 subset uses the same generated SVG data URIs as
// nsh-icon-hugeicons. Its upstream license is alongside the assets.

const COPY: PreviewIcon = PreviewIcon(
    "Copy",
    [
        Lucide::Copy,
        Tabler::Copy,
        Phosphor::Copy,
        Remix::FileCopyLine,
        Icon::new(
            "copy-01",
            include_str!("../../../assets/create-icons/hugeicons/copy-01.uri"),
        ),
    ],
);

const ALERT: PreviewIcon = PreviewIcon(
    "Alert",
    [
        Lucide::CircleAlert,
        Tabler::AlertCircle,
        Phosphor::WarningCircle,
        Remix::ErrorWarningLine,
        Icon::new(
            "alert-circle",
            include_str!("../../../assets/create-icons/hugeicons/alert-circle.uri"),
        ),
    ],
);

pub(super) const TRASH: PreviewIcon = PreviewIcon(
    "Trash",
    [
        Lucide::Trash,
        Tabler::Trash,
        Phosphor::Trash,
        Remix::DeleteBinLine,
        Icon::new(
            "delete-02",
            include_str!("../../../assets/create-icons/hugeicons/delete-02.uri"),
        ),
    ],
);

const SHARE: PreviewIcon = PreviewIcon(
    "Share",
    [
        Lucide::Share,
        Tabler::Share,
        Phosphor::Share,
        Remix::ShareLine,
        Icon::new(
            "share-01",
            include_str!("../../../assets/create-icons/hugeicons/share-01.uri"),
        ),
    ],
);

const BAG: PreviewIcon = PreviewIcon(
    "Bag",
    [
        Lucide::ShoppingBag,
        Tabler::ShoppingBag,
        Phosphor::ShoppingBag,
        Remix::ShoppingBagLine,
        Icon::new(
            "shopping-bag-01",
            include_str!("../../../assets/create-icons/hugeicons/shopping-bag-01.uri"),
        ),
    ],
);

const MORE: PreviewIcon = PreviewIcon(
    "More",
    [
        Lucide::Ellipsis,
        Tabler::Dots,
        Phosphor::DotsThree,
        Remix::MoreLine,
        Icon::new(
            "more-horizontal",
            include_str!("../../../assets/create-icons/hugeicons/more-horizontal.uri"),
        ),
    ],
);

const LOADING: PreviewIcon = PreviewIcon(
    "Loading",
    [
        Lucide::LoaderCircle,
        Tabler::Loader2,
        Phosphor::SpinnerGap,
        Remix::Loader4Line,
        Icon::new(
            "loading-01",
            include_str!("../../../assets/create-icons/hugeicons/loading-01.uri"),
        ),
    ],
);

pub(super) const ADD: PreviewIcon = PreviewIcon(
    "Add",
    [
        Lucide::Plus,
        Tabler::Plus,
        Phosphor::Plus,
        Remix::AddLine,
        Icon::new(
            "add-01",
            include_str!("../../../assets/create-icons/hugeicons/add-01.uri"),
        ),
    ],
);

const REMOVE: PreviewIcon = PreviewIcon(
    "Remove",
    [
        Lucide::Minus,
        Tabler::Minus,
        Phosphor::Minus,
        Remix::SubtractLine,
        Icon::new(
            "minus-sign",
            include_str!("../../../assets/create-icons/hugeicons/minus-sign.uri"),
        ),
    ],
);

const PREVIOUS: PreviewIcon = PreviewIcon(
    "Previous",
    [
        Lucide::ArrowLeft,
        Tabler::ArrowLeft,
        Phosphor::ArrowLeft,
        Remix::ArrowLeftLine,
        Icon::new(
            "arrow-left-02",
            include_str!("../../../assets/create-icons/hugeicons/arrow-left-02.uri"),
        ),
    ],
);

const NEXT: PreviewIcon = PreviewIcon(
    "Next",
    [
        Lucide::ArrowRight,
        Tabler::ArrowRight,
        Phosphor::ArrowRight,
        Remix::ArrowRightLine,
        Icon::new(
            "arrow-right-02",
            include_str!("../../../assets/create-icons/hugeicons/arrow-right-02.uri"),
        ),
    ],
);

const CHECK: PreviewIcon = PreviewIcon(
    "Check",
    [
        Lucide::Check,
        Tabler::Check,
        Phosphor::Check,
        Remix::CheckLine,
        Icon::new(
            "tick-01",
            include_str!("../../../assets/create-icons/hugeicons/tick-01.uri"),
        ),
    ],
);

pub(super) const EXPAND: PreviewIcon = PreviewIcon(
    "Expand",
    [
        Lucide::ChevronDown,
        Tabler::ChevronDown,
        Phosphor::CaretDown,
        Remix::ArrowDownSLine,
        Icon::new(
            "arrow-down-01",
            include_str!("../../../assets/create-icons/hugeicons/arrow-down-01.uri"),
        ),
    ],
);

const FORWARD: PreviewIcon = PreviewIcon(
    "Forward",
    [
        Lucide::ChevronRight,
        Tabler::ChevronRight,
        Phosphor::CaretRight,
        Remix::ArrowRightSLine,
        Icon::new(
            "arrow-right-01",
            include_str!("../../../assets/create-icons/hugeicons/arrow-right-01.uri"),
        ),
    ],
);

pub(super) const SEARCH: PreviewIcon = PreviewIcon(
    "Search",
    [
        Lucide::Search,
        Tabler::Search,
        Phosphor::MagnifyingGlass,
        Remix::SearchLine,
        Icon::new(
            "search-01",
            include_str!("../../../assets/create-icons/hugeicons/search-01.uri"),
        ),
    ],
);

pub(super) const SETTINGS: PreviewIcon = PreviewIcon(
    "Settings",
    [
        Lucide::Settings,
        Tabler::Settings,
        Phosphor::Gear,
        Remix::Settings3Line,
        Icon::new(
            "settings-01",
            include_str!("../../../assets/create-icons/hugeicons/settings-01.uri"),
        ),
    ],
);

pub(super) const GRID: [PreviewIcon; 16] = [
    COPY, ALERT, TRASH, SHARE, BAG, MORE, LOADING, ADD, REMOVE, PREVIOUS, NEXT, CHECK, EXPAND,
    FORWARD, SEARCH, SETTINGS,
];
