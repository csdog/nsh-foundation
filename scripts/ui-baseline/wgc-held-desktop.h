// Temporary single-output runner mode for the explicit Windows Sheet experiment.
struct HeldDisplay {
    MONITORINFOEXW monitor{};
    DEVMODEW mode{};
    UINT dpi{};
};

HeldDisplay held_display() {
    HeldDisplay result{};
    result.monitor.cbSize = sizeof(result.monitor);
    result.mode.dmSize = sizeof(result.mode);
    POINT origin{};
    if (GetSystemMetrics(SM_CMONITORS) != 1
        || !GetMonitorInfoW(MonitorFromPoint(origin, MONITOR_DEFAULTTOPRIMARY), reinterpret_cast<MONITORINFO*>(&result.monitor))
        || !EnumDisplaySettingsExW(result.monitor.szDevice, ENUM_CURRENT_SETTINGS, &result.mode, 0)
        || result.mode.dmDriverExtra != 0
        || !(result.monitor.dwFlags & MONITORINFOF_PRIMARY)) {
        throw std::runtime_error("Held Sheet requires one known active primary display");
    }
    result.dpi = GetDpiForSystem();
    return result;
}

bool same_display_mode(const DEVMODEW& a, const DEVMODEW& b) {
    return a.dmPelsWidth == b.dmPelsWidth && a.dmPelsHeight == b.dmPelsHeight
        && a.dmBitsPerPel == b.dmBitsPerPel && a.dmDisplayFrequency == b.dmDisplayFrequency
        && a.dmDisplayOrientation == b.dmDisplayOrientation && a.dmDisplayFlags == b.dmDisplayFlags
        && a.dmPosition.x == b.dmPosition.x && a.dmPosition.y == b.dmPosition.y;
}

void log_held_display(const char* stage, const HeldDisplay& display) {
    LARGE_INTEGER ticks{}, frequency{};
    check_bool(QueryPerformanceCounter(&ticks) && QueryPerformanceFrequency(&frequency));
    std::cout << "{\"stage\":\"" << stage << "\",\"qpc\":" << ticks.QuadPart
              << ",\"qpc_hz\":" << frequency.QuadPart << ",\"dpi\":" << display.dpi << ",\"monitor\":";
    write_rect(std::cout, display.monitor.rcMonitor);
    std::cout << ",\"work_area\":";
    write_rect(std::cout, display.monitor.rcWork);
    const auto& mode = display.mode;
    std::cout << ",\"mode\":[" << mode.dmPelsWidth << ',' << mode.dmPelsHeight << ',' << mode.dmBitsPerPel
              << ',' << mode.dmDisplayFrequency << ',' << mode.dmDisplayOrientation << ',' << mode.dmDisplayFlags
              << ',' << mode.dmPosition.x << ',' << mode.dmPosition.y << "]}\n" << std::flush;
}

HeldDisplay await_display(const HeldDisplay& before, const DEVMODEW& wanted) {
    for (int attempt = 0; attempt < 20; ++attempt) {
        const auto observed = held_display();
        if (std::wstring_view(observed.monitor.szDevice) == before.monitor.szDevice
            && observed.dpi == before.dpi && same_display_mode(observed.mode, wanted)
            && observed.monitor.rcMonitor.right - observed.monitor.rcMonitor.left == static_cast<LONG>(wanted.dmPelsWidth)
            && observed.monitor.rcMonitor.bottom - observed.monitor.rcMonitor.top == static_cast<LONG>(wanted.dmPelsHeight)) {
            return observed;
        }
        Sleep(50);
    }
    throw std::runtime_error("Display did not settle at the requested mode");
}

