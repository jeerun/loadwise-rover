// Registered shipping gate. The intake binds each observation to one physical step.
#include "shipping_door_model.inc"
#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <ctime>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <signal.h>
#include <unistd.h>
#endif
enum Phase {APPROACH, OPEN, LOCK, CROSS, UNLOCK, CLOSE, SECURED, JAM_HOLD, REOPEN, CURTAIN_HOLD};
const char* const phase_name[]={"APPROACH","OPEN","LOCK","CROSS","UNLOCK","CLOSE","SECURED","JAM_HOLD","REOPEN","CURTAIN_HOLD"};
struct State {double x,v,front,rear,top,left,right,stroke,rate,pin; int external,done;};
struct Reply {double drive,door,pin; int phase; std::uint64_t ns;};

struct Governor {
    Phase phase=APPROACH;
    int settled=0,stalled=0;
    double last_progress=0.;
    Reply step(const State& s) {
        const double gap=closed_bottom+s.stroke;
        const bool beam=(s.front>=gate_x-.10 && s.rear<=gate_x+.10) || s.external;
        const bool raised=s.stroke>=travel-.012 && std::abs(s.rate)<.04;
        const bool clear=gap>=s.top+.10 && s.left<=gate_y+clear_width/2-.08 && s.right>=gate_y-clear_width/2+.08;
        const bool pin_in=s.pin>=pin_stroke-.01;
        const bool departed=s.rear>gate_x+.22;
        if(phase==APPROACH){
            if(std::abs(s.x-wait_x)<.026 && std::abs(s.v)<.028)++settled;else settled=0;
            if(settled>=8){phase=OPEN;last_progress=s.stroke;}
        } else if(phase==OPEN || phase==REOPEN){
            if(raised){phase=phase==OPEN?LOCK:CURTAIN_HOLD;stalled=0;}
            else if(s.stroke>=last_progress+.006){last_progress=s.stroke;stalled=0;}
            else if(++stalled>=40){phase=JAM_HOLD;}
        } else if(phase==LOCK){
            if(raised && pin_in && clear && !s.external)phase=CROSS;
        } else if(phase==CROSS){
            if(departed && !beam)phase=UNLOCK;
        } else if(phase==UNLOCK){
            if(beam){phase=REOPEN;stalled=0;last_progress=s.stroke;}
            else if(s.pin<.009)phase=CLOSE;
        } else if(phase==CLOSE){
            if(beam){phase=REOPEN;stalled=0;last_progress=s.stroke;}
            else if(s.stroke<.013 && std::abs(s.rate)<.035)phase=SECURED;
        } else if(phase==CURTAIN_HOLD && !beam && departed){
            phase=UNLOCK;
        }
        double drive=0.,target=0.,pin=0.;
        if(phase==APPROACH)drive=std::clamp(1.55*(wait_x-s.x),-.11,.55);
        if(phase==OPEN||phase==LOCK||phase==CROSS||phase==UNLOCK||phase==REOPEN||phase==CURTAIN_HOLD)target=travel;
        if(phase==JAM_HOLD)target=s.stroke;
        if(phase==LOCK || phase==CROSS)pin=pin_stroke;
        const bool permission=(phase==CROSS && raised && clear && pin_in && !s.external) ||
            (departed && (phase==UNLOCK || phase==CLOSE || phase==SECURED || phase==REOPEN || phase==CURTAIN_HOLD));
        if(permission)drive=std::clamp(1.55*(exit_x-s.x),-.11,.66);
        return {drive,target,pin,phase,0};
    }
};

std::uint64_t now_ns(){
#ifdef __QNXNTO__
    timespec ts{};clock_gettime(CLOCK_MONOTONIC,&ts);
    return std::uint64_t(ts.tv_sec)*1000000000+ts.tv_nsec;
#else
    return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
#endif
}

