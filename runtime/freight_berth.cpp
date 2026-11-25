// QNX freight transfer interlock. Inputs describe measured fixture, lift, pusher and pallet state.
#include "berth_worlds.inc"
#include <cmath>
#include <iostream>
#include <sstream>
#include <string>
#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <unistd.h>
#include <cerrno>
#include <csignal>
#include <ctime>
#include <cstdint>
#endif

enum Phase { intake, raising, feeding, retracting, lowering, completed };
enum Action { hold, raise_lift, hold_hoist, feed, retract, lower, complete };
enum Reason { floor_support, lift_travel, at_level, pallet_feed, on_receiver, empty_return, load_seated,
              stale, undocked, unlocked, mass, occupied, position, lost_support };
const char* actions[]={"HOLD","RAISE","HOLD_HOIST","FEED","RETRACT","LOWER","COMPLETE"};
const char* reasons[]={"FLOOR_SUPPORT","LIFT_TRAVEL","LEVEL_SETTLE","PALLET_FEED","RECEIVER_SUPPORTED",
    "EMPTY_RETURN","LOAD_SEATED","STALE","UNDOCKED","UNLOCKED","LOAD_MASS","RECEIVER_OCCUPIED",
    "PLATFORM_POSITION","SUPPORT_LOST"};
struct Sample { int flags[10]={}; double kg=0, age=0; bool finish=false; };
struct Decision { Action action; Reason reason; };
Decision decide(Phase& p,const Sample& s) {
    const auto& f=s.flags;
    if (s.age>100) return {hold,stale};
    if (!f[0]) return {hold,undocked};
    if (!f[1]) return {hold,unlocked};
    if (std::abs(s.kg-120.)>.05) return {hold,mass};
    if (p==intake) {
        if (!f[9]) return {hold,occupied};
        if (!f[2]) return {hold,floor_support};
        if (!f[8] || !f[7]) return {hold,position};
        p=raising;return {raise_lift,floor_support};
    }
    if (p==raising) {
        if (!f[9]) return {hold,occupied};
        if (!f[2]) return {hold,lost_support};
        if (!f[3]) return {raise_lift,lift_travel};
        if (!f[4]) return {hold_hoist,at_level};
        p=feeding;
    }
    if (p==feeding) {
        if (!f[3] || !f[4]) return {hold,position};
        if (!(f[5] && f[6])) return {feed,pallet_feed};
        p=retracting;
    }
    if (!f[5] || !f[6]) return {hold,lost_support};
    if (p==retracting) {
        if (!f[7]) return {retract,on_receiver};
        p=lowering;
    }
    if (p==lowering && !f[8]) return {lower,empty_return};
    p=completed;return {complete,load_seated};
}

template<class Send> int serve(const std::string& run,const std::string& world,int reader,int controller,Send send) {
    std::cout<<"LWBERTH1 READY "<<run<<" "<<world<<" "<<reader<<" "<<controller<<std::endl;
    int last=0;double previous=-1;
    for (std::string line;std::getline(std::cin,line);) {
        std::istringstream in(line);std::string magic,id,digest,extra;Sample s;
        int seq=0;double t=0;bool ok=line.size()<350 && bool(in>>magic>>id>>digest>>seq>>t);
        for(auto& v:s.flags) ok=ok && bool(in>>v) && (v==0 || v==1);
        ok=ok && bool(in>>s.kg>>s.age) && !(in>>extra) && magic=="LWBERTH1" && run==id && world==digest
            && seq==last+1 && std::isfinite(t) && t>=0 && t<=600 && (!last || std::abs(t-previous-.01)<1e-7)
            && std::isfinite(s.kg) && s.kg>=0 && s.kg<=5000 && std::isfinite(s.age) && s.age>=0 && s.age<=10000;
        if (!ok) {std::cout<<"LWBERTH1 STOP "<<run<<" "<<seq<<" INVALID"<<std::endl;continue;}
        Decision d{hold,stale};
        if (!send(s,d)) return 5;
        last=seq;previous=t;
        std::cout<<"LWBERTH1 C "<<run<<" "<<seq<<" "<<actions[d.action]<<" "<<reasons[d.reason]<<std::endl;
    }
    Sample s;s.finish=true;Decision d{hold,stale};if(!send(s,d)) return 5;
    std::cout<<"LWBERTH1 END "<<run<<" "<<last<<std::endl;return 0;
}
int main(int argc,char** argv) {
    if(argc!=3) return 6;
    const std::string run=argv[1],world=argv[2];bool valid=false;
    for(const auto* w:worlds) if(world==w) valid=true;
    if(!valid || run.empty() || run.size()>80 || run.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")!=std::string::npos) return 6;
    Phase state=intake;
#ifdef __QNXNTO__
    int channel=ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if (channel<0) return 4;
    const auto parent=getpid(),child=fork();if(child<0) return 4;
    if(!child) {
        int coid=ConnectAttach(0,parent,channel,_NTO_SIDE_CHANNEL,0);if(coid<0) _exit(4);
        auto tx=[&](const Sample& s,Decision& d) {
            std::uint64_t ns=100000000;
            return TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&ns,nullptr)==0
                && MsgSend(coid,&s,sizeof(s),&d,sizeof(d))==0;
        };
        _exit(serve(run,world,getpid(),parent,tx));
    }
    close(STDIN_FILENO);int status=0;
    while(true) {
        Sample s;_msg_info info{};std::uint64_t ns=1000000000;
        if(TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_RECEIVE,nullptr,&ns,nullptr)<0) break;
        int id=MsgReceive(channel,&s,sizeof(s),&info);
        if(id<0) {if(errno!=ETIMEDOUT && errno!=EINTR) break;
            if(waitpid(child,&status,WNOHANG)==child) return WIFEXITED(status)?WEXITSTATUS(status):4;
            continue;}
        if(!id) continue;
        if(info.pid!=child || info.msglen!=sizeof(s)) {MsgError(id,EINVAL);continue;}
        auto d=s.finish?Decision{hold,stale}:decide(state,s);
        MsgReply(id,0,&d,sizeof(d));
        if(s.finish) {waitpid(child,&status,0);return WIFEXITED(status)?WEXITSTATUS(status):4;}
    }
    kill(child,SIGTERM);waitpid(child,&status,0);return 4;
#else
    return serve(run,world,0,0,[&](const Sample& s,Decision& d){if(!s.finish)d=decide(state,s);return true;});
#endif
}
