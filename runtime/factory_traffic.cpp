// Bounded conflict-zone admission for two opposed factory cargo carriers.
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <string_view>
#include "endurance_config.inc"

namespace {
constexpr double cap = 1.05, entry = -3.8, hold_line = -.65, clear = 1.25, reserve = .09;
struct State { double x[2], speed[2]; int dir[2], bay; double forecast, half_width, offset; };
struct Decision {
    std::string lane[2]{"main","main"}, reason{"SEPARATED"};
    bool hold[2]{};
    double limit[2]{cap,cap}, line{hold_line}, gap{}, meeting{};
};
class Arbiter {
    int assigned_bay = -1;
public:
    Decision decide(const State& s, const std::string& mode, int priority) {
        Decision d;
        const double p[]{s.x[0]*s.dir[0],s.x[1]*s.dir[1]};
        double earliest[2], latest[2], pace[2];
        for (int i=0;i<2;++i) {
            pace[i] = s.speed[i]<.05 ? cap : std::max(.20,s.speed[i]);
            earliest[i] = std::max(0.,(-1.25-p[i])/pace[i]);
            latest[i] = (1.25-p[i])/pace[i];
        }
        d.meeting=std::max(0.,(-p[0]-p[1])/(pace[0]+pace[1]));
        d.gap=std::min(s.forecast,s.offset-2*s.half_width);
        const bool conflict = std::max(earliest[0],earliest[1])<=std::min(latest[0],latest[1])+.10;
        if (assigned_bay<0 && !conflict) return d;
        const int yielding=1-priority;
        if (assigned_bay<0 && p[yielding]<=entry && s.bay==1 && d.gap>=reserve)
            assigned_bay=yielding;
        if (assigned_bay<0 || (s.bay==0 && p[0]<clear && p[1]<clear) || d.gap<reserve) {
            d.hold[0]=d.hold[1]=true;
            d.line=entry;
            d.reason=s.bay==0 ? "BAY_BLOCKED" : d.gap<reserve ? "INSUFFICIENT_CLEARANCE" : "PAST_ENTRY";
        } else {
            d.lane[assigned_bay]="bay";
            d.reason=p[priority]>clear ? "PRIORITY_CLEAR" : "ROLLING_PASS";
            if (mode=="hold" && p[priority]<=clear) {
                d.hold[assigned_bay]=true;
                d.reason="YIELD_AT_BAY";
            }
        }
        for (int i=0;i<2;++i) if (d.hold[i]) {
            // The host continues finite wheel actuation. Reserve one control/transport
            // delay and size the permissible approach for 1.1 m/s² braking.
            double remaining=std::max(0.,d.line-p[i]-.10*s.speed[i]-.025);
            d.limit[i]=std::min(cap,std::sqrt(2*1.1*remaining));
        }
        return d;
    }
};
bool valid(const State& s) {
    for (int i=0;i<2;++i) if (!(std::isfinite(s.x[i]) && std::abs(s.x[i])<=30 &&
             std::isfinite(s.speed[i]) && s.speed[i]>=0 && s.speed[i]<=6 && std::abs(s.dir[i])==1)) return false;
    return s.dir[0]==-s.dir[1] && (s.bay==0 || s.bay==1) && std::isfinite(s.forecast) &&
           std::abs(s.forecast)<=20 && s.half_width>=.15 && s.half_width<=.7 && s.offset>=0 && s.offset<=4;
}
void check(bool ok) { if (!ok) throw std::runtime_error("admission fixture failed"); }
void fixtures() {
    State s{{-5.2,5.2},{0,0},{1,-1},1,.16,.30,.8};
    Arbiter nominal;
    auto p=nominal.decide(s,"rolling",0);
    check(p.lane[1]=="bay" && !p.hold[0] && !p.hold[1] && p.limit[1]==cap);
    Arbiter reversed;
    check(reversed.decide(s,"rolling",1).lane[0]=="bay");
    Arbiter held;
    check(held.decide(s,"hold",0).hold[1]);
    s.x[0]=1.4; s.x[1]=.7;
    check(!held.decide(s,"hold",0).hold[1]);
    s.x[0]=-5; s.x[1]=5; s.bay=0;
    Arbiter blocked;
    check(blocked.decide(s,"rolling",0).hold[0]);
    s.x[0]=-3.80; s.x[1]=3.80;
    auto b=blocked.decide(s,"rolling",0);
    check(b.limit[0]==0 && b.limit[1]==0);
    s.bay=1; s.forecast=.05;
    check(blocked.decide(s,"rolling",0).reason=="INSUFFICIENT_CLEARANCE");
    s.forecast=.18; s.x[0]=-2; s.x[1]=2;
    check(blocked.decide(s,"rolling",0).reason=="PAST_ENTRY");
    std::cout<<"PASS rolling, reversed priority, holding, release, blocked, clearance, no-return\n";
}
}

int main(int argc,char** argv) try {
    if (argc==2 && std::string_view(argv[1])=="--self-test") { fixtures(); return 0; }
    if (argc!=4) return 2;
    std::string run=argv[1],mode=argv[2],priority=argv[3];
    if ((mode!="rolling" && mode!="hold") || (priority!="a" && priority!="b")) return 2;
    Arbiter arbiter;
    int last=0;
    std::cout<<std::setprecision(17)<<"LWTRAFFIC1 READY "<<run<<' '<<model_id<<' '<<model_digest<<std::endl;
    for (std::string line;std::getline(std::cin,line);) {
        std::istringstream in(line);
        std::string protocol,type,session,digest,extra;
        int seq=0;
        State s{};
        bool accepted=line.size()<=512 && (in>>protocol>>type>>session>>seq>>digest>>s.x[0]>>s.x[1]
            >>s.speed[0]>>s.speed[1]>>s.dir[0]>>s.dir[1]>>s.bay>>s.forecast>>s.half_width>>s.offset)
            && !(in>>extra) && protocol=="LWTRAFFIC1" && type=="S" && session==run &&
            digest==model_digest && seq==last+1 && seq<1000000 && valid(s);
        if (!accepted) { std::cout<<"LWTRAFFIC1 STOP "<<run<<' '<<seq<<" INVALID 0 0"<<std::endl; continue; }
        last=seq;
        auto d=arbiter.decide(s,mode,priority=="a" ? 0 : 1);
        std::cout<<"LWTRAFFIC1 C "<<run<<' '<<seq<<' '<<d.lane[0]<<' '<<d.lane[1]<<' '
                 <<d.hold[0]<<' '<<d.hold[1]<<' '<<d.line<<' '<<d.limit[0]<<' '<<d.limit[1]<<' '
                 <<d.reason<<' '<<d.gap<<' '<<d.meeting<<' '<<model_digest<<std::endl;
    }
    return 0;
} catch (const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
