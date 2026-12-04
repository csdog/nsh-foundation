// Independently collect composed desktop pixels for a verified, foreground Sheet client.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <winrt/base.h>

#include <algorithm>
#include <array>
#include <cstring>
#include <cerrno>
#include <cstdint>
#include <cwchar>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

struct Failure {
    const char* stage;
    HRESULT hr;
};

void check(HRESULT hr, const char* stage) {
    if (FAILED(hr)) throw Failure{stage, hr};
}

std::int64_t qpc() {
    LARGE_INTEGER ticks{};
    if (!QueryPerformanceCounter(&ticks)) throw Failure{"QueryPerformanceCounter", E_FAIL};
    return ticks.QuadPart;
}

std::uint64_t number(const wchar_t* value, std::uint64_t limit) {
    if (*value < L'0' || *value > L'9') throw Failure{"arguments", E_INVALIDARG};
    errno = 0;
    wchar_t* end = nullptr;
    const auto parsed = std::wcstoull(value, &end, 10);
    if (errno == ERANGE || end == value || *end != L'\0' || parsed == 0 || parsed > limit) {
        throw Failure{"arguments", E_INVALIDARG};
    }
    return parsed;
}

struct Geometry {
    HMONITOR monitor;
    RECT desktop;
    RECT client;
};

Geometry target_geometry(HWND hwnd, DWORD pid) {
    DWORD owner = 0;
    if (GetForegroundWindow() != hwnd || GetDpiForWindow(hwnd) != 96 || !IsWindowVisible(hwnd) || IsIconic(hwnd)
        || !GetWindowThreadProcessId(hwnd, &owner) || owner != pid) {
        throw Failure{"window-identity", HRESULT_FROM_WIN32(ERROR_INVALID_WINDOW_HANDLE)};
    }
    const auto monitor = MonitorFromWindow(hwnd, MONITOR_DEFAULTTONULL);
    MONITORINFO info{};
    info.cbSize = sizeof(info);
    RECT client{};
    if (!monitor || !GetMonitorInfoW(monitor, &info) || !GetClientRect(hwnd, &client)) {
        throw Failure{"window-geometry", E_FAIL};
    }
    POINT a{client.left, client.top}, b{client.right, client.bottom};
    if (!ClientToScreen(hwnd, &a) || !ClientToScreen(hwnd, &b)) {
        throw Failure{"client-screen-coordinates", E_FAIL};
    }
    if (b.x - a.x != 1028 || b.y - a.y != 749 || a.x < info.rcWork.left || a.y < info.rcWork.top
        || b.x > info.rcWork.right || b.y > info.rcWork.bottom) {
        throw Failure{"unexpected-full-client-bounds", E_INVALIDARG};
    }
    return {monitor, info.rcMonitor, {a.x, a.y, b.x, b.y}};
}

struct Output {
    winrt::com_ptr<IDXGIAdapter1> adapter;
    winrt::com_ptr<IDXGIOutput1> output;
};

Output output_for(const Geometry& target) {
    winrt::com_ptr<IDXGIFactory1> factory;
    check(CreateDXGIFactory1(IID_PPV_ARGS(factory.put())), "CreateDXGIFactory1");
    Output match;
    for (UINT i = 0;; ++i) {
        winrt::com_ptr<IDXGIAdapter1> adapter;
        const HRESULT next_adapter = factory->EnumAdapters1(i, adapter.put());
        if (next_adapter == DXGI_ERROR_NOT_FOUND) break;
        check(next_adapter, "EnumAdapters1");
        for (UINT j = 0;; ++j) {
            winrt::com_ptr<IDXGIOutput> output;
            const HRESULT next_output = adapter->EnumOutputs(j, output.put());
            if (next_output == DXGI_ERROR_NOT_FOUND) break;
            check(next_output, "EnumOutputs");
            DXGI_OUTPUT_DESC desc{};
            check(output->GetDesc(&desc), "output-description");
            if (desc.Monitor != target.monitor) continue;
            if (!desc.AttachedToDesktop || desc.Rotation != DXGI_MODE_ROTATION_IDENTITY
                || !EqualRect(&desc.DesktopCoordinates, &target.desktop) || match.output) {
                throw Failure{"monitor-desktop-coordinates", DXGI_ERROR_INVALID_CALL};
            }
            check(output->QueryInterface(IID_PPV_ARGS(match.output.put())), "IDXGIOutput1");
            match.adapter = adapter;
        }
    }
    if (!match.output || !factory->IsCurrent()) throw Failure{"monitor-output", DXGI_ERROR_NOT_FOUND};
    return match;
}


