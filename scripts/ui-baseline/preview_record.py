from run import ROOT, Case, capture_native
import json, signal, subprocess as sp, sys, time
from pathlib import Path
platform=sys.argv[1]
out=ROOT/"recording"
out.mkdir(exist_ok=True)
ready=out/"ready.png"
device={"ios":"iPhone 16 Pro Max","android":"emulator-5554","windows":None}[platform]
def run(cmd,**opts):
    proc=sp.Popen(cmd,**opts)
    while not ready.exists():
        if proc.poll() is not None: raise RuntimeError("Example exited before recording")
        time.sleep(.05)
    if platform=="windows":
        from desktop_motion import window_capture
        import ctypes, psutil
        from ctypes import wintypes as wt
        u=ctypes.windll.user32
        u.SetProcessDPIAware()
        candidates=[]
        @ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
        def enum(hwnd,_):
            pid=wt.DWORD()
            u.GetWindowThreadProcessId(wt.HWND(hwnd),ctypes.byref(pid))
            try: name=psutil.Process(pid.value).name().lower()
            except psutil.Error: return True
            if not name.startswith("nsh"): return True
            r=wt.RECT()
            u.GetClientRect(wt.HWND(hwnd),ctypes.byref(r))
            print("NSH",hwnd,name,r.right,r.bottom)
            if (r.right,r.bottom)==(800,600):
                candidates.append(hwnd)
            return True
        u.EnumWindows(enum,0)
        if not candidates: raise RuntimeError("no NSH windows")
        from concurrent.futures import ThreadPoolExecutor
        start=time.monotonic()
        def record(hwnd):
            folder=out/str(hwnd)
            folder.mkdir(exist_ok=True)
            grab=window_capture("windows","",window=hwnd)
            from PIL import ImageChops
            frames=[]; stamps=[]; last=None
            while proc.poll() is None and time.monotonic()-start<17:
                try: frame=grab()
                except Exception as ex:
                    print("capture ended",hwnd,ex)
                    break
                stamp=round((time.monotonic()-start)*1000)
                stamps.append((stamp,time.time()))
                if last is None or ImageChops.difference(last,frame).getbbox() or stamp-prev>500:
                    frames.append((stamp,frame.copy()))
                    last=frame
                    prev=stamp
                time.sleep(.002)
            (folder/"stamps.json").write_text(json.dumps(stamps))
            for stamp,frame in frames: frame.save(folder/f"frame-{stamp:06d}.png",compress_level=2)
        with ThreadPoolExecutor() as pool:
            list(pool.map(record,candidates))
        import shutil,tempfile
        for path in Path(tempfile.gettempdir()).glob("preview-*.csv"): shutil.copy(path,out)
    elif platform=="android":
        adb=["adb","-s",device]
        remote="/sdcard/notes.mp4"
        rec=sp.Popen([*adb,"shell",f"echo $$; exec screenrecord --time-limit 30 --bit-rate 10000000 {remote}"],stdout=sp.PIPE,text=True)
        pid=int(rec.stdout.readline())
        with (out/"gfx.txt").open("wb") as f:
            for i in range(105):
                if proc.poll() is not None:break
                sp.run([*adb,"shell","date +%s%N; cat /proc/uptime; dumpsys gfxinfo com.longbridge.nsh.host framestats; logcat -d -s PreviewFrames:I PreviewMeasure:I"],stdout=f)
                time.sleep(2)
        proc.wait(timeout=100)
        with (out/"android-trace.txt").open("wb") as f:
            sp.run([*adb,"shell","logcat -d -s PreviewFrames:I PreviewMeasure:I"],stdout=f)
        with (out/"gpu.txt").open("wb") as f:
            sp.run([*adb,"shell","dumpsys SurfaceFlinger | grep GLES; wm size; wm density"],stdout=f)
        if rec.poll() is None: sp.run([*adb,"shell","kill","-2",str(pid)])
        rec.wait(timeout=25)
        sp.run([*adb,"pull",remote,str(out/"android.mp4")],check=True)
    else:
        devices=json.loads(sp.check_output(["xcrun","simctl","list","devices","booted","-j"]))["devices"]
        uid=next(d["udid"] for group in devices.values() for d in group if d["name"]==device)
        print("iOS",uid)
        flow=out/"preview.yaml"
        flow.write_text("""appId: com.example.nshfoundation
---
- takeScreenshot: before
- longPressOn:
    point: "50%,48%"
- waitForAnimationToEnd:
    timeout: 3000
- takeScreenshot: menu
- tapOn:
    text: "Pin note"
    optional: true
- waitForAnimationToEnd:
    timeout: 3000
- takeScreenshot: pinned
- tapOn:
    point: "10%,20%"
- longPressOn:
    point: "50%,48%"
- waitForAnimationToEnd:
    timeout: 3000
- takeScreenshot: again
- tapOn:
    point: "50%,40%"
- waitForAnimationToEnd:
    timeout: 3000
- takeScreenshot: after
""")
        rec=sp.Popen(["xcrun","simctl","io",uid,"recordVideo","--codec=h264",str(out/"ios.mov")])
        try:
            time.sleep(2)
            sp.run(["maestro","--device",uid,"test",str(flow)],cwd=out,timeout=260,check=True)
            time.sleep(2)
        finally:
            import shutil
            for path in (Path.home()/"Library/Developer/CoreSimulator/Devices"/uid/"data/Containers/Data/Application").glob("*/tmp/preview-*.csv"): shutil.copy(path,out)
            rec.send_signal(signal.SIGINT)
            rec.wait(timeout=30)
    if proc.wait(timeout=325): raise RuntimeError("native example failed")
for label,size,density in [("full","reset","reset"),("compact","720x1600","280")]:
    out=ROOT/"recording"/label
    out.mkdir(exist_ok=True)
    ready=out/"ready.png"
    sp.run(["adb","shell",f"wm size {size}; wm density {density}"],check=True)
    time.sleep(3)
    sp.run(["bash","scripts/ui-baseline/android-control.sh",label])
    sp.run(["adb","logcat","-c"])
    capture_native(platform,[(Case("preview","/context-menu","Preview","note-trigger"),"","light",ready)],device,motion=True,window_size={} if device else dict(width=800,height=600),command_runner=run)
