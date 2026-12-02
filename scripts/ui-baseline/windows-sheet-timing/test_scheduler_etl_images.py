"""Synthetic ETL image lifetimes for offline Windows Sheet stack attribution."""

from audit_scheduler_etl import ImageEvent, resolve_stack_image


def check(events, qpc, expected, *, pid=12, base=0x1000, addr=0x1020):
    assert resolve_stack_image(addr, qpc, 12, {(pid, base): events}) == expected


load = ImageEvent(20, 10, 0x100, "first.dll")
unload = ImageEvent(30, 2, 0x100, "first.dll")
remap = ImageEvent(40, 10, 0x100, "second.dll")
check([load, unload, remap], 19, "0x1020")
check([load, unload, remap], 20, "candidate: first.dll")
check([load, unload, remap], 21, "first.dll")
check([load, unload, remap], 31, "0x1020")
check([load, unload, remap], 41, "second.dll")
check([unload], 25, "candidate: first.dll")
check([unload], 31, "0x1020")
check([load, ImageEvent(30, 2, 0, "")], 31, "0x1020")
check([ImageEvent(100, 4, 0x100, "rundown.dll")], 21, "candidate: rundown.dll")
check([ImageEvent(100, 4, 0x100, "rundown.dll"), remap], 21, "0x1020")
check([load], 21, "0x1020", pid=27)
check([load, ImageEvent(20, 10, 0x100, "another.dll")], 21, "candidate: another.dll, first.dll")
conflicting_rundown = ImageEvent(25, 4, 0x100, "rundown.dll")
check([load, conflicting_rundown], 24, "first.dll")
check([load, conflicting_rundown], 25, "candidate: first.dll, rundown.dll")
check([load, conflicting_rundown], 26, "candidate: first.dll, rundown.dll")
check([load, ImageEvent(25, 3, 0x100, "First.dll")], 25, "first.dll")
assert resolve_stack_image(0x1020, 21, 12, {
    (12, 0x1000): [load],
    (12, 0x1010): [ImageEvent(15, 10, 0x50, "overlap.dll")],
}) == "candidate: first.dll, overlap.dll"

print("ETL image lifetimes, remapping, rundown, ambiguity and PID scope passed.")
