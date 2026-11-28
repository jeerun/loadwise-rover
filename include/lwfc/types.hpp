// LWFC shared vocabulary: wire tokens for every enumerated field. Portable C++17, no OS calls.
#pragma once
#include <cstdint>
#include <string_view>

namespace lwfc {

using Ms = std::int64_t;  // milliseconds on ONE caller-supplied clock; never mixed with another clock

template <class T> struct Names;
#define LWFC_NAMES(T, ...)                                                    \
    template <> struct Names<T> {                                             \
        static constexpr const char* list[] = {__VA_ARGS__};                  \
        static constexpr int count = int(sizeof(list) / sizeof(list[0]));     \
    };

enum class Motion { GO, HOLD, STOP };
LWFC_NAMES(Motion, "GO", "HOLD", "STOP")
enum class TaskCmd { NONE, PICK, PLACE };
LWFC_NAMES(TaskCmd, "NONE", "PICK", "PLACE")
enum class TaskState { IDLE, MOVING, ARRIVED, PICKING, PLACING, DONE_PICK, DONE_PLACE, BRAKED };
LWFC_NAMES(TaskState, "IDLE", "MOVING", "ARRIVED", "PICKING", "PLACING", "DONE_PICK", "DONE_PLACE", "BRAKED")
// Load on a vehicle (VOBS uses '-' for EMPTY) and load kind of an order ('none' is a visit without handling).
enum class Load { EMPTY, CASE, PALLET };
LWFC_NAMES(Load, "-", "case", "pallet")
enum class LoadKind { CASE, PALLET, NONE };
LWFC_NAMES(LoadKind, "case", "pallet", "none")
enum class CellState { CLOSED, OPENING, OPEN_LOCKED, CLOSING, JAM_HOLD, HOME_LOCKED, MOVING, RAISED, RUNNING, STOPPING,
                       STOPPED_EMPTY, STOPPED_LOADED, FAULT, UNKNOWN };
LWFC_NAMES(CellState, "CLOSED", "OPENING", "OPEN_LOCKED", "CLOSING", "JAM_HOLD", "HOME_LOCKED", "MOVING", "RAISED", "RUNNING",
           "STOPPING", "STOPPED_EMPTY", "STOPPED_LOADED", "FAULT", "UNKNOWN")
enum class Sensor { CLOSED, OPENING, OPEN, CLOSING, HOME, MOVING, RAISED, RUNNING, STOPPED_EMPTY, STOPPED_LOADED };
LWFC_NAMES(Sensor, "CLOSED", "OPENING", "OPEN", "CLOSING", "HOME", "MOVING", "RAISED", "RUNNING", "STOPPED_EMPTY", "STOPPED_LOADED")
enum class CellCmd { OPEN, CLOSE, RAISE, LOWER, RUN, STOP, HOLD };
LWFC_NAMES(CellCmd, "OPEN", "CLOSE", "RAISE", "LOWER", "RUN", "STOP", "HOLD")
// What the traffic manager wants from a cell. KEEP: continue the last adopted demand (used after a traffic restart).
enum class Want { KEEP, OPEN, CLOSE, HOME, RAISE, RUN, STOP_PICK, STOP_PLACE };
LWFC_NAMES(Want, "KEEP", "OPEN", "CLOSE", "HOME", "RAISE", "RUN", "STOP_PICK", "STOP_PLACE")
#undef LWFC_NAMES

template <class T> constexpr const char* name(T v) { return Names<T>::list[int(v)]; }
template <class T> bool parse_token(std::string_view s, T& out) {
    for (int i = 0; i < Names<T>::count; ++i)
        if (s == Names<T>::list[i]) { out = T(i); return true; }
    return false;
}

enum class CellKind { DOOR = 0, LIFT = 1, CONVEYOR = 2 };

// Which sensor states, commands and wants belong to each cell kind.
inline bool sensor_valid(CellKind k, Sensor s) {
    switch (k) {
    case CellKind::DOOR: return s == Sensor::CLOSED || s == Sensor::OPENING || s == Sensor::OPEN || s == Sensor::CLOSING;
    case CellKind::LIFT: return s == Sensor::HOME || s == Sensor::MOVING || s == Sensor::RAISED;
    default: return s == Sensor::RUNNING || s == Sensor::STOPPED_EMPTY || s == Sensor::STOPPED_LOADED;
    }
}
inline bool command_valid(CellKind k, CellCmd c) {
    if (c == CellCmd::HOLD) return true;
    switch (k) {
    case CellKind::DOOR: return c == CellCmd::OPEN || c == CellCmd::CLOSE;
    case CellKind::LIFT: return c == CellCmd::RAISE || c == CellCmd::LOWER;
    default: return c == CellCmd::RUN || c == CellCmd::STOP;
    }
}
inline bool want_valid(CellKind k, Want w) {
    if (w == Want::KEEP) return true;
    switch (k) {
    case CellKind::DOOR: return w == Want::OPEN || w == Want::CLOSE;
    case CellKind::LIFT: return w == Want::HOME || w == Want::RAISE;
    default: return w == Want::RUN || w == Want::STOP_PICK || w == Want::STOP_PLACE;
    }
}

} // namespace lwfc