bool same_geometry(const Geometry& a, const Geometry& b) {
    return a.monitor == b.monitor && EqualRect(&a.desktop, &b.desktop) && EqualRect(&a.client, &b.client);
}

// The legacy DXGI probe also uses one staging texture and validates the
// originating output. Preserve original packed BGRA bytes for the entire client.
class Readback {
public:
    Readback(ID3D11Device* device, RECT region, const RECT& screen)
        : bounds_{static_cast<UINT>(region.left - screen.left), static_cast<UINT>(region.top - screen.top), 0,
                  static_cast<UINT>(region.right - screen.left), static_cast<UINT>(region.bottom - screen.top), 1},
          width_(bounds_.right - bounds_.left), height_(bounds_.bottom - bounds_.top) {
        D3D11_TEXTURE2D_DESC description{};
        description.Width = width_;
        description.Height = height_;
        description.MipLevels = description.ArraySize = 1;
        description.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        description.SampleDesc.Count = 1;
        description.Usage = D3D11_USAGE_STAGING;
        description.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        check(device->CreateTexture2D(&description, nullptr, staging_.put()), "create-staging");
    }

    void enqueue(ID3D11DeviceContext* context, ID3D11Texture2D* texture) const {
        context->CopySubresourceRegion(staging_.get(), 0, 0, 0, 0, texture, 0, &bounds_);
    }

    std::vector<std::uint8_t> read_staging(ID3D11DeviceContext* context) const {
        std::vector<std::uint8_t> pixels(static_cast<std::size_t>(width_) * height_ * 4);
        D3D11_MAPPED_SUBRESOURCE mapped{};
        check(context->Map(staging_.get(), 0, D3D11_MAP_READ, 0, &mapped), "map-client-frame");
        if (!mapped.pData || mapped.RowPitch < width_ * 4) {
            context->Unmap(staging_.get(), 0);
            throw Failure{"source-row-pitch", E_UNEXPECTED};
        }
        const auto* source = static_cast<const std::uint8_t*>(mapped.pData);
        for (UINT y = 0; y < height_; ++y) {
            std::memcpy(pixels.data() + static_cast<std::size_t>(y) * width_ * 4,
                        source + static_cast<std::size_t>(y) * mapped.RowPitch, width_ * 4);
        }
        context->Unmap(staging_.get(), 0);
        return pixels;
    }

    std::vector<std::uint8_t> read(ID3D11DeviceContext* context, ID3D11Texture2D* texture) const {
        enqueue(context, texture);
        return read_staging(context);
    }

private:
    D3D11_BOX bounds_;
    UINT width_, height_;
    winrt::com_ptr<ID3D11Texture2D> staging_;
};

class CopyCompletion {
public:
    explicit CopyCompletion(ID3D11Device* device) {
        const D3D11_QUERY_DESC event{D3D11_QUERY_EVENT, 0};
        check(device->CreateQuery(&event, query_.put()), "create-copy-completion-event");
    }

    void wait(ID3D11DeviceContext* context, std::int64_t qpf) const {
        // Flush submits the copy and event. The event, rather than Flush,
        // proves that the GPU has finished using the borrowed DXGI surface.
        const auto deadline = qpc() + qpf / 4;
        context->End(query_.get());
        context->Flush();
        do {
            BOOL complete = FALSE;
            const HRESULT result = context->GetData(query_.get(), &complete, sizeof(complete),
                                                    D3D11_ASYNC_GETDATA_DONOTFLUSH);
            check(result, "copy-completion-event");
            if (result == S_OK && complete) return;
            SwitchToThread();
        } while (qpc() < deadline);
        throw Failure{"copy-completion-timeout", HRESULT_FROM_WIN32(ERROR_TIMEOUT)};
    }

private:
    winrt::com_ptr<ID3D11Query> query_;
};

