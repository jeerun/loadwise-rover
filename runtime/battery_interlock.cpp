// The exchange station's guest process owns permission for each actuator and vehicle release.
#include "battery_world.inc"
#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <string>
#include <cerrno>
#include <csignal>
#include <ctime>
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <unistd.h>

enum Step {isolate,unlock,extract,index_tray,insert,latch,energize,depart};
enum Response {hold,open_bus,unlock_pack,withdraw,move_tray,insert_pack,lock_pack,close_bus,release_vehicle};
enum Cause {ok,standing,dock,stale,watchdog,unexpected_lock,bus_live,withdrawal,alignment,seat,identity,lock_feedback,power};
const char* const names[]={"HOLD","ISOLATE","UNLOCK","EXTRACT","INDEX","INSERT","LATCH","ENERGIZE","DEPART"};
const char* const reasons[]={"READY","VEHICLE_MOVING","DOCK_OPEN","STALE_OBSERVATION","GUEST_TIMEOUT","LATCH_CLOSED","BUS_LIVE","OLD_PACK_NOT_STOWED","INDEX_NOT_ALIGNED","NEW_PACK_NOT_SEATED","PACK_ID","LOCK_UNCONFIRMED","SUPPLY_FEEDBACK"};
struct Sample {
    int stop=0,docked=0,stationary=0,isolated=0,latched=0,old_out=0,indexed=0,seated=0,id_ok=0,power_ready=0;
    double age_ms=0.;
};
struct Reply {Response action=hold;Cause reason=ok;int pulses=0;};
class Exchange {
    Step stage=isolate;
public:
    Reply sample(const Sample& s) {
        if(s.age_ms>100.)return {hold,stale};
        if(!s.docked)return {hold,dock};
        if(!s.stationary)return {hold,standing};
        if(stage>isolate && stage<energize && !s.isolated)return {hold,bus_live};
        if(stage>=extract && stage<=insert && s.latched)return {hold,unexpected_lock};
        if(stage>=index_tray && !s.old_out)return {hold,withdrawal};
        if(stage>=insert && !s.indexed)return {hold,alignment};
        if(stage>=latch && !s.seated)return {hold,seat};
        if(stage>=latch && !s.id_ok)return {hold,identity};
        if(stage>=energize && !s.latched)return {hold,lock_feedback};
        switch(stage){
            case isolate: if(!s.isolated)return {open_bus,ok}; stage=unlock; [[fallthrough]];
            case unlock: if(s.latched)return {unlock_pack,ok}; stage=extract; [[fallthrough]];
            case extract: if(!s.old_out)return {withdraw,ok}; stage=index_tray; [[fallthrough]];
            case index_tray: if(!s.indexed)return {move_tray,ok}; stage=insert; [[fallthrough]];
            case insert:
                if(!s.seated)return {insert_pack,ok};
                if(!s.id_ok)return {hold,identity};
                stage=latch; [[fallthrough]];
            case latch: if(!s.latched)return {lock_pack,ok};stage=energize; [[fallthrough]];
            case energize:
                if(s.isolated)return {close_bus,ok};
                if(!s.power_ready)return {hold,power};
                stage=depart; [[fallthrough]];
            case depart:
                if(s.isolated||!s.power_ready)return {hold,power};
                return {release_vehicle,ok};
        }
        return {hold,stale};
    }
};

long long monotonic_ns(){
    timespec t{};clock_gettime(CLOCK_MONOTONIC,&t);
    return static_cast<long long>(t.tv_sec)*1000000000LL+t.tv_nsec;
}
bool ipc(int coid,const Sample& in,Reply& out){
    uint64_t timeout=100000000;
    return TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&timeout,nullptr)==0
        && MsgSend(coid,&in,sizeof(in),&out,sizeof(out))==0;
}

