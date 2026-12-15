use nsh_core::element::{IntoReactive, Memo, Svg};
use nsh_icon::{Icon, icon};
use nsh_icon_lucide::Lucide;
use nsh_icon_phosphor::Phosphor;
use nsh_icon_remix::Remix;
use nsh_icon_tabler::Tabler;

use super::Choice;

pub(super) type PreviewIconLibrary = Memo<Choice>;

// Brand marks identify the picker option. Sample controls below use each
// library's own glyphs, including when previewing an uncommitted selection.
pub(super) fn library_logo(library: &str) -> &'static str {
    macro_rules! logo {
        ($name:literal) => {
            include_str!(concat!(
                "../../../../../vendors/shadcn/create/",
                $name,
                ".svg"
            ))
        };
    }
    match library {
        "tabler" => logo!("tabler"),
        "phosphor" => logo!("phosphor"),
        "remixicon" => logo!("remixicon"),
        "hugeicons" => logo!("hugeicons"),
        _ => logo!("lucide"),
    }
}

#[derive(Clone, Copy)]
pub(super) struct PreviewIcon(pub &'static str, [Icon; 5]);

impl PreviewIcon {
    pub(super) fn render(self, library: impl IntoReactive<Choice>) -> Svg {
        icon(
            library
                .into_reactive()
                .map(move |(key, _)| self.variant(key).src()),
        )
    }

    fn variant(self, library: &str) -> Icon {
        let [lucide, tabler, phosphor, remix, hugeicons] = self.1;
        match library {
            "tabler" => tabler,
            "phosphor" => phosphor,
            "remixicon" => remix,
            "hugeicons" => hugeicons,
            _ => lucide,
        }
    }
}

// The Hugeicons Free 4.5.0 subset uses the same generated SVG data URIs as
// nsh-icon-hugeicons. Its upstream license is alongside the assets.

pub(super) const COPY: PreviewIcon = PreviewIcon(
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

pub(super) const ALERT: PreviewIcon = PreviewIcon(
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

pub(super) const MORE: PreviewIcon = PreviewIcon(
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

pub(super) const NEXT: PreviewIcon = PreviewIcon(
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

pub(super) const CHECK: PreviewIcon = PreviewIcon(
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

pub(super) const FORWARD: PreviewIcon = PreviewIcon(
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

macro_rules! preview_icons {
    ($($name:ident, $label:literal, $lucide:ident, $tabler:ident, $phosphor:ident, $remix:ident, $hugeicons:literal;)*) => {
        $(
            pub(super) const $name: PreviewIcon = PreviewIcon(
                $label,
                [
                    Lucide::$lucide,
                    Tabler::$tabler,
                    Phosphor::$phosphor,
                    Remix::$remix,
                    Icon::new(
                        $hugeicons,
                        include_str!(concat!("../../../assets/create-icons/hugeicons/", $hugeicons, ".uri")),
                    ),
                ],
            );
        )*
    };
}

preview_icons! {
    CLOSE, "Close", X, X, X, CloseLine, "cancel-01";
    LOCK, "Lock", LockKeyhole, Lock, Lock, LockLine, "lock-keyhole";
    COFFEE, "Coffee", Coffee, Coffee, Coffee, CupLine, "coffee-02";
    CART, "Cart", ShoppingCart, ShoppingCart, ShoppingCart, ShoppingCart2Line, "shopping-cart-01";
    WALLET, "Wallet", Wallet, Wallet, Wallet, Wallet3Line, "wallet-02";
    CAR, "Car", Car, Car, Car, CarLine, "car-front";
    TV, "Television", Tv, DeviceTv, Television, TvLine, "tv-01";
    SERVER, "Server", Server, Server, HardDrives, ServerLine, "server-stack-01";
    UPLOAD, "Cloud upload", CloudUpload, CloudUpload, CloudArrowUp, UploadCloud2Line, "cloud-upload";
    SUN, "Brightness", Sun, Sun, Sun, SunLine, "sun-01";
    THERMOMETER, "Temperature", Thermometer, Temperature, Thermometer, TempHotLine, "temperature";
    VOLUME, "Volume", Volume2, Volume, SpeakerHigh, VolumeUpLine, "volume-high";
    TIMER, "Timer", Timer, Stopwatch, Timer, TimerLine, "timer-01";
    DASHBOARD, "Dashboard", LayoutDashboard, LayoutDashboard, SquaresFour, DashboardLine, "dashboard-square-01";
    TRANSFER, "Transfer", ArrowRightLeft, ArrowsExchange, ArrowsLeftRight, ArrowLeftRightLine, "arrow-left-right";
    TREND, "Trend", TrendingUp, TrendingUp, TrendUp, LineChartLine, "chart-increase";
    BUILDING, "Accounts", Building2, Building, Buildings, BuildingLine, "building-03";
    PIE, "Spending", ChartPie, ChartPie, ChartPie, PieChartLine, "pie-chart";
    TARGET, "Goal", Target, Target, Target, Focus3Line, "target-02";
    REPORT, "Report", FileChartColumn, FileAnalytics, FileText, FileChartLine, "file-validation";
    DOCUMENT, "Document", FileText, FileText, FileText, FileTextLine, "file-01";
    USER, "Profile", User, User, User, UserLine, "user";
    CARD, "Payment card", CreditCard, CreditCard, CreditCard, BankCardLine, "credit-card";
    BELL, "Notifications", Bell, Bell, Bell, Notification3Line, "notification-01";
    SHIELD, "Security", Shield, Shield, Shield, ShieldLine, "shield-01";
    GAUGE, "Limit", Gauge, Gauge, Gauge, Dashboard3Line, "dashboard-speed-01";
    CALENDAR, "Calendar", Calendar, Calendar, Calendar, CalendarLine, "calendar-03";
    REPEAT, "Repeat", Repeat, Repeat, Repeat, RepeatLine, "repeat";
    REFRESH, "Refresh", RefreshCw, Refresh, ArrowsClockwise, RefreshLine, "refresh";
    CHART, "Chart", AudioLines, ChartBar, ChartBar, BarChartLine, "chart-bar-line";
    CAMERA, "Camera", Camera, Camera, Camera, CameraLine, "camera-01";
    CLOUD, "Cloud", Cloud, Cloud, Cloud, CloudLine, "cloud";
    GLOBE, "Globe", Globe, World, Globe, GlobalLine, "global";
    BRUSH, "Appearance", Paintbrush, Brush, PaintBrush, BrushLine, "paint-brush-01";
    HELP, "Help", CircleQuestionMark, HelpCircle, Question, QuestionLine, "help-circle";
    MESSAGE, "Contact", MessageSquare, Message, Chat, Chat3Line, "message-01";
    BOOK, "Documentation", BookOpen, Book, BookOpen, BookOpenLine, "book-open-01";
    ACTIVITY, "Status", Activity, Activity, Pulse, PulseLine, "activity-01";
}
