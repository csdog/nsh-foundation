#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <dwmapi.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <cstdint>
#include <chrono>
#include <cstring>
#include <cwchar>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <type_traits>
#include <vector>

#include "wgc-probe-deadline.h"

using namespace winrt;
using namespace winrt::Windows::Graphics::Capture;
using namespace winrt::Windows::Graphics::DirectX;
using winrt::Windows::Graphics::DirectX::Direct3D11::IDirect3DDevice;

struct Device {
    com_ptr<ID3D11Device> gpu;
    com_ptr<ID3D11DeviceContext> context;
    IDirect3DDevice capture_device{nullptr};
    const char* driver = "hardware";
};

Device start_device() {
    if (!GraphicsCaptureSession::IsSupported()) {
        throw std::runtime_error("Windows Graphics Capture is not supported in this runner session");
    }
    Device device;
    auto create = [&](D3D_DRIVER_TYPE type) {
        return D3D11CreateDevice(nullptr, type, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                                 nullptr, 0, D3D11_SDK_VERSION, device.gpu.put(),
                                 nullptr, device.context.put());
    };
    if (FAILED(create(D3D_DRIVER_TYPE_HARDWARE))) {
        device.gpu = nullptr;
        device.context = nullptr;
        device.driver = "warp";
        check_hresult(create(D3D_DRIVER_TYPE_WARP));
    }
    com_ptr<::IInspectable> wrapped;
    check_hresult(CreateDirect3D11DeviceFromDXGIDevice(device.gpu.as<IDXGIDevice>().get(), wrapped.put()));
    device.capture_device = wrapped.as<IDirect3DDevice>();
    return device;
}

struct Crop {
    LONG x;
    LONG y;
    LONG width;
    LONG height;
};

Crop client_crop(HWND hwnd, LONG frame_width, LONG frame_height) {
    RECT client{}, extended{}, window{};
    POINT origin{};
    check_bool(GetClientRect(hwnd, &client));
    check_bool(ClientToScreen(hwnd, &origin));
    const LONG width = client.right - client.left, height = client.bottom - client.top;
    if (width == frame_width && height == frame_height) {
        return {0, 0, width, height};
    }
    check_bool(GetWindowRect(hwnd, &window));
    check_hresult(DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, &extended, sizeof(extended)));
    const auto matches = [&](RECT r) {
        return r.right - r.left == frame_width && r.bottom - r.top == frame_height;
    };
    if (!matches(window) && !matches(extended)) {
        throw std::runtime_error("Frame size matches neither the client area nor documented window bounds");
    }
    if (matches(window) && matches(extended) && (window.left != extended.left || window.top != extended.top)) {
        throw std::runtime_error("Client crop origin is ambiguous");
    }
    const auto bounds = matches(extended) ? extended : window;
    const LONG x = origin.x - bounds.left, y = origin.y - bounds.top;
    if (x < 0 || y < 0 || width <= 0 || height <= 0 || x + width > frame_width || y + height > frame_height) {
        throw std::runtime_error("Client bounds are outside the captured frame");
    }
    return {x, y, width, height};
}

struct Sample {
    std::vector<char> bytes;
    int64_t presented{}, received{}, copied{};
};

struct WindowGeometry {
    DWORD pid{};
    HWND foreground{};
    HMONITOR monitor{};
    RECT window{}, frame{}, client{}, screen{}, work{};
};

bool read_geometry(HWND hwnd, WindowGeometry& geometry) {
    MONITORINFO monitor_info{sizeof(MONITORINFO)};
    geometry.foreground = GetForegroundWindow();
    geometry.monitor = MonitorFromWindow(hwnd, MONITOR_DEFAULTTONULL);
    RECT client{};
    POINT top_left{}, bottom_right{};
    DWORD cloaked{};
    if (!IsWindowVisible(hwnd) || IsIconic(hwnd) || !GetWindowThreadProcessId(hwnd, &geometry.pid)
        || FAILED(DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, &cloaked, sizeof(cloaked))) || cloaked
        || !geometry.monitor || !GetMonitorInfoW(geometry.monitor, &monitor_info)
        || !GetWindowRect(hwnd, &geometry.window) || !GetClientRect(hwnd, &client)
        || FAILED(DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, &geometry.frame, sizeof(geometry.frame)))) {
        return false;
    }
    top_left = {client.left, client.top};
    bottom_right = {client.right, client.bottom};
    if (!ClientToScreen(hwnd, &top_left) || !ClientToScreen(hwnd, &bottom_right)) return false;
    geometry.client = {top_left.x, top_left.y, bottom_right.x, bottom_right.y};
    geometry.screen = monitor_info.rcMonitor;
    geometry.work = monitor_info.rcWork;
    return !IsRectEmpty(&geometry.client) && !IsRectEmpty(&geometry.frame) && !IsRectEmpty(&geometry.work);
}

