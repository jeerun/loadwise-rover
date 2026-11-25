// One loaded ground carrier, two docking pockets and a shared crossing.
#include "ground_freight_model.inc"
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

struct Observation {int operation,s_mm,v_mm_s,age_ms,occupied,door_open,route_clear,locked,kg;};
enum Reason {load,travel,approach,arrived,blocked,off_berth,stale,unlocked,overload,limit,not_loaded,door_closed,route_blocked,standby};
const char* labels[]={"LOAD_ACCEPTED","TRAVEL","APPROACH","ARRIVED","CROSSING_OCCUPIED","OFF_BERTH",
                      "STALE_INPUT","LOAD_UNLOCKED","WRONG_LOAD","POSITION_LIMIT","LOAD_REQUIRED","DOOR_CLOSED","ROUTE_BLOCKED","AWAIT_LOAD"};
struct Reply {int speed_mm_s; Reason reason; std::uint64_t ns;};
class Governor {
    bool onboard=false;
public:
    Reply command(const Observation& o){
        if(o.age_ms>age_limit_ms) return {0,stale,0};
        if(o.s_mm < -dock_tolerance_mm || o.s_mm>end_mm+dock_tolerance_mm) return {0,limit,0};
        if(o.kg!=registered_load_kg) return {0,overload,0};
        if(o.operation==2) return {0,standby,0};
        const bool stopped=std::abs(o.v_mm_s)<=stop_mm_s;
        if(o.operation==1){
            if(std::abs(o.s_mm)>dock_tolerance_mm || !stopped) return {0,off_berth,0};
            if(!o.locked) return {0,unlocked,0};
            onboard=true;
            return {0,load,0};
        }
        if(!onboard) return {0,not_loaded,0};
        if(!o.locked) return {0,unlocked,0};
        if(!o.route_clear) return {0,route_blocked,0};
        if(o.occupied) return {0,blocked,0};
        if(!o.door_open) return {0,door_closed,0};
        const int error=end_mm-o.s_mm;
        if(std::abs(error)<=dock_tolerance_mm) return {0,stopped?arrived:approach,0};
        const auto brake_margin=brake_mm_s2*period_s;
        const auto room=std::max(0,std::abs(error)-dock_tolerance_mm/2);
        const auto envelope=static_cast<int>(std::sqrt(brake_margin*brake_margin+2.*brake_mm_s2*room)-brake_margin);
        const int command=std::min(maximum_mm_s,envelope);
        return {error>=0?command:-command,command<maximum_mm_s?approach:travel,0};
    }
    Reply timed(const Observation& state) {
        timespec a{},b{};clock_gettime(CLOCK_MONOTONIC,&a);
        auto answer=command(state);clock_gettime(CLOCK_MONOTONIC,&b);
        answer.ns=static_cast<std::uint64_t>((b.tv_sec-a.tv_sec)*1000000000LL+b.tv_nsec-a.tv_nsec);
        return answer;
    }
};

int main(int argc,char** argv) {
    if(argc!=3 || std::string(argv[2])!=site_digest) return 6;
    const std::string run=argv[1];
    if(run.empty() || run.size()>80 || run.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")!=std::string::npos) return 6;
    Governor governor;int last=0,status=0,pid=0,ch=0;
#ifdef __QNXNTO__
    ch=ChannelCreate(_NTO_CHF_FIXED_PRIORITY); if(ch<0) return 5;
    pid=getpid();const int co=ConnectAttach(0,pid,ch,_NTO_SIDE_CHANNEL,0);
    if(co<0){ChannelDestroy(ch);return 5;}
    std::thread worker([&]{
        for(;;){Observation o{};_msg_info info{};const int id=MsgReceive(ch,&o,sizeof(o),&info);
            if(id<0) break;
            if(id==0) continue;
            if(info.pid!=pid || info.msglen!=sizeof(o)){MsgError(id,EINVAL);continue;}
            if(o.operation<0){MsgReply(id,0,nullptr,0);break;}
            auto d=governor.timed(o);MsgReply(id,0,&d,sizeof(d));
        }
    });
#endif
    std::cout<<"LWFRT1 READY "<<run<<" "<<site_digest<<" "<<pid<<" "<<ch<<std::endl;
    for(std::string line;std::getline(std::cin,line);){
        std::istringstream in(line);std::string tag,id,survey,op,extra;int n=0;Observation o{};
        if(line.size()>400 || !(in>>tag>>id>>survey>>n>>op>>o.s_mm>>o.v_mm_s>>o.age_ms>>o.occupied>>o.door_open>>o.route_clear>>o.locked>>o.kg)
           || (in>>extra) || tag!="LWFRT1" || run!=id || survey!=site_digest || n!=last+1 || n>100000
           || (op!="LOAD" && op!="MOVE" && op!="WAIT") || o.s_mm< -200000 || o.s_mm>200000 || o.v_mm_s< -10000 || o.v_mm_s>10000
           || o.age_ms<0 || o.age_ms>60000 || (o.occupied&~1) || (o.door_open&~1) || (o.route_clear&~1)
           || (o.locked&~1) || o.kg<0 || o.kg>5000){status=3;break;}
        o.operation=op=="WAIT"?2:int(op=="LOAD");Reply d{};
#ifdef __QNXNTO__
        std::uint64_t ns=100000000;
        if(TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&ns,nullptr)<0 ||
           MsgSend(co,&o,sizeof(o),&d,sizeof(d))!=0){status=5;break;}
#else
        d=governor.timed(o);
#endif
        last=n;std::cout<<"LWFRT1 C "<<run<<" "<<n<<" "<<labels[d.reason]<<" "<<d.speed_mm_s
            <<" "<<int(d.reason==load)<<" "<<int(d.reason==arrived)<<" "<<d.ns<<std::endl;
    }
#ifdef __QNXNTO__
    Observation end{};end.operation=-1;std::uint64_t ns=100000000;
    TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&ns,nullptr);
    MsgSend(co,&end,sizeof(end),nullptr,0);ConnectDetach(co);ChannelDestroy(ch);worker.join();
#endif
    if(!status) std::cout<<"LWFRT1 END "<<run<<" "<<last<<std::endl;
    return status;
}
