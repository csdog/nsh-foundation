// Standalone WinSDK capability/one-frame probe for a specific visible HWND.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <winrt/base.h>

#include <algorithm>
#include <array>
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <cwchar>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <optional>
#include <string_view>
#include <tuple>
#include <utility>
#include <vector>

#include "wgc-probe-deadline.h"

struct Failure {
    const char* stage;
    HRESULT hr;
};

void check(HRESULT hr, const char* stage) {
    if (FAILED(hr)) throw Failure{stage, hr};
}

struct Result {
    const char* status = "error";
    const char* stage = "arguments";
    HRESULT hr = S_OK;
    HWND hwnd = nullptr;
    DWORD pid = 0;
    HMONITOR monitor = nullptr;
    RECT desktop{};
    LUID adapter{};
    std::int64_t qpc_hz = 0, acquire_start = 0, acquire_end = 0;
    DXGI_OUTDUPL_FRAME_INFO frame{};
    bool release_attempted = false;
    HRESULT release_hr = S_OK;
    bool image_observed = false;
    LONG sample_x = 0, sample_y = 0;
    UINT red = 0, green = 0, blue = 0;
};

std::int64_t qpc() {
    LARGE_INTEGER ticks{};
    if (!QueryPerformanceCounter(&ticks)) throw Failure{"QueryPerformanceCounter", E_FAIL};
    return ticks.QuadPart;
}

