// Survey-bound supervisory speed command for a swivelling-bogie freight platform.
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
#include "rail_curve_model.inc"

struct Sample { int goal,station_mm,velocity_mm_s,age_ms,blocked; };
enum Reason { LINE, BRAKE_FOR_CURVE, CURVE_LIMIT, BERTH_APPROACH, ARRIVED, OCCUPIED, STALE, OVERSPEED, LIMIT };
const char* const names[]={"LINE","BRAKE_FOR_CURVE","CURVE_LIMIT","BERTH_APPROACH","ARRIVED","OCCUPIED","STALE_INPUT","OVERSPEED","LIMIT"};
struct Permit { Reason reason;int speed_mm_s;std::uint64_t elapsed_ns; };

int approach(int distance_mm,int terminal_mm_s) {
    const double margin=brake_mm_s2*interval_s;
    // Solve v*delay + (v²-v_target²)/(2*b) <= distance with a conservative one-tick reserve.
    const int bound=static_cast<int>(std::sqrt(double(terminal_mm_s)*terminal_mm_s+
        margin*margin+2.0*brake_mm_s2*std::max(0,distance_mm))-margin);
    return std::max(terminal_mm_s,bound);
}
Permit calculate(const Sample& s) {
    if(s.age_ms>max_age_ms)return {STALE,0,0};
    if(s.blocked)return {OCCUPIED,0,0};
    if(s.station_mm< -berth_tolerance_mm || s.station_mm>north_mm+berth_tolerance_mm)return {LIMIT,0,0};
    const bool guarded=s.station_mm>=guard_start_mm && s.station_mm<=guard_end_mm;
    if(guarded && std::abs(s.velocity_mm_s)>bend_mm_s+speed_sensor_tolerance)return {OVERSPEED,0,0};
    const int goal=s.goal?north_mm:0,delta=goal-s.station_mm;
    if(std::abs(delta)<=berth_tolerance_mm)return {std::abs(s.velocity_mm_s)<=stopped_mm_s?ARRIVED:BERTH_APPROACH,0,0};
    int limit=max_speed_mm_s;Reason reason=LINE;
    const int direction=delta>0?1:-1;
    const int to_bend=direction>0?guard_start_mm-s.station_mm:s.station_mm-guard_end_mm;
    if(guarded){limit=bend_mm_s;reason=CURVE_LIMIT;}
    else if(to_bend>0){
        const int allowed=approach(to_bend-guard_preview_mm,bend_mm_s);
        if(allowed<limit){limit=allowed;reason=BRAKE_FOR_CURVE;}
    }
    const int berth=approach(std::abs(delta)-berth_tolerance_mm/2,0);
    if(berth<limit){limit=berth;reason=BERTH_APPROACH;}
    return {reason,direction*limit,0};
}
Permit timed(const Sample& sample){
    static bool overspeed_latched=false;
    timespec a{},b{};clock_gettime(CLOCK_MONOTONIC,&a);
    Permit result=overspeed_latched?Permit{OVERSPEED,0,0}:calculate(sample);
    if(result.reason==OVERSPEED)overspeed_latched=true;
    clock_gettime(CLOCK_MONOTONIC,&b);
    result.elapsed_ns=(b.tv_sec-a.tv_sec)*1000000000LL+b.tv_nsec-a.tv_nsec;return result;
}
int main(int argc,char** argv){
    if(argc!=3 || std::string(argv[2])!=survey_sha)return 6;
    std::string run=argv[1];
    if(run.empty()||run.size()>64||run.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_-")!=std::string::npos)return 6;
#ifdef __QNXNTO__
    int ch=ChannelCreate(_NTO_CHF_FIXED_PRIORITY);if(ch<0)return 5;
    int co=ConnectAttach(0,getpid(),ch,_NTO_SIDE_CHANNEL,0);if(co<0){ChannelDestroy(ch);return 5;}
    std::thread worker([ch]{
        for(;;){
            Sample s{};int rc=MsgReceive(ch,&s,sizeof(s),nullptr);if(rc<0)break;if(rc==0)continue;
            if(s.goal<0){MsgReply(rc,0,nullptr,0);break;}
            Permit p=timed(s);MsgReply(rc,0,&p,sizeof(p));
        }
    });
    std::cout<<"LWCURVE1 READY "<<run<<" "<<survey_sha<<" "<<getpid()<<" "<<ch<<std::endl;
#else
    std::cout<<"LWCURVE1 READY "<<run<<" "<<survey_sha<<" 0 0"<<std::endl;
#endif
    std::string line;int seq=0,status=0;
    while(std::getline(std::cin,line)){
        std::string protocol,id,sha,station,extra;std::istringstream in(line);Sample s{};int n;
        if(line.size()>512||!(in>>protocol>>id>>sha>>n>>station>>s.station_mm>>s.velocity_mm_s>>s.age_ms>>s.blocked)
            ||(in>>extra)||protocol!="LWCURVE1"||id!=run||sha!=survey_sha||n!=seq+1||n>100000
            ||(station!="west"&&station!="north")||s.station_mm< -100000||s.station_mm>200000
            ||s.velocity_mm_s< -10000||s.velocity_mm_s>10000||s.age_ms<0||s.age_ms>60000||(s.blocked & ~1)){status=3;break;}
        s.goal=station=="north";Permit permit{};
#ifdef __QNXNTO__
        std::uint64_t timeout=100000000ULL;
        if(TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&timeout,nullptr)<0 ||
            MsgSend(co,&s,sizeof(s),&permit,sizeof(permit))<0){status=5;break;}
#else
        permit=timed(s);
#endif
        seq=n;std::cout<<"LWCURVE1 C "<<run<<" "<<seq<<" "<<names[permit.reason]<<" "<<permit.speed_mm_s
                       <<" "<<(permit.reason==ARRIVED?1:0)<<" "<<permit.elapsed_ns<<std::endl;
    }
#ifdef __QNXNTO__
    Sample end{};end.goal=-1;std::uint64_t stop_ns=100000000ULL;
    TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&stop_ns,nullptr);
    MsgSend(co,&end,sizeof(end),nullptr,0);ConnectDetach(co);ChannelDestroy(ch);worker.join();
#endif
    if(!status)std::cout<<"LWCURVE1 END "<<run<<" "<<seq<<std::endl;
    return status;
}
