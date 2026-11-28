// Recovery helpers for the write-ahead journal file of lwfc_traffic. Portable C++17, no OS calls.
//
// The file holds one journal record per line (journal.hpp). After a crash the last line may be torn. The traffic
// manager recovers from the non-empty lines (Traffic::start stops at the first invalid one); the file is then cut
// back to the end of the last applied line, so the next incarnation appends after valid records only.
#pragma once
#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace lwfc {
namespace ipc {

struct JournalScan {
    std::vector<std::string> lines;   // non-empty lines, without their '\n'
    std::vector<std::size_t> ends;    // byte offset just past the text of each line
    std::vector<bool> newline;        // whether a '\n' follows that text
};

inline JournalScan scan_journal(const std::string& bytes) {
    JournalScan s;
    std::size_t i = 0;
    while (i < bytes.size()) {
        std::size_t j = bytes.find('\n', i);
        bool nl = j != std::string::npos;
        if (!nl) j = bytes.size();
        if (j > i) {
            s.lines.push_back(bytes.substr(i, j - i));
            s.ends.push_back(j);
            s.newline.push_back(nl);
        }
        i = nl ? j + 1 : j;
    }
    return s;
}

// The file size to keep after `applied` lines were recovered, and whether a '\n' must be appended to the last one.
inline std::pair<std::size_t, bool> keep_prefix(const JournalScan& s, int applied) {
    if (applied <= 0 || s.lines.empty()) return {0, false};
    std::size_t k = std::size_t(applied) - 1;
    if (k >= s.lines.size()) k = s.lines.size() - 1;
    return {s.ends[k] + (s.newline[k] ? 1 : 0), !s.newline[k]};
}

} // namespace ipc
} // namespace lwfc
