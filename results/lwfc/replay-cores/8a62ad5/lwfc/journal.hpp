// LWFC journal line format, shared by the write-ahead log and the decision log. Portable C++17, no OS calls.
//
//   LWJ1 <seq> <ms> <W|D|I> <TYPE> [field ...] *<fnv1a32>
//
// seq increases by one per record across restarts; ms is the traffic manager's clock (on QNX: CLOCK_MONOTONIC of
// the guest); W records change durable state and must be on stable storage before any effect is published; D records
// describe decisions and are informational; I records (optional) are the traffic manager's inputs, written before
// the records they cause, so a host build can re-run them and reproduce every W and D record. Fields never contain
// spaces. The checksum is FNV-1a (32 bit, lower-case hex) of every byte before " *". Recovery stops at the first line
// that fails any check (torn tail).
#pragma once
#include <cstdint>
#include <cstdio>
#include <string>
#include <string_view>
#include <vector>

namespace lwfc {
namespace journal {

struct Record {
    std::uint64_t seq = 0;
    std::int64_t ms = 0;
    char cls = 'D';
    std::vector<std::string> fields;  // fields[0] is the record type
};

inline std::uint32_t fnv1a(std::string_view s) {
    std::uint32_t h = 2166136261u;
    for (unsigned char c : s) {
        h ^= c;
        h *= 16777619u;
    }
    return h;
}

inline std::string format(const Record& r) {
    std::string s = "LWJ1 " + std::to_string(r.seq) + " " + std::to_string(r.ms) + " " + r.cls;
    for (const auto& f : r.fields) s += " " + f;
    char crc[16];
    std::snprintf(crc, sizeof crc, " *%08x", unsigned(fnv1a(s)));
    return s + crc;
}

inline bool field_ok(std::string_view f) {
    if (f.empty() || f.size() > 64) return false;
    for (char c : f)
        if (c < 0x21 || c > 0x7e || c == '*') return false;
    return true;
}

inline bool parse(std::string_view line, Record& r) {
    while (!line.empty() && (line.back() == '\n' || line.back() == '\r')) line.remove_suffix(1);
    std::size_t star = line.rfind(" *");
    if (star == std::string_view::npos || line.size() != star + 10) return false;
    char crc[16];
    std::snprintf(crc, sizeof crc, "%08x", unsigned(fnv1a(line.substr(0, star))));
    if (line.substr(star + 2) != crc) return false;
    std::vector<std::string> t;
    std::string_view body = line.substr(0, star);
    std::size_t i = 0;
    while (i <= body.size()) {
        std::size_t j = body.find(' ', i);
        if (j == std::string_view::npos) j = body.size();
        t.emplace_back(body.substr(i, j - i));
        i = j + 1;
    }
    if (t.size() < 5 || t[0] != "LWJ1" || (t[3] != "W" && t[3] != "D" && t[3] != "I")) return false;
    auto number = [](const std::string& s, std::uint64_t& v) {
        if (s.empty() || s.size() > 19 || s.find_first_not_of("0123456789") != std::string::npos) return false;
        v = std::stoull(s);
        return true;
    };
    std::uint64_t seq = 0, ms = 0;
    if (!number(t[1], seq) || !number(t[2], ms)) return false;
    for (std::size_t k = 4; k < t.size(); ++k)
        if (!field_ok(t[k])) return false;
    r.seq = seq;
    r.ms = std::int64_t(ms);
    r.cls = t[3][0];
    r.fields.assign(t.begin() + 4, t.end());
    return true;
}

} // namespace journal
} // namespace lwfc
