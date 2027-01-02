use nsh_core::element::{IntoReactive, Memo, Svg};
use nsh_icon::{Icon, icon};
use nsh_icon_hugeicons::Hugeicons;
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

pub(super) const COPY: PreviewIcon = PreviewIcon(
    "Copy",
    [
        Lucide::Copy,
        Tabler::Copy,
        Phosphor::Copy,
        Remix::FileCopyLine,
        Hugeicons::Copy01,
    ],
);

pub(super) const ALERT: PreviewIcon = PreviewIcon(
    "Alert",
    [
        Lucide::CircleAlert,
        Tabler::AlertCircle,
        Phosphor::WarningCircle,
        Remix::ErrorWarningLine,
        Hugeicons::AlertCircle,
    ],
);

pub(super) const TRASH: PreviewIcon = PreviewIcon(
    "Trash",
    [
        Lucide::Trash,
        Tabler::Trash,
        Phosphor::Trash,
        Remix::DeleteBinLine,
        Hugeicons::Delete02,
    ],
);

const SHARE: PreviewIcon = PreviewIcon(
    "Share",
    [
        Lucide::Share,
        Tabler::Share,
        Phosphor::Share,
        Remix::ShareLine,
        Hugeicons::Share01,
    ],
);

const BAG: PreviewIcon = PreviewIcon(
    "Bag",
    [
        Lucide::ShoppingBag,
        Tabler::ShoppingBag,
        Phosphor::ShoppingBag,
        Remix::ShoppingBagLine,
        Hugeicons::ShoppingBag01,
    ],
);

pub(super) const MORE: PreviewIcon = PreviewIcon(
    "More",
    [
        Lucide::Ellipsis,
        Tabler::Dots,
        Phosphor::DotsThree,
        Remix::MoreLine,
        Hugeicons::MoreHorizontal,
    ],
);

const LOADING: PreviewIcon = PreviewIcon(
    "Loading",
    [
        Lucide::LoaderCircle,
        Tabler::Loader2,
        Phosphor::SpinnerGap,
        Remix::Loader4Line,
        Hugeicons::Loading01,
    ],
);

pub(super) const ADD: PreviewIcon = PreviewIcon(
    "Add",
    [
        Lucide::Plus,
        Tabler::Plus,
        Phosphor::Plus,
        Remix::AddLine,
        Hugeicons::Add01,
    ],
);

const REMOVE: PreviewIcon = PreviewIcon(
    "Remove",
    [
        Lucide::Minus,
        Tabler::Minus,
        Phosphor::Minus,
        Remix::SubtractLine,
        Hugeicons::MinusSign,
    ],
);

const PREVIOUS: PreviewIcon = PreviewIcon(
    "Previous",
    [
        Lucide::ArrowLeft,
        Tabler::ArrowLeft,
        Phosphor::ArrowLeft,
        Remix::ArrowLeftLine,
        Hugeicons::ArrowLeft02,
    ],
);

pub(super) const NEXT: PreviewIcon = PreviewIcon(
    "Next",
    [
        Lucide::ArrowRight,
        Tabler::ArrowRight,
        Phosphor::ArrowRight,
        Remix::ArrowRightLine,
        Hugeicons::ArrowRight02,
    ],
);

pub(super) const CHECK: PreviewIcon = PreviewIcon(
    "Check",
    [
        Lucide::Check,
        Tabler::Check,
        Phosphor::Check,
        Remix::CheckLine,
        Hugeicons::Tick01,
    ],
);

pub(super) const EXPAND: PreviewIcon = PreviewIcon(
    "Expand",
    [
        Lucide::ChevronDown,
        Tabler::ChevronDown,
        Phosphor::CaretDown,
        Remix::ArrowDownSLine,
        Hugeicons::ArrowDown01,
    ],
);

pub(super) const FORWARD: PreviewIcon = PreviewIcon(
    "Forward",
    [
        Lucide::ChevronRight,
        Tabler::ChevronRight,
        Phosphor::CaretRight,
        Remix::ArrowRightSLine,
        Hugeicons::ArrowRight01,
    ],
);

pub(super) const SEARCH: PreviewIcon = PreviewIcon(
    "Search",
    [
        Lucide::Search,
        Tabler::Search,
        Phosphor::MagnifyingGlass,
        Remix::SearchLine,
        Hugeicons::Search01,
    ],
);

pub(super) const SETTINGS: PreviewIcon = PreviewIcon(
    "Settings",
    [
        Lucide::Settings,
        Tabler::Settings,
        Phosphor::Gear,
        Remix::Settings3Line,
        Hugeicons::Settings01,
    ],
);

