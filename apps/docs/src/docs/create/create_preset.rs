// Preset field ordering and theme data follow shadcn/ui (MIT).
use serde_json::{Value, json};
use std::sync::LazyLock;

pub type Choice = (&'static str, &'static str);

macro_rules! icon_libraries {
    ($($key:literal, $label:literal, $crate_name:literal, $icon:literal;)*) => {
        const ICON_LIBRARIES: &[Choice] = &[$(($key, $label),)*];
    };
}

include!("icon_libraries.in");

pub const BASES: &[Choice] = &[
    ("base", "Base UI"),
    ("radix", "Radix UI"),
    ("aria", "React Aria"),
    ("ui-sdk", "UI SDK"),
];
pub const FRAMEWORKS: &[Choice] = &[
    ("next", "Next.js"),
    ("vite", "Vite"),
    ("start", "TanStack Start"),
    ("react-router", "React Router"),
    ("astro", "Astro"),
    ("laravel", "Laravel"),
];
pub const MANAGERS: &[Choice] = &[
    ("pnpm", "pnpm"),
    ("npm", "npm"),
    ("yarn", "Yarn"),
    ("bun", "Bun"),
];
const BASE_COLORS: &[Choice] = &[
    ("neutral", "Neutral"),
    ("stone", "Stone"),
    ("zinc", "Zinc"),
    ("gray", "Gray"),
    ("mauve", "Mauve"),
    ("olive", "Olive"),
    ("mist", "Mist"),
    ("taupe", "Taupe"),
];
const COLORS: &[Choice] = &[
    ("neutral", "Neutral"),
    ("stone", "Stone"),
    ("zinc", "Zinc"),
    ("gray", "Gray"),
    ("amber", "Amber"),
    ("blue", "Blue"),
    ("cyan", "Cyan"),
    ("emerald", "Emerald"),
    ("fuchsia", "Fuchsia"),
    ("green", "Green"),
    ("indigo", "Indigo"),
    ("lime", "Lime"),
    ("orange", "Orange"),
    ("pink", "Pink"),
    ("purple", "Purple"),
    ("red", "Red"),
    ("rose", "Rose"),
    ("sky", "Sky"),
    ("teal", "Teal"),
    ("violet", "Violet"),
    ("yellow", "Yellow"),
    ("mauve", "Mauve"),
    ("olive", "Olive"),
    ("mist", "Mist"),
    ("taupe", "Taupe"),
];

macro_rules! fonts {
    ($($id:literal => $label:literal),+ $(,)?) => {
        const FONTS: &[Choice] = &[$(($id, $label)),+];
        const HEADINGS: &[Choice] = &[("inherit", "Inherit"), $(($id, $label)),+];
    };
}

fonts! {
    "inter" => "Inter", "noto-sans" => "Noto Sans", "nunito-sans" => "Nunito Sans",
    "figtree" => "Figtree", "roboto" => "Roboto", "raleway" => "Raleway",
    "dm-sans" => "DM Sans", "public-sans" => "Public Sans", "outfit" => "Outfit",
    "jetbrains-mono" => "JetBrains Mono", "geist" => "Geist", "geist-mono" => "Geist Mono",
    "lora" => "Lora", "merriweather" => "Merriweather", "playfair-display" => "Playfair Display",
    "noto-serif" => "Noto Serif", "roboto-slab" => "Roboto Slab", "oxanium" => "Oxanium",
    "manrope" => "Manrope", "space-grotesk" => "Space Grotesk", "montserrat" => "Montserrat",
    "ibm-plex-sans" => "IBM Plex Sans", "source-sans-3" => "Source Sans 3",
    "instrument-sans" => "Instrument Sans", "eb-garamond" => "EB Garamond",
    "instrument-serif" => "Instrument Serif",
}

#[repr(usize)]
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Field {
    MenuColor,
    MenuAccent,
    Radius,
    Font,
    IconLibrary,
    Theme,
    BaseColor,
    Style,
    ChartColor,
    Heading,
}

