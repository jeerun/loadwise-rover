// Bounded floor elevator permits. Only this process chooses base speed and lift destination.
#include "floor_lift_model.inc"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <signal.h>
#include <unistd.h>
#include <cerrno>
#include <ctime>
#endif
struct State { double distance, speed, stroke, requested, dt; int inside, contact, done; };
struct Command { double drive, target; int phase; };
const char* phases[]={"BOARD","SETTLE","RAISE","HEIGHT_HOLD","UNREACHABLE","SUPPORT_HOLD"};
struct Governor {
    double stable=0.; bool engaged=false;
    Command step(State s) {
        if (engaged && (s.inside!=15 || s.contact!=15))return {0.,s.stroke,5};
        if (!engaged && (std::abs(s.distance)>center_allow || s.inside!=15)) {
            stable=0.; return {std::clamp(1.35*s.distance,-.16,.43),0.,0};
        }
        if (!engaged) {
            if(std::abs(s.speed)>start_speed || s.contact!=15){stable=0.;return {0.,0.,1};}
            stable+=s.dt;
            if(stable+1e-8<min_still)return {0.,0.,1};
            if(s.requested < base_height || s.requested > base_height+travel)return {0.,0.,4};
            engaged=true;
        }
        const double target=s.requested-base_height;
        return {0.,target,std::abs(s.stroke-target)<.004?3:2};
    }
};
template<class Exchange>
int receive(const std::string& run,const std::string& model,int ingress,int arbiter,Exchange exchange) {
    std::cout<<"LWFL1 READY "<<run<<" "<<model<<" "<<ingress<<" "<<arbiter<<std::endl;
    int last=0; double previous=0.,requested=-1.;
    for(std::string line;std::getline(std::cin,line);){
        std::istringstream in(line);std::string protocol,id,digest,extra;int seq;double sim;State s{};
        if(line.size()>360||!(in>>protocol>>id>>digest>>seq>>sim>>s.distance>>s.speed>>s.stroke>>s.requested>>s.inside>>s.contact)||
           in>>extra||protocol!="LWFL1"||id!=run||digest!=model||seq!=last+1||seq>2000||!(sim>previous)||
           sim-previous>.021||!std::isfinite(sim)||!std::isfinite(s.distance)||std::abs(s.distance)>10||
           !std::isfinite(s.speed)||std::abs(s.speed)>4||!std::isfinite(s.stroke)||s.stroke<-.005||s.stroke>travel+.005||
           !std::isfinite(s.requested)||s.requested<=0||s.requested>2||s.inside<0||s.inside>15||s.contact<0||s.contact>15||
           (requested>=0&&requested!=s.requested)) return 3;
        s.dt=sim-previous;previous=sim;last=seq;requested=s.requested;
        Command cmd{};if(!exchange(s,cmd))return 4;
        std::cout<<"LWFL1 C "<<run<<" "<<seq<<" "<<std::setprecision(17)<<cmd.drive<<" "<<cmd.target<<" "<<phases[cmd.phase]<<std::endl;
    }
    State end{};end.done=1;Command ack{};if(!exchange(end,ack))return 4;
    std::cout<<"LWFL1 END "<<run<<" "<<last<<std::endl;return 0;
}
int main(int argc,char** argv){
    if(argc!=3)return 6;
    const std::string id=argv[1],model=argv[2];
    if(id.empty()||id.size()>75||id.find_first_not_of("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-")!=std::string::npos||
       (model!=world_1ms && model!=world_fine))return 6;
    Governor governor;
#ifdef __QNXNTO__
    int channel=ChannelCreate(_NTO_CHF_FIXED_PRIORITY);if(channel<0)return 4;
    const int arbiter=getpid(),ingress=fork();if(ingress<0)return 4;
    if(ingress==0){
        int co=ConnectAttach(0,arbiter,channel,_NTO_SIDE_CHANNEL,0);if(co<0)_exit(4);
        auto exchange=[&](const State& s,Command& c){
            std::uint64_t t=100000000;
            return TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&t,nullptr)==0 && MsgSend(co,&s,sizeof(s),&c,sizeof(c))==0;
        };
        _exit(receive(id,model,getpid(),arbiter,exchange));
    }
    close(STDIN_FILENO);int status=0;
    for(;;){
        State s{};_msg_info meta{};std::uint64_t t=1000000000;
        if(TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_RECEIVE,nullptr,&t,nullptr)<0)break;
        int r=MsgReceive(channel,&s,sizeof(s),&meta);
        if(r<0){if(errno!=ETIMEDOUT&&errno!=EINTR)break;if(waitpid(ingress,&status,WNOHANG)==ingress)return 4;continue;}
        if(!r)continue;
        if(meta.pid!=ingress||meta.msglen!=sizeof(s)){MsgError(r,EINVAL);continue;}
        auto c=s.done?Command{}:governor.step(s);MsgReply(r,0,&c,sizeof(c));
        if(s.done){waitpid(ingress,&status,0);return WIFEXITED(status)?WEXITSTATUS(status):4;}
    }
    kill(ingress,SIGTERM);waitpid(ingress,&status,0);return 4;
#else
    return receive(id,model,0,0,[&](const State& s,Command& c){if(!s.done)c=governor.step(s);return true;});
#endif
}
