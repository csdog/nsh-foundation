package com.nshfoundation.baseline.buttonprobe;

import android.app.Activity;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.MotionEvent;
import java.io.File;

/** Same touchscreen injection as the Carousel probe, with a deadline for the release signal. */
public final class ButtonHoldProbe extends Instrumentation {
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
            int x = Integer.parseInt(arguments.getString("x", "-1"));
            int y = Integer.parseInt(arguments.getString("y", "-1"));
            String release = arguments.getString("release", "");
            String scenario = arguments.getString("scenario", "button");
            boolean slider = scenario.equals("slider-interior");
            if (!slider && !scenario.equals("button")) {
                throw new IllegalArgumentException("Unknown touch probe scenario");
            }
            String marker = slider ? "slider-interior-[a-z0-9_-]+\\.release" : "button-held-[a-z0-9_-]+\\.release";
            if (x < 0 || y < 0 || !release.matches(marker) || (slider && (x != 740 || y != 1200))) {
                throw new IllegalArgumentException("Invalid target or per-contact release path");
            }
            File gate = new File(getTargetContext().getFilesDir(), release);
            gate.getParentFile().mkdirs();
            if (gate.exists()) throw new IllegalStateException("Release gate already exists");
            UiAutomation automation = getUiAutomation(UiAutomation.FLAG_DONT_USE_ACCESSIBILITY);
            if (automation == null) throw new IllegalStateException("Could not connect to UiAutomation");
            long down = SystemClock.uptimeMillis();
            long deadline = down + 2400;
            result.putLong("downMs", down);
            result.putString("release", release);
            long seen = -1;
            int terminalX = x;
            try {
                inject(automation, down, down, MotionEvent.ACTION_DOWN, x, y);
                long downReturned = SystemClock.uptimeMillis();
                result.putLong("downReturnedMs", downReturned);
                Bundle live = new Bundle();
                live.putString("downAccepted", release);
                if (slider) {
                    live.putLong("downMs", down);
                    live.putLong("downReturnedMs", downReturned);
                }
                sendStatus(1, live);
                if (slider) {
                    // The checked managed fixture has a 320pt rail, a 16pt thumb and a 2.625 scale.
                    // 117, 120 and 122px of travel all land inside tick 90, with distinct coordinates.
                    for (int dx = 13; dx <= 104; dx += 13) {
                        SystemClock.sleep(24);
                        requireTime(deadline);
                        sliderMove(automation, release, down, x + dx, y);
                        terminalX = x + dx;
                    }
                    for (int dx : new int[]{117, 120, 122}) {
                        SystemClock.sleep(32);
                        requireTime(deadline);
                        sliderMove(automation, release, down, x + dx, y);
                        terminalX = x + dx;
                    }
                    requireTime(deadline);
                    if (gate.exists()) throw new IllegalStateException("Release marker preceded the Slider endpoint");
                    Bundle endpoint = new Bundle();
                    endpoint.putString("endpointAccepted", release);
                    endpoint.putLong("endpointMs", SystemClock.uptimeMillis());
                    sendStatus(1, endpoint);
                }
                long remaining = deadline - SystemClock.uptimeMillis();
                while (remaining > 0 && !gate.exists()) {
                    SystemClock.sleep(Math.min(5, remaining));
                    remaining = deadline - SystemClock.uptimeMillis();
                }
                if (gate.exists()) seen = SystemClock.uptimeMillis();
                remaining = Math.min(deadline, downReturned + 600) - SystemClock.uptimeMillis();
                if (remaining > 0) SystemClock.sleep(remaining);
            } finally {
                long up = SystemClock.uptimeMillis();
                int action = slider && (seen < 0 || seen >= deadline)
                    ? MotionEvent.ACTION_CANCEL : MotionEvent.ACTION_UP;
                inject(automation, down, up, action, terminalX, y);
                if (slider) {
                    result.putInt("terminalAction", action);
                    result.putInt("terminalX", terminalX);
                    result.putInt("terminalY", y);
                    result.putLong("terminalReturnedMs", SystemClock.uptimeMillis());
                }
                result.putLong("upMs", up);
                gate.delete();
            }
            if (seen < down || seen >= deadline || result.getLong("upMs") > deadline) {
                throw new IllegalStateException("App screenshots did not authorize release before timeout");
            }
            result.putLong("releaseSeenMs", seen);
            finish(Activity.RESULT_OK, result);
        } catch (Exception error) {
            result.putString("probeFailure", error.toString());
            finish(Activity.RESULT_CANCELED, result);
        }
    }

    private void requireTime(long deadline) {
        if (SystemClock.uptimeMillis() >= deadline) throw new IllegalStateException("Slider contact deadline elapsed");
    }

    private void sliderMove(UiAutomation automation, String release, long down, int x, int y) {
        long time = SystemClock.uptimeMillis();
        inject(automation, down, time, MotionEvent.ACTION_MOVE, x, y);
        Bundle move = new Bundle();
        move.putString("moveContact", release);
        move.putLong("moveMs", time);
        move.putInt("moveX", x);
        move.putInt("moveY", y);
        sendStatus(1, move);
    }

    private void inject(UiAutomation automation, long down, long time, int action, int x, int y) {
        MotionEvent.PointerProperties finger = new MotionEvent.PointerProperties();
        finger.id = 0;
        finger.toolType = MotionEvent.TOOL_TYPE_FINGER;
        MotionEvent.PointerCoords point = new MotionEvent.PointerCoords();
        point.x = x;
        point.y = y;
        point.pressure = action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_MOVE ? 1 : 0;
        point.size = 1;
        MotionEvent event = MotionEvent.obtain(down, time, action, 1,
            new MotionEvent.PointerProperties[]{finger}, new MotionEvent.PointerCoords[]{point},
            0, 0, 1, 1, 0, 0, InputDevice.SOURCE_TOUCHSCREEN, 0);
        try {
            if (!automation.injectInputEvent(event, true)) {
                throw new IllegalStateException("Android rejected action " + action);
            }
        } finally {
            event.recycle();
        }
    }
}