std::uint64_t number(const wchar_t* value, std::uint64_t limit) {
    if (*value < L'0' || *value > L'9') throw Failure{"arguments", E_INVALIDARG};
    errno = 0;
    wchar_t* end = nullptr;
    const auto base = *value == L'0' && (value[1] == L'x' || value[1] == L'X') ? 16 : 10;
    const auto parsed = std::wcstoull(value, &end, base);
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
    if (!IsWindow(hwnd) || !IsWindowVisible(hwnd) || IsIconic(hwnd)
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

class FrameLease {
public:
    FrameLease(IDXGIOutputDuplication* duplication, Result& result) : duplication_(duplication), result_(result) {}
    FrameLease(const FrameLease&) = delete;
    FrameLease& operator=(const FrameLease&) = delete;
    ~FrameLease() { release(); }

    HRESULT release() noexcept {
        if (!result_.release_attempted) {
            result_.release_attempted = true;
            result_.release_hr = duplication_->ReleaseFrame();
        }
        return result_.release_hr;
    }

private:
    IDXGIOutputDuplication* duplication_;
    Result& result_;
};

void read_pixel(ID3D11Device* device, ID3D11DeviceContext* context, IDXGIResource* resource, Result& result) {
    if (!resource) throw Failure{"acquired-resource", E_UNEXPECTED};
    winrt::com_ptr<ID3D11Texture2D> texture;
    check(resource->QueryInterface(IID_PPV_ARGS(texture.put())), "acquired-texture");
    D3D11_TEXTURE2D_DESC source_desc{};
    texture->GetDesc(&source_desc);
    if (source_desc.Format != DXGI_FORMAT_B8G8R8A8_UNORM || source_desc.SampleDesc.Count != 1
        || source_desc.Width != static_cast<UINT>(result.desktop.right - result.desktop.left)
        || source_desc.Height != static_cast<UINT>(result.desktop.bottom - result.desktop.top)) {
        throw Failure{"acquired-texture-geometry", E_UNEXPECTED};
    }
    const auto x = static_cast<UINT>(result.sample_x - result.desktop.left);
    const auto y = static_cast<UINT>(result.sample_y - result.desktop.top);
    D3D11_TEXTURE2D_DESC staging_desc{};
    staging_desc.Width = staging_desc.Height = staging_desc.MipLevels = staging_desc.ArraySize = 1;
    staging_desc.Format = source_desc.Format;
    staging_desc.SampleDesc.Count = 1;
    staging_desc.Usage = D3D11_USAGE_STAGING;
    staging_desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    winrt::com_ptr<ID3D11Texture2D> staging;
    check(device->CreateTexture2D(&staging_desc, nullptr, staging.put()), "one-pixel-staging");
    const D3D11_BOX box{x, y, 0, x + 1, y + 1, 1};
    context->CopySubresourceRegion(staging.get(), 0, 0, 0, 0, texture.get(), 0, &box);
    D3D11_MAPPED_SUBRESOURCE mapped{};
    check(context->Map(staging.get(), 0, D3D11_MAP_READ, 0, &mapped), "map-one-pixel");
    if (!mapped.pData || mapped.RowPitch < 4) {
        context->Unmap(staging.get(), 0);
        throw Failure{"mapped-pixel", E_UNEXPECTED};
    }
    const auto* pixel = static_cast<const std::uint8_t*>(mapped.pData);
    result.red = pixel[2];
    result.green = pixel[1];
    result.blue = pixel[0];
    context->Unmap(staging.get(), 0);
}

void capture(Result& result, UINT timeout_ms) {
    if (!SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)) {
        throw Failure{"per-monitor-DPI", E_FAIL};
    }
    LARGE_INTEGER frequency{};
    if (!QueryPerformanceFrequency(&frequency) || frequency.QuadPart <= 0) {
        throw Failure{"QueryPerformanceFrequency", E_FAIL};
    }
    result.qpc_hz = frequency.QuadPart;
    const auto initial = target_geometry(result.hwnd, result.pid);
    result.monitor = initial.monitor;
    result.desktop = initial.desktop;
    RECT visible{};
    if (!IntersectRect(&visible, &initial.desktop, &initial.client)) {
        throw Failure{"visible-client-intersection", DXGI_ERROR_NOT_FOUND};
    }
    result.sample_x = visible.left + (visible.right - visible.left) / 2;
    result.sample_y = visible.top + (visible.bottom - visible.top) / 2;

    const auto selected = output_for(initial);
    DXGI_ADAPTER_DESC1 adapter_desc{};
    check(selected.adapter->GetDesc1(&adapter_desc), "adapter-description");
    result.adapter = adapter_desc.AdapterLuid;
    winrt::com_ptr<ID3D11Device> device;
    winrt::com_ptr<ID3D11DeviceContext> context;
    check(D3D11CreateDevice(selected.adapter.get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr,
                            D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION,
                            device.put(), nullptr, context.put()), "D3D11CreateDevice");
    winrt::com_ptr<IDXGIOutputDuplication> duplication;
    check(selected.output->DuplicateOutput(device.get(), duplication.put()), "DuplicateOutput");
    winrt::com_ptr<IDXGIResource> resource;
    result.acquire_start = qpc();
    result.hr = duplication->AcquireNextFrame(timeout_ms, &result.frame, resource.put());
    if (FAILED(result.hr)) result.frame = {};
    if (result.hr == DXGI_ERROR_WAIT_TIMEOUT) {
        result.acquire_end = qpc();
        result.status = "timeout";
        result.stage = "AcquireNextFrame";
        return;
    }
    check(result.hr, "AcquireNextFrame");
    FrameLease lease(duplication.get(), result);
    result.acquire_end = qpc();
    const auto present = result.frame.LastPresentTime.QuadPart;
    if (!present && result.frame.AccumulatedFrames == 0) {
        check(lease.release(), "ReleaseFrame");
        result.status = "pointer-only";
        result.stage = "AcquireNextFrame";
        return;
    }
    if (present <= 0 || present > result.acquire_end || result.frame.AccumulatedFrames == 0) {
        throw Failure{"frame-timing", E_UNEXPECTED};
    }
    read_pixel(device.get(), context.get(), resource.get(), result);
    check(lease.release(), "ReleaseFrame");
    const auto final = target_geometry(result.hwnd, result.pid);
    if (final.monitor != initial.monitor || !EqualRect(&final.desktop, &initial.desktop)
        || !EqualRect(&final.client, &initial.client)) {
        throw Failure{"geometry-changed", DXGI_ERROR_ACCESS_LOST};
    }
    result.image_observed = true;
    result.status = "desktop-frame";
    result.stage = "one-pixel-readback";
}

bool same_target(const Geometry& a, const Geometry& b) {
    return a.monitor == b.monitor && EqualRect(&a.desktop, &b.desktop) && EqualRect(&a.client, &b.client);
}

bool contained(const RECT& inner, const RECT& outer) {
    return inner.left < inner.right && inner.top < inner.bottom
        && outer.left <= inner.left && outer.top <= inner.top
        && inner.right <= outer.right && inner.bottom <= outer.bottom;
}

std::array<RECT, 6> sheet_regions(const Geometry& target) {
    const auto [left, top, right, bottom] = target.client;
    const auto width = right - left;
    const auto height = bottom - top;
    const auto scan_right = std::min(right, target.desktop.right);
    const auto line = [&](LONG fraction) -> RECT {
        const LONG y = top + height * fraction / 100;
        return {left + width / 2, y, scan_right, y + 1};
    };
    const std::array<RECT, 6> regions{{
        {left + width / 24, top + height / 8, left + width / 5, top + height / 6},
        {left + 7 * width / 8, top + height / 2, left + 15 * width / 16, top + 5 * height / 8},
        line(24), line(32), line(53), line(65),
    }};
    for (const auto& region : regions) {
        if (!contained(region, target.client) || !contained(region, target.desktop)) {
            throw Failure{"sheet-roi-unavailable", DXGI_ERROR_UNSUPPORTED};
        }
    }
    return regions;
}

std::size_t rgb_bytes(const RECT& rect) {
    return static_cast<std::size_t>(rect.right - rect.left) * (rect.bottom - rect.top) * 3;
}

void write_rect(std::ostream& out, const RECT& rect) {
    out << '[' << rect.left << ',' << rect.top << ',' << rect.right << ',' << rect.bottom << ']';
}

constexpr std::size_t max_readback_rgb = 65536;

class Readback {
public:
    Readback(ID3D11Device* device, const RECT* areas, std::size_t count) : areas_(areas), count_(count) {
        for (std::size_t i = 0; i < count; ++i) {
            const auto& area = areas[i];
            width_ = std::max(width_, static_cast<UINT>(area.right - area.left));
            height_ += static_cast<UINT>(area.bottom - area.top);
            stride_ += rgb_bytes(area);
        }
        if (!width_ || !height_ || stride_ > max_readback_rgb) throw Failure{"readback-size", E_INVALIDARG};
        D3D11_TEXTURE2D_DESC desc{};
        desc.Width = width_;
        desc.Height = height_;
        desc.MipLevels = desc.ArraySize = 1;
        desc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        desc.SampleDesc.Count = 1;
        desc.Usage = D3D11_USAGE_STAGING;
        desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        check(device->CreateTexture2D(&desc, nullptr, staging_.put()), "roi-staging");
    }

    void copy(ID3D11DeviceContext* context, ID3D11Texture2D* texture, const RECT& desktop) {
        UINT row = 0;
        for (std::size_t i = 0; i < count_; ++i) {
            const auto& area = areas_[i];
            const D3D11_BOX box{
                static_cast<UINT>(area.left - desktop.left), static_cast<UINT>(area.top - desktop.top), 0,
                static_cast<UINT>(area.right - desktop.left), static_cast<UINT>(area.bottom - desktop.top), 1,
            };
            context->CopySubresourceRegion(staging_.get(), 0, 0, row, 0, texture, 0, &box);
            row += box.bottom - box.top;
        }
    }

    std::optional<std::vector<std::uint8_t>> map(ID3D11DeviceContext* context, bool deferred) {
        std::vector<std::uint8_t> rgb(stride_);
        D3D11_MAPPED_SUBRESOURCE mapped{};
        const auto status = context->Map(staging_.get(), 0, D3D11_MAP_READ,
                                         deferred ? static_cast<UINT>(D3D11_MAP_FLAG_DO_NOT_WAIT) : 0u, &mapped);
        if (deferred && status == DXGI_ERROR_WAS_STILL_DRAWING) return std::nullopt;
        check(status, "map-roi");
        if (!mapped.pData || mapped.RowPitch < width_ * 4) {
            context->Unmap(staging_.get(), 0);
            throw Failure{"mapped-roi", E_UNEXPECTED};
        }
        const auto* source = static_cast<const std::uint8_t*>(mapped.pData);
        auto dest = rgb.begin();
        UINT row = 0;
        for (std::size_t i = 0; i < count_; ++i) {
            const auto& area = areas_[i];
            for (LONG y = area.top; y < area.bottom; ++y, ++row) {
                const auto* pixel = source + static_cast<std::size_t>(row) * mapped.RowPitch;
                for (LONG x = area.left; x < area.right; ++x, pixel += 4) {
                    *dest++ = pixel[2];
                    *dest++ = pixel[1];
                    *dest++ = pixel[0];
                }
            }
        }
        context->Unmap(staging_.get(), 0);
        return rgb;
    }

    std::vector<std::uint8_t> read(ID3D11DeviceContext* context, ID3D11Texture2D* texture, const RECT& desktop) {
        copy(context, texture, desktop);
        return std::move(map(context, false).value());
    }

    std::size_t stride() const { return stride_; }

private:
    const RECT* areas_;
    std::size_t count_;
    UINT width_{}, height_{};
    std::size_t stride_{};
    winrt::com_ptr<ID3D11Texture2D> staging_;
};

class RawFrames {
public:
    explicit RawFrames(const std::filesystem::path& path) : bytes_(path, std::ios::binary) {
        bytes_.exceptions(std::ios::badbit | std::ios::failbit);
    }

    int append(std::vector<std::uint8_t> next) {
        if (next == last_) return index_;
        if (index_ == 95) throw Failure{"roi-frame-cap", HRESULT_FROM_WIN32(ERROR_BUFFER_OVERFLOW)};
        bytes_.write(reinterpret_cast<const char*>(next.data()), next.size());
        bytes_.flush();
        last_ = std::move(next);
        return ++index_;
    }

private:
    std::ofstream bytes_;
    std::vector<std::uint8_t> last_;
    int index_ = -1;
};

enum class ReadbackMode { existing, blocking, deferred };

struct PollReceipt {
    std::int64_t begin, acquired, released, presented;
    const char* kind;
    UINT count;
    int sheet_index = -1, control_index = -1;
    HRESULT status = S_OK;
    bool complete = true;
    std::int64_t copied = 0, submitted = 0, map_begin = 0, map_end = 0;
    int slot = -1;
};

struct StagingSlot {
    std::optional<Readback> sheet;
    std::optional<Readback> packed;
    std::size_t poll = 0;
    bool has_control = false;
};

void observe(Result& result, const std::filesystem::path& folder, ReadbackMode mode, UINT poll_timeout) {
    const probe_deadline::Timer poll_timer{poll_timeout == 0};
    if (!SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)) {
        throw Failure{"per-monitor-DPI", E_FAIL};
    }
    LARGE_INTEGER frequency{};
    if (!QueryPerformanceFrequency(&frequency) || frequency.QuadPart <= 0) {
        throw Failure{"QueryPerformanceFrequency", E_FAIL};
    }
    result.qpc_hz = frequency.QuadPart;
    const auto initial = target_geometry(result.hwnd, result.pid);
    result.monitor = initial.monitor;
    result.desktop = initial.desktop;
    const auto regions = sheet_regions(initial);
    const auto selected = output_for(initial);
    DXGI_ADAPTER_DESC1 adapter_desc{};
    check(selected.adapter->GetDesc1(&adapter_desc), "adapter-description");
    result.adapter = adapter_desc.AdapterLuid;
    winrt::com_ptr<ID3D11Device> device;
    winrt::com_ptr<ID3D11DeviceContext> context;
    check(D3D11CreateDevice(selected.adapter.get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr,
                            D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION,
                            device.put(), nullptr, context.put()), "D3D11CreateDevice");
    winrt::com_ptr<IDXGIOutputDuplication> duplication;
    check(selected.output->DuplicateOutput(device.get(), duplication.put()), "DuplicateOutput");

    std::array<RECT, std::tuple_size_v<decltype(regions)> + 1> packed_regions{};
    auto& control = packed_regions.back();
    std::optional<Readback> sheet(std::in_place, device.get(), regions.data(), regions.size());
    const auto sheet_stride = sheet->stride();
    std::optional<Readback> control_readback;
    bool packed_control = false;
    std::array<StagingSlot, 4> ring;
    std::size_t head = 0, pending = 0, emitted = 0;
    if (mode == ReadbackMode::deferred) {
        for (auto& slot : ring) slot.sheet.emplace(device.get(), regions.data(), regions.size());
    }
    std::vector<PollReceipt> receipts;
    if (mode != ReadbackMode::existing) receipts.reserve(3500);
    RawFrames sheet_frames(folder / "sheet.rgb"), control_frames(folder / "control.rgb");
    std::ofstream polls(folder / "polls.csv");
    polls.exceptions(std::ios::badbit | std::ios::failbit);
    polls << "begin_qpc,acquired_qpc,released_qpc,kind,present_qpc,accumulated_frames,sheet_index,control_index,hresult\n";
    std::ofstream timing;
    if (mode != ReadbackMode::existing) {
        timing.exceptions(std::ios::badbit | std::ios::failbit);
        timing.open(folder / "readback-timing.csv");
        timing << "begin_qpc,copied_qpc,submitted_qpc,map_begin_qpc,map_end_qpc,slot\n" << std::flush;
    }
    const auto write_poll = [&](const PollReceipt& poll) {
        polls << poll.begin << ',' << poll.acquired << ',' << poll.released << ',' << poll.kind << ','
              << poll.presented << ',' << poll.count << ',' << poll.sheet_index << ',' << poll.control_index
              << ',' << static_cast<std::uint32_t>(poll.status) << '\n' << std::flush;
        if (timing.is_open() && poll.map_end) {
            timing << poll.begin << ',' << poll.copied << ',' << poll.submitted << ',' << poll.map_begin
                   << ',' << poll.map_end << ',' << poll.slot << '\n' << std::flush;
        }
    };
    const auto drain = [&] {
        while (pending) {
            auto& slot = ring[head];
            auto& poll = receipts[slot.poll];
            auto& readback = slot.has_control ? *slot.packed : *slot.sheet;
            const auto map_begin = qpc();
            auto pixels = readback.map(context.get(), true);
            if (!pixels) break;
            poll.map_begin = map_begin;
            poll.map_end = qpc();
            if (slot.has_control) {
                const auto first = pixels->begin() + static_cast<std::ptrdiff_t>(sheet_stride);
                poll.control_index = control_frames.append(std::vector<std::uint8_t>(first, pixels->end()));
                pixels->resize(sheet_stride);
            }
            poll.sheet_index = sheet_frames.append(std::move(*pixels));
            poll.complete = true;
            head = (head + 1) % ring.size();
            --pending;
        }
        while (emitted < receipts.size() && receipts[emitted].complete) write_poll(receipts[emitted++]);
    };
    {
        std::ofstream ready(folder / "layout.partial");
        ready.exceptions(std::ios::badbit | std::ios::failbit);
        ready << "{\"pid\":" << result.pid << ",\"hwnd\":" << reinterpret_cast<std::uintptr_t>(result.hwnd)
              << ",\"monitor_id\":" << reinterpret_cast<std::uintptr_t>(result.monitor)
              << ",\"qpc_hz\":" << result.qpc_hz << ",\"poll_timeout_ms\":" << poll_timeout
              << ",\"adapter_luid\":["
              << result.adapter.HighPart << ',' << result.adapter.LowPart << "],\"monitor\":";
        write_rect(ready, initial.desktop);
        ready << ",\"client\":";
        write_rect(ready, initial.client);
        ready << ",\"sheet_stride\":" << sheet_stride << ",\"sheet_rects\":[";
        for (std::size_t i = 0; i < regions.size(); ++i) {
            if (i) ready << ',';
            write_rect(ready, regions[i]);
        }
        ready << "]}\n";
        ready.close();
    }
    std::filesystem::rename(folder / "layout.partial", folder / "layout.json");

    const auto deadline = qpc() + 12 * result.qpc_hz;
    const auto stop = folder / "stop";
    const auto control_path = folder / "control.rect";
    int image_samples = 0;
    int iteration = 0;
    const int iteration_limit = poll_timeout == 0 ? 24000 : 3500;
    for (; iteration < iteration_limit && qpc() < deadline && !std::filesystem::exists(stop); ++iteration) {
        if (mode == ReadbackMode::deferred) drain();
        if (!same_target(initial, target_geometry(result.hwnd, result.pid))) {
            throw Failure{"geometry-changed", DXGI_ERROR_ACCESS_LOST};
        }
        if (!packed_control && !control_readback && std::filesystem::exists(control_path)) {
            std::ifstream slot(control_path);
            if (!(slot >> control.left >> control.top >> control.right >> control.bottom)
                || !contained(control, initial.desktop) || control.right - control.left != 16
                || control.bottom - control.top != 16) {
                throw Failure{"control-roi", E_INVALIDARG};
            }
            RECT overlap{};
            if (IntersectRect(&overlap, &control, &initial.client)) throw Failure{"control-client-overlap", E_INVALIDARG};
            if (rgb_bytes(control) <= max_readback_rgb - sheet_stride) {
                std::copy(regions.begin(), regions.end(), packed_regions.begin());
                // The original regions stay first and the disjoint control appends to the same staging texture.
                if (mode == ReadbackMode::deferred) {
                    for (auto& item : ring) item.packed.emplace(device.get(), packed_regions.data(), packed_regions.size());
                } else {
                    sheet.emplace(device.get(), packed_regions.data(), packed_regions.size());
                }
                packed_control = true;
            } else {
                if (mode != ReadbackMode::existing) throw Failure{"profile-needs-packed-control", E_INVALIDARG};
                control_readback.emplace(device.get(), &control, 1);
            }
        }

        Result frame;
        winrt::com_ptr<IDXGIResource> resource;
        int sheet_index = -1, control_index = -1;
        const auto begin = qpc();
        const HRESULT acquired = duplication->AcquireNextFrame(poll_timeout, &frame.frame, resource.put());
        const auto arrived = qpc();
        const auto presented = frame.frame.LastPresentTime.QuadPart;
        const auto count = frame.frame.AccumulatedFrames;
        const char* kind = "error";
        HRESULT status = acquired;
        if (acquired == DXGI_ERROR_WAIT_TIMEOUT) {
            kind = "timeout";
        } else if (SUCCEEDED(acquired)) {
            FrameLease lease(duplication.get(), frame);
            if (!presented && !count) {
                kind = "pointer";
            } else if (presented > 0 && presented <= arrived && count && resource) {
                winrt::com_ptr<ID3D11Texture2D> texture;
                check(resource->QueryInterface(IID_PPV_ARGS(texture.put())), "acquired-texture");
                D3D11_TEXTURE2D_DESC desc{};
                texture->GetDesc(&desc);
                if (desc.Format != DXGI_FORMAT_B8G8R8A8_UNORM || desc.SampleDesc.Count != 1
                    || desc.Width != static_cast<UINT>(result.desktop.right - result.desktop.left)
                    || desc.Height != static_cast<UINT>(result.desktop.bottom - result.desktop.top)) {
                    throw Failure{"acquired-texture-geometry", E_UNEXPECTED};
                }
                PollReceipt poll{begin, arrived, 0, presented, "desktop", count};
                if (mode == ReadbackMode::deferred) {
                    // Only the copy commands may use the duplication image. The
                    // pending slot stores its own staging texture and no DXGI resource.
                    if (pending == ring.size()) {
                        throw Failure{"staging-ring-full", HRESULT_FROM_WIN32(ERROR_BUFFER_OVERFLOW)};
                    }
                    const auto tail = (head + pending) % ring.size();
                    auto& slot = ring[tail];
                    auto& readback = packed_control ? *slot.packed : *slot.sheet;
                    readback.copy(context.get(), texture.get(), initial.desktop);
                    poll.copied = qpc();
                    context->Flush();
                    poll.submitted = qpc();
                    check(lease.release(), "ReleaseFrame");
                    poll.released = qpc();
                    poll.slot = static_cast<int>(tail);
                    poll.complete = false;
                    slot.poll = receipts.size();
                    slot.has_control = packed_control;
                    receipts.push_back(poll);
                    ++pending;
                    ++image_samples;
                    continue;
                }
                std::vector<std::uint8_t> pixels;
                if (mode == ReadbackMode::blocking) {
                    sheet->copy(context.get(), texture.get(), initial.desktop);
                    poll.copied = poll.submitted = qpc(); // Map submits the copy in this profile.
                    poll.map_begin = qpc();
                    pixels = std::move(sheet->map(context.get(), false).value());
                    poll.map_end = qpc();
                } else {
                    pixels = sheet->read(context.get(), texture.get(), initial.desktop);
                }
                std::vector<std::uint8_t> control_pixels;
                if (control_readback) control_pixels = control_readback->read(context.get(), texture.get(), initial.desktop);
                check(lease.release(), "ReleaseFrame");
                poll.released = qpc();
                if (packed_control) {
                    control_pixels.assign(pixels.begin() + static_cast<std::ptrdiff_t>(sheet_stride), pixels.end());
                    pixels.resize(sheet_stride);
                }
                sheet_index = sheet_frames.append(std::move(pixels));
                if (packed_control || control_readback) control_index = control_frames.append(std::move(control_pixels));
                ++image_samples;
                poll.sheet_index = sheet_index;
                poll.control_index = control_index;
                write_poll(poll);
                continue;
            } else {
                status = E_UNEXPECTED;
            }
            const HRESULT released = lease.release();
            if (FAILED(released)) status = released;
        }
        PollReceipt poll{begin, arrived, qpc(), presented, kind, count};
        poll.status = status;
        if (mode == ReadbackMode::deferred) receipts.push_back(poll);
        else write_poll(poll);
        if (acquired != DXGI_ERROR_WAIT_TIMEOUT) check(status, "AcquireNextFrame-or-ReleaseFrame");
        // Nonblocking acquisition still yields to the compositor and timing probes.
        else if (poll_timeout == 0) poll_timer.wait_until(poll.released + result.qpc_hz / 2000, result.qpc_hz);
    }
    if (!std::filesystem::exists(stop)) throw Failure{"observer-coverage-limit", HRESULT_FROM_WIN32(ERROR_TIMEOUT)};
    if (mode == ReadbackMode::deferred) {
        const auto drain_deadline = qpc() + result.qpc_hz / 10;
        do {
            drain();
            if (!pending) break;
            Sleep(1);
        } while (qpc() < drain_deadline);
        if (pending || emitted != receipts.size()) {
            throw Failure{"staging-ring-incomplete", HRESULT_FROM_WIN32(ERROR_TIMEOUT)};
        }
    }
    if (!image_samples) throw Failure{"observer-no-desktop-frames", E_UNEXPECTED};
    result.status = "desktop-stream";
    result.stage = "roi-readback";
}