impl Field {
    const PACKED: [Self; 10] = [
        Self::MenuColor,
        Self::MenuAccent,
        Self::Radius,
        Self::Font,
        Self::IconLibrary,
        Self::Theme,
        Self::BaseColor,
        Self::Style,
        Self::ChartColor,
        Self::Heading,
    ];
    pub const CONTROLS: [Self; 10] = [
        Self::Style,
        Self::BaseColor,
        Self::Theme,
        Self::ChartColor,
        Self::Heading,
        Self::Font,
        Self::IconLibrary,
        Self::Radius,
        Self::MenuColor,
        Self::MenuAccent,
    ];

    pub fn label(self) -> &'static str {
        match self {
            Self::MenuColor => "Menu color",
            Self::MenuAccent => "Menu accent",
            Self::Radius => "Radius",
            Self::Font => "Body font",
            Self::IconLibrary => "Icon library",
            Self::Theme => "Theme",
            Self::BaseColor => "Base color",
            Self::Style => "Style",
            Self::ChartColor => "Chart color",
            Self::Heading => "Heading font",
        }
    }

    pub fn options(self) -> &'static [Choice] {
        match self {
            Self::MenuColor => &[
                ("default", "Default"),
                ("inverted", "Inverted"),
                ("default-translucent", "Default translucent"),
                ("inverted-translucent", "Inverted translucent"),
            ],
            Self::MenuAccent => &[("subtle", "Subtle"), ("bold", "Bold")],
            Self::Radius => &[
                ("default", "Default"),
                ("none", "None"),
                ("small", "Small"),
                ("medium", "Medium"),
                ("large", "Large"),
            ],
            Self::Font => FONTS,
            Self::IconLibrary => ICON_LIBRARIES,
            Self::Theme | Self::ChartColor => COLORS,
            Self::BaseColor => BASE_COLORS,
            Self::Style => &[
                ("nova", "Nova"),
                ("vega", "Vega"),
                ("maia", "Maia"),
                ("lyra", "Lyra"),
                ("mira", "Mira"),
                ("luma", "Luma"),
                ("sera", "Sera"),
                ("rhea", "Rhea"),
            ],
            Self::Heading => HEADINGS,
        }
    }

    /// The picker follows the reference presentation. The packed preset
    /// indexes still follow `options`.
    pub fn picker_groups(self) -> &'static [(&'static str, &'static [&'static str])] {
        const FONTS: &[(&str, &[&str])] = &[
            (
                "Sans Serif",
                &[
                    "geist",
                    "inter",
                    "noto-sans",
                    "nunito-sans",
                    "figtree",
                    "roboto",
                    "raleway",
                    "dm-sans",
                    "public-sans",
                    "outfit",
                    "oxanium",
                    "manrope",
                    "space-grotesk",
                    "montserrat",
                    "ibm-plex-sans",
                    "source-sans-3",
                    "instrument-sans",
                ],
            ),
            ("Monospace", &["geist-mono", "jetbrains-mono"]),
            (
                "Serif",
                &[
                    "noto-serif",
                    "roboto-slab",
                    "merriweather",
                    "lora",
                    "playfair-display",
                    "eb-garamond",
                    "instrument-serif",
                ],
            ),
        ];
        match self {
            Self::Font | Self::Heading => FONTS,
            Self::Style => &[(
                "",
                &[
                    "vega", "nova", "maia", "lyra", "mira", "luma", "sera", "rhea",
                ],
            )],
            Self::IconLibrary => &[(
                "",
                &["lucide", "tabler", "hugeicons", "phosphor", "remixicon"],
            )],
            _ => &[],
        }
    }

    fn bits(self) -> u32 {
        match self {
            Self::MenuColor | Self::MenuAccent => 3,
            Self::Radius => 4,
            Self::Heading => 5,
            _ => 6,
        }
    }
}

const BASE62: &[u8] = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";
static THEMES: LazyLock<Value> = LazyLock::new(|| {
    serde_json::from_str(include_str!("themes/shadcn.json")).expect("bundled CSS variables")
});

