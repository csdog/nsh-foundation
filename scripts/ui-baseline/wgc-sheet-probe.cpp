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
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <type_traits>
#include <vector>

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
    void metadata(const std::filesystem::path&, const Sample&) const;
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

void WindowCapture::metadata(const std::filesystem::path& path, const Sample& sample) const {
    std::ofstream info{path};
    info << "{\"width\":" << width << ",\"height\":" << height << ",\"crop\":["
         << crop.x << ',' << crop.y << ',' << crop.width << ',' << crop.height << "],\"pid\":" << pid
         << ",\"hwnd\":" << reinterpret_cast<std::uintptr_t>(hwnd)
         << ",\"frame_100ns\":" << sample.presented << ",\"receive_qpc\":" << sample.received
         << ",\"copied_qpc\":" << sample.copied
         << ",\"qpc_hz\":" << frequency.QuadPart << ",\"driver\":\"" << device.driver << "\"}\n";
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

void stream(Device& device, const wchar_t* title, const std::filesystem::path& folder) {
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
        window.metadata(pending, latest);
        std::filesystem::rename(pending, ready);
    }
    window.close();
}

void present_control(Device& device, HWND target, DWORD expected_pid, const std::filesystem::path& path) {
    check_bool(SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2) != nullptr);
    DWORD target_pid{};
    check_bool(GetWindowThreadProcessId(target, &target_pid) != 0 && target_pid == expected_pid);
    check_bool(IsWindowVisible(target) && !IsIconic(target));
    const auto monitor = MonitorFromWindow(target, MONITOR_DEFAULTTONULL);
    MONITORINFO display{sizeof(MONITORINFO)};
    check_bool(monitor && GetMonitorInfoW(monitor, &display));
    RECT target_bounds{};
    check_bool(GetWindowRect(target, &target_bounds));
    const auto& work = display.rcWork;
    constexpr LONG side = 80;
    if (work.right - work.left < side || work.bottom - work.top < side) {
        throw std::runtime_error("The target monitor has no room for the Present control");
    }
    const RECT corners[]{
        {work.left, work.top, work.left + side, work.top + side},
        {work.right - side, work.top, work.right, work.top + side},
        {work.left, work.bottom - side, work.left + side, work.bottom},
        {work.right - side, work.bottom - side, work.right, work.bottom},
    };
    RECT slot{};
    for (const auto& corner : corners) {
        RECT overlap{};
        if (!IntersectRect(&overlap, &target_bounds, &corner)) {
            slot = corner;
            break;
        }
    }
    if (IsRectEmpty(&slot)) {
        throw std::runtime_error("No non-overlapping slot on the Sheet monitor for the Present control");
    }

    const auto foreground = GetForegroundWindow();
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
        RECT actual{}, latest_target{}, overlap{};
        check_bool(GetWindowRect(control.get(), &actual) && GetWindowRect(target, &latest_target));
        if (cloaked || !IsWindowVisible(control.get()) || GetForegroundWindow() != foreground
            || MonitorFromWindow(control.get(), MONITOR_DEFAULTTONULL) != monitor
            || !EqualRect(&actual, &slot) || IntersectRect(&overlap, &actual, &latest_target)) {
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

    LARGE_INTEGER frequency{};
    check_bool(QueryPerformanceFrequency(&frequency));
    std::ofstream output{path};
    const auto rect = [&](const RECT& r) { output << '[' << r.left << ',' << r.top << ',' << r.right << ',' << r.bottom << ']'; };
    output << "{\"pid\":" << GetCurrentProcessId()
           << ",\"hwnd\":" << reinterpret_cast<std::uintptr_t>(control.get())
           << ",\"target_pid\":" << target_pid
           << ",\"target_hwnd\":" << reinterpret_cast<std::uintptr_t>(target)
           << ",\"qpc_hz\":" << frequency.QuadPart << ",\"driver\":\"" << device.driver << "\",\"monitor\":";
    rect(display.rcMonitor);
    output << ",\"work_area\":";
    rect(work);
    output << ",\"target_bounds\":";
    rect(target_bounds);
    output << ",\"control_bounds\":";
    rect(slot);
    output << "}\n" << std::flush;
    if (!output) throw std::runtime_error("Could not write Present control metadata");

    for (int i = 0; i < 16; ++i) {
        check_window();
        const float color[]{i % 2 ? 0.8f : 0.2f, 0.3f, i % 2 ? 0.2f : 0.8f, 1.f};
        auto* render_target = view.get();
        device.context->OMSetRenderTargets(1, &render_target, nullptr);
        device.context->ClearRenderTargetView(view.get(), color);
        LARGE_INTEGER before{}, after{};
        check_bool(QueryPerformanceCounter(&before));
        const auto result = chain->Present(1, 0);
        check_bool(QueryPerformanceCounter(&after));
        output << "{\"before_qpc\":" << before.QuadPart << ",\"after_qpc\":" << after.QuadPart
               << ",\"hresult\":" << result << "}\n" << std::flush;
        if (result != S_OK || !output) throw std::runtime_error("The DXGI Present control did not submit a frame");
        MSG message{};
        while (PeekMessageW(&message, control.get(), 0, 0, PM_REMOVE)) {
            DispatchMessageW(&message);
        }
        Sleep(30);
    }
    check_window();
}

int wmain(int argc, wchar_t** argv) {
    try {
        init_apartment(apartment_type::multi_threaded);
        auto device = start_device();
        if (argc == 2 && std::wstring_view(argv[1]) == L"--check") {
            std::cout << "WGC and D3D11 initialization passed: " << device.driver << '\n';
        } else if (argc == 5 && std::wstring_view(argv[1]) == L"--capture") {
            capture(device, argv[2], argv[3], argv[4]);
        } else if (argc == 4 && std::wstring_view(argv[1]) == L"--stream") {
            stream(device, argv[2], argv[3]);
        } else if (argc == 5 && std::wstring_view(argv[1]) == L"--present-control") {
            const auto target = reinterpret_cast<HWND>(static_cast<std::uintptr_t>(std::stoull(argv[2])));
            present_control(device, target, std::stoul(argv[3]), argv[4]);
        } else {
            throw std::runtime_error("Expected --check, --capture TITLE FRAME.bgra FRAME.json, --stream TITLE OUTPUT, or --present-control HWND PID OUTPUT");
        }
        return 0;
    } catch (const hresult_error& error) {
        std::cerr << "WGC: " << to_string(error.message()) << " (HRESULT " << error.code().value << ")\n";
    } catch (const std::exception& error) {
        std::cerr << "WGC: " << error.what() << '\n';
    }
    return 1;
}