bool same_geometry(const WindowGeometry& a, const WindowGeometry& b) {
    return a.pid == b.pid && a.foreground == b.foreground && a.monitor == b.monitor
        && EqualRect(&a.window, &b.window) && EqualRect(&a.frame, &b.frame) && EqualRect(&a.client, &b.client)
        && EqualRect(&a.screen, &b.screen) && EqualRect(&a.work, &b.work);
}

void write_rect(std::ostream& output, const RECT& rect) {
    output << '[' << rect.left << ',' << rect.top << ',' << rect.right << ',' << rect.bottom << ']';
}

void write_geometry(std::ostream& output, const WindowGeometry& geometry) {
    output << "{\"foreground\":" << reinterpret_cast<std::uintptr_t>(geometry.foreground)
           << ",\"monitor_id\":" << reinterpret_cast<std::uintptr_t>(geometry.monitor) << ",\"monitor\":";
    write_rect(output, geometry.screen);
    output << ",\"work_area\":";
    write_rect(output, geometry.work);
    output << ",\"window\":";
    write_rect(output, geometry.window);
    output << ",\"frame\":";
    write_rect(output, geometry.frame);
    output << ",\"client\":";
    write_rect(output, geometry.client);
    output << '}';
}

#include "wgc-held-desktop.h"

struct ControlSlot {
    RECT bounds{};
    const char* placement{};
};

ControlSlot choose_control_slot(const WindowGeometry& window, bool native_caption, bool held_title_control) {
    const auto& work = window.work;
    constexpr LONG corner_side = 80;
    if (!held_title_control && work.right - work.left >= corner_side && work.bottom - work.top >= corner_side) {
        const RECT corners[]{
            {work.left, work.top, work.left + corner_side, work.top + corner_side},
            {work.right - corner_side, work.top, work.right, work.top + corner_side},
            {work.left, work.bottom - corner_side, work.left + corner_side, work.bottom},
            {work.right - corner_side, work.bottom - corner_side, work.right, work.bottom},
        };
        for (const auto& corner : corners) {
            RECT overlap{};
            if (!IntersectRect(&overlap, &window.window, &corner)) return {corner, "desktop-corner"};
        }
    }

    constexpr LONG side = 16;
    constexpr LONG padding = 3;
    const RECT title_bar{std::max(window.frame.left, window.client.left), window.frame.top,
                         std::min(window.frame.right, window.client.right), window.client.top};
    RECT visible{};
    if (!native_caption || !IntersectRect(&visible, &title_bar, &work)
        || visible.right - visible.left < side + 2 * padding || visible.bottom - visible.top < side + 2 * padding) {
        return {};
    }
    const LONG left = visible.left + (visible.right - visible.left - side) / 2;
    const LONG top = visible.top + (visible.bottom - visible.top - side) / 2;
    return {{left, top, left + side, top + side}, "native-title-bar"};
}

struct WindowCapture {
    Device& device;
    HWND hwnd{};
    DWORD pid{};
    LONG width{}, height{};
    Crop crop{};
    LARGE_INTEGER frequency{};
    com_ptr<ID3D11Texture2D> staging;
    Direct3D11CaptureFramePool pool{nullptr};
    GraphicsCaptureSession session{nullptr};
    std::shared_ptr<handle> signal;
    Direct3D11CaptureFramePool::FrameArrived_revoker arrived;

    WindowCapture(Device&, const wchar_t*);
    bool read(Sample&);
    void metadata(const std::filesystem::path&, const Sample&, bool = false, bool = false) const;
    void close();
};

