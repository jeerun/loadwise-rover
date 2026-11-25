// Fixed SCARA cell. The native governor owns each MOVE or OPEN state transition.
#include "arm_world.inc"
#include <cmath>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <string>
#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <cerrno>
#include <csignal>
#include <ctime>
#include <unistd.h>
#endif

namespace {
enum Request {idle, move, open, finish};
enum Reason {waiting, direction, order, stale, occupied, jaws, low, alignment, support, travel, release};
const char *names[]={"IDLE","LEG_DIRECTION","PHASE_ORDER","STALE_SAMPLE","STATION_OCCUPIED","BILATERAL_GRIP","LIFT_CLEARANCE","ALIGNMENT","RECEIVER_SUPPORT","TRAVEL_GRANTED","RELEASE_GRANTED"};
struct State {int request=idle, origin=0, dest=1, bilateral=0, aligned=0, supported=0, ready=0; double gap=0,age_ms=0;};
struct Result {int reason=waiting;};
class Interlock {
    int leg=0;
    bool carried=false;
public:
    Result decide(const State& s) {
        if (s.age_ms>100.) return {stale};
        if (s.request==idle) return {waiting};
        if (leg>=2 || s.origin!=leg || s.dest!=1-leg) return {direction};
        if (!s.ready) return {occupied};
        if (s.request==move) {
            if (carried) return {order};
            if (!s.bilateral) return {jaws};
            if (s.gap<.075) return {low};
            carried=true;
            return {travel};
        }
        if (!carried) return {order};
        if (!s.aligned) return {alignment};
        if (!s.supported) return {support};
        carried=false;
        ++leg;
        return {release};
    }
};
bool flag(int i) {return i==0 || i==1;}

template<class Send>
int intake(const std::string& run, int pid, int governor, Send send) {
    int last=0;
    double last_s=-1.;
    std::cout<<"LWARM1 READY "<<run<<" "<<arm_world_digest<<" "<<pid<<" "<<governor<<std::endl;
    for (std::string line;std::getline(std::cin,line);) {
        std::istringstream in(line);
        std::string proto,session,digest,req,from,to,extra;
        int seq=0;double sim_s=0.;State s;
        bool valid=line.size()<=360 && (in>>proto>>session>>digest>>seq>>sim_s>>req>>from>>to>>
            s.bilateral>>s.gap>>s.aligned>>s.supported>>s.ready>>s.age_ms) && !(in>>extra) &&
            proto=="LWARM1" && session==run && digest==arm_world_digest && seq==last+1 && seq<=100000 &&
            std::isfinite(sim_s) && sim_s>=0. && sim_s<=1000. && (last==0 || std::abs(sim_s-last_s-.01)<1e-7) &&
            (req=="IDLE" || req=="MOVE" || req=="OPEN") && ((from=="A" && to=="B") || (from=="B" && to=="A")) &&
            flag(s.bilateral) && flag(s.aligned) && flag(s.supported) && flag(s.ready) && std::isfinite(s.gap) &&
            std::abs(s.gap)<=2. && std::isfinite(s.age_ms) && s.age_ms>=0. && s.age_ms<=10000.;
        if (!valid) {
            std::cout<<"LWARM1 STOP "<<run<<" "<<seq<<" INVALID"<<std::endl;
            continue;
        }
        last=seq; last_s=sim_s;
        s.origin=from=="B";s.dest=to=="B";s.request=req=="MOVE" ? move : req=="OPEN" ? open : idle;
        Result d;
        if (!send(s,d)) {
            std::cout<<"LWARM1 STOP "<<run<<" "<<seq<<" IPC_TIMEOUT"<<std::endl;
            return 5;
        }
        std::cout<<"LWARM1 C "<<run<<" "<<seq<<" "<<(d.reason==travel)<<" "<<(d.reason==release)<<" "<<names[d.reason]<<std::endl;
    }
    State end; end.request=finish; Result ack;
    if (!send(end,ack)) return 5;
    std::cout<<"LWARM1 END "<<run<<" "<<last<<std::endl;
    return 0;
}
}

int main(int argc,char** argv) {
    if (argc!=3 || std::string(argv[2])!=arm_world_digest) return 6;
    std::string run=argv[1];
    if (run.empty() || run.size()>80 || run.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")!=std::string::npos) return 6;
    Interlock law;
#ifdef __QNXNTO__
    const auto chid=ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if (chid<0) return 4;
    const auto parent=getpid(), child=fork();
    if (child<0) return 4;
    if (!child) {
        const auto coid=ConnectAttach(0,parent,chid,_NTO_SIDE_CHANNEL,0);
        if (coid<0) _exit(4);
        auto send=[&](const State& s, Result& r) {
            std::uint64_t ns=100000000;
            if (TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&ns,nullptr)<0) return false;
            return MsgSend(coid,&s,sizeof(s),&r,sizeof(r))==0;
        };
        _exit(intake(run,getpid(),parent,send));
    }
    close(STDIN_FILENO);
    int status=0;
    for (;;) {
        State s; _msg_info info{};
        std::uint64_t timeout=1000000000;
        if (TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_RECEIVE,nullptr,&timeout,nullptr)<0) break;
        const int from=MsgReceive(chid,&s,sizeof(s),&info);
        if (from<0) {
            if (errno!=ETIMEDOUT && errno!=EINTR) break;
            if (waitpid(child,&status,WNOHANG)==child) return WIFEXITED(status)?WEXITSTATUS(status):4;
            continue;
        }
        if (!from) continue;
        if (info.pid!=child || info.msglen!=sizeof(s)) {MsgError(from,EINVAL);continue;}
        auto r=s.request==finish ? Result{} : law.decide(s);
        MsgReply(from,0,&r,sizeof(r));
        if (s.request==finish) {waitpid(child,&status,0);return WIFEXITED(status)?WEXITSTATUS(status):4;}
    }
    kill(child,SIGTERM);waitpid(child,&status,0);return 4;
#else
    return intake(run,0,0,[&](const State& s,Result& r){if(s.request!=finish) r=law.decide(s); return true;});
#endif
}
