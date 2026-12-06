// Period and round-trip statistics for the LWFC QNX processes. The callers feed nanoseconds converted from
// ClockCycles() (SYSPAGE qtime cycles_per_sec); this header only counts. Percentiles are the upper edge of a fixed
// histogram bin (10 us for release intervals up to 4 periods, 2 us for work up to one period and for round trips up
// to 50 ms; longer samples land in an overflow bin), capped at the exact maximum, so a reported percentile is never
// below the sample it stands for.
// Portable C++17, no OS calls.
#pragma once
#include <algorithm>
#include <cstdint>
#include <vector>

#include "msg.hpp"

namespace lwfc {
namespace ipc {

class Histogram {
public:
    Histogram(std::uint64_t bin_ns, std::size_t bins) : bin_ns_(bin_ns), bins_(bins + 1, 0) {}
    void add(std::uint64_t ns) {
        std::size_t k = std::size_t(ns / bin_ns_);
        ++bins_[std::min(k, bins_.size() - 1)];  // the last bin collects everything beyond the range
        ++count_;
        max_ = std::max(max_, ns);
        min_ = count_ == 1 ? ns : std::min(min_, ns);
    }
    std::uint64_t count() const { return count_; }
    std::uint64_t max_ns() const { return max_; }
    std::uint64_t min_ns() const { return min_; }
    // Upper edge of the bin that holds the q-quantile sample (nearest-rank), capped at the observed maximum.
    std::uint64_t quantile_ns(double q) const {
        if (!count_) return 0;
        std::uint64_t rank = std::uint64_t(q * double(count_) + 0.999999999);
        rank = std::max<std::uint64_t>(1, std::min(rank, count_));
        std::uint64_t seen = 0;
        for (std::size_t k = 0; k < bins_.size(); ++k) {
            seen += bins_[k];
            if (seen >= rank) return std::min<std::uint64_t>((k + 1) * bin_ns_, max_);
        }
        return max_;
    }

private:
    std::uint64_t bin_ns_;
    std::vector<std::uint32_t> bins_;
    std::uint64_t count_ = 0, max_ = 0, min_ = 0;
};

inline std::uint32_t us(std::uint64_t ns) { return std::uint32_t(std::min<std::uint64_t>(ns / 1000, 0xffffffffu)); }

// One periodic loop: release() when the timer pulse is received, done() when the work of that release is finished.
class PeriodStats {
public:
    explicit PeriodStats(std::uint64_t period_ns)
        : period_ns_(period_ns), interval_(10000, std::size_t(period_ns * 4 / 10000)), work_(2000, std::size_t(period_ns / 2000)) {}
    void release(std::uint64_t now_ns) {
        if (released_) {
            std::uint64_t d = now_ns - last_ns_;
            interval_.add(d);
            if (d * 2 > period_ns_ * 3) ++overruns_;
        }
        released_ = true;
        last_ns_ = now_ns;
        ++ticks_;
    }
    void done(std::uint64_t now_ns) {
        if (released_ && now_ns >= last_ns_) work_.add(now_ns - last_ns_);
    }
    PeriodSummary summary() const {
        PeriodSummary s{};
        s.ticks = ticks_;
        s.overruns = overruns_;
        s.period_us = us(period_ns_);
        s.p50_us = us(interval_.quantile_ns(0.50));
        s.p95_us = us(interval_.quantile_ns(0.95));
        s.max_us = us(interval_.max_ns());
        s.min_us = us(interval_.min_ns());
        s.work_p50_us = us(work_.quantile_ns(0.50));
        s.work_p95_us = us(work_.quantile_ns(0.95));
        s.work_max_us = us(work_.max_ns());
        return s;
    }
    std::uint64_t intervals() const { return interval_.count(); }

private:
    std::uint64_t period_ns_;
    Histogram interval_, work_;
    bool released_ = false;
    std::uint64_t last_ns_ = 0, ticks_ = 0, overruns_ = 0;
};

// Outcomes of one client's MsgSend calls.
class IpcStats {
public:
    IpcStats() : rtt_(2000, 25000) {}
    void replied(std::uint64_t ns) { ++sent_; ++replied_; rtt_.add(ns); }
    void timed_out() { ++sent_; ++timeouts_; }
    void refused() { ++sent_; ++refused_; }
    void failed() { ++sent_; ++failed_; }
    IpcSummary summary() const {
        IpcSummary s{};
        s.sent = sent_;
        s.replied = replied_;
        s.timeouts = timeouts_;
        s.refused = refused_;
        s.failed = failed_;
        s.p50_us = us(rtt_.quantile_ns(0.50));
        s.p95_us = us(rtt_.quantile_ns(0.95));
        s.max_us = us(rtt_.max_ns());
        return s;
    }
    static IpcSummary merge(const IpcSummary& a, const IpcSummary& b) {
        IpcSummary s = a;  // counts add up; percentiles of a merged set are not derivable, so report the larger
        s.sent += b.sent;
        s.replied += b.replied;
        s.timeouts += b.timeouts;
        s.refused += b.refused;
        s.failed += b.failed;
        s.p50_us = std::max(a.p50_us, b.p50_us);
        s.p95_us = std::max(a.p95_us, b.p95_us);
        s.max_us = std::max(a.max_us, b.max_us);
        return s;
    }

private:
    Histogram rtt_;
    std::uint64_t sent_ = 0, replied_ = 0, timeouts_ = 0, refused_ = 0, failed_ = 0;
};

// Time a process spends on one request from receipt to its last reply, for example lwfc_gw from recvfrom() of a VOBS
// to sendto() of its VCMD. 2 us bins up to 50 ms, like IpcStats; longer samples land in the overflow bin.
struct LatencySummary {
    std::uint64_t count;
    std::uint32_t p50_us, p95_us, p99_us, max_us;
};

class LatencyStats {
public:
    LatencyStats() : h_(2000, 25000) {}
    void add(std::uint64_t ns) { h_.add(ns); }
    LatencySummary summary() const {
        LatencySummary s{};
        s.count = h_.count();
        s.p50_us = us(h_.quantile_ns(0.50));
        s.p95_us = us(h_.quantile_ns(0.95));
        s.p99_us = us(h_.quantile_ns(0.99));
        s.max_us = us(h_.max_ns());
        return s;
    }

private:
    Histogram h_;
};

} // namespace ipc
} // namespace lwfc