WindowCapture::WindowCapture(Device& input, const wchar_t* title) : device(input) {
    check_bool(SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2) != nullptr);
    hwnd = FindWindowW(nullptr, title);
    if (!hwnd || !IsWindowVisible(hwnd) || IsIconic(hwnd)) {
        throw std::runtime_error("The exact window title did not identify a visible, non-minimized Sheet host");
    }
    check_bool(GetWindowThreadProcessId(hwnd, &pid) != 0);
    check_bool(QueryPerformanceFrequency(&frequency));
    GraphicsCaptureItem item{nullptr};
    const auto interop = get_activation_factory<GraphicsCaptureItem, IGraphicsCaptureItemInterop>();
    check_hresult(interop->CreateForWindow(hwnd, guid_of<IGraphicsCaptureItem>(), put_abi(item)));
    pool = Direct3D11CaptureFramePool::CreateFreeThreaded(
        device.capture_device, DirectXPixelFormat::B8G8R8A8UIntNormalized, 2, item.Size());
    session = pool.CreateCaptureSession(item);
    session.IsCursorCaptureEnabled(false);
    signal = std::make_shared<handle>(CreateEventW(nullptr, FALSE, FALSE, nullptr));
    check_bool(signal->get() != nullptr);
    arrived = pool.FrameArrived(auto_revoke, [event = signal](auto const&, auto const&) { SetEvent(event->get()); });
    session.StartCapture();
}

bool WindowCapture::read(Sample& sample) {
    auto frame = pool.TryGetNextFrame();
    if (!frame) return false;
    LARGE_INTEGER received{};
    check_bool(QueryPerformanceCounter(&received));
    const auto size = frame.ContentSize();
    const auto presented = frame.SystemRelativeTime().count();
    if (presented <= sample.presented) {
        throw std::runtime_error("The compositor did not provide increasing frame timestamps");
    }
    const auto access = frame.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
    com_ptr<ID3D11Texture2D> texture;
    check_hresult(access->GetInterface(IID_PPV_ARGS(texture.put())));
    D3D11_TEXTURE2D_DESC desc{};
    texture->GetDesc(&desc);
    if (size.Width <= 0 || size.Height <= 0 || static_cast<UINT>(size.Width) > desc.Width
        || static_cast<UINT>(size.Height) > desc.Height || desc.Format != DXGI_FORMAT_B8G8R8A8_UNORM) {
        throw std::runtime_error("Unexpected dimensions or format for the captured BGRA texture");
    }
    const auto current_crop = client_crop(hwnd, size.Width, size.Height);
    if (!staging) {
        width = size.Width;
        height = size.Height;
        crop = current_crop;
        desc.Width = static_cast<UINT>(width);
        desc.Height = static_cast<UINT>(height);
        desc.Usage = D3D11_USAGE_STAGING;
        desc.BindFlags = 0;
        desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        desc.MiscFlags = 0;
        check_hresult(device.gpu->CreateTexture2D(&desc, nullptr, staging.put()));
        sample.bytes.resize(static_cast<size_t>(width) * height * 4);
    }
    if (size.Width != width || size.Height != height || current_crop.x != crop.x || current_crop.y != crop.y
        || current_crop.width != crop.width || current_crop.height != crop.height) {
        throw std::runtime_error("Window size or client crop changed during capture");
    }
    const D3D11_BOX region{0, 0, 0, static_cast<UINT>(width), static_cast<UINT>(height), 1};
    device.context->CopySubresourceRegion(staging.get(), 0, 0, 0, 0, texture.get(), 0, &region);
    D3D11_MAPPED_SUBRESOURCE pixels{};
    check_hresult(device.context->Map(staging.get(), 0, D3D11_MAP_READ, 0, &pixels));
    const auto stride = static_cast<size_t>(width) * 4;
    for (LONG y = 0; y < height; ++y) {
        std::memcpy(sample.bytes.data() + static_cast<size_t>(y) * stride,
                    static_cast<const char*>(pixels.pData) + static_cast<size_t>(y) * pixels.RowPitch, stride);
    }
    device.context->Unmap(staging.get(), 0);
    frame.Close();
    LARGE_INTEGER copied{};
    check_bool(QueryPerformanceCounter(&copied));
    sample.presented = presented;
    sample.received = received.QuadPart;
    sample.copied = copied.QuadPart;
    return true;
}

