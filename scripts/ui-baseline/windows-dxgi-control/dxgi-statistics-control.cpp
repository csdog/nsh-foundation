// Standalone visual capability only. The original observer binary is unchanged.
#define wmain original_desktop_stream_entry
#include "wgc-sheet-desktop-stream.cpp"
#include <memory>
#include <dwmapi.h>
#include <dxgi1_3.h>
#undef wmain

namespace capability {
constexpr LONG width = 160, height = 120;
constexpr unsigned samples = 6;
constexpr std::array<std::array<unsigned, 3>, samples> colors{{
    {32, 64, 224}, {192, 48, 96}, {48, 192, 112}, {224, 128, 48}, {80, 160, 240}, {128, 216, 56}
}};
constexpr HRESULT disjoint = DXGI_ERROR_FRAME_STATISTICS_DISJOINT;
using winrt::com_ptr;

void need(bool condition, const char* stage) {
    if (!condition) throw Failure{stage, E_UNEXPECTED};
}

std::int64_t frequency() {
    LARGE_INTEGER rate{};
    need(QueryPerformanceFrequency(&rate) != 0 && rate.QuadPart > 0, "qpc-frequency");
    return rate.QuadPart;
}

void pump() {
    MSG command{};
    while (PeekMessageW(&command, nullptr, 0, 0, PM_REMOVE)) {
        TranslateMessage(&command);
        DispatchMessageW(&command);
    }
}

void await(const std::filesystem::path& file, std::int64_t qpf) {
    const auto deadline = qpc() + 7 * qpf;
    while (!std::filesystem::exists(file)) {
        need(qpc() < deadline, "bounded-host-handshake");
        pump();
        Sleep(5);
    }
}

Geometry owned(HWND window, DWORD pid) {
    DWORD actual{};
    need(IsWindowVisible(window) && !IsIconic(window)
         && GetWindowThreadProcessId(window, &actual) && actual == pid, "window-owner");
    DWORD cloaked{};
    check(DwmGetWindowAttribute(window, DWMWA_CLOAKED, &cloaked, sizeof(cloaked)), "cloak");
    need(!cloaked && GetForegroundWindow() == window, "interactive-owned-foreground");
    const auto monitor = MonitorFromWindow(window, MONITOR_DEFAULTTONULL);
    MONITORINFO info{};
    info.cbSize = sizeof(info);
    RECT client{};
    POINT start{}, end{width, height};
    need(monitor && GetMonitorInfoW(monitor, &info) && GetClientRect(window, &client)
         && client.right == width && client.bottom == height && ClientToScreen(window, &start)
         && ClientToScreen(window, &end) && start.x >= info.rcWork.left && start.y >= info.rcWork.top
         && end.x <= info.rcWork.right && end.y <= info.rcWork.bottom
         && GetSystemMetrics(SM_CMONITORS) == 1 && !GetSystemMetrics(SM_REMOTESESSION),
         "single-local-output-client");
    return {monitor, info.rcMonitor, {start.x, start.y, end.x, end.y}};
}

std::int64_t layout(std::ostream& out, HWND window, DWORD pid, const Geometry& geometry,
                    const DXGI_ADAPTER_DESC1& adapter) {
    const auto qpf = frequency();
    out << "{\"hwnd\":" << reinterpret_cast<std::uintptr_t>(window) << ",\"pid\":" << pid
        << ",\"qpf\":" << qpf << ",\"monitor\":" << reinterpret_cast<std::uintptr_t>(geometry.monitor)
        << ",\"adapter\":[" << adapter.AdapterLuid.HighPart << ',' << adapter.AdapterLuid.LowPart
        << "],\"adapter_flags\":" << adapter.Flags << ",\"desktop\":";
    write_rect(out, geometry.desktop);
    out << ",\"client\":";
    write_rect(out, geometry.client);
    out << ",\"dpi\":" << GetDpiForWindow(window) << "}\n";
    return qpf;
}

void painter(const std::filesystem::path& folder) {
    const auto monitor = MonitorFromPoint(POINT{0, 0}, MONITOR_DEFAULTTOPRIMARY);
    MONITORINFO screen{};
    screen.cbSize = sizeof(screen);
    need(monitor && GetMonitorInfoW(monitor, &screen), "desktop-monitor");
    const auto destroy = [](std::remove_pointer_t<HWND>* window) { DestroyWindow(window); };
    std::unique_ptr<std::remove_pointer_t<HWND>, decltype(destroy)> window(
        CreateWindowExW(WS_EX_TOOLWINDOW, L"STATIC", L"NSH isolated DXGI statistics capability",
                        WS_POPUP | WS_VISIBLE, screen.rcWork.left + 60, screen.rcWork.top + 60,
                        width, height, nullptr, nullptr, GetModuleHandleW(nullptr), nullptr), destroy);
    need(window != nullptr, "create-capability-window");
    ShowWindow(window.get(), SW_SHOW);
    SetForegroundWindow(window.get());
    pump();
    const auto pid = GetCurrentProcessId();
    const auto geometry = owned(window.get(), pid);
    const auto output = output_for(geometry);
    DXGI_ADAPTER_DESC1 adapter{};
    check(output.adapter->GetDesc1(&adapter), "painter-adapter");
    need(!(adapter.Flags & DXGI_ADAPTER_FLAG_SOFTWARE), "software-painter-adapter");
    com_ptr<ID3D11Device> device;
    com_ptr<ID3D11DeviceContext> context;
    check(D3D11CreateDevice(output.adapter.get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                            nullptr, 0, D3D11_SDK_VERSION, device.put(), nullptr, context.put()), "d3d11-hardware");
    com_ptr<IDXGIFactory2> factory;
    check(output.adapter->GetParent(IID_PPV_ARGS(factory.put())), "chain-factory");
    const DXGI_SWAP_CHAIN_DESC1 desc{width, height, DXGI_FORMAT_B8G8R8A8_UNORM, FALSE, {1, 0},
        DXGI_USAGE_RENDER_TARGET_OUTPUT, 2, DXGI_SCALING_NONE, DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL,
        DXGI_ALPHA_MODE_IGNORE, DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT};
    com_ptr<IDXGISwapChain1> chain;
    check(factory->CreateSwapChainForHwnd(device.get(), window.get(), &desc, nullptr, nullptr, chain.put()),
          "hwnd-flip-sequential");
    check(chain.as<IDXGISwapChain2>()->SetMaximumFrameLatency(1), "single-frame-latency");
    HWND bound{};
    check(chain->GetHwnd(&bound), "swap-chain-hwnd");
    need(bound == window.get(), "swap-chain-owner");
    com_ptr<ID3D11Texture2D> buffer;
    check(chain->GetBuffer(0, IID_PPV_ARGS(buffer.put())), "color-buffer");
    com_ptr<ID3D11RenderTargetView> view;
    check(device->CreateRenderTargetView(buffer.get(), nullptr, view.put()), "color-target");
    std::int64_t qpf;
    {
        std::ofstream ticket(folder / "target.partial");
        ticket.exceptions(std::ios::badbit | std::ios::failbit);
        qpf = layout(ticket, window.get(), pid, geometry, adapter);
        ticket.close();
        std::filesystem::rename(folder / "target.partial", folder / "target.json");
    }
    await(folder / "capture-ready", qpf);
    std::ofstream trace(folder / "statistics.csv");
    trace.exceptions(std::ios::badbit | std::ios::failbit);
    trace << "sample,before_qpc,after_qpc,present_hr,count_hr,present_id,stats_before_qpc,stats_after_qpc,"
             "stats_hr,observed_id,present_refresh,sampled_refresh,sampled_qpc\n";
    DXGI_FRAME_STATISTICS prime{};
    const auto prime_result = chain->GetFrameStatistics(&prime);
    need(prime_result == S_OK || prime_result == disjoint, "prime-statistics");
    for (unsigned index = 0; index < samples; ++index) {
        need(same_geometry(geometry, owned(window.get(), pid)), "painter-geometry");
        const auto& rgb = colors[index];
        const float clear[]{rgb[0] / 255.f, rgb[1] / 255.f, rgb[2] / 255.f, 1};
        context->ClearRenderTargetView(view.get(), clear);
        const auto before = qpc();
        const auto present = chain->Present(1, 0);
        const auto after = qpc();
        UINT count{};
        const auto count_hr = chain->GetLastPresentCount(&count);
        const auto deadline = after + qpf / 3;
        do {
            const auto read_start = qpc();
            DXGI_FRAME_STATISTICS stats{};
            const auto status = chain->GetFrameStatistics(&stats);
            const auto read_end = qpc();
            trace << index << ',' << before << ',' << after << ',' << static_cast<std::uint32_t>(present)
                  << ',' << static_cast<std::uint32_t>(count_hr) << ',' << count << ',' << read_start << ',' << read_end
                  << ',' << static_cast<std::uint32_t>(status) << ',' << stats.PresentCount << ','
                  << stats.PresentRefreshCount << ',' << stats.SyncRefreshCount << ',' << stats.SyncQPCTime.QuadPart << '\n';
            trace.flush();
            need(present == S_OK && count_hr == S_OK && count && status == S_OK, "presentation-statistics-unavailable");
            if (stats.PresentCount == count) break;
            pump();
            Sleep(5);
        } while (qpc() < deadline);
        pump();
        Sleep(30);
    }
    need(same_geometry(geometry, owned(window.get(), pid)), "final-painter-geometry");
    std::ofstream(folder / "capture-stop").put('\n');
    await(folder / "capture-stopped", qpf);
}

void collector(const std::filesystem::path& folder, HWND window, DWORD pid) {
    const winrt::handle owner_process(OpenProcess(SYNCHRONIZE, FALSE, pid));
    need(owner_process && WaitForSingleObject(owner_process.get(), 0) == WAIT_TIMEOUT, "capture-owner-process");
    const auto target = owned(window, pid);
    const auto verify_owner = [&] {
        need(WaitForSingleObject(owner_process.get(), 0) == WAIT_TIMEOUT
             && same_geometry(target, owned(window, pid)), "capture-owner-or-geometry-changed");
    };
    const auto output = output_for(target);
    DXGI_ADAPTER_DESC1 adapter{};
    check(output.adapter->GetDesc1(&adapter), "capture-adapter");
    need(!(adapter.Flags & DXGI_ADAPTER_FLAG_SOFTWARE), "software-capture-adapter");
    com_ptr<ID3D11Device> device;
    com_ptr<ID3D11DeviceContext> context;
    check(D3D11CreateDevice(output.adapter.get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                            nullptr, 0, D3D11_SDK_VERSION, device.put(), nullptr, context.put()), "capture-hardware");
    com_ptr<IDXGIOutputDuplication> feed;
    check(output.output->DuplicateOutput(device.get(), feed.put()), "single-dd-feed");
    const Readback readback(device.get(), target.client, target.desktop);
    std::ofstream receipt(folder / "capture.json");
    receipt.exceptions(std::ios::badbit | std::ios::failbit);
    const auto qpf = layout(receipt, window, pid, target, adapter);
    receipt.close();
    std::ofstream frames(folder / "original-client.bgra", std::ios::binary);
    std::ofstream index(folder / "original-client.csv");
    frames.exceptions(std::ios::badbit | std::ios::failbit);
    index.exceptions(std::ios::badbit | std::ios::failbit);
    index << "index,desktop_qpc,acquired_qpc,released_qpc,accumulated\n";
    std::ofstream(folder / "capture-ready").put('\n');
    const auto deadline = qpc() + 8 * qpf;
    unsigned count = 0;
    std::int64_t previous = 0;
    while (!std::filesystem::exists(folder / "capture-stop")) {
        need(qpc() < deadline && count < 96, "bounded-dd-capture");
        verify_owner();
        DXGI_OUTDUPL_FRAME_INFO meta{};
        com_ptr<IDXGIResource> resource;
        const auto status = feed->AcquireNextFrame(5, &meta, resource.put());
        const auto acquired = qpc();
        if (status == DXGI_ERROR_WAIT_TIMEOUT) continue;
        check(status, "dd-acquire");
        verify_owner();
        const auto desktop = meta.LastPresentTime.QuadPart;
        if (!desktop) {
            check(feed->ReleaseFrame(), "pointer-release");
            continue;
        }
        need(resource && desktop > previous && desktop <= acquired && meta.AccumulatedFrames, "dd-frame-order");
        auto texture = resource.as<ID3D11Texture2D>();
        D3D11_TEXTURE2D_DESC description{};
        texture->GetDesc(&description);
        need(description.Format == DXGI_FORMAT_B8G8R8A8_UNORM && description.SampleDesc.Count == 1
             && description.Width == static_cast<UINT>(target.desktop.right - target.desktop.left)
             && description.Height == static_cast<UINT>(target.desktop.bottom - target.desktop.top), "dd-frame-format");
        const auto pixels = readback.read(context.get(), texture.get());
        check(feed->ReleaseFrame(), "dd-release");
        const auto released = qpc();
        verify_owner();
        frames.write(reinterpret_cast<const char*>(pixels.data()), static_cast<std::streamsize>(pixels.size()));
        index << count++ << ',' << desktop << ',' << acquired << ',' << released << ',' << meta.AccumulatedFrames << '\n';
        previous = desktop;
    }
    need(count > 0, "missing-original-frames");
    frames.close();
    index.close();
    std::ofstream(folder / "capture-stopped").put('\n');
}
}  // namespace capability

int wmain(int argc, wchar_t** argv) {
    try {
        winrt::init_apartment(winrt::apartment_type::multi_threaded);
        capability::need(SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2) != nullptr,
                         "per-monitor-dpi");
        const auto own = argc == 3 && std::wstring_view(argv[1]) == L"paint";
        const auto capture = argc == 5 && std::wstring_view(argv[1]) == L"capture";
        capability::need(own || capture, "paint-or-capture");
        if (own) capability::painter(argv[2]);
        else capability::collector(argv[2], reinterpret_cast<HWND>(static_cast<std::uintptr_t>(
            number(argv[3], std::numeric_limits<std::uintptr_t>::max()))),
            static_cast<DWORD>(number(argv[4], std::numeric_limits<DWORD>::max())));
        return 0;
    } catch (const Failure& failure) {
        std::cerr << failure.stage << ' ' << static_cast<std::uint32_t>(failure.hr) << '\n';
    } catch (const std::exception& failure) {
        std::cerr << failure.what() << '\n';
    }
    return 1;
}