void wait_vblank(Result& result, const std::filesystem::path& folder) {
    if (!SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)) {
        throw Failure{"per-monitor-DPI", E_FAIL};
    }
    LARGE_INTEGER frequency{};
    if (!QueryPerformanceFrequency(&frequency) || frequency.QuadPart <= 0) {
        throw Failure{"QueryPerformanceFrequency", E_FAIL};
    }
    const auto initial = target_geometry(result.hwnd, result.pid);
    const auto selected = output_for(initial);
    DXGI_OUTPUT_DESC output{};
    check(selected.output->GetDesc(&output), "output-description");
    DXGI_ADAPTER_DESC1 adapter{};
    check(selected.adapter->GetDesc1(&adapter), "adapter-description");
    DEVMODEW mode{};
    mode.dmSize = static_cast<WORD>(sizeof(mode));
    if (!EnumDisplaySettingsExW(output.DeviceName, ENUM_CURRENT_SETTINGS, &mode, 0)
        || mode.dmDisplayFrequency <= 1) {
        throw Failure{"wait-refresh-mode", E_FAIL};
    }
    result.monitor = initial.monitor;
    result.desktop = initial.desktop;
    result.adapter = adapter.AdapterLuid;
    result.qpc_hz = frequency.QuadPart;
    const auto layout = folder / "wait-layout.json";
    const auto pending = folder / "wait-layout.partial";
    {
        std::ofstream file(pending);
        file << "{\"pid\":" << result.pid << ",\"hwnd\":" << reinterpret_cast<std::uintptr_t>(result.hwnd)
             << ",\"monitor_id\":" << reinterpret_cast<std::uintptr_t>(result.monitor)
             << ",\"adapter_luid\":[" << result.adapter.HighPart << ',' << result.adapter.LowPart
             << "],\"qpc_hz\":" << result.qpc_hz << ",\"refresh_hz\":" << mode.dmDisplayFrequency << ",\"monitor\":";
        write_rect(file, initial.desktop);
        file << ",\"client\":";
        write_rect(file, initial.client);
        file << "}\n";
        file.close();
        if (!file) throw Failure{"wait-layout-write", E_FAIL};
    }
    std::filesystem::rename(pending, layout);
    std::ofstream waits(folder / "wait-vblank.csv");
    waits.exceptions(std::ios::badbit | std::ios::failbit);
    waits << "before_qpc,after_qpc,hresult\n" << std::flush;
    const auto start = qpc();
    const auto stop = folder / "wait-stop";
    for (int count = 0; !std::filesystem::exists(stop); ++count) {
        if (count == 256 || qpc() - start > 4 * result.qpc_hz) {
            throw Failure{"wait-coverage-limit", HRESULT_FROM_WIN32(ERROR_TIMEOUT)};
        }
        const auto before = qpc();
        const auto hr = selected.output->WaitForVBlank();
        const auto after = qpc();
        waits << before << ',' << after << ',' << static_cast<std::uint32_t>(hr) << '\n' << std::flush;
        if (hr != S_OK) throw Failure{"WaitForVBlank", hr};
        if (count == 1) {
            std::ofstream ready(folder / "wait-ready");
            if (!ready) throw Failure{"wait-ready-write", E_FAIL};
        }
    }
    if (!same_target(initial, target_geometry(result.hwnd, result.pid))) {
        throw Failure{"geometry-changed", DXGI_ERROR_ACCESS_LOST};
    }
    result.status = "vblank-wait";
    result.stage = "WaitForVBlank";
}