bool physical_number(std::istream& in,double& output){
    std::string token;
    if(!(in>>token) || token.size()>30 || token.find_first_not_of("0123456789+-.eE")!=std::string::npos)return false;
    char* end=nullptr;
    // A fully retracted servo can settle to a finite subnormal. QNX libc++
    // num_get sets failbit on ERANGE even when strtod returns that valid value.
    output=std::strtod(token.c_str(),&end);
    return end!=token.c_str() && *end=='\0' && std::isfinite(output);
}
template<class Exchange> int intake(std::string id,std::string model,int pid,int arbiter,Exchange exchange){
    std::cout<<"LWDOOR1 READY "<<id<<" "<<model<<" "<<pid<<" "<<arbiter<<std::endl;
    int last=0;
    for(std::string row;std::getline(std::cin,row);){
        std::istringstream in(row);std::string proto,rid,hash,extra;int seq;double t;State s{};
        if(row.size()>620 || !(in>>proto>>rid>>hash>>seq) || !physical_number(in,t)||!physical_number(in,s.x)||
           !physical_number(in,s.v)||!physical_number(in,s.front)||!physical_number(in,s.rear)||!physical_number(in,s.top)||
           !physical_number(in,s.left)||!physical_number(in,s.right)||!physical_number(in,s.stroke)||
           !physical_number(in,s.rate)||!physical_number(in,s.pin)||!(in>>s.external)
           || in>>extra || proto!="LWDOOR1" || rid!=id || hash!=model || seq!=last+1 || seq>10000 ||
           !std::isfinite(t) || std::abs(t-seq*.02)>.00001 || !std::isfinite(s.x) || s.x<start_x-.5 || s.x>exit_x+.5 ||
           !std::isfinite(s.v)||!std::isfinite(s.front)||!std::isfinite(s.rear)||!std::isfinite(s.top)||
           !std::isfinite(s.left)||!std::isfinite(s.right)||!std::isfinite(s.stroke)||!std::isfinite(s.rate)||
           !std::isfinite(s.pin)||std::abs(s.v)>3 || s.rear>=s.x || s.front<=s.x || s.front-s.rear>1.65 || s.top<.2 || s.top>1.6 ||
           s.left<s.right || s.left-s.right>1.5 || s.stroke<-.01 || s.stroke>travel+.035 || std::abs(s.rate)>2.5 ||
           s.pin<-.003 || s.pin>pin_stroke+.006 || (s.external!=0&&s.external!=1))return 3;
        ++last;Reply r{};if(!exchange(s,r))return 4;
        std::cout<<"LWDOOR1 C "<<id<<" "<<seq<<" "<<std::setprecision(17)<<r.drive<<" "<<r.door<<" "<<r.pin<<" "<<phase_name[r.phase]<<" "<<r.ns<<std::endl;
    }
    State finish{};finish.done=1;Reply ignored{};
    if(!exchange(finish,ignored))return 4;
    std::cout<<"LWDOOR1 END "<<id<<" "<<last<<std::endl;return 0;
}
int main(int argc,char** argv){
    if(argc!=3)return 6;
    std::string id=argv[1],model=argv[2];
    if(id.empty()||id.size()>75||id.find_first_not_of("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-")!=std::string::npos||
       (model!=world1 && model!=world05))return 6;
    Governor g;
#ifdef __QNXNTO__
    int ch=ChannelCreate(_NTO_CHF_FIXED_PRIORITY);if(ch<0)return 4;
    int parent=getpid(),child=fork();if(child<0)return 4;
    if(child==0){
        int co=ConnectAttach(0,parent,ch,_NTO_SIDE_CHANNEL,0);
        auto request=[&](const State&s,Reply&r){
            std::uint64_t ns=100000000;
            return co>=0 && TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&ns,nullptr)==0
                && MsgSend(co,&s,sizeof(s),&r,sizeof(r))==0;
        };
        _exit(intake(id,model,getpid(),parent,request));
    }
    close(STDIN_FILENO);int status=0;
    for(;;){
        State s{};_msg_info info{};std::uint64_t ns=1000000000;
        if(TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_RECEIVE,nullptr,&ns,nullptr)<0)break;
        int rc=MsgReceive(ch,&s,sizeof(s),&info);
        if(rc<0){if(errno!=ETIMEDOUT&&errno!=EINTR)break;if(waitpid(child,&status,WNOHANG)==child)return 4;continue;}
        if(!rc)continue;
        if(info.pid!=child||info.msglen!=sizeof(s)){MsgError(rc,EINVAL);continue;}
        auto before=now_ns();Reply r=s.done?Reply{}:g.step(s);r.ns=now_ns()-before;MsgReply(rc,0,&r,sizeof(r));
        if(s.done){waitpid(child,&status,0);return WIFEXITED(status)?WEXITSTATUS(status):4;}
    }
    kill(child,SIGTERM);waitpid(child,&status,0);return 4;
#else
    return intake(id,model,0,0,[&](const State&s,Reply&r){auto before=now_ns();if(!s.done)r=g.step(s);r.ns=now_ns()-before;return true;});
#endif
}
