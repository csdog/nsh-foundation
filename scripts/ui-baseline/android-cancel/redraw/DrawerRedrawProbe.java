package com.longbridge.nsh;

import android.os.Build;
import android.os.IBinder;
import android.os.Process;
import android.os.SystemClock;
import android.system.Os;
import android.util.Log;
import android.view.Display;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewTreeObserver;
import android.view.WindowInsets;

/** Diagnostic Java runtime only. Observe input after the ordinary modal dispatch. */
final class DrawerRedrawProbe {
    private static final String TAG = "NshDrawerRedraw";
    private static final int STEPS = 10;
    private static final int SWIPE_PIXELS = 472;
    private static final int FIRST_MS = 550;
    private static final int STOP_MS = 950;
    private static final int STEP_MS = 50;

    private final Mounter mounter;
    private final String nonce;
    private final Runnable redraw = this::redraw;
    private final Runnable expire = this::reset;
    private View decor;
    private View panel;
    private View handle;
    private IBinder token;
    private ViewTreeObserver observer;
    private Runnable commit;
    private long downTime;
    private long deadline;
    private float downX;
    private float downY;
    private int moves;
    private int requests;

    DrawerRedrawProbe(Mounter mounter) {
        this.mounter = mounter;
        String value = Os.getenv("NSH_DRAWER_REDRAW_PROBE");
        nonce = Build.VERSION.SDK_INT == 35 && value != null && value.matches("[0-9a-f]{32}") ? value : null;
    }

    void observe(View window, MotionEvent event) {
        if (nonce == null) return;
        try {
            inspect(window, event);
        } catch (RuntimeException error) {
            reset();
            Log.w(TAG, "Diagnostic could not observe the Drawer", error);
        }
    }

    private void inspect(View window, MotionEvent event) {
        int action = event.getActionMasked();
        if (action == MotionEvent.ACTION_DOWN) {
            reset();
            if (event.getPointerCount() != 1 || !event.isFromSource(InputDevice.SOURCE_TOUCHSCREEN)
                    || window == null || !window.isAttachedToWindow() || !window.hasWindowFocus()
                    || !window.isHardwareAccelerated() || window.getDisplay() == null
                    || window.getDisplay().getDisplayId() != Display.DEFAULT_DISPLAY
                    || window.getResources().getDisplayMetrics().densityDpi != 420) return;
            decor = window;
            token = window.getWindowToken();
            panel = mounter.drawerRedrawNode(window, "drawer-panel");
            handle = panel == null ? null : mounter.drawerRedrawNode(panel, "drawer-swipe-handle");
            downTime = event.getDownTime();
            downX = event.getRawX();
            downY = event.getRawY();
            if (ownsWindow() && insideHandle()) {
                recordStatusBarInsets();
            } else {
                reset();
            }
            return;
        }

        if (decor == null) return;
        if (action != MotionEvent.ACTION_MOVE || deadline != 0 || event.getDownTime() != downTime
                || event.getPointerCount() != 1 || !event.isFromSource(InputDevice.SOURCE_TOUCHSCREEN)
                || !ownsWindow() || Math.abs(event.getRawX() - downX) > 1
                || Math.abs(event.getRawY() - downY - (SWIPE_PIXELS * (moves + 1) / (float) STEPS)) > 1) {
            reset();
            return;
        }
        if (++moves == STEPS) {
            long now = SystemClock.uptimeMillis();
            long eventTime = event.getEventTime();
            if (eventTime < downTime || eventTime > now || now - eventTime >= FIRST_MS) {
                reset();
                return;
            }
            // The injector starts its quiet hold after this dispatch finishes.
            deadline = now + STOP_MS;
            log("armed", 0);
            decor.postDelayed(redraw, FIRST_MS);
            decor.postDelayed(expire, STOP_MS);
        }
    }

    private void recordStatusBarInsets() {
        WindowInsets insets = decor.getRootWindowInsets();
        if (insets == null) return;
        int bars = WindowInsets.Type.statusBars();
        int cutoutTop = insets.getDisplayCutout() == null ? 0 : insets.getDisplayCutout().getSafeInsetTop();
        Log.i(TAG, "nonce=" + nonce + " pid=" + Process.myPid() + " dialog="
                + System.identityHashCode(decor) + " down=" + downTime
                + " statusBarsVisible=" + insets.isVisible(bars) + " statusBarsTop=" + insets.getInsets(bars).top
                + " statusBarsStableTop=" + insets.getInsetsIgnoringVisibility(bars).top + " cutoutTop=" + cutoutTop);
    }

    private boolean ownsWindow() {
        return decor != null && token != null && decor.isAttachedToWindow() && decor.hasWindowFocus()
                && decor.getWindowToken() == token && mounter.topModalWindow() == decor
                && panel != null && panel.isShown() && panel.getWindowToken() == token
                && handle != null && handle.isShown() && handle.getWindowToken() == token
                && mounter.drawerRedrawNode(decor, "drawer-panel") == panel
                && mounter.drawerRedrawNode(panel, "drawer-swipe-handle") == handle;
    }

    private boolean insideHandle() {
        int[] location = new int[2];
        handle.getLocationOnScreen(location);
        return location[0] <= downX && downX < location[0] + handle.getWidth()
                && location[1] <= downY && downY < location[1] + handle.getHeight();
    }

    private void redraw() {
        try {
            if (!ownsWindow() || SystemClock.uptimeMillis() >= deadline) {
                reset();
                return;
            }
            int request = ++requests;
            if (commit == null) {
                observer = decor.getViewTreeObserver();
                View requestWindow = decor;
                long requestDown = downTime;
                commit = new Runnable() {
                    @Override public void run() {
                        if (commit != this) return;
                        commit = null;
                        observer = null;
                        if (decor == requestWindow && downTime == requestDown && ownsWindow()
                                && SystemClock.uptimeMillis() < deadline) log("commit-callback", request);
                    }
                };
                observer.registerFrameCommitCallback(commit);
            }
            // Repaint the existing view. No new pixels, input, layout or state are supplied.
            log("invalidate", request);
            panel.invalidate();
            if (request < (STOP_MS - FIRST_MS) / STEP_MS) decor.postDelayed(redraw, STEP_MS);
        } catch (RuntimeException error) {
            reset();
            Log.w(TAG, "Diagnostic redraw stopped", error);
        }
    }

    private void log(String phase, int request) {
        Log.i(TAG, "nonce=" + nonce + " pid=" + Process.myPid() + " dialog="
                + System.identityHashCode(decor) + " down_uptime_ms=" + downTime
                + " boot_ns=" + SystemClock.elapsedRealtimeNanos() + " phase=" + phase + " request=" + request);
    }

    void reset() {
        if (decor != null) {
            decor.removeCallbacks(redraw);
            decor.removeCallbacks(expire);
        }
        if (commit != null && observer.isAlive()) observer.unregisterFrameCommitCallback(commit);
        observer = null;
        commit = null;
        decor = null;
        panel = null;
        handle = null;
        token = null;
        deadline = 0;
        moves = 0;
        requests = 0;
    }
}
