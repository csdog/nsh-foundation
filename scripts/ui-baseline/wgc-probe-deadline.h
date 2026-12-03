#pragma once

#include <cstdint>

#ifdef _WIN32
#include <windows.h>
#include <winrt/base.h>
#include <stdexcept>
#endif

namespace probe_deadline {

// Divide the index as well as the frequency to avoid accumulating a rounded period.
constexpr std::int64_t refresh(std::int64_t start, std::int64_t frequency, int index) {
    return start + (frequency * index + 32) / 64;
}

constexpr std::int64_t relative_due(std::int64_t remaining, std::int64_t frequency) {
    return -((remaining * 10000000 + frequency - 1) / frequency);
}

#ifdef _WIN32
class Timer {
public:
    explicit Timer(bool enabled) {
        if (enabled) {
            handle_ = winrt::handle{CreateWaitableTimerExW(
                nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_MODIFY_STATE | SYNCHRONIZE)};
            winrt::check_bool(handle_.get() != nullptr);
        }
    }

    static std::int64_t counter() {
        LARGE_INTEGER ticks{};
        winrt::check_bool(QueryPerformanceCounter(&ticks));
        return ticks.QuadPart;
    }

    void wait_until(std::int64_t deadline, std::int64_t frequency) const {
        for (auto left = deadline - counter(); left > 0; left = deadline - counter()) {
            LARGE_INTEGER due{};
            due.QuadPart = relative_due(left, frequency);
            winrt::check_bool(SetWaitableTimer(handle_.get(), &due, 0, nullptr, nullptr, FALSE));
            if (WaitForSingleObject(handle_.get(), 500) != WAIT_OBJECT_0) {
                throw std::runtime_error("The diagnostic high-resolution timer did not signal");
            }
        }
    }

private:
    winrt::handle handle_;
};
#endif

} // namespace probe_deadline
