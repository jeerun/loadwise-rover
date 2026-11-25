// Two finite mast forces per common physics observation. Independent geometric admission.
#include "twin_registration.inc"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#ifdef __QNXNTO__
#include <unistd.h>
#endif

struct Observation { double q, dq, dx, dy; };

int main(int argc, char** argv) {
    if (argc != 3) return 6;
    const std::string run = argv[1], model = argv[2];
    if (run.empty() || run.size()>80 || run.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyz-")!=std::string::npos ||
        std::find(worlds, worlds+4, model)==worlds+4) return 6;
#ifdef __QNXNTO__
    int pid = getpid();
#else
    int pid = 0;
#endif
    std::cout << "LWTWIN1 READY " << run << ' ' << model << ' ' << pid << std::endl;
    std::cout << std::setprecision(17);
    int previous=0;
    for (std::string line; std::getline(std::cin,line);) {
        std::istringstream in(line);
        std::string tag, id, digest, extra;
        int seq;
        double t;
        Observation lane[2]{};
        if (line.size()>600 || !(in>>tag>>id>>digest>>seq>>t) || tag!="LWTWIN1" || id!=run ||
            digest!=model || seq!=previous+1 || seq>samples || !std::isfinite(t) || std::abs(t-seq*period)>1e-8) return 3;
        for (auto& v:lane) {
            if (!(in>>v.q>>v.dq>>v.dx>>v.dy) || !std::isfinite(v.q) || !std::isfinite(v.dq) ||
                !std::isfinite(v.dx) || !std::isfinite(v.dy) || v.q<-.005 || v.q>.525 ||
                std::abs(v.dq)>1 || std::abs(v.dx)>5 || std::abs(v.dy)>5) return 3;
        }
        if (in>>extra) return 3;
        std::cout << "LWTWIN1 C " << run << ' ' << seq;
        for (int k=0;k<2;++k) {
            const auto& v=lane[k];
            bool aligned=std::abs(v.dx-expected_dx)<=x_tolerance && std::abs(v.dy)<=y_tolerance;
            const double fraction=std::clamp(std::min((t-start[k])/ramp,1.-(t-down[k])/ramp),0.,1.);
            // Off-centre inventory holds the current position. The empty-mast feedforward
            // covers its own six kilograms. The nominal force is bounded at every update.
            const double goal=aligned ? high[k]*fraction : v.q;
            const double support=aligned ? std::clamp((goal-.019)/.026,0.,1.) : 0.;
            const double force=std::clamp((6.+33.*support)*9.80665+8500.*(goal-v.q)-550.*v.dq,-effort,effort);
            std::cout << ' ' << (aligned?"ALIGNED":"OFFSET_HOLD") << ' ' << goal << ' ' << force;
        }
        std::cout << std::endl;
        previous=seq;
    }
    std::cout << "LWTWIN1 END " << run << ' ' << previous << std::endl;
}