void enter_held_display(const std::filesystem::path& snapshot) {
    const auto current = held_display();
    log_held_display("original", current);
    if (current.dpi != 96 || current.mode.dmPosition.x != 0 || current.mode.dmPosition.y != 0
        || current.mode.dmDisplayOrientation != DMDO_DEFAULT) {
        throw std::runtime_error("Held Sheet requires a 96 DPI primary display at (0, 0) in landscape orientation");
    }
    {
        std::ofstream file(snapshot, std::ios::binary);
        file.write(reinterpret_cast<const char*>(&current), sizeof(current));
        file.close();
        if (!file) throw std::runtime_error("Could not persist the display state before setup");
    }
    // Use an enumerated native mode and preserve refresh, pixel format, rotation and origin.
    auto selected = current.mode;
    if (selected.dmPelsWidth < 1280 || selected.dmPelsHeight < 900) {
        DWORD best_area = 0;
        for (DWORD index = 0; index < 512; ++index) {
            DEVMODEW mode{};
            mode.dmSize = sizeof(mode);
            if (!EnumDisplaySettingsExW(current.monitor.szDevice, index, &mode, 0)) break;
            if (mode.dmPelsWidth < 1280 || mode.dmPelsWidth > 1600
                || mode.dmPelsHeight < 900 || mode.dmPelsHeight > 1080
                || mode.dmDriverExtra != 0 || mode.dmBitsPerPel != current.mode.dmBitsPerPel
                || mode.dmDisplayFrequency != current.mode.dmDisplayFrequency
                || mode.dmDisplayOrientation != current.mode.dmDisplayOrientation
                || mode.dmDisplayFlags != current.mode.dmDisplayFlags
                || mode.dmPosition.x != current.mode.dmPosition.x || mode.dmPosition.y != current.mode.dmPosition.y) continue;
            const DWORD area = mode.dmPelsWidth * mode.dmPelsHeight;
            if (best_area && area >= best_area) continue;
            const auto rc = ChangeDisplaySettingsExW(current.monitor.szDevice, &mode, nullptr, CDS_TEST, nullptr);
            std::cout << "{\"stage\":\"test\",\"size\":[" << mode.dmPelsWidth << ',' << mode.dmPelsHeight
                      << "],\"result\":" << rc << "}\n" << std::flush;
            if (rc == DISP_CHANGE_SUCCESSFUL) {
                selected = mode;
                best_area = area;
            }
        }
        if (!best_area) throw std::runtime_error("No bounded same-refresh larger display mode passed CDS_TEST");
        const auto rc = ChangeDisplaySettingsExW(current.monitor.szDevice, &selected, nullptr, 0, nullptr);
        std::cout << "{\"stage\":\"change\",\"result\":" << rc << "}\n" << std::flush;
        if (rc != DISP_CHANGE_SUCCESSFUL) throw std::runtime_error("Temporary display mode change failed");
    }
    const auto actual = await_display(current, selected);
    log_held_display("held", actual);
    const auto& work = actual.monitor.rcWork;
    if (work.right - work.left < 1044 || work.bottom - work.top < 788) {
        throw std::runtime_error("Held desktop work area cannot contain the known Sheet outer window");
    }
}

void restore_held_display(const std::filesystem::path& snapshot) {
    HeldDisplay original{};
    std::ifstream file(snapshot, std::ios::binary);
    if (!file.read(reinterpret_cast<char*>(&original), sizeof(original))
        || file.peek() != std::char_traits<char>::eof()
        || original.monitor.cbSize != sizeof(original.monitor) || original.mode.dmSize != sizeof(original.mode)
        || !std::wmemchr(original.monitor.szDevice, L'\0', CCHDEVICENAME)) {
        throw std::runtime_error("Original display snapshot is incomplete");
    }
    const auto current = held_display();
    if (std::wstring_view(current.monitor.szDevice) != original.monitor.szDevice)
        throw std::runtime_error("Original display is no longer the active primary monitor");
    if (!same_display_mode(current.mode, original.mode)) {
        if (ChangeDisplaySettingsExW(original.monitor.szDevice, &original.mode, nullptr, 0, nullptr)
            != DISP_CHANGE_SUCCESSFUL) throw std::runtime_error("Temporary display mode could not be restored");
    }
    const auto restored = await_display(original, original.mode);
    log_held_display("restored", restored);
    if (!EqualRect(&original.monitor.rcMonitor, &restored.monitor.rcMonitor)
        || !EqualRect(&original.monitor.rcWork, &restored.monitor.rcWork)) {
        throw std::runtime_error("Restored desktop geometry differs from the original");
    }
}
