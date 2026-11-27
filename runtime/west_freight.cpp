// PT1 Shipping F to West. One register, order and cargo per process.
#include "west_freight_model.inc"
#include <algorithm>
#include <cmath>
#include <iostream>
#include <sstream>
#include <string>
#ifdef __QNXNTO__
#include <cerrno>
#include <cstdint>
#include <sys/neutrino.h>
#include <thread>
#include <time.h>
#include <unistd.h>
#endif

struct Sensors {
    int progress_mm, velocity_mm_s, mass_g, restraint, reserved, door, age_ms;
    bool matching_cargo, quit;
};
enum Reason { wrong_cargo, wrong_mass, stale, off_route, unlocked, unreserved, door_closed,
              load, off_pickup, travel, approach, braking, gear_stop, arrived };
constexpr const char* reasons[] = {"WRONG_CARGO", "WRONG_MASS", "STALE_INPUT", "OFF_ROUTE",
    "RESTRAINT_OPEN", "ROUTE_UNRESERVED", "DOOR_CLOSED", "LOAD_ACCEPTED", "OFF_PICKUP",
    "TRAVEL", "APPROACH", "BRAKE_TO_STOP", "GEAR_STOP", "AT_WEST"};
struct Decision { Reason reason; int leg, speed_mm_s; };

class Governor {
    bool onboard = false;
    int leg = 0;
public:
    Decision decide(const Sensors& s) {
        const auto stop = [&](Reason why) {return Decision{why, leg, 0};};
        if (!s.matching_cargo) return stop(wrong_cargo);
        if (s.mass_g != cargo_g) return stop(wrong_mass);
        if (s.age_ms > max_age_ms) return stop(stale);
        const int start = leg ? legs[leg-1].end_mm : 0;
        const int remaining = legs[leg].end_mm - s.progress_mm;
        if (s.progress_mm < start - tolerance_mm || remaining < -tolerance_mm) return stop(off_route);
        if (!s.restraint) return stop(unlocked);
        if (!s.reserved) return stop(unreserved);
        if (!s.door) return stop(door_closed);
        if (!onboard) {
            if (std::abs(s.progress_mm) > tolerance_mm || s.velocity_mm_s != 0) return stop(off_pickup);
            onboard = true;
            return stop(load);
        }
        if (remaining <= tolerance_mm) {
            if (s.velocity_mm_s != 0) return stop(braking);
            if (leg + 1 == leg_count) return stop(arrived);
            const auto answer = stop(gear_stop);
            ++leg;
            return answer;
        }
        // One observation period of braking reserve before a signed axle speed target.
        const double margin = brake_mm_s2 * period_s;
        const double room = remaining - tolerance_mm/2.;
        const int ceiling = static_cast<int>(std::sqrt(margin*margin + 2.*brake_mm_s2*room)-margin);
        const int target = std::min(legs[leg].speed_mm_s, ceiling);
        return {target == legs[leg].speed_mm_s ? travel : approach, leg, legs[leg].gear * target};
    }
};

int main(int argc, char** argv) {
    if (argc != 3 || std::string(argv[2]) != registration) return 6;
    const std::string order = argv[1];
    if (order.empty() || order.size() > 72 || order.find_first_not_of(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_") != std::string::npos) return 6;
    Governor control;
    int pid=0, channel=0, seq=0, status=0;
#ifdef __QNXNTO__
    pid=getpid(); channel=ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if (channel < 0) return 5;
    const int co=ConnectAttach(0,pid,channel,_NTO_SIDE_CHANNEL,0);
    if (co < 0) { ChannelDestroy(channel); return 5; }
    auto bound = []() {
        std::uint64_t ns=100000000;
        return TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&ns,nullptr);
    };
    std::thread worker([&] {
        for (;;) {
            Sensors sensor{}; _msg_info info{};
            int id=MsgReceive(channel,&sensor,sizeof(sensor),&info);
            if (id<0) { if (errno==EINTR) continue; break; }
            if (!id) continue;
            if (info.pid!=pid || info.msglen!=sizeof(sensor)) { MsgError(id,EINVAL); continue; }
            if (sensor.quit) { MsgReply(id,0,nullptr,0); break; }
            const auto command=control.decide(sensor); MsgReply(id,0,&command,sizeof(command));
        }
    });
#endif
    std::cout<<"LWWEST1 READY "<<order<<" "<<registration<<" "<<pid<<" "<<channel<<std::endl;
    for (std::string line; std::getline(std::cin,line);) {
        std::istringstream in(line); std::string tag,id,model,carton,extra; int n=0; Sensors s{};
        if (line.size()>360 || !(in>>tag>>id>>model>>n>>carton>>s.progress_mm>>s.velocity_mm_s>>
                s.mass_g>>s.restraint>>s.reserved>>s.door>>s.age_ms) || in>>extra ||
            tag!="LWWEST1" || id!=order || model!=registration || n!=seq+1 || n>100000 ||
            std::abs(static_cast<long long>(s.velocity_mm_s))>8000 ||
            s.progress_mm< -1000 || s.progress_mm>1000000 || s.mass_g<0 || s.mass_g>500000 ||
            (s.restraint&~1) || (s.reserved&~1) || (s.door&~1) || s.age_ms<0 || s.age_ms>60000) {
            status=3; break;
        }
        s.matching_cargo=carton==cargo_id;
        Decision d{};
#ifdef __QNXNTO__
        if (bound()<0 || MsgSend(co,&s,sizeof(s),&d,sizeof(d))!=0) {status=5; break;}
#else
        d=control.decide(s);
#endif
        seq=n;
        std::cout<<"LWWEST1 C "<<order<<" "<<seq<<" "<<carton<<" "<<reasons[d.reason]<<" "
                 <<d.leg<<" "<<d.speed_mm_s<<std::endl;
    }
#ifdef __QNXNTO__
    Sensors quit{}; quit.quit=true;
    if (bound()==0) MsgSend(co,&quit,sizeof(quit),nullptr,0);
    ConnectDetach(co); ChannelDestroy(channel); worker.join();
#endif
    if (!status) std::cout<<"LWWEST1 END "<<order<<" "<<seq<<std::endl;
    return status;
}
