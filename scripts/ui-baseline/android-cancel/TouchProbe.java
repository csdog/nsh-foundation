package com.nshfoundation.baseline.inputprobe;

import android.app.Activity;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.MotionEvent;

/** Inject one touchscreen stream into the currently focused emulator window. */
public final class TouchProbe extends Instrumentation {
    private static final int MOVE_STEPS = 10;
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
        try {
            int x = Integer.parseInt(arguments.getString("x"));
            int y = Integer.parseInt(arguments.getString("y"));
            int dx = Integer.parseInt(arguments.getString("dx"));
            String end = arguments.getString("end", "cancel");
            int terminalAction = switch (end) {
                case "cancel", "no-move" -> MotionEvent.ACTION_CANCEL;
                case "up" -> MotionEvent.ACTION_UP;
                default -> throw new IllegalArgumentException("Expected cancel, up, or no-move");
            };
            if (x < 0 || y < 0 || x + dx < 0 || dx == 0) {
                throw new IllegalArgumentException("Expected display pixels and a nonzero horizontal move");
            }
            UiAutomation automation = getUiAutomation(UiAutomation.FLAG_DONT_USE_ACCESSIBILITY);
            long downTime = SystemClock.uptimeMillis();
            inject(automation, downTime, downTime, MotionEvent.ACTION_DOWN, x, y);
            if (end.equals("no-move")) {
                SystemClock.sleep(16L * MOVE_STEPS);
            } else {
                for (int step = 1; step <= MOVE_STEPS; step++) {
                    SystemClock.sleep(16);
                    inject(automation, downTime, SystemClock.uptimeMillis(), MotionEvent.ACTION_MOVE,
                           x + dx * ((float) step / MOVE_STEPS), y);
                }
                x += dx;
            }
            SystemClock.sleep(450);
            inject(automation, downTime, SystemClock.uptimeMillis(), terminalAction, x, y);
            result.putString("result", end);
            finish(Activity.RESULT_OK, result);
        } catch (RuntimeException error) {
            result.putString("error", error.toString());
            finish(Activity.RESULT_CANCELED, result);
        }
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