#[derive(Clone, Copy, Default, PartialEq, Eq, Debug)]
pub struct Preset([usize; 10]);

impl Preset {
    pub fn choice(self, field: Field) -> Choice {
        field.options()[self.0[field as usize]]
    }

    pub fn preview_font(self, heading: bool) -> String {
        let heading_index = self.0[Field::Heading as usize];
        let index = if heading && heading_index != 0 {
            heading_index
        } else {
            self.0[Field::Font as usize] + 1
        };
        format!("Foundation Preview {index:02}")
    }

    pub fn available(self, field: Field, key: &str) -> bool {
        if key == "gray" && matches!(field, Field::BaseColor | Field::Theme | Field::ChartColor) {
            return false;
        }
        if matches!(field, Field::MenuAccent) && key == "bold" && self.translucent_menu() {
            return false;
        }
        !matches!(field, Field::Theme | Field::ChartColor)
            || !BASE_COLORS.iter().any(|option| option.0 == key)
            || self.choice(Field::BaseColor).0 == key
    }

    pub fn translucent_menu(self) -> bool {
        self.choice(Field::MenuColor).0.ends_with("-translucent")
    }

    pub fn set(&mut self, field: Field, key: &str) {
        if !self.available(field, key) {
            return;
        }
        if let Some(index) = field.options().iter().position(|option| option.0 == key) {
            self.0[field as usize] = index;
            if matches!(field, Field::MenuColor) && self.translucent_menu() {
                self.set(Field::MenuAccent, "subtle");
            }
            if matches!(field, Field::BaseColor) {
                for color in [Field::Theme, Field::ChartColor] {
                    if !self.available(color, self.choice(color).0) {
                        self.set(color, key);
                    }
                }
            }
        }
    }

    pub fn encode(self) -> String {
        let mut value = 0;
        let mut offset = 0;
        for field in Field::PACKED {
            value |= (self.0[field as usize] as u64) << offset;
            offset += field.bits();
        }
        let mut digits = vec![BASE62[(value % 62) as usize]];
        while value >= 62 {
            value /= 62;
            digits.push(BASE62[(value % 62) as usize]);
        }
        std::iter::once('b')
            .chain(digits.into_iter().rev().map(char::from))
            .collect()
    }

    pub fn decode(code: &str) -> Option<Self> {
        let code = code.trim();
        let count = match code.as_bytes().first()? {
            b'a' => 8,
            b'b' => 10,
            _ => return None,
        };
        let digits = code.get(1..)?;
        if digits.is_empty() || digits.len() > 9 || (digits.len() > 1 && digits.starts_with('0')) {
            return None;
        }
        let mut value = digits.bytes().try_fold(0_u64, |value, byte| {
            let digit = BASE62.iter().position(|&entry| entry == byte)?;
            Some(value * 62 + digit as u64)
        })?;
        let mut preset = Self::default();
        for &field in &Field::PACKED[..count] {
            let index = (value & ((1 << field.bits()) - 1)) as usize;
            field.options().get(index)?;
            preset.0[field as usize] = index;
            value >>= field.bits();
        }
        if value != 0 {
            return None;
        }
        if preset.translucent_menu() {
            preset.set(Field::MenuAccent, "subtle");
        }
        if count == 8 {
            let chart = match preset.choice(Field::Theme).0 {
                "neutral" => "blue",
                "stone" => "lime",
                "zinc" => "amber",
                "mauve" => "emerald",
                "olive" => "violet",
                "mist" => "rose",
                "taupe" => "cyan",
                other => other,
            };
            preset.set(Field::ChartColor, chart);
        }
        [Field::BaseColor, Field::Theme, Field::ChartColor]
            .into_iter()
            .all(|field| preset.available(field, preset.choice(field).0))
            .then_some(preset)
    }

