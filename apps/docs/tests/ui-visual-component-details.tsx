import { colorScheme, host, mount, setColorScheme, View } from "nsh";
import {
  AspectRatioExample, Avatar, ButtonGroupExample, DirectionExample, EmptyExample,
  GalleryVariant, ItemExample, KbdExample, LabelExample, NativeSelectExample, NavigationMenuExample,
  PaginationExample, SeparatorExample, SidebarExample, SkeletonExample, SpinnerExample,
} from "nsh-foundation/native";

const examples = {
  "field-input-initial": () => <GalleryVariant variant="variant_field_input" />,
  "code-block-line-numbers": () => <GalleryVariant variant="variant_code_block_line_numbers" />,
  "data-table-page-two": () => <GalleryVariant variant="baseline_data_table_pagination" />,
  "calendar-booked-date": () => <GalleryVariant variant="baseline_calendar_booked" />,
  "date-picker-input-selected": () => <GalleryVariant variant="variant_date_picker_input" />,
  "alert-destructive": () => <GalleryVariant variant="variant_alert_destructive" />,
  "badge-variants": () => <GalleryVariant variant="variant_badge_variants" />,
  "breadcrumb-basic": () => <GalleryVariant variant="variant_breadcrumb_basic" />,
  "card-small": () => <GalleryVariant variant="variant_card_small" />,
  "kbd-demo": () => <KbdExample />,
  "separator-demo": () => <SeparatorExample />,
  "button-group-compact": () => <ButtonGroupExample />,
  "item-outline-initial": () => <ItemExample />,
  "label-terms-unchecked": () => <LabelExample />,
  "native-select-status-placeholder": () => <NativeSelectExample />,
  "pagination-page-two": () => <PaginationExample />,
  "skeleton-person-static": () => <SkeletonExample />,
  "chart-mobile-series": () => <GalleryVariant variant="baseline_chart_mobile_series" />,
  "direction-arabic-rtl": () => <DirectionExample />,
  "message-scroller-opening-start": () => <GalleryVariant variant={host.params.androidMessageScroller === "true" || host.params.iosMessageScroller === "true"
    ? "baseline_message_scroller_opening_start" : "variant_message_scroller_opening_saved_threads"} />,
  "questionnaire-multiple-selected": () => <GalleryVariant variant="variant_questionnaire_multiple_selection" />,
  "attachment-upload-cancelled": () => <GalleryVariant variant="variant_attachment_states" />,
  "bubble-opposite-alignment": () => <GalleryVariant variant="variant_bubble_alignment" />,
  "marker-variants": () => <GalleryVariant variant="variant_marker_variants" />,
  "message-header-footer": () => <GalleryVariant variant="variant_message_header_and_footer" />,
  "trace-disclosure-open": () => <GalleryVariant variant="variant_trace_collapsible" />,
  "aspect-ratio-landscape": () => <AspectRatioExample />,
  "avatar-initials": () => <Avatar name="Ada Lovelace" fallback="AL" />,
  "empty-projects": () => <EmptyExample />,
  // The native static runner sets reduced motion, so Spinner shows its intentional resting pose.
  "spinner-payment-reduced": () => <SpinnerExample />,
  "table-footer-initial": () => <GalleryVariant variant="variant_table_footer" />,
  "typography-heading-two": () => <GalleryVariant variant="variant_typography_h2" />,
  "navigation-menu-getting-started-open": () => <NavigationMenuExample />,
  "resizable-handle-dragged": () => <GalleryVariant variant={host.params.androidResizable === "true"
    || host.params.iosResizable === "true"
    ? "baseline_resizable_handle" : "variant_resizable_handle"} />,
  "sidebar-icon-rail-collapsed": () => <SidebarExample />,
  "sidebar-mobile-sheet-open": () => <SidebarExample />,
};

const state = host.params.state as keyof typeof examples;
const theme = host.params.theme;
if (!Object.hasOwn(examples, state) || (theme !== "light" && theme !== "dark")) {
  throw new Error("Select a known component fixture and an explicit light or dark theme");
}
const Example = examples[state];
setColorScheme(theme);
mount(() => (
  <View class="flex-1 items-center justify-center bg-background p-4 text-foreground"
    testID={`visual-details-${state}-${colorScheme()}`}>
    <View class="absolute left-4 top-4 h-4 w-4" testID="visual-details-pointer-corner" />
    <Example />
  </View>
));
