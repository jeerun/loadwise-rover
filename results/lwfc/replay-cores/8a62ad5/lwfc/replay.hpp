// Re-run a recorded LWFC journal through this build of the traffic manager and compare every record bit for bit.
// Each incarnation (BOOT record) is restarted from the journal lines before it, exactly as the recorded process was,
// and fed its own I records; the records it produces must equal the recorded lines. Portable C++17, no OS calls.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

#include "journal.hpp"
#include "traffic.hpp"

namespace lwfc {

struct ReplayResult {
    int incarnations = 0;
    std::uint64_t inputs = 0, compared = 0, mismatches = 0, unrecorded = 0;
    bool torn_tail = false;
    std::string first_mismatch;
    bool ok() const { return incarnations > 0 && mismatches == 0 && inputs > 0; }
};

inline ReplayResult replay(const std::vector<std::string>& lines, TrafficConfig cfg = {}) {
    cfg.record_inputs = true;
    ReplayResult out;
    std::vector<journal::Record> recs;
    for (const auto& l : lines) {
        journal::Record r;
        if (!journal::parse(l, r)) { out.torn_tail = true; break; }  // a torn last record ends the recording
        recs.push_back(r);
    }
    std::vector<std::size_t> boots;
    for (std::size_t i = 0; i < recs.size(); ++i)
        if (recs[i].cls == 'W' && recs[i].fields[0] == "BOOT") boots.push_back(i);
    for (std::size_t b = 0; b < boots.size(); ++b) {
        std::size_t begin = boots[b], end = b + 1 < boots.size() ? boots[b + 1] : recs.size();
        std::vector<std::string> prefix(lines.begin(), lines.begin() + std::ptrdiff_t(begin));
        Traffic t(cfg);
        t.start(recs[begin].ms, begin ? &prefix : nullptr);
        std::vector<std::string> produced = t.take_journal();
        for (std::size_t i = begin; i < end; ++i)
            if (recs[i].cls == 'I') {
                ++out.inputs;
                if (!t.apply_input(recs[i])) {
                    ++out.mismatches;
                    if (out.first_mismatch.empty()) out.first_mismatch = "unreadable input: " + lines[i];
                }
                auto more = t.take_journal();
                produced.insert(produced.end(), more.begin(), more.end());
            }
        ++out.incarnations;
        for (std::size_t i = begin; i < end; ++i) {
            std::size_t k = i - begin;
            ++out.compared;
            if (k >= produced.size() || produced[k] != lines[i]) {
                ++out.mismatches;
                if (out.first_mismatch.empty())
                    out.first_mismatch = "recorded: " + lines[i] + " | replayed: " + (k < produced.size() ? produced[k] : "<none>");
            }
        }
        // A killed instance may have stopped writing after its last input record: the recording must be a prefix of
        // the replay, and the records it never wrote are counted separately.
        if (produced.size() > end - begin) out.unrecorded += produced.size() - (end - begin);
    }
    return out;
}

} // namespace lwfc