void WindowCapture::close() {
    arrived.revoke();
    session.Close();
    pool.Close();
}

void WindowCapture::metadata(const std::filesystem::path& path, const Sample& sample,
                             bool record_geometry, bool held_geometry) const {
    std::ofstream info{path};
    info << "{\"width\":" << width << ",\"height\":" << height << ",\"crop\":["
         << crop.x << ',' << crop.y << ',' << crop.width << ',' << crop.height << "],\"pid\":" << pid
         << ",\"hwnd\":" << reinterpret_cast<std::uintptr_t>(hwnd)
         << ",\"frame_100ns\":" << sample.presented << ",\"receive_qpc\":" << sample.received
         << ",\"copied_qpc\":" << sample.copied
         << ",\"qpc_hz\":" << frequency.QuadPart << ",\"driver\":\"" << device.driver << '"';
    if (held_geometry) info << ",\"dpi\":" << GetDpiForWindow(hwnd);
    if (record_geometry || held_geometry) {
        WindowGeometry actual{};
        if (read_geometry(hwnd, actual) && actual.pid == pid) {
            info << ",\"geometry\":";
            write_geometry(info, actual);
        }
    }
    info << "}\n";
    if (!info) {
        throw std::runtime_error("Could not write the captured frame metadata");
    }
}

void write_pixels(const std::filesystem::path& path, const std::vector<std::vector<char>>& frames) {
    std::ofstream file(path, std::ios::binary);
    for (const auto& pixels : frames) {
        file.write(pixels.data(), static_cast<std::streamsize>(pixels.size()));
    }
    file.close();
    if (!file) throw std::runtime_error("Could not write raw BGRA frames");
}

void capture(Device& device, const wchar_t* title, const wchar_t* raw, const wchar_t* metadata) {
    WindowCapture window(device, title);
    Sample sample;
    if (WaitForSingleObject(window.signal->get(), 8000) != WAIT_OBJECT_0 || !window.read(sample)) {
        throw std::runtime_error("No compositor frame arrived within 8 seconds");
    }
    window.close();
    write_pixels(raw, {std::move(sample.bytes)});
    window.metadata(metadata, sample);
}

struct FrameTime {
    int64_t presented, received, copied;
    size_t raw_index;
};

void write_segment(const std::filesystem::path& folder, const std::string& segment,
                   const std::vector<std::vector<char>>& frames, const std::vector<FrameTime>& times) {
    write_pixels(folder / (segment + "-frames.bgra"), frames);
    std::ofstream timeline(folder / (segment + "-pts.csv"));
    timeline << "frame_100ns,receive_qpc,copied_qpc,raw_index\n";
    for (const auto& t : times) {
        timeline << t.presented << ',' << t.received << ',' << t.copied << ',' << t.raw_index << '\n';
    }
    timeline.close();
    if (!timeline) throw std::runtime_error("Could not write the compositor timeline");
}

void stream(Device& device, const wchar_t* title, const std::filesystem::path& folder, bool record_geometry, bool held_geometry) {
    using Clock = std::chrono::steady_clock;
    WindowCapture window(device, title);
    Sample latest;
    std::vector<std::vector<char>> frames;
    std::vector<FrameTime> times;
    for (const auto phase : {"before", "open", "settled"}) {
        const bool initial = std::string_view(phase) == "before";
        const std::string segment = std::string_view(phase) == "open" ? "opening" : "closing";
        const auto request = folder / (std::string(phase) + "-request");
        const auto ready = folder / (std::string(phase) + "-frame.json");
        const auto expires = Clock::now() + std::chrono::seconds(15);
        try {
            do {
                WaitForSingleObject(window.signal->get(), 5);
                for (int i = 0; i < 2 && window.read(latest); ++i) {
                    if (frames.empty() || frames.back() != latest.bytes) {
                        if (frames.size() == 32 || (frames.size() + 1) * latest.bytes.size() > 128 * 1024 * 1024) {
                            throw std::runtime_error("Compositor capture exceeded the distinct-frame or memory limit");
                        }
                        frames.push_back(latest.bytes);
                    }
                    times.push_back({latest.presented, latest.received, latest.copied, frames.size() - 1});
                }
                if (Clock::now() > expires) throw std::runtime_error("Timed out waiting for the Sheet checkpoint");
            } while (frames.empty() || !std::filesystem::exists(request));
        } catch (...) {
            if (!initial) write_segment(folder, segment, frames, times);
            throw;
        }

        write_pixels(folder / (std::string(phase) + "-window.bgra"), {latest.bytes});
        if (!initial) write_segment(folder, segment, frames, times);
        frames.clear();
        frames.push_back(latest.bytes);
        times.clear();
        times.push_back({latest.presented, latest.received, latest.copied, 0});
        auto pending = ready;
        pending += ".tmp";
        window.metadata(pending, latest, initial && record_geometry, held_geometry);
        std::filesystem::rename(pending, ready);
    }
    window.close();
}

