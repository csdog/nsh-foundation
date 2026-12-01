#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <d3d11.h>
#include <dwmapi.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string_view>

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

void capture(Device& device, const wchar_t* title, const wchar_t* raw, const wchar_t* metadata) {
    check_bool(SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2) != nullptr);
    HWND hwnd = FindWindowW(nullptr, title);
    if (!hwnd || !IsWindowVisible(hwnd) || IsIconic(hwnd)) {
        throw std::runtime_error("The exact window title did not identify a visible, non-minimized Sheet host");
    }
    DWORD pid{};
    GetWindowThreadProcessId(hwnd, &pid);
    GraphicsCaptureItem item{nullptr};
    const auto interop = get_activation_factory<GraphicsCaptureItem, IGraphicsCaptureItemInterop>();
    check_hresult(interop->CreateForWindow(hwnd, guid_of<IGraphicsCaptureItem>(), put_abi(item)));
    auto pool = Direct3D11CaptureFramePool::CreateFreeThreaded(
        device.capture_device, DirectXPixelFormat::B8G8R8A8UIntNormalized, 2, item.Size());
    auto session = pool.CreateCaptureSession(item);
    session.IsCursorCaptureEnabled(false);
    auto signal = std::make_shared<handle>(CreateEventW(nullptr, TRUE, FALSE, nullptr));
    check_bool(signal->get() != nullptr);
    auto arrived = pool.FrameArrived(auto_revoke, [signal](auto const&, auto const&) { SetEvent(signal->get()); });
    session.StartCapture();
    if (WaitForSingleObject(signal->get(), 8000) != WAIT_OBJECT_0) {
        throw std::runtime_error("No compositor frame arrived within 8 seconds");
    }
    LARGE_INTEGER received{}, frequency{};
    QueryPerformanceCounter(&received);
    QueryPerformanceFrequency(&frequency);
    auto frame = pool.TryGetNextFrame();
    if (!frame) {
        throw std::runtime_error("FrameArrived signaled but returned no compositor frame");
    }
    const auto size = frame.ContentSize();
    const auto presented = frame.SystemRelativeTime().count();
    const auto crop = client_crop(hwnd, size.Width, size.Height);
    if (presented <= 0) {
        throw std::runtime_error("The compositor did not provide a frame timestamp");
    }
    const auto access = frame.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
    com_ptr<ID3D11Texture2D> texture, staging;
    check_hresult(access->GetInterface(IID_PPV_ARGS(texture.put())));
    D3D11_TEXTURE2D_DESC desc{};
    texture->GetDesc(&desc);
    if (size.Width <= 0 || size.Height <= 0 || static_cast<UINT>(size.Width) > desc.Width
        || static_cast<UINT>(size.Height) > desc.Height || desc.Format != DXGI_FORMAT_B8G8R8A8_UNORM) {
        throw std::runtime_error("Unexpected dimensions or format for the captured BGRA texture");
    }
    desc.Width = static_cast<UINT>(size.Width);
    desc.Height = static_cast<UINT>(size.Height);
    desc.Usage = D3D11_USAGE_STAGING;
    desc.BindFlags = 0;
    desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    desc.MiscFlags = 0;
    check_hresult(device.gpu->CreateTexture2D(&desc, nullptr, staging.put()));
    const D3D11_BOX region{0, 0, 0, desc.Width, desc.Height, 1};
    device.context->CopySubresourceRegion(staging.get(), 0, 0, 0, 0, texture.get(), 0, &region);
    D3D11_MAPPED_SUBRESOURCE pixels{};
    check_hresult(device.context->Map(staging.get(), 0, D3D11_MAP_READ, 0, &pixels));
    std::ofstream bytes(std::filesystem::path(raw), std::ios::binary);
    for (UINT y = 0; y < desc.Height; ++y) {
        bytes.write(static_cast<const char*>(pixels.pData) + static_cast<size_t>(y) * pixels.RowPitch,
                    static_cast<std::streamsize>(desc.Width) * 4);
    }
    device.context->Unmap(staging.get(), 0);
    bytes.close();
    if (!bytes) {
        throw std::runtime_error("Could not write the raw BGRA compositor frame");
    }
    frame.Close();
    arrived.revoke();
    session.Close();
    pool.Close();
    std::ofstream info{std::filesystem::path(metadata)};
    info << "{\"width\":" << size.Width << ",\"height\":" << size.Height << ",\"crop\":["
         << crop.x << ',' << crop.y << ',' << crop.width << ',' << crop.height << "],\"pid\":" << pid
         << ",\"hwnd\":" << reinterpret_cast<std::uintptr_t>(hwnd)
         << ",\"frame_100ns\":" << presented << ",\"receive_qpc\":" << received.QuadPart
         << ",\"qpc_hz\":" << frequency.QuadPart << ",\"driver\":\"" << device.driver << "\"}\n";
    if (!info) {
        throw std::runtime_error("Could not write the captured frame metadata");
    }
}

int wmain(int argc, wchar_t** argv) {
    try {
        init_apartment(apartment_type::multi_threaded);
        auto device = start_device();
        if (argc == 2 && std::wstring_view(argv[1]) == L"--check") {
            std::cout << "WGC and D3D11 initialization passed: " << device.driver << '\n';
        } else if (argc == 5 && std::wstring_view(argv[1]) == L"--capture") {
            capture(device, argv[2], argv[3], argv[4]);
        } else {
            throw std::runtime_error("Expected --check or --capture TITLE FRAME.bgra FRAME.json");
        }
        return 0;
    } catch (const hresult_error& error) {
        std::cerr << "WGC: " << to_string(error.message()) << " (HRESULT " << error.code().value << ")\n";
    } catch (const std::exception& error) {
        std::cerr << "WGC: " << error.what() << '\n';
    }
    return 1;
}
