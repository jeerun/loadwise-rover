// Route admission identical to runtime/square_dispatch.cpp judge(): same table, same Dijkstra loop and tie-breaking,
// same reason order. route_to() is that route() with the target given as a node so the traffic manager can also
// route to sidings; route() keeps the original station-target signature. Portable C++17, no OS calls.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <limits>
#include <string>

#include "site.hpp"

namespace lwfc {
namespace adm {

using site::destinations;
using site::edges;
using site::max_age_ms;
using site::min_margin;
using site::nodes;

struct Request {int vehicle,source,target,door,age; std::array<bool,E> closed;};
struct Answer {int reason,n; double distance,clearance; std::array<int,N> path;};
enum Reason {ADMITTED, INCOMPATIBLE, STALE_INPUT, DOOR_CLOSED, AISLE_CLOSED, NO_CLEAR_ROUTE, INSUFFICIENT_WIDTH};
constexpr const char* reasons[] = {"ADMITTED","INCOMPATIBLE","STALE_INPUT","DOOR_CLOSED","AISLE_CLOSED","NO_CLEAR_ROUTE","INSUFFICIENT_WIDTH"};

// The body is square_dispatch.cpp route() with destinations[r.target].node replaced by the target node argument.
inline bool route_to(int source, int target, int vehicle, bool door, const std::array<bool,E>& closed,
                     bool ignore_door, bool ignore_closed, Answer& answer, bool ignore_width = false) {
    std::array<double,N> d;d.fill(std::numeric_limits<double>::infinity());
    std::array<int,N> previous,via;previous.fill(-1);via.fill(-1);
    std::array<bool,N> done{};d[source]=0;
    for(int iter=0;iter<N;iter++){
        int u=-1;
        for(int k=0;k<N;k++)if(!done[k]&&(u<0||d[k]+1e-10<d[u]))u=k;
        if(u<0||!std::isfinite(d[u]))return false;
        if(u==target)break;
        done[u]=true;
        for(int i=0;i<E;i++){
            const site::Edge& e=edges[i];int v=e.a==u?e.b:e.b==u?e.a:-1;
            if(v<0||done[v]||(!ignore_closed&&closed[i])||(!ignore_door&&e.gate&&!door)||
               (!ignore_width&&e.clear[vehicle]+1e-10<min_margin[vehicle]))continue;
            double candidate=d[u]+e.length;
            if(candidate+1e-10<d[v]){d[v]=candidate;previous[v]=u;via[v]=i;}
        }
    }
    if(!std::isfinite(d[target]))return false;
    int at=target;answer.n=0;answer.distance=d[target];answer.clearance=std::numeric_limits<double>::infinity();
    while(at!=source){
        if(at<0||via[at]<0||answer.n>=N-1)return false;
        answer.path[answer.n++]=at;answer.clearance=std::min(answer.clearance,edges[via[at]].clear[vehicle]);at=previous[at];
    }
    answer.path[answer.n++]=source;std::reverse(answer.path.begin(),answer.path.begin()+answer.n);
    return answer.n>1;
}

inline bool route(const Request& r,bool ignore_door,bool ignore_closed,Answer& answer,bool ignore_width=false){
    return route_to(r.source,destinations[r.target].node,r.vehicle,r.door!=0,r.closed,ignore_door,ignore_closed,answer,ignore_width);
}

inline Answer judge(const Request& r){
    Answer a{},probe{};
    if(!(destinations[r.target].mask&(1<<r.vehicle)))a.reason=1;
    else if(r.age>max_age_ms)a.reason=2;
    else if(route(r,false,false,a))a.reason=0;
    else if(route(r,false,false,probe,true))a.reason=6;
    else if(!r.door&&route(r,true,false,probe))a.reason=3;
    else if(route(r,false,true,probe))a.reason=4;
    else a.reason=5;
    if(a.reason){a.n=0;a.distance=a.clearance=0.;}
    return a;
}

// Same hold classification as judge() for a node target (compatibility and age are the caller's concern).
inline int classify_to(int source, int target, int vehicle, bool door, const std::array<bool,E>& closed, Answer& a) {
    Answer probe{};
    if (route_to(source, target, vehicle, door, closed, false, false, a)) return ADMITTED;
    if (route_to(source, target, vehicle, door, closed, false, false, probe, true)) return INSUFFICIENT_WIDTH;
    if (!door && route_to(source, target, vehicle, door, closed, true, false, probe)) return DOOR_CLOSED;
    if (route_to(source, target, vehicle, door, closed, false, true, probe)) return AISLE_CLOSED;
    return NO_CLEAR_ROUTE;
}

inline std::string fmt17(double x) {
    char buf[40];
    std::snprintf(buf, sizeof buf, "%.17g", x);
    return buf;
}

// The LWSQ1 reply of square_dispatch.cpp without its trailing guest timing field.
inline std::string format_reply(const std::string& run, int seq, const Answer& a) {
    std::string out = "LWSQ1 C " + run + " " + std::to_string(seq) + " " + (a.reason ? "HOLD" : "ADMIT") + " " +
                      reasons[a.reason] + " " + fmt17(a.distance) + " " + fmt17(a.clearance) + " " + std::to_string(a.n);
    for (int i = 0; i < a.n; ++i) out += std::string(" ") + nodes[a.path[i]].key;
    return out;
}

// Parse one LWSQ1 request line with the checks of square_dispatch.cpp main(). Returns false where it exits 3.
inline bool parse_request(const std::string& line, const std::string& run, int last, Request& r, int& seq) {
    auto split = [](const std::string& s, std::array<std::string, 11>& out) {
        int n = 0;
        size_t i = 0;
        while (i < s.size()) {
            while (i < s.size() && (s[i] == ' ' || s[i] == '\t')) ++i;
            if (i >= s.size()) break;
            size_t j = i;
            while (j < s.size() && s[j] != ' ' && s[j] != '\t') ++j;
            if (n == 11) return 12;
            out[n++] = s.substr(i, j - i);
            i = j;
        }
        return n;
    };
    std::array<std::string, 11> t;
    if (line.size() > 1024 || split(line, t) != 10) return false;
    auto integer = [](const std::string& s, int& v) {
        if (s.empty() || s.size() > 9 || s.find_first_not_of("0123456789") != std::string::npos) return false;
        v = std::stoi(s);
        return true;
    };
    if (t[0] != "LWSQ1" || t[1] != run || t[2] != site::site_digest || !integer(t[3], seq) || seq != last + 1 || seq > 1000 ||
        !integer(t[7], r.door) || !integer(t[8], r.age) || r.age > 60000 || (r.door != 0 && r.door != 1) ||
        int(t[9].size()) != E || t[9].find_first_not_of("01") != std::string::npos) return false;
    r.vehicle = -1;
    for (int i = 0; i < kClasses; ++i) if (t[4] == class_names[i]) r.vehicle = i;
    r.source = node_index(t[5]);
    r.target = station_index(t[6]);
    if (r.source < 0 || r.target < 0 || r.vehicle < 0 || r.source == destinations[r.target].node) return false;
    for (int i = 0; i < E; ++i) r.closed[i] = t[9][i] == '1';
    return true;
}

} // namespace adm
} // namespace lwfc
