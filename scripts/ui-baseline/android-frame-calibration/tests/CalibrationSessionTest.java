package com.longbridge.nsh;

public final class CalibrationSessionTest {
    private static void check(boolean valid, String data, String url) {
        if (CalibrationTag.isStockTestSession(data, url) != valid) {
            throw new AssertionError(data + " " + url);
        }
    }

    public static void main(String[] args) {
        String endpoint = "ws://127.0.0.1:49152/ws";
        check(true, "app-0", endpoint);
        check(true, "app-18446744073709551615", "ws://127.0.0.1:65535/ws");
        for (String data : new String[] {
                null, "app-00", "app--1", "app-2/..", "app-2\n", "app-18446744073709551616"
        }) {
            check(false, data, endpoint);
        }
        for (String url : new String[] {
                null, "ws://127.0.0.1:8790", "ws://localhost:49152/ws", "wss://127.0.0.1:49152/ws",
                "ws://127.0.0.1:0/ws", "ws://127.0.0.1:65536/ws", "ws://127.0.0.1:049152/ws",
                "ws://127.0.0.1:49152/ws?nonce=a", "ws://127.0.0.1:49152/ws#fragment",
                "ws://127.0.0.1:49152/ws/", "ws://127.0.0.1:49152/@/ws"
        }) {
            check(false, "app-1", url);
        }
        String nonce = "00000000000000ab";
        long parsed = CalibrationTag.parseNonce(nonce);
        if (parsed != 0xab || !CalibrationTag.formatNonce(parsed).equals(nonce)) {
            throw new AssertionError("lost leading zeros in nonce");
        }
        if (!CalibrationTag.formatNonce(CalibrationTag.parseNonce("fb67bbde4a096a3f")).equals("fb67bbde4a096a3f")) {
            throw new AssertionError("changed unsigned nonce");
        }
        for (String invalid : new String[] { null, "ab", "00000000000000AB", "0000000000000000", nonce + "\n" }) {
            if (CalibrationTag.parseNonce(invalid) != 0) throw new AssertionError("accepted invalid nonce");
        }
    }
}
