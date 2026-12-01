// LWFC site model: the generated Transfer Court tables plus zone geometry. Portable C++17, no OS calls.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <string_view>

namespace lwfc {
namespace site {
// Node, Edge and Destination have the layout of runtime/square_dispatch.cpp so its generated table is reused verbatim.
struct Node {const char* key; double x,y;};
struct Edge {const char* key; int a,b; double length,clear[3]; bool gate;};
struct Destination {const char* key; int node, mask;};
struct Vehicle {const char* id; int cls; int home; double speed;};
struct Cell {const char* name; int kind; int station; const char* guarded; const char* portal;};
} // namespace site
} // namespace lwfc

#include "site_model.inc"

namespace lwfc {

constexpr int N = int(sizeof(site::nodes) / sizeof(site::Node));               // nodes
constexpr int E = int(sizeof(site::edges) / sizeof(site::Edge));               // edges
constexpr int S = int(sizeof(site::destinations) / sizeof(site::Destination)); // stations
constexpr int V = int(sizeof(site::fleet) / sizeof(site::Vehicle));            // vehicles
constexpr int C = int(sizeof(site::cells) / sizeof(site::Cell));               // cells
constexpr int Z = N + E;  // zones: node i is zone i, edge j is zone N + j
constexpr int kClasses = 3;
constexpr const char* class_names[kClasses] = {"carrier", "forklift", "scout"};
enum CellIndex { kDoor = 0, kLift = 1, kConveyor = 2 };
static_assert(C == 3, "LWFC controls exactly door_f, lift_w and conveyor_b");

inline int node_index(std::string_view key) {
    for (int i = 0; i < N; ++i) if (key == site::nodes[i].key) return i;
    return -1;
}
inline int edge_index(std::string_view key) {
    for (int i = 0; i < E; ++i) if (key == site::edges[i].key) return i;
    return -1;
}
inline int station_index(std::string_view key) {
    for (int i = 0; i < S; ++i) if (key == site::destinations[i].key) return i;
    return -1;
}
inline int vehicle_index(std::string_view key) {
    for (int i = 0; i < V; ++i) if (key == site::fleet[i].id) return i;
    return -1;
}
inline int cell_index(std::string_view key) {
    for (int i = 0; i < C; ++i) if (key == site::cells[i].name) return i;
    return -1;
}
inline int station_at_node(int node) {
    for (int i = 0; i < S; ++i) if (site::destinations[i].node == node) return i;
    return -1;
}
inline int edge_between(int a, int b) {
    for (int i = 0; i < E; ++i) {
        const site::Edge& e = site::edges[i];
        if ((e.a == a && e.b == b) || (e.a == b && e.b == a)) return i;
    }
    return -1;
}
inline int other_end(int edge, int node) {
    const site::Edge& e = site::edges[edge];
    return e.a == node ? e.b : e.b == node ? e.a : -1;
}
inline bool guarded(int cell, int edge) { return site::cells[cell].guarded[edge] == '1'; }
inline bool station_serves(int station, int cls) { return (site::destinations[station].mask >> cls) & 1; }
inline const char* zone_name(int zone) { return zone < N ? site::nodes[zone].key : site::edges[zone - N].key; }

// Minimum planar distance between two zones (points for nodes, centre-line segments for edges), in metres.
class Geometry {
public:
    Geometry() {
        for (int i = 0; i < Z; ++i)
            for (int j = 0; j < Z; ++j) d_[i][j] = i == j ? 0. : distance(i, j);
    }
    double distance_m(int a, int b) const { return d_[a][b]; }
    // Two vehicles of the given classes may hold the two zones at once only if their declared discs cannot touch.
    bool conflict(int cls_a, int zone_a, int cls_b, int zone_b) const {
        return d_[zone_a][zone_b] < site::disc_radius_m[cls_a] + site::disc_radius_m[cls_b];
    }

private:
    struct P { double x, y; };
    static P at(int node) { return {site::nodes[node].x, site::nodes[node].y}; }
    static double point_segment(P p, P a, P b) {
        double vx = b.x - a.x, vy = b.y - a.y, len = vx * vx + vy * vy;
        double t = len > 0 ? ((p.x - a.x) * vx + (p.y - a.y) * vy) / len : 0.;
        t = std::max(0., std::min(1., t));
        return std::hypot(p.x - (a.x + t * vx), p.y - (a.y + t * vy));
    }
    static double cross(P o, P a, P b) { return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x); }
    static bool crosses(P a, P b, P c, P d) {
        double d1 = cross(c, d, a), d2 = cross(c, d, b), d3 = cross(a, b, c), d4 = cross(a, b, d);
        return ((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0));
    }
    static double distance(int i, int j) {
        if (i < N && j < N) return std::hypot(at(i).x - at(j).x, at(i).y - at(j).y);
        if (i >= N && j < N) std::swap(i, j);
        if (j >= N && i < N) {
            const site::Edge& e = site::edges[j - N];
            return point_segment(at(i), at(e.a), at(e.b));
        }
        const site::Edge &e = site::edges[i - N], &f = site::edges[j - N];
        P a = at(e.a), b = at(e.b), c = at(f.a), d = at(f.b);
        if (crosses(a, b, c, d)) return 0.;
        return std::min(std::min(point_segment(a, c, d), point_segment(b, c, d)),
                        std::min(point_segment(c, a, b), point_segment(d, a, b)));
    }
    std::array<std::array<double, Z>, Z> d_{};
};

inline const Geometry& geometry() {
    static const Geometry g;
    return g;
}

} // namespace lwfc
