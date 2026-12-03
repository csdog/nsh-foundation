"""Read the independent flip-model color control's DXGI present statistics."""

import csv


COLUMNS = ("before_qpc", "after_qpc", "hresult", "present_id", "present_refresh", "sync_refresh", "sync_qpc")
DISJOINT = 0x887A000B


def correlate_present_statistics(path, calls, desktop, period, destroyed, control, frequency):
    if path.stat().st_size > 64 * 1024:
        raise ValueError("DXGI statistics exceed their byte budget")
    lines = path.read_text(encoding="ascii").splitlines()
    owner = f'# pid={control["pid"]} hwnd={control["hwnd"]} qpc_hz={frequency}'
    if (not 4 <= len(lines) <= 515 or lines[0] != owner or lines[1] != ",".join(COLUMNS)
            or lines[-1] != "# complete"):
        raise ValueError("Missing or incomplete original DXGI statistics")
    ids = [call["present_id"] for call in calls]
    if (len(ids) != 16 or ids[0] <= 0 or ids != list(range(ids[0], ids[0] + 16))
            or any(call["present_id_hresult"] for call in calls)):
        raise ValueError("Present IDs do not identify sixteen successful indexed submissions")
    indexed = dict(zip(ids, calls))
    observed = {}
    last_query = last_id = last_refresh = last_projection = 0
    guard = period // 4
    for index, fields in enumerate(csv.reader(lines[2:-1])):
        if len(fields) != len(COLUMNS):
            raise ValueError("Invalid original DXGI statistics row")
        before, after, status, present_id, refresh, sync_refresh, sync_qpc = map(int, fields)
        if not 0 <= last_query <= before <= after < destroyed:
            raise ValueError("DXGI statistics are out of query order or control lifetime")
        last_query = after
        if (status & 0xffffffff) == DISJOINT and index == 0:
            continue
        if status:
            raise ValueError("DXGI statistics returned an error or changed sequence")
        if present_id == 0 and not last_id:
            continue
        call = indexed.get(present_id)
        if call is None or not min(refresh, sync_refresh, sync_qpc) > 0:
            raise ValueError("An original DXGI query has no identifiable present")
        projection = sync_qpc + (refresh - sync_refresh) * period
        if not call["before_qpc"] <= projection <= min(after + guard, destroyed - 1):
            raise ValueError("Projected DXGI refresh is outside its causal QPC bounds")
        if present_id == last_id:
            if refresh != last_refresh or abs(projection - last_projection) > guard:
                raise ValueError("Repeated queries disagree on one original present")
            continue
        if not (present_id > last_id and refresh > last_refresh and projection > last_projection):
            raise ValueError("Distinct original DXGI presents are out of order")
        observed[call["color_index"]] = {"present_id": present_id, "present_refresh": refresh,
                                         "projected_qpc": projection, "query_qpc": [before, after]}
        last_id, last_refresh, last_projection = present_id, refresh, projection

    visible = {row["color_index"]: row for row in desktop}
    if len(visible) != len(desktop):
        raise ValueError("Original desktop color repeats ambiguously")
    anchors = {}
    for color in sorted(visible.keys() & observed.keys()):
        row = visible[color]
        delta = row["last_present_qpc"] - observed[color]["projected_qpc"]
        if abs(delta) > guard:
            raise ValueError("Original desktop colors disagree with the DXGI QPC projection")
        if row["accumulated_frames"] == 1:
            anchors[color] = delta

    # A count jump cannot prove absence. A missing-color receipt needs two
    # actual color anchors, consecutive refresh counts, and local 64 Hz submits.
    gaps = []
    anchor_colors = list(anchors)
    for lower, upper in zip(anchor_colors, anchor_colors[1:]):
        window = list(range(lower, upper + 1))
        if upper == lower + 1 or any(color not in observed for color in window):
            continue
        arrivals = [calls[color]["before_qpc"] for color in window]
        if (any(abs(right - left - period) > guard for left, right in zip(arrivals, arrivals[1:]))
                or any(8 * (calls[color]["before_qpc"] - calls[color]["deadline_qpc"]) > period
                       for color in window)):
            continue
        refreshes = [observed[color]["present_refresh"] for color in window]
        projections = [observed[color]["projected_qpc"] for color in window]
        if (refreshes != list(range(refreshes[0], refreshes[0] + len(window)))
                or any(abs(b - a - period) > guard for a, b in zip(projections, projections[1:]))):
            continue
        gaps.extend(color for color in window[1:-1] if color not in visible)
    return {"status": "missing-desktop-color-has-dxgi-receipt" if gaps else "inconclusive",
            "desktop_anchor_residual_qpc": anchors, "original_statistics": path.name,
            "recorded_swap_chain_presents": observed, "missing_desktop_colors_with_receipts": gaps}
