package com.nshfoundation.baseline.inputprobe;

import android.app.Activity;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.content.Context;
import android.graphics.Bitmap;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.MotionEvent;

import java.io.IOException;
import java.io.OutputStream;

/** Inject one touchscreen stream into the currently focused emulator window. */
public final class TouchProbe extends Instrumentation {
    private static final int MOVE_STEPS = 10;
    private static final int DRAWER_QUIET_DWELL_MS = 600;
    private static final int DRAWER_CAPTURE_GAP_MS = 120;
    private Bundle arguments;

    @Override
    public void onCreate(Bundle arguments) {
        super.onCreate(arguments);
        this.arguments = arguments;
        start();
    }

    @Override
    public void onStart() {
        Bundle result = new Bundle();
        Bitmap heldDisplay = null;
        Bitmap plateauDisplay = null;
        try {
            int x = Integer.parseInt(arguments.getString("x"));
            int y = Integer.parseInt(arguments.getString("y"));
            int dx = Integer.parseInt(arguments.getString("dx"));
            int dy = Integer.parseInt(arguments.getString("dy", "0"));
            String end = arguments.getString("end", "cancel");
            int terminalAction = switch (end) {
                case "cancel", "no-move" -> MotionEvent.ACTION_CANCEL;
                case "up" -> MotionEvent.ACTION_UP;
                default -> throw new IllegalArgumentException("Expected cancel, up, or no-move");
            };
            if (x < 0 || y < 0 || x + dx < 0 || y + dy < 0 || (dx == 0) == (dy == 0)) {
                throw new IllegalArgumentException("Expected display pixels and a nonzero move on exactly one axis");
            }
            String heldFile = arguments.getString("heldFile");
            String plateauFile = arguments.getString("plateauFile");
            if (plateauFile != null && (heldFile == null || heldFile.equals(plateauFile) || dy <= 0 || end.equals("no-move"))) {
                throw new IllegalArgumentException("Expected a moving Drawer hold with two screenshot paths");
            }
            UiAutomation automation = getUiAutomation(UiAutomation.FLAG_DONT_USE_ACCESSIBILITY);
            long downTime = SystemClock.uptimeMillis();
            inject(automation, downTime, downTime, MotionEvent.ACTION_DOWN, x, y);
            long holdMs = 450;
            if (end.equals("no-move")) {
                SystemClock.sleep(16L * MOVE_STEPS);
            } else {
                for (int step = 1; step <= MOVE_STEPS; step++) {
                    SystemClock.sleep(16);
                    float progress = (float) step / MOVE_STEPS;
                    inject(automation, downTime, SystemClock.uptimeMillis(), MotionEvent.ACTION_MOVE,
                           x + dx * progress, y + dy * progress);
                }
                x += dx;
                y += dy;
            }
            if (plateauFile != null) {
                SystemClock.sleep(DRAWER_QUIET_DWELL_MS);
                long holdUntil = SystemClock.uptimeMillis() + holdMs;
                heldDisplay = takeHeldDisplay(automation, result, "held");
                if (heldDisplay != null) {
                    // Persist the primary witness before the supplemental call.
                    saveHeldDisplay(heldDisplay, heldFile, result, "held");
                }
                SystemClock.sleep(DRAWER_CAPTURE_GAP_MS);
                plateauDisplay = takeHeldDisplay(automation, result, "plateau");
                holdMs = Math.max(0, holdUntil - SystemClock.uptimeMillis());
            } else if (heldFile != null) {
                long holdUntil = SystemClock.uptimeMillis() + holdMs;
                heldDisplay = takeHeldDisplay(automation, result, "held");
                holdMs = Math.max(0, holdUntil - SystemClock.uptimeMillis());
            }
            SystemClock.sleep(holdMs);
            inject(automation, downTime, SystemClock.uptimeMillis(), terminalAction, x, y);
            if (plateauFile != null) {
                if (plateauDisplay != null) saveHeldDisplay(plateauDisplay, plateauFile, result, "plateau");
            } else if (heldDisplay != null) {
                // Save only after the terminal event, so encoding cannot delay input.
                saveHeldDisplay(heldDisplay, heldFile, result, "held");
            }
            result.putString("result", end);
            finish(Activity.RESULT_OK, result);
        } catch (RuntimeException error) {
            result.putString("error", error.toString());
            finish(Activity.RESULT_CANCELED, result);
        } finally {
            if (heldDisplay != null) heldDisplay.recycle();
            if (plateauDisplay != null) plateauDisplay.recycle();
        }
    }

    private Bitmap takeHeldDisplay(UiAutomation automation, Bundle result, String prefix) {
        result.putLong(prefix + "CaptureStartBootNs", SystemClock.elapsedRealtimeNanos());
        try {
            Bitmap screenshot = automation.takeScreenshot();
            if (screenshot == null) result.putString(prefix + "CaptureError", "Display screenshot unavailable");
            return screenshot;
        } catch (RuntimeException error) {
            result.putString(prefix + "CaptureError", error.toString());
            return null;
        } finally {
            result.putLong(prefix + "CaptureEndBootNs", SystemClock.elapsedRealtimeNanos());
        }
    }

    private void saveHeldDisplay(Bitmap heldDisplay, String name, Bundle result, String prefix) {
        try (OutputStream png = getTargetContext().openFileOutput(name, Context.MODE_PRIVATE)) {
            if (!heldDisplay.compress(Bitmap.CompressFormat.PNG, 100, png)) {
                throw new IOException("Unable to encode display screenshot");
            }
        } catch (IOException | RuntimeException error) {
            result.putString(prefix + "CaptureError", error.toString());
            return;
        }
        result.putString(prefix + "File", name);
    }

    private void inject(UiAutomation automation, long downTime, long eventTime, int action,
                        float x, float y) {
        MotionEvent.PointerProperties finger = new MotionEvent.PointerProperties();
        finger.id = 0;
        finger.toolType = MotionEvent.TOOL_TYPE_FINGER;
        MotionEvent.PointerCoords coordinates = new MotionEvent.PointerCoords();
        coordinates.x = x;
        coordinates.y = y;
        coordinates.pressure = action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL ? 0 : 1;
        coordinates.size = 1;
        MotionEvent event = MotionEvent.obtain(downTime, eventTime, action, 1,
            new MotionEvent.PointerProperties[]{finger}, new MotionEvent.PointerCoords[]{coordinates},
            0, 0, 1, 1, 0, 0, InputDevice.SOURCE_TOUCHSCREEN, 0);
        try {
            if (!automation.injectInputEvent(event, true)) {
                throw new IllegalStateException("Android rejected action " + action);
            }
            Bundle status = new Bundle();
            status.putLong("downTimeMs", downTime);
            status.putLong("eventTimeMs", eventTime);
            status.putInt("action", action);
            status.putFloat("x", x);
            status.putFloat("y", y);
            sendStatus(1, status);
        } finally {
            event.recycle();
        }
    }
}