int read_samples(int channel,pid_t parent,const std::string& session){
    const int coid=ConnectAttach(0,parent,channel,_NTO_SIDE_CHANNEL,0);
    if(coid<0)return 4;
    std::cout<<"LWBAT1 READY "<<session<<" "<<battery_world_digest<<" "<<getpid()<<" "<<parent<<std::endl;
    unsigned last=0;double previous=-1.;
    for(std::string line;std::getline(std::cin,line);){
        std::istringstream reader(line);std::string proto,run,hash,extra;
        unsigned seq=0;double t=0.;Sample s;
        bool valid=line.size()<512 && bool(reader>>proto>>run>>hash>>seq>>t>>s.docked>>s.stationary
          >>s.isolated>>s.latched>>s.old_out>>s.indexed>>s.seated>>s.id_ok>>s.power_ready>>s.age_ms)
          && !(reader>>extra) && proto=="LWBAT1" && run==session && hash==battery_world_digest
          && last<50000 && seq==last+1 && std::isfinite(t) && t>=0 && t>previous
          && std::isfinite(s.age_ms) && s.age_ms>=0.;
        for(int bit:{s.docked,s.stationary,s.isolated,s.latched,s.old_out,s.indexed,s.seated,s.id_ok,s.power_ready})
            valid=valid&&(bit==0||bit==1);
        if(!valid){std::cout<<"LWBAT1 DENY "<<session<<" "<<seq<<" INVALID"<<std::endl;continue;}
        Reply r;if(!ipc(coid,s,r))return 5;
        previous=t;last=seq;
        std::cout<<"LWBAT1 C "<<session<<" "<<seq<<" "<<names[r.action]<<" "<<reasons[r.reason]<<" "<<r.pulses<<std::endl;
    }
    Sample finish;finish.stop=1;Reply r;if(!ipc(coid,finish,r))return 5;
    std::cout<<"LWBAT1 END "<<session<<" "<<last<<" "<<r.pulses<<std::endl;
    return 0;
}
int main(int argc,char** argv){
    if(argc!=3||std::string(argv[2])!=battery_world_digest)return 6;
    const std::string session=argv[1];
    if(session.empty()||session.size()>80||session.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")!=std::string::npos)return 6;
    const int channel=ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if(channel<0)return 4;
    int self=ConnectAttach(0,0,channel,_NTO_SIDE_CHANNEL,0);
    if(self<0)return 4;
    const pid_t parent=getpid(),child=fork();
    if(child<0)return 4;
    if(child==0)_exit(read_samples(channel,parent,session));
    close(STDIN_FILENO);
    const int tick_code=_PULSE_CODE_MINAVAIL;
    sigevent event{};SIGEV_PULSE_INIT(&event,self,SIGEV_PULSE_PRIO_INHERIT,tick_code,0);
    timer_t timer;int result=4,status=0;
    if(timer_create(CLOCK_MONOTONIC,&event,&timer)==0){
        itimerspec period{{0,50000000},{0,50000000}};
        if(timer_settime(timer,0,&period,nullptr)==0){
            Exchange rule;long long last=0;int pulses=0;bool timed_out=false;
            for(;;){
                union {struct _pulse pulse;Sample sample;} message{};
                _msg_info info{};
                int rc=MsgReceive(channel,&message,sizeof(message),&info);
                if(rc<0){if(errno==EINTR)continue;break;}
                const auto now=monotonic_ns();
                if(rc==0){
                    if(message.pulse.code==tick_code){
                        ++pulses;
                        if(last&&now-last>500000000LL)timed_out=true;
                        if(waitpid(child,&status,WNOHANG)==child){timer_delete(timer);return 4;}
                    }
                    continue;
                }
                if(info.pid!=child||info.srcmsglen!=sizeof(Sample)){MsgError(rc,EINVAL);continue;}
                // Check the deadline on receipt as well as on the periodic pulse.
                if(last&&now-last>500000000LL)timed_out=true;
                last=now;
                Reply r=message.sample.stop?Reply{}:(timed_out?Reply{hold,watchdog}:rule.sample(message.sample));
                r.pulses=pulses;
                if(MsgReply(rc,0,&r,sizeof(r))<0)break;
                if(message.sample.stop){result=0;break;}
            }
        }
        timer_delete(timer);
    }
    if(result)kill(child,SIGTERM);
    waitpid(child,&status,0);ConnectDetach(self);ChannelDestroy(channel);
    return !result&&WIFEXITED(status)?WEXITSTATUS(status):4;
}