void write_hresult(HRESULT hr) {
    std::cout << "\"0x" << std::hex << std::setw(8) << std::setfill('0')
              << static_cast<std::uint32_t>(hr) << std::dec << "\"";
}

void report(const Result& r) {
    std::cout << "{\"status\":\"" << r.status << "\",\"stage\":\"" << r.stage << "\",\"hresult\":";
    write_hresult(r.hr);
    std::cout << ",\"hwnd\":" << reinterpret_cast<std::uintptr_t>(r.hwnd)
              << ",\"pid\":" << r.pid << ",\"monitor\":" << reinterpret_cast<std::uintptr_t>(r.monitor)
              << ",\"desktop_coordinates\":[" << r.desktop.left << ',' << r.desktop.top << ','
              << r.desktop.right << ',' << r.desktop.bottom << ']'
              << ",\"adapter_luid\":[" << r.adapter.HighPart << ',' << r.adapter.LowPart << ']'
              << ",\"qpc_hz\":" << r.qpc_hz << ",\"acquire_start_qpc\":" << r.acquire_start
              << ",\"acquire_end_qpc\":" << r.acquire_end
              << ",\"last_present_qpc\":" << r.frame.LastPresentTime.QuadPart
              << ",\"accumulated_frames\":" << r.frame.AccumulatedFrames << ",\"release_hresult\":";
    if (r.release_attempted) write_hresult(r.release_hr);
    else std::cout << "null";
    std::cout << ",\"image_observed\":" << (r.image_observed ? "true" : "false");
    if (r.image_observed) {
        std::cout << ",\"sample_screen\":[" << r.sample_x << ',' << r.sample_y << "],\"sample_rgb\":["
                  << r.red << ',' << r.green << ',' << r.blue << ']';
    }
    std::cout << "}\n";
}

