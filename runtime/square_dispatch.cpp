// On-target admission of a named job through the registered factory aisle graph.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>
#include <string>
#include <vector>
#include <ctime>
#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <unistd.h>
#include <thread>
#endif

struct Node {const char* key; double x,y;};
struct Edge {const char* key; int a,b; double length,clear[3]; bool gate;};
struct Destination {const char* key; int node, mask;};
#include "square_dispatch_model.inc"
constexpr int N=sizeof(nodes)/sizeof(Node), E=sizeof(edges)/sizeof(Edge);
const std::array<std::string,3> vehicles={"carrier","forklift","scout"};
struct Request {int vehicle,source,target,door,age; std::array<bool,E> closed;};
struct Answer {int reason,n; double distance,clearance; std::array<int,N> path; std::uint64_t ns;};
const char* const reasons[]={"ADMITTED","INCOMPATIBLE","STALE_INPUT","DOOR_CLOSED","AISLE_CLOSED","NO_CLEAR_ROUTE","INSUFFICIENT_WIDTH"};

bool route(const Request& r,bool ignore_door,bool ignore_closed,Answer& answer,bool ignore_width=false){
    std::array<double,N> d;d.fill(std::numeric_limits<double>::infinity());
    std::array<int,N> previous,via;previous.fill(-1);via.fill(-1);
    std::array<bool,N> done{};d[r.source]=0;
    int target=destinations[r.target].node;
    for(int iter=0;iter<N;iter++){
        int u=-1;
        for(int k=0;k<N;k++)if(!done[k]&&(u<0||d[k]+1e-10<d[u]))u=k;
        if(u<0||!std::isfinite(d[u]))return false;
        if(u==target)break;
        done[u]=true;
        for(int i=0;i<E;i++){
            const Edge& e=edges[i];int v=e.a==u?e.b:e.b==u?e.a:-1;
            if(v<0||done[v]||(!ignore_closed&&r.closed[i])||(!ignore_door&&e.gate&&!r.door)||
               (!ignore_width&&e.clear[r.vehicle]+1e-10<min_margin[r.vehicle]))continue;
            double candidate=d[u]+e.length;
            if(candidate+1e-10<d[v]){d[v]=candidate;previous[v]=u;via[v]=i;}
        }
    }
    if(!std::isfinite(d[target]))return false;
    int at=target;answer.n=0;answer.distance=d[target];answer.clearance=std::numeric_limits<double>::infinity();
    while(at!=r.source){
        if(at<0||via[at]<0||answer.n>=N-1)return false;
        answer.path[answer.n++]=at;answer.clearance=std::min(answer.clearance,edges[via[at]].clear[r.vehicle]);at=previous[at];
    }
    answer.path[answer.n++]=r.source;std::reverse(answer.path.begin(),answer.path.begin()+answer.n);
    return answer.n>1;
}
Answer judge(const Request& r){
    Answer a{},probe{};
    if(!(destinations[r.target].mask&(1<<r.vehicle)))a.reason=1;
    else if(r.age>max_age_ms)a.reason=2;
    else if(route(r,false,false,a))a.reason=0;
    else if(route(r,false,false,probe,true))a.reason=6;
    else if(!r.door&&route(r,true,false,probe))a.reason=3;
    else if(route(r,false,true,probe))a.reason=4;
    else a.reason=5;
    if(a.reason){a.n=0;a.distance=a.clearance=0.;}
    return a;
}
int main(int argc,char** argv){
    if(argc!=3||std::string(argv[2])!=site_digest)return 6;
    const std::string id=argv[1];if(id.empty()||id.size()>64||id.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_-")!=std::string::npos)return 6;
#ifdef __QNXNTO__
    int ch=ChannelCreate(_NTO_CHF_FIXED_PRIORITY);if(ch<0)return 5;
    int co=ConnectAttach(0,getpid(),ch,_NTO_SIDE_CHANNEL,0);if(co<0)return 5;
    struct CleanChannel {int co,ch;~CleanChannel(){ConnectDetach(co);ChannelDestroy(ch);}} clean{co,ch};
    std::thread worker([&]{
        for(;;){Request r{};int rc=MsgReceive(ch,&r,sizeof(r),nullptr);if(rc<1)return;
            if(r.vehicle<0){MsgReply(rc,0,nullptr,0);return;}
            timespec a{},b{};clock_gettime(CLOCK_MONOTONIC,&a);Answer result=judge(r);clock_gettime(CLOCK_MONOTONIC,&b);
            result.ns=std::uint64_t((b.tv_sec-a.tv_sec)*1000000000LL+b.tv_nsec-a.tv_nsec);MsgReply(rc,0,&result,sizeof(result));}
    });
    struct StopWorker {int co;std::thread& t;~StopWorker(){Request r{};r.vehicle=-1;MsgSend(co,&r,sizeof(r),nullptr,0);if(t.joinable())t.join();}} stop{co,worker};
    std::cout<<"LWSQ1 READY "<<id<<" "<<site_digest<<" "<<getpid()<<" "<<ch<<std::endl;
#else
    std::cout<<"LWSQ1 READY "<<id<<" "<<site_digest<<" 0 0"<<std::endl;
#endif
    int last=0;std::string line;
    while(std::getline(std::cin,line)){
        std::istringstream in(line);std::string protocol,run,hash,machine,origin,dest,mask,extra;Request r{};int seq;
        if(line.size()>1024||!(in>>protocol>>run>>hash>>seq>>machine>>origin>>dest>>r.door>>r.age>>mask)||
           in>>extra||protocol!="LWSQ1"||run!=id||hash!=site_digest||seq!=last+1||seq>1000||
           r.age<0||r.age>60000||(r.door!=0&&r.door!=1)||mask.size()!=E||mask.find_first_not_of("01")!=std::string::npos)return 3;
        r.source=r.target=r.vehicle=-1;
        for(int i=0;i<3;i++)if(vehicles[i]==machine)r.vehicle=i;
        for(int i=0;i<N;i++)if(nodes[i].key==origin)r.source=i;
        for(int i=0;i<int(sizeof(destinations)/sizeof(Destination));i++)if(destinations[i].key==dest)r.target=i;
        if(r.source<0||r.target<0||r.vehicle<0||r.source==destinations[r.target].node)return 3;
        for(int i=0;i<E;i++)r.closed[i]=mask[i]=='1';
        ++last;Answer result{};
#ifdef __QNXNTO__
        std::uint64_t timeout=100000000;
        if(TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,nullptr,&timeout,nullptr)<0||
           MsgSend(co,&r,sizeof(r),&result,sizeof(result))!=0)return 5;
#else
        result=judge(r);
#endif
        std::cout<<"LWSQ1 C "<<id<<" "<<seq<<" "<<(result.reason?"HOLD":"ADMIT")<<" "<<reasons[result.reason]<<" "
                 <<std::setprecision(17)<<result.distance<<" "<<result.clearance<<" "<<result.n;
        for(int i=0;i<result.n;i++)std::cout<<" "<<nodes[result.path[i]].key;
        std::cout<<" "<<result.ns<<std::endl;
    }
    std::cout<<"LWSQ1 END "<<id<<" "<<last<<std::endl;
}
