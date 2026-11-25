// The registered governor owns the complete transfer request and finite wheel torque.
// The host supplies observed Gazebo state and applies the approved joint targets.
#include "loadwise/scout_balance.hpp"
#include "transfer_spec.inc"
#include <algorithm>
#include <array>
#include <cerrno>
#include <cmath>
#include <cstring>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

namespace {
struct Sample {
    int tick{};
    double t{}, x{}, vx{}, pitch{}, omega{}, box_x{}, gap{};
};
enum Phase { align, clamp, raise, transport, lower, release, withdraw, complete, interlock };
enum Reason { scheduled, excess_tilt, too_low, off_receiver };
const char* phases[]={"ALIGN","CLAMP","RAISE","TRANSPORT","LOWER","RELEASE","WITHDRAW","COMPLETE","INTERLOCK"};
const char* reasons[]={"SCHEDULE","TILT","LOW_CLEARANCE","RECEIVER_ALIGNMENT"};
struct Command {
    Phase phase=align;
    Reason reason=scheduled;
    double torque{}, jaw{}, arm{}, xref{}, vref{};
};
double progress(double t,double a,double b) {return std::clamp((t-a)/(b-a),0.,1.);}
double smooth(double t,double a,double b) {
    const double u=progress(t,a,b);
    return u*u*(3.-2.*u);
}
double ramp(double t,const double span[4]) {return smooth(t,span[0],span[1])-smooth(t,span[2],span[3]);}
void move(double t,const double span[2],double dist,Command& c) {
    const double u=progress(t,span[0],span[1]);
    c.xref+=dist*u*u*(3.-2.*u);
    c.vref+=dist*6.*u*(1.-u)/(span[1]-span[0]);
}
bool valid(const Sample& s) {
    const double v[]={s.t,s.x,s.vx,s.pitch,s.omega,s.box_x,s.gap};
    for(double d:v) if(!std::isfinite(d)) return false;
    return s.tick>=1 && s.tick<=spec::last_tick && std::abs(s.t-.01*s.tick)<1e-8 &&
        std::abs(s.x)<10 && std::abs(s.vx)<10 && std::abs(s.pitch)<=1.6 && std::abs(s.omega)<100 &&
        std::abs(s.box_x)<10 && std::abs(s.gap)<5;
}
class Governor {
    Reason latch=scheduled;
    double hold_x=0., hold_jaw=0., hold_arm=0.;
    int previous=0;
public:
    bool step(const Sample& s,Command& c) {
        if(!valid(s) || s.tick<=previous || (previous==0 && s.tick!=1)) return false;
        previous=s.tick;
        c.arm=ramp(s.t,spec::lift);
        c.jaw=ramp(s.t,spec::grip);
        c.phase=s.t<spec::grip[0]?align:s.t<spec::lift[0]?clamp:s.t<spec::travel[0]?raise:
            s.t<spec::lift[2]?transport:s.t<spec::grip[2]?lower:s.t<spec::withdrawal[0]?release:
            s.t<spec::withdrawal[1]?withdraw:complete;
        if(latch==scheduled) {
            if(std::abs(s.pitch)>spec::max_degrees*3.141592653589793/180.) latch=excess_tilt;
            else if(c.phase==transport && s.gap<spec::clearance) latch=too_low;
            else if(c.phase==release && (std::abs(s.box_x-spec::receiver)>spec::receiver_span ||
                                       std::abs(s.gap)>spec::release_height)) latch=off_receiver;
            if(latch!=scheduled) {hold_x=s.x; hold_arm=c.arm; hold_jaw=c.jaw;}
        }
        if(latch!=scheduled) {
            c.phase=interlock; c.reason=latch; c.xref=hold_x; c.arm=hold_arm; c.jaw=hold_jaw;
        } else {
            move(s.t,spec::travel,-spec::distance,c);
            move(s.t,spec::withdrawal,-spec::retreat,c);
        }
        const double terms[]={spec::gain[0]*(s.x-c.xref),spec::gain[1]*(s.vx-c.vref),
                              spec::gain[2]*s.pitch,spec::gain[3]*s.omega};
        c.torque=std::clamp(-loadwise::scout::python_sum4(terms)/2.,-spec::max_torque,spec::max_torque);
        return true;
    }
};

template<class Exchange> int serve(const std::string& run,Exchange exchange) {
    std::array<char,768> line{};
    while(std::cin.getline(line.data(),line.size())) {
        std::istringstream in(line.data());
        std::string protocol,kind,id,extra;
        Sample s{};
        if(!(in>>protocol>>kind>>id>>s.tick>>s.t>>s.x>>s.vx>>s.pitch>>s.omega>>s.box_x>>s.gap) ||
           protocol!="LWXFER1" || kind!="S" || id!=run || (in>>extra) || !valid(s)) return 7;
        Command c{};
        if(!exchange(s,c)) return 7;
        std::cout<<"LWXFER1 C "<<run<<' '<<s.tick<<' '<<spec::lease<<' '<<phases[c.phase]<<' '<<reasons[c.reason]
                 <<' '<<std::setprecision(17)<<c.torque<<' '<<c.jaw<<' '<<c.arm<<' '<<c.xref<<' '<<c.vref<<std::endl;
    }
    return std::cin.eof()?0:7;
}
#ifdef __QNXNTO__
int native(const std::string& run) {
    const int chid=ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if(chid<0) return 5;
    const pid_t governor=getpid(), child=fork();
    if(child<0) return 5;
    if(child==0) {
        const int coid=ConnectAttach(0,governor,chid,_NTO_SIDE_CHANNEL,0);
        if(coid<0) _exit(5);
        std::cout<<"LWXFER1 READY "<<run<<' '<<governor<<' '<<getpid()<<" neutrino-msg"<<std::endl;
        auto exchange=[coid](const Sample& s,Command& c) {
            const std::uint64_t limit=50000000;
            if(TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&limit,nullptr)<0) return false;
            return MsgSend(coid,&s,sizeof(s),&c,sizeof(c))==0;
        };
        const int result=serve(run,exchange);
        Sample finish{}; Command ignored{};
        exchange(finish,ignored);
        ConnectDetach(coid);
        _exit(result);
    }
    close(STDIN_FILENO);
    Governor control;
    for(;;) {
        Sample sample{}; struct _msg_info info{};
        const std::uint64_t idle=250000000;
        if(TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_RECEIVE,nullptr,&idle,nullptr)<0) return 5;
        const int rc=MsgReceive(chid,&sample,sizeof(sample),&info);
        if(rc<0) {
            if(errno!=ETIMEDOUT && errno!=EINTR) return 5;
            int status=0;
            if(waitpid(child,&status,WNOHANG)==child) return WIFEXITED(status)?WEXITSTATUS(status):5;
            continue;
        }
        if(rc==0) continue;
        if(info.pid!=child || info.srcmsglen!=sizeof(sample) || info.msglen!=sizeof(sample)) {
            MsgError(rc,EINVAL);
            continue;
        }
        Command command{};
        if(sample.tick==0) {MsgReply(rc,0,&command,sizeof(command));break;}
        if(control.step(sample,command)) MsgReply(rc,0,&command,sizeof(command));
        else MsgError(rc,EINVAL);
    }
    int status=0;
    while(waitpid(child,&status,0)<0 && errno==EINTR) {}
    ChannelDestroy(chid);
    return WIFEXITED(status)?WEXITSTATUS(status):5;
}
#endif
}

int main(int argc,char** argv) {
    if(argc!=6 || std::strcmp(argv[1],spec::model) || std::strcmp(argv[2],spec::world_sha256) ||
       std::strcmp(argv[3],spec::plan_sha256)) return 6;
    const std::string run=argv[5];
    if(run.empty() || run.size()>80 || run.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")!=std::string::npos) return 6;
    if(!std::strcmp(argv[4],"identify")) {
        std::cout<<"LWXFER1 ID "<<spec::model<<' '<<spec::world_sha256<<' '<<spec::plan_sha256<<std::endl;
        return 0;
    }
    if(std::strcmp(argv[4],"serve")) return 6;
#ifdef __QNXNTO__
    return native(run);
#else
    std::cout<<"LWXFER1 READY "<<run<<" 0 0 host-reference"<<std::endl;
    Governor governor;
    return serve(run,[&governor](const Sample& s,Command& c){return governor.step(s,c);});
#endif
}