int wmain(int argc, wchar_t** argv) {
    Result result;
    try {
        const auto option = argc == 5 ? std::wstring_view(argv[1]) : std::wstring_view{};
        const bool polling = option == L"--observe-deferred-zero";
        const bool watching = option == L"--observe" || option == L"--observe-blocking"
            || option == L"--observe-deferred" || polling;
        const bool waiting = argc == 5 && std::wstring_view(argv[1]) == L"--wait-vblank";
        if (!watching && !waiting && argc != 3 && argc != 4) throw Failure{"arguments: HWND PID [TIMEOUT_MS]", E_INVALIDARG};
        const int handle_arg = watching || waiting ? 2 : 1;
        result.hwnd = reinterpret_cast<HWND>(static_cast<std::uintptr_t>(
            number(argv[handle_arg], std::numeric_limits<std::uintptr_t>::max())));
        result.pid = static_cast<DWORD>(number(argv[handle_arg + 1], std::numeric_limits<DWORD>::max()));
        if (watching) {
            ReadbackMode mode = ReadbackMode::existing;
            if (option == L"--observe-blocking") mode = ReadbackMode::blocking;
            if (option == L"--observe-deferred" || polling) mode = ReadbackMode::deferred;
            observe(result, argv[4], mode, polling ? 0 : 5);
        }
        else if (waiting) wait_vblank(result, argv[4]);
        else capture(result, argc == 4 ? static_cast<UINT>(number(argv[3], 2000)) : 1000);
    } catch (const Failure& error) {
        result.stage = error.stage;
        result.hr = error.hr;
        if (error.hr == DXGI_ERROR_UNSUPPORTED) result.status = "unsupported";
        else if (error.hr == E_ACCESSDENIED || error.hr == DXGI_ERROR_NOT_CURRENTLY_AVAILABLE
                 || error.hr == DXGI_ERROR_SESSION_DISCONNECTED || error.hr == DXGI_ERROR_ACCESS_LOST) {
            result.status = "unavailable";
        }
    } catch (const std::exception& error) {
        result.stage = "observer-io";
        result.hr = E_FAIL;
        std::cerr << error.what() << '\n';
    }
    report(result);
    if (result.image_observed || std::string_view(result.status) == "desktop-stream"
        || std::string_view(result.status) == "vblank-wait") return 0;
    return std::string_view(result.status) == "timeout" || std::string_view(result.status) == "pointer-only" ? 2 : 1;
}