// The paced no-app control owns this worker. Its subprocess is already bounded.
void sample_present_statistics(const com_ptr<IDXGISwapChain1>& chain, const std::filesystem::path& path,
                               std::stop_token stop, std::int64_t frequency, HWND hwnd) noexcept {
    try {
        winrt::init_apartment(winrt::apartment_type::multi_threaded);
        struct Apartment {
            ~Apartment() { winrt::uninit_apartment(); }
        } apartment;
        auto filename = path;
        filename.replace_extension(".frame-statistics.csv");
        std::ofstream output(filename);
        output.exceptions(std::ios::badbit | std::ios::failbit);
        output << "# pid=" << GetCurrentProcessId() << " hwnd=" << reinterpret_cast<std::uintptr_t>(hwnd)
               << " qpc_hz=" << frequency << '\n'
               << "before_qpc,after_qpc,hresult,present_id,present_refresh,sync_refresh,sync_qpc\n";
        const probe_deadline::Timer timer{true};
        for (int i = 0; i < 512 && !stop.stop_requested(); ++i) {
            DXGI_FRAME_STATISTICS stats{};
            const auto before = probe_deadline::Timer::counter();
            const auto status = chain->GetFrameStatistics(&stats);
            const auto after = probe_deadline::Timer::counter();
            output << before << ',' << after << ',' << status << ',' << stats.PresentCount << ','
                   << stats.PresentRefreshCount << ',' << stats.SyncRefreshCount << ','
                   << stats.SyncQPCTime.QuadPart << '\n';
            timer.wait_until(after + frequency / 1000, frequency);
        }
        output << "# complete\n" << std::flush;
    } catch (...) {
        std::cerr << "The independent DXGI frame statistics were not retained\n";
    }
}