    pub fn theme(self) -> Value {
        let base = self.choice(Field::BaseColor).0;
        let accent = self.choice(Field::Theme).0;
        let chart = self.choice(Field::ChartColor).0;
        let radius = ["", "0px", "0.45rem", "0.625rem", "0.875rem"][self.0[Field::Radius as usize]];
        let vars = |mode: &str| {
            let mut vars = THEMES[base][mode]
                .as_object()
                .expect("base has both appearances")
                .clone();
            vars.extend(
                THEMES[accent][mode]
                    .as_object()
                    .expect("theme has both appearances")
                    .clone(),
            );
            for i in 1..=5 {
                let key = format!("chart-{i}");
                if let Some(value) = THEMES[chart][mode].get(&key) {
                    vars.insert(key, value.clone());
                }
            }
            if self.choice(Field::MenuAccent).0 == "bold" {
                vars.insert("accent".into(), vars["primary"].clone());
                vars.insert(
                    "accent-foreground".into(),
                    vars["primary-foreground"].clone(),
                );
            }
            if !radius.is_empty() {
                vars.insert("radius".into(), radius.into());
            }
            vars
        };
        let body = self.choice(Field::Font).1;
        let heading = self.choice(Field::Heading);
        json!({"cssVars": {
            "theme": {"font-sans": body, "font-heading": if heading.0 == "inherit" { body } else { heading.1 }},
            "light": vars("light"), "dark": vars("dark")
        }})
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_shadcn_codes_and_rejects_untrusted_input() {
        assert_eq!(Preset::default().encode(), "b0");
        let mut stone = Preset::default();
        stone.set(Field::BaseColor, "stone");
        assert_eq!(stone.choice(Field::Theme).0, "stone");
        assert_eq!(stone.choice(Field::ChartColor).0, "stone");
        assert_eq!(Preset::decode(&stone.encode()), Some(stone));
        assert_eq!(
            Preset::decode("a0").unwrap().choice(Field::ChartColor).0,
            "blue"
        );
        assert_eq!(Preset::decode("b2D0wqNxT").unwrap().encode(), "b2D0wqNxT");
        for invalid in [
            "b",
            "b00",
            "bzzzzzzzzz",
            "bzzzzzzzzzz",
            "b0?rtl=true",
            "--preset b0",
            "javascript:0",
        ] {
            assert!(Preset::decode(invalid).is_none(), "{invalid}");
        }
    }

    #[test]
    fn translucent_menus_use_the_subtle_accent_even_for_older_codes() {
        for menu in ["default-translucent", "inverted-translucent"] {
            let mut preset = Preset::default();
            preset.set(Field::MenuAccent, "bold");
            preset.set(Field::MenuColor, menu);
            preset.set(Field::MenuAccent, "bold");
            assert_eq!(preset.choice(Field::MenuAccent).0, "subtle");
        }
        assert_eq!(Preset::decode("bA").unwrap().encode(), "b2");
        assert_eq!(Preset::decode("bB").unwrap().encode(), "b3");
    }

    #[test]
    fn grouped_pickers_keep_all_canonical_options() {
        for field in [
            Field::Font,
            Field::Heading,
            Field::Style,
            Field::IconLibrary,
        ] {
            let mut displayed: Vec<_> = field
                .picker_groups()
                .iter()
                .flat_map(|(_, keys)| keys.iter().copied())
                .collect();
            if matches!(field, Field::Heading) {
                displayed.push("inherit");
            }
            let mut canonical: Vec<_> = field.options().iter().map(|&(key, _)| key).collect();
            displayed.sort_unstable();
            canonical.sort_unstable();
            assert_eq!(displayed, canonical);
        }
    }

    #[test]
    fn every_option_round_trips_and_color_values_are_available() {
        for field in Field::PACKED {
            for &(key, _) in field.options() {
                let mut preset = Preset::default();
                if !preset.available(field, key) {
                    continue;
                }
                preset.set(field, key);
                assert_eq!(Preset::decode(&preset.encode()), Some(preset));
                let theme = preset.theme();
                for mode in ["light", "dark"] {
                    for token in ["background", "foreground", "primary", "chart-1", "chart-5"] {
                        assert!(
                            theme["cssVars"][mode][token].is_string(),
                            "{key} {mode} {token}"
                        );
                    }
                }
            }
        }
    }
}
