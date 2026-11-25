// Native longitudinal authority for the fixed transfer table rails.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <string>
#include <time.h>
#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <thread>
#include <unistd.h>
#endif
#include "rail_transfer_model.inc"

struct Observation {
    int station, position_mm, velocity_mm_s, age_ms, obstruction, secured, stop, payload_kg;
};
enum Reason { TRAVEL, APPROACH, ARRIVED, OCCUPIED, STALE_INPUT, LOAD_UNLOCKED, EMERGENCY_STOP, LIMIT, OVERLOAD };
constexpr const char* reason_names[] = {
    "TRAVEL","APPROACH","ARRIVED","OCCUPIED","STALE_INPUT","LOAD_UNLOCKED","EMERGENCY_STOP","LIMIT","OVERLOAD"
};
struct Command { int velocity_mm_s; Reason reason; std::uint64_t elapsed_ns; };

Command decide(const Observation& state) {
    if (state.stop) return {0,EMERGENCY_STOP,0};
    if (state.age_ms>max_age_ms) return {0,STALE_INPUT,0};
    if (state.obstruction) return {0,OCCUPIED,0};
    if (!state.secured) return {0,LOAD_UNLOCKED,0};
    if (state.payload_kg>max_payload_kg) return {0,OVERLOAD,0};
    if (state.position_mm<min_position_mm || state.position_mm>max_position_mm) return {0,LIMIT,0};
    int error=stations_mm[state.station]-state.position_mm;
    const int distance=std::abs(error);
    if (distance<=station_tolerance_mm)
        return {0,std::abs(state.velocity_mm_s)<=stopped_mm_s ? ARRIVED : APPROACH,0};
    // Reserve a control interval before calculating the braking envelope.
    const int usable=std::max(0,distance-station_tolerance_mm/2);
    const double delay_s=control_interval_s;
    const double margin_velocity=brake_mm_s2*delay_s;
    const int braking=static_cast<int>(std::sqrt(margin_velocity*margin_velocity+2.0*brake_mm_s2*usable)-margin_velocity);
    const int speed=std::min(max_speed_mm_s,braking);
    return {error>0?speed:-speed,speed<max_speed_mm_s?APPROACH:TRAVEL,0};
}

Command timed_decision(const Observation& state) {
    timespec first{},last{};
    clock_gettime(CLOCK_MONOTONIC,&first);
    Command decision=decide(state);
    clock_gettime(CLOCK_MONOTONIC,&last);
    decision.elapsed_ns=static_cast<std::uint64_t>((last.tv_sec-first.tv_sec)*1000000000LL+last.tv_nsec-first.tv_nsec);
    return decision;
}

int main(int argc,char** argv) {
    if (argc!=3 || std::string(argv[2])!=site_digest) return 6;
    const std::string run=argv[1];
    if (run.empty() || run.size()>64 || run.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_-")!=std::string::npos) return 6;
#ifdef __QNXNTO__
    const int ch=ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if (ch==-1) return 5;
    const int co=ConnectAttach(0,getpid(),ch,_NTO_SIDE_CHANNEL,0);
    if (co==-1) { ChannelDestroy(ch);return 5; }
    std::thread worker([ch]{
        for (;;) {
            Observation state{};
            const int rc=MsgReceive(ch,&state,sizeof(state),nullptr);
            if (rc==-1) break;
            if (rc==0) continue;
            if (state.station==-1) { MsgReply(rc,0,nullptr,0);break; }
            Command decision=timed_decision(state);
            MsgReply(rc,0,&decision,sizeof(decision));
        }
    });
    std::cout<<"LWRAIL1 READY "<<run<<" "<<site_digest<<" "<<getpid()<<" "<<ch<<std::endl;
#else
    std::cout<<"LWRAIL1 READY "<<run<<" "<<site_digest<<" 0 0"<<std::endl;
#endif
    int last=0,status=0;
    std::string line;
    while (std::getline(std::cin,line)) {
        std::istringstream input(line);
        std::string tag,id,survey,target,extra;
        int seq=0;
        Observation state{};
        if (line.size()>512 || !(input>>tag>>id>>survey>>seq>>target>>state.position_mm>>state.velocity_mm_s
              >>state.age_ms>>state.obstruction>>state.secured>>state.stop>>state.payload_kg) || (input>>extra)
            || tag!="LWRAIL1" || id!=run || survey!=site_digest || seq!=last+1 || seq>100000
            || state.position_mm< -200000 || state.position_mm>200000 || state.velocity_mm_s< -10000 || state.velocity_mm_s>10000
            || state.age_ms<0 || state.age_ms>60000 || state.payload_kg<0 || state.payload_kg>100000
            || (state.obstruction & ~1) || (state.secured & ~1) || (state.stop & ~1)) { status=3;break; }
        int station=0;
        while (station<station_count && target!=station_ids[station]) ++station;
        if (station==station_count) { status=3;break; }
        state.station=station;
        Command result{};
#ifdef __QNXNTO__
        std::uint64_t timeout=100000000ULL;
        if (TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&timeout,nullptr)==-1
            || MsgSend(co,&state,sizeof(state),&result,sizeof(result))==-1) { status=5;break; }
#else
        result=timed_decision(state);
#endif
        last=seq;
        std::cout<<"LWRAIL1 C "<<run<<" "<<seq<<" "<<reason_names[result.reason]<<" "<<result.velocity_mm_s
                 <<" "<<(result.reason==ARRIVED?1:0)<<" "<<result.elapsed_ns<<std::endl;
    }
#ifdef __QNXNTO__
    Observation end{};end.station=-1;
    std::uint64_t shutdown_ns=100000000ULL;
    TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&shutdown_ns,nullptr);
    MsgSend(co,&end,sizeof(end),nullptr,0);
    ConnectDetach(co);ChannelDestroy(ch);worker.join();
#endif
    if (!status) std::cout<<"LWRAIL1 END "<<run<<" "<<last<<std::endl;
    return status;
}