pub(super) const GRID: [PreviewIcon; 16] = [
    COPY, ALERT, TRASH, SHARE, BAG, MORE, LOADING, ADD, REMOVE, PREVIOUS, NEXT, CHECK, EXPAND,
    FORWARD, SEARCH, SETTINGS,
];

macro_rules! preview_icons {
    ($($name:ident, $label:literal, $lucide:ident, $tabler:ident, $phosphor:ident, $remix:ident, $hugeicons:ident;)*) => {
        $(
            pub(super) const $name: PreviewIcon = PreviewIcon(
                $label,
                [
                    Lucide::$lucide,
                    Tabler::$tabler,
                    Phosphor::$phosphor,
                    Remix::$remix,
                    Hugeicons::$hugeicons,
                ],
            );
        )*
    };
}

preview_icons! {
    CLOSE, "Close", X, X, X, CloseLine, Cancel01;
    LOCK, "Lock", LockKeyhole, Lock, Lock, LockLine, LockKeyhole;
    COFFEE, "Coffee", Coffee, Coffee, Coffee, CupLine, Coffee02;
    CART, "Cart", ShoppingCart, ShoppingCart, ShoppingCart, ShoppingCart2Line, ShoppingCart01;
    WALLET, "Wallet", Wallet, Wallet, Wallet, Wallet3Line, Wallet02;
    CAR, "Car", Car, Car, Car, CarLine, CarFront;
    TV, "Television", Tv, DeviceTv, Television, TvLine, Tv01;
    SERVER, "Server", Server, Server, HardDrives, ServerLine, ServerStack01;
    UPLOAD, "Cloud upload", CloudUpload, CloudUpload, CloudArrowUp, UploadCloud2Line, CloudUpload;
    SUN, "Brightness", Sun, Sun, Sun, SunLine, Sun01;
    THERMOMETER, "Temperature", Thermometer, Temperature, Thermometer, TempHotLine, Temperature;
    VOLUME, "Volume", Volume2, Volume, SpeakerHigh, VolumeUpLine, VolumeHigh;
    TIMER, "Timer", Timer, Stopwatch, Timer, TimerLine, Timer01;
    DASHBOARD, "Dashboard", LayoutDashboard, LayoutDashboard, SquaresFour, DashboardLine, DashboardSquare01;
    TRANSFER, "Transfer", ArrowRightLeft, ArrowsExchange, ArrowsLeftRight, ArrowLeftRightLine, ArrowLeftRight;
    TREND, "Trend", TrendingUp, TrendingUp, TrendUp, LineChartLine, ChartIncrease;
    BUILDING, "Accounts", Building2, Building, Buildings, BuildingLine, Building03;
    PIE, "Spending", ChartPie, ChartPie, ChartPie, PieChartLine, PieChart;
    TARGET, "Goal", Target, Target, Target, Focus3Line, Target02;
    REPORT, "Report", FileChartColumn, FileAnalytics, FileText, FileChartLine, FileValidation;
    DOCUMENT, "Document", FileText, FileText, FileText, FileTextLine, File01;
    USER, "Profile", User, User, User, UserLine, User;
    CARD, "Payment card", CreditCard, CreditCard, CreditCard, BankCardLine, CreditCard;
    BELL, "Notifications", Bell, Bell, Bell, Notification3Line, Notification01;
    SHIELD, "Security", Shield, Shield, Shield, ShieldLine, Shield01;
    GAUGE, "Limit", Gauge, Gauge, Gauge, Dashboard3Line, DashboardSpeed01;
    CALENDAR, "Calendar", Calendar, Calendar, Calendar, CalendarLine, Calendar03;
    REPEAT, "Repeat", Repeat, Repeat, Repeat, RepeatLine, Repeat;
    REFRESH, "Refresh", RefreshCw, Refresh, ArrowsClockwise, RefreshLine, Refresh;
    CHART, "Chart", AudioLines, ChartBar, ChartBar, BarChartLine, ChartBarLine;
    CAMERA, "Camera", Camera, Camera, Camera, CameraLine, Camera01;
    CLOUD, "Cloud", Cloud, Cloud, Cloud, CloudLine, Cloud;
    GLOBE, "Globe", Globe, World, Globe, GlobalLine, Global;
    BRUSH, "Appearance", Paintbrush, Brush, PaintBrush, BrushLine, PaintBrush01;
    HELP, "Help", CircleQuestionMark, HelpCircle, Question, QuestionLine, HelpCircle;
    MESSAGE, "Contact", MessageSquare, Message, Chat, Chat3Line, Message01;
    BOOK, "Documentation", BookOpen, Book, BookOpen, BookOpenLine, BookOpen01;
    ACTIVITY, "Status", Activity, Activity, Pulse, PulseLine, Activity01;
}