class Frames {
public:
    int append(std::vector<std::uint8_t> pixels, std::size_t limit) {
        if (items_.empty() || items_.back() != pixels) {
            if (items_.size() == limit) throw Failure{"original-frame-cap", HRESULT_FROM_WIN32(ERROR_BUFFER_OVERFLOW)};
            items_.push_back(std::move(pixels));
        }
        return static_cast<int>(items_.size()) - 1;
    }

    void save(const std::filesystem::path& path, bool latest = false) const {
        std::ofstream file(path, std::ios::binary);
        file.exceptions(std::ios::badbit | std::ios::failbit);
        const auto first = latest && !items_.empty() ? items_.size() - 1 : 0;
        for (std::size_t i = first; i < items_.size(); ++i) {
            const auto& item = items_[i];
            file.write(reinterpret_cast<const char*>(item.data()), static_cast<std::streamsize>(item.size()));
        }
    }

private:
    std::vector<std::vector<std::uint8_t>> items_;
};

void write_rect(std::ostream& output, const RECT& rect) {
    output << '[' << rect.left << ',' << rect.top << ',' << rect.right << ',' << rect.bottom << ']';
}

void observe(HWND hwnd, DWORD pid, const std::filesystem::path& folder, bool checkpoints) {
    if (!SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)) {
        throw Failure{"per-monitor-DPI", E_FAIL};
    }
    LARGE_INTEGER frequency{};
    if (!QueryPerformanceFrequency(&frequency) || frequency.QuadPart <= 0) {
        throw Failure{"QueryPerformanceFrequency", E_FAIL};
    }
    const auto target = target_geometry(hwnd, pid);
    if (target.desktop.left != 0 || target.desktop.top != 0 ||
        target.desktop.right != 1440 || target.desktop.bottom != 900) {
        throw Failure{"held-monitor", E_INVALIDARG};
    }
    const RECT control{target.desktop.right - 32, target.desktop.top + 32,
                       target.desktop.right - 16, target.desktop.top + 48};
    RECT overlap{};
    if (IntersectRect(&overlap, &control, &target.client)) throw Failure{"control-overlap", E_INVALIDARG};
    const auto output = output_for(target);
    DXGI_ADAPTER_DESC1 adapter{};
    check(output.adapter->GetDesc1(&adapter), "adapter-description");
    winrt::com_ptr<ID3D11Device> device;
    winrt::com_ptr<ID3D11DeviceContext> context;
    check(D3D11CreateDevice(output.adapter.get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                            nullptr, 0, D3D11_SDK_VERSION, device.put(), nullptr, context.put()), "D3D11CreateDevice");
    winrt::com_ptr<IDXGIOutputDuplication> duplication;
    check(output.output->DuplicateOutput(device.get(), duplication.put()), "DuplicateOutput");
    const Readback client_readback(device.get(), target.client, target.desktop);
    const Readback calibration_readback(device.get(), control, target.desktop);
    std::optional<CopyCompletion> completion;
    std::ofstream transfers;
    if (checkpoints) {
        completion.emplace(device.get());
        transfers.open(folder / "copy-timing.csv");
        transfers.exceptions(std::ios::badbit | std::ios::failbit);
        transfers << "present_qpc,raw_index,accumulated_frames,begin_qpc,acquired_qpc,copy_begin_qpc,"
                     "copy_submitted_qpc,copy_completed_qpc,release_begin_qpc,dxgi_released_qpc,"
                     "map_begin_qpc,map_completed_qpc,poll_completed_qpc\n";
    }
    std::ofstream polls(folder / "polls.csv");
    polls.exceptions(std::ios::badbit | std::ios::failbit);
    polls << "begin_qpc,acquired_qpc,released_qpc,kind,present_qpc,accumulated_frames,client_index,control_index\n";
    {
        std::ofstream ready(folder / "layout.partial");
        ready.exceptions(std::ios::badbit | std::ios::failbit);
        ready << "{\"pid\":" << pid << ",\"hwnd\":" << reinterpret_cast<std::uintptr_t>(hwnd)
              << ",\"monitor_id\":" << reinterpret_cast<std::uintptr_t>(target.monitor)
              << ",\"qpc_hz\":" << frequency.QuadPart << ",\"poll_timeout_ms\":5,\"adapter_luid\":["
              << adapter.AdapterLuid.HighPart << ',' << adapter.AdapterLuid.LowPart << "],\"monitor\":";
        write_rect(ready, target.desktop);
        ready << ",\"client\":";
        write_rect(ready, target.client);
        ready << ",\"control\":";
        write_rect(ready, control);
        if (checkpoints) ready << ",\"copy_completion\":\"gpu-event-before-release\"";
        ready << "}\n";
        ready.close();
    }
    std::filesystem::rename(folder / "layout.partial", folder / "layout.json");

    Frames client, calibration;
    const auto stop = folder / "stop";
    const auto calibrated = folder / "calibrated";
    const auto deadline = qpc() + 16 * frequency.QuadPart;
    auto last_present = std::int64_t{};
    int last_client_index = -1;
    bool calibration_done = false;
    constexpr std::array<const char*, 3> phases{"before", "open", "settled"};
    std::size_t next_phase = 0;
    try {
        for (int i = 0; i < 3500 && qpc() < deadline && !std::filesystem::exists(stop); ++i) {
            if (!same_geometry(target, target_geometry(hwnd, pid))) {
                throw Failure{"client-geometry-changed", DXGI_ERROR_ACCESS_LOST};
            }
            calibration_done = calibration_done || std::filesystem::exists(calibrated);
            if (checkpoints && calibration_done && last_client_index >= 0 && next_phase < phases.size()) {
                const std::string phase = phases[next_phase];
                if (std::filesystem::exists(folder / (phase + "-request"))) {
                    const auto seen = qpc();
                    polls.flush();
                    if (next_phase == 0) calibration.save(folder / "control.bgra");
                    client.save(folder / (phase + "-snapshot.bgra"), true);
                    if (!same_geometry(target, target_geometry(hwnd, pid))) {
                        throw Failure{"checkpoint-owner-changed", DXGI_ERROR_ACCESS_LOST};
                    }
                    const auto ready = folder / (phase + "-checkpoint.json");
                    auto pending = ready;
                    pending += ".partial";
                    std::ofstream receipt(pending);
                    receipt.exceptions(std::ios::badbit | std::ios::failbit);
                    receipt << "{\"phase\":\"" << phase << "\",\"pid\":" << pid
                            << ",\"hwnd\":" << reinterpret_cast<std::uintptr_t>(hwnd)
                            << ",\"qpc_hz\":" << frequency.QuadPart << ",\"poll_count\":" << i
                            << ",\"raw_index\":" << last_client_index << ",\"present_qpc\":" << last_present
                            << ",\"request_seen_qpc\":" << seen << ",\"receipt_qpc\":" << qpc() << "}\n";
                    receipt.close();
                    std::filesystem::rename(pending, ready);
                    ++next_phase;
                }
            }
            DXGI_OUTDUPL_FRAME_INFO metadata{};
            winrt::com_ptr<IDXGIResource> resource;
            const auto begin = qpc();
            const HRESULT result = duplication->AcquireNextFrame(5, &metadata, resource.put());
            const auto acquired = qpc();
            if (result == DXGI_ERROR_WAIT_TIMEOUT) {
                polls << begin << ',' << acquired << ',' << acquired << ",timeout,0,0,-1,-1\n";
                continue;
            }
            check(result, "AcquireNextFrame");
            const auto presented = metadata.LastPresentTime.QuadPart;
            const auto count = metadata.AccumulatedFrames;
            int client_index = -1, control_index = -1;
            std::int64_t copy_begin{}, copy_submitted{}, copy_completed{}, release_begin{}, dxgi_released{},
                         map_begin{}, map_completed{};
            bool held = true;
            bool copy_pending = false;
            const auto release = [&] {
                release_begin = qpc();
                held = false;
                check(duplication->ReleaseFrame(), "ReleaseFrame");
                dxgi_released = qpc();
            };
            try {
                if (presented || count) {
                    if (presented <= last_present || presented > acquired || !count || !resource ||
                        !same_geometry(target, target_geometry(hwnd, pid))) {
                        throw Failure{"invalid-presentation-or-owner", E_UNEXPECTED};
                    }
                    winrt::com_ptr<ID3D11Texture2D> texture;
                    check(resource->QueryInterface(IID_PPV_ARGS(texture.put())), "acquired-texture");
                    D3D11_TEXTURE2D_DESC description{};
                    texture->GetDesc(&description);
                    if (description.Format != DXGI_FORMAT_B8G8R8A8_UNORM || description.SampleDesc.Count != 1 ||
                        description.Width != 1440 || description.Height != 900) {
                        throw Failure{"desktop-output-format", E_UNEXPECTED};
                    }
                    if (completion) {
                        copy_begin = qpc();
                        copy_pending = true;
                        client_readback.enqueue(context.get(), texture.get());
                        if (!calibration_done) calibration_readback.enqueue(context.get(), texture.get());
                        copy_submitted = qpc();
                        completion->wait(context.get(), frequency.QuadPart);
                        copy_pending = false;
                        copy_completed = qpc();
                        release();
                        // The staging allocations are owned by this collector and
                        // the query confirmed that no copy still reads the DD surface.
                        map_begin = qpc();
                        auto pixels = client_readback.read_staging(context.get());
                        auto control_pixels = calibration_done ? std::vector<std::uint8_t>{}
                                                              : calibration_readback.read_staging(context.get());
                        map_completed = qpc();
                        client_index = client.append(std::move(pixels), 48);
                        if (!calibration_done) control_index = calibration.append(std::move(control_pixels), 64);
                    } else {
                        client_index = client.append(client_readback.read(context.get(), texture.get()), 48);
                        if (!calibration_done) {
                            control_index = calibration.append(calibration_readback.read(context.get(), texture.get()), 64);
                        }
                    }
                    if (!same_geometry(target, target_geometry(hwnd, pid))) {
                        throw Failure{"client-geometry-changed", DXGI_ERROR_ACCESS_LOST};
                    }
                    last_present = presented;
                    last_client_index = client_index;
                }
            } catch (...) {
                // If completion was unproved, abandon this entire DXGI/D3D
                // capture session. Never explicitly release a borrowed surface
                // that an in-flight copy may still use.
                if (held && !copy_pending) duplication->ReleaseFrame();
                throw;
            }
            if (held) release();
            const bool read_back = completion && client_index >= 0;
            // The legacy poll end includes readback, packing and ownership validation.
            // Only the separate transfer receipt reports the early DXGI release.
            const auto poll_completed = read_back ? qpc() : dxgi_released;
            polls << begin << ',' << acquired << ',' << poll_completed << ',' << (client_index < 0 ? "pointer" : "desktop")
                  << ',' << presented << ',' << count << ',' << client_index << ',' << control_index << '\n';
            if (read_back) {
                transfers << presented << ',' << client_index << ',' << count << ',' << begin << ',' << acquired
                          << ',' << copy_begin << ',' << copy_submitted << ',' << copy_completed << ','
                          << release_begin << ',' << dxgi_released << ',' << map_begin << ',' << map_completed
                          << ',' << poll_completed << '\n';
            }
        }
        if (!std::filesystem::exists(stop) || !last_present || !calibration_done
            || (checkpoints && next_phase != phases.size())) {
            throw Failure{"incomplete-bounded-observer", HRESULT_FROM_WIN32(ERROR_TIMEOUT)};
        }
    } catch (...) {
        // Preserve the partial originals for diagnosis instead of silently substituting a frame.
        client.save(folder / "client.bgra");
        calibration.save(folder / "control.bgra");
        throw;
    }
    client.save(folder / "client.bgra");
    calibration.save(folder / "control.bgra");
}

int wmain(int argc, wchar_t** argv) {
    try {
        const bool checkpoints = argc == 5 && std::wstring_view(argv[4]) == L"--checkpoints";
        if (argc != 4 && !checkpoints) throw Failure{"expected HWND PID OUTPUT [--checkpoints]", E_INVALIDARG};
        const auto hwnd = reinterpret_cast<HWND>(static_cast<std::uintptr_t>(
            number(argv[1], std::numeric_limits<std::uintptr_t>::max())));
        const auto pid = static_cast<DWORD>(number(argv[2], std::numeric_limits<DWORD>::max()));
        observe(hwnd, pid, argv[3], checkpoints);
        std::cout << "{\"status\":\"desktop-stream\"}\n";
        return 0;
    } catch (const Failure& error) {
        std::cout << "{\"status\":\"error\",\"stage\":\"" << error.stage << "\",\"hresult\":"
                  << static_cast<std::uint32_t>(error.hr) << "}\n";
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 1;
}