void present_control(Device& device, const wchar_t* title, const std::filesystem::path& path, bool held_title_control,
                     bool indexed, bool paced, bool present_statistics) {
    check_bool(SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2) != nullptr);
    const auto target = FindWindowW(nullptr, title);
    WindowGeometry reference{};
    if (!target || !read_geometry(target, reference)) throw std::runtime_error("Cannot verify Sheet window geometry");
    LARGE_INTEGER frequency{};
    check_bool(QueryPerformanceFrequency(&frequency));
    std::ofstream output{path};
    output << "{\"target_pid\":" << reference.pid << ",\"target_hwnd\":" << reinterpret_cast<std::uintptr_t>(target)
           << ",\"qpc_hz\":" << frequency.QuadPart << ",\"driver\":\"" << device.driver << "\",\"target_geometry\":";
    write_geometry(output, reference);
    output << "}\n" << std::flush;
    if (!output) throw std::runtime_error("Could not write Present control geometry");

    const auto style = GetWindowLongPtrW(target, GWL_STYLE);
    const auto [slot, placement] = choose_control_slot(
        reference, (style & WS_CAPTION) == WS_CAPTION, held_title_control);
    if (!placement) {
        throw std::runtime_error("No safe desktop corner or visible native title bar for the Present control");
    }
    const LONG side = slot.right - slot.left;

    std::unique_ptr<std::remove_pointer_t<HWND>, decltype(&DestroyWindow)> control{
        CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW, L"STATIC", L"NSH DXGI Present control", WS_POPUP,
                        slot.left, slot.top, side, side, nullptr, nullptr, GetModuleHandleW(nullptr), nullptr),
        DestroyWindow};
    check_bool(control != nullptr);
    check_bool(SetWindowPos(control.get(), HWND_TOPMOST, slot.left, slot.top, side, side,
                             SWP_NOACTIVATE | SWP_SHOWWINDOW));

    const auto check_window = [&] {
        DWORD cloaked{};
        check_hresult(DwmGetWindowAttribute(control.get(), DWMWA_CLOAKED, &cloaked, sizeof(cloaked)));
        RECT actual{}, overlap{};
        WindowGeometry current{};
        check_bool(GetWindowRect(control.get(), &actual));
        if (cloaked || !IsWindowVisible(control.get()) || !read_geometry(target, current) || !same_geometry(reference, current)
            || MonitorFromWindow(control.get(), MONITOR_DEFAULTTONULL) != reference.monitor
            || !EqualRect(&actual, &slot) || IntersectRect(&overlap, &actual, &current.client)) {
            throw std::runtime_error("The Present control lost visibility, bounds, or desktop focus isolation");
        }
    };
    check_window();

    com_ptr<IDXGIAdapter> adapter;
    check_hresult(device.gpu.as<IDXGIDevice>()->GetAdapter(adapter.put()));
    com_ptr<IDXGIFactory2> factory;
    check_hresult(adapter->GetParent(IID_PPV_ARGS(factory.put())));
    DXGI_SWAP_CHAIN_DESC1 description{};
    description.Width = side;
    description.Height = side;
    description.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
    description.SampleDesc.Count = 1;
    description.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    description.BufferCount = 2;
    description.Scaling = DXGI_SCALING_STRETCH;
    description.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
    description.AlphaMode = DXGI_ALPHA_MODE_IGNORE;
    com_ptr<IDXGISwapChain1> chain;
    check_hresult(factory->CreateSwapChainForHwnd(device.gpu.get(), control.get(), &description,
                                                   nullptr, nullptr, chain.put()));
    com_ptr<ID3D11Texture2D> buffer;
    check_hresult(chain->GetBuffer(0, IID_PPV_ARGS(buffer.put())));
    com_ptr<ID3D11RenderTargetView> view;
    check_hresult(device.gpu->CreateRenderTargetView(buffer.get(), nullptr, view.put()));

    output << "{\"pid\":" << GetCurrentProcessId()
           << ",\"hwnd\":" << reinterpret_cast<std::uintptr_t>(control.get())
           << ",\"placement\":\"" << placement << "\",\"control_bounds\":";
    write_rect(output, slot);
    output << "}\n" << std::flush;
    if (!output) throw std::runtime_error("Could not write Present control metadata");

    std::jthread statistics;
    if (present_statistics) {
        statistics = std::jthread([chain, path, hz = frequency.QuadPart, hwnd = control.get()](std::stop_token stop) {
            sample_present_statistics(chain, path, stop, hz, hwnd);
        });
    }
    const probe_deadline::Timer timer{paced};
    // Give the observer four refreshes to attach to the control after its geometry is published.
    const auto epoch = paced ? probe_deadline::Timer::counter() : 0;
    for (int i = 0; i < 16; ++i) {
        check_window();
        float color[]{i % 2 ? 0.8f : 0.2f, 0.3f, i % 2 ? 0.2f : 0.8f, 1.f};
        if (indexed) {
            // Each code fits the existing alternating palette's 8-level tolerance.
            color[0] = static_cast<float>((i % 2 ? 204 : 51) + 4 * (i / 4) - 6) / 255.f;
            color[1] = static_cast<float>(76 + 4 * (i % 4) - 6) / 255.f;
        }
        auto* render_target = view.get();
        device.context->OMSetRenderTargets(1, &render_target, nullptr);
        device.context->ClearRenderTargetView(view.get(), color);
        LARGE_INTEGER before{}, after{};
        const auto deadline = paced ? probe_deadline::refresh(epoch, frequency.QuadPart, i + 4) : 0;
        if (paced) timer.wait_until(deadline, frequency.QuadPart);
        check_bool(QueryPerformanceCounter(&before));
        const auto result = chain->Present(1, 0);
        check_bool(QueryPerformanceCounter(&after));
        output << "{\"before_qpc\":" << before.QuadPart << ",\"after_qpc\":" << after.QuadPart
               << ",\"hresult\":" << result;
        if (indexed) output << ",\"color_index\":" << i;
        if (paced) output << ",\"deadline_qpc\":" << deadline;
        if (present_statistics) {
            UINT id{};
            const auto status = chain->GetLastPresentCount(&id);
            output << ",\"present_id\":" << id << ",\"present_id_hresult\":" << status;
        }
        output << "}\n" << std::flush;
        if (result != S_OK || !output) throw std::runtime_error("The DXGI Present control did not submit a frame");
        MSG message{};
        while (PeekMessageW(&message, control.get(), 0, 0, PM_REMOVE)) {
            DispatchMessageW(&message);
        }
        if (!paced) Sleep(30);
    }
    if (paced) timer.wait_until(probe_deadline::refresh(probe_deadline::Timer::counter(), frequency.QuadPart, 2),
                                frequency.QuadPart);
    if (statistics.joinable()) {
        statistics.request_stop();
        statistics.join();
    }
    check_window();
    const auto control_hwnd = control.get();
    device.context->OMSetRenderTargets(0, nullptr, nullptr);
    view = nullptr;
    buffer = nullptr;
    chain = nullptr;
    control.reset();
    WindowGeometry final{};
    if (IsWindow(control_hwnd) || !read_geometry(target, final) || !same_geometry(reference, final)) {
        throw std::runtime_error("Cannot verify control destruction and unchanged Sheet geometry");
    }
    LARGE_INTEGER destroyed{};
    check_bool(QueryPerformanceCounter(&destroyed));
    output << "{\"destroyed_qpc\":" << destroyed.QuadPart << "}\n" << std::flush;
    if (!output) throw std::runtime_error("Could not write Present control destruction time");
}

