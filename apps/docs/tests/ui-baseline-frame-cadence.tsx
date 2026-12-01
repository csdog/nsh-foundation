import { cleanup, mount, signal, Text, View } from "nsh";

function FrameCadenceProbe() {
  const value = signal(0);
  const marked = signal(false);
  let pending: number | undefined;

  const start = () => {
    if (pending !== undefined) cancelAnimationFrame(pending);
    marked.set(false);
    value.set(0);
    let frames = 0;
    let started: number | undefined;
    const paint = (now: number) => {
      started ??= now;
      frames += 1;
      value.set(frames & 255);
      pending = now - started < 1600 && frames < 240 ? requestAnimationFrame(paint) : undefined;
    };
    pending = requestAnimationFrame(paint);
  };
  cleanup(() => { if (pending !== undefined) cancelAnimationFrame(pending); });

  // The decoder reads black, eight binary cells, even parity, and white.
  const counter = Array.from({ length: 8 }, (_, i) => () => (value() >> (7 - i)) & 1);
  const parity = () => counter.reduce((bit, read) => bit ^ read(), 0);
  const cells = [() => 0, ...counter, parity, () => 1];

  return (
    <View testID="frame-cadence-viewport" style={{ flex: 1, backgroundColor: "#d4d4d4", padding: 24 }}>
      <View
        testID="frame-cadence-event"
        role="button"
        style={{ padding: 12, flexDirection: "row", gap: 8, backgroundColor: "#ffffff" }}
        onPressDown={start}
        onLongPress={() => marked.set(true)}
      >
        <View testID="frame-cadence-swatch"
          style={{ width: 16, height: 16, backgroundColor: marked() ? "#facc15" : "#ffffff" }} />
        <Text>{marked() ? "Input marked" : "Hold to mark input"}</Text>
      </View>
      <View
        testID="frame-cadence-strip"
        style={{ position: "absolute", left: 12, bottom: 64, flexDirection: "row", pointerEvents: "none" }}
      >
        {cells.map((read, index) => (
          <View testID={`frame-cadence-cell-${index}`}
            style={{ width: 8, height: 20, backgroundColor: read() ? "#ffffff" : "#000000" }} />
        ))}
      </View>
    </View>
  );
}

mount(FrameCadenceProbe);