int wmain(int argc, wchar_t** argv) {
    try {
        const auto option = argc > 1 ? std::wstring_view(argv[1]) : std::wstring_view{};
        if (argc == 3 && (option == L"--hold-desktop" || option == L"--restore-desktop")) {
            check_bool(SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2) != nullptr);
            if (option == L"--hold-desktop") enter_held_display(argv[2]);
            else restore_held_display(argv[2]);
            return 0;
        }
        init_apartment(apartment_type::multi_threaded);
        auto device = start_device();
        if (argc == 2 && std::wstring_view(argv[1]) == L"--check") {
            std::cout << "WGC and D3D11 initialization passed: " << device.driver << '\n';
        } else if (argc == 5 && std::wstring_view(argv[1]) == L"--capture") {
            capture(device, argv[2], argv[3], argv[4]);
        } else if ((argc == 4 || (argc == 5 && std::wstring_view(argv[4]) == L"--record-geometry")
                    || (argc == 6 && std::wstring_view(argv[4]) == L"--record-geometry"
                        && std::wstring_view(argv[5]) == L"--held-geometry")) && option == L"--stream") {
            stream(device, argv[2], argv[3], argc >= 5, argc == 6);
        } else if ((argc == 4 || (argc == 5 && std::wstring_view(argv[4]) == L"--held-geometry")
                    || ((argc == 6 || argc == 7 || argc == 8) && std::wstring_view(argv[4]) == L"--held-geometry"
                        && std::wstring_view(argv[5]) == L"--indexed-colors"
                        && (argc == 6 || std::wstring_view(argv[6]) == L"--paced-1p")
                        && (argc < 8 || std::wstring_view(argv[7]) == L"--present-statistics")))
                   && option == L"--present-control") {
            present_control(device, argv[2], argv[3], argc >= 5, argc >= 6, argc >= 7, argc == 8);
        } else {
            throw std::runtime_error("Expected --check, --capture TITLE FRAME.bgra FRAME.json, --stream TITLE OUTPUT [--record-geometry], or --present-control TITLE OUTPUT");
        }
        return 0;
    } catch (const hresult_error& error) {
        std::cerr << "WGC: " << to_string(error.message()) << " (HRESULT " << error.code().value << ")\n";
    } catch (const std::exception& error) {
        std::cerr << "WGC: " << error.what() << '\n';
    }
    return 1;
}
