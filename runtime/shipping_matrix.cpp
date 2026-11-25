// Straight, counterbalanced reach truck. Local +X follows world +Y.
#include "matrix_registration.inc"
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#ifdef __QNXNTO__
#include <unistd.h>
#endif

namespace {
struct Sample {
    std::string slot;
    double time,gap,x,y,speed,yaw,q,dq,box_x,box_y,pallet_z;
    int left,right,donor,receiver,wheels,box_contact;
    double pallet_x,pallet_y,box_z;
    bool valid() const {
        const std::array<double,14> values{time,gap,x,y,speed,yaw,q,dq,box_x,box_y,pallet_z,pallet_x,pallet_y,box_z};
        const std::array<int,5> flags{left,right,donor,receiver,box_contact};
        return std::all_of(values.begin(),values.end(),[](double v){return std::isfinite(v);})
            && std::all_of(flags.begin(),flags.end(),[](int v){return v==0||v==1;})
            && wheels>=0 && wheels<=15 && std::abs(speed)<2 && std::abs(dq)<1.2 && q>-.015 && q<max_q+.015;
    }
};
enum class Phase{Check,Prelift,Approach,Lift,Retract,TravelHeight,Carry,Lower,Withdraw,Stow,Parked,Hold};
constexpr const char* names[]={"CHECK","PRELIFT","APPROACH","LIFT","RETRACT","TRAVEL_HEIGHT",
                               "CARRY","LOWER","WITHDRAW","STOW","PARKED"};

struct Governor {
    const Registration& station;
    Phase phase=Phase::Check;
    const char* reason=nullptr;
    double entered=0.,last_ground=0.,q_reference=0.,stop_y=0.,stop_q=0.;
    bool loaded=false,refused_at_start=false;
    explicit Governor(const Registration& bay):station(bay){}
    void enter(Phase next,double t){phase=next;entered=t;}
    void hold(const char* why,const Sample& s){
        reason=why;refused_at_start=phase==Phase::Check;
        stop_y=s.y;stop_q=s.q;enter(Phase::Hold,s.time);
    }
    bool clear_of_rack(const Sample& s) const {
        return s.pallet_y+station.half_length <= rack_front_y-.060;
    }
    void update(const Sample& s){
        if(phase==Phase::Hold)return;
        if(s.slot!=station.slot)return hold("SLOT_HOLD",s);
        if(s.gap<min_gap || std::abs(s.gap-station.gap)>1e-6)return hold("CLEARANCE_HOLD",s);
        if(station.q_lift>max_q-.01 || station.q_entry<0.)return hold("HEIGHT_HOLD",s);
        if(station.aisle_gap<min_aisle)return hold("AISLE_HOLD",s);
        if(loaded_mass*gravity>=mast_limit || station.tip_accel<=0.)return hold("CAPACITY_HOLD",s);
        if(std::abs(s.x-station.x)>.045 || std::abs(std::remainder(s.yaw-1.5707963267948966,6.283185307179586))>.08
           || std::abs(s.box_x-station.x)>.05)return hold("ALIGNMENT_HOLD",s);
        if((s.wheels&3)&&(s.wheels&12))last_ground=s.time;
        if(s.time-last_ground>.35)return hold("WHEEL_SUPPORT_HOLD",s);
        const bool seated=s.box_contact && std::hypot(s.box_x-s.pallet_x,s.box_y-s.pallet_y)<.055
            && std::abs(s.box_z-s.pallet_z-station.box_above_pallet)<.015;
        if(!seated && (phase!=Phase::Check || s.time>.30))return hold("CARTON_SUPPORT_HOLD",s);
        const bool both=s.left&&s.right,stopped=std::abs(s.speed)<.022,steady=std::abs(s.dq)<.035;
        const bool donor_aligned=std::abs(s.pallet_y-station.source_y)<.045;
        const bool on_board=std::abs(s.pallet_z-station.board)<.010;
        const bool receiver_aligned=std::abs(s.pallet_y-receiver_y)<.055;
        const bool on_stand=receiver_aligned && std::abs(s.pallet_z-stand_top)<.010 && s.receiver;
        const bool truck_load=both && std::abs(s.pallet_y-s.y-(station.source_y-pick_y))<.085;
        const double age=s.time-entered;
        switch(phase){
        case Phase::Check:
            if(!donor_aligned || !on_board)return hold("STOCK_HOLD",s);
            if(s.time>=.30 && s.donor && seated && last_ground>=s.time-.07)enter(Phase::Prelift,s.time);
            else if(s.time>1.)hold("DONOR_HOLD",s);
            break;
        case Phase::Prelift:
        case Phase::Approach:
            if(!donor_aligned||!on_board||!s.donor)return hold("DONOR_HOLD",s);
            if(phase==Phase::Prelift){
                if(std::abs(s.q-station.q_entry)<.006&&steady&&stopped)enter(Phase::Approach,s.time);
                else if(age>station.q_entry/mast_slew+3.)hold("PRELIFT_TIMEOUT",s);
            }else if(std::abs(s.y-pick_y)<.010&&stopped)enter(Phase::Lift,s.time);
            else if(age>24.)hold("APPROACH_TIMEOUT",s);
            break;
        case Phase::Lift:
            loaded=both;
            if(!donor_aligned||std::abs(s.y-pick_y)>.04)return hold("PICK_POSITION_HOLD",s);
            if(both&&!s.donor&&s.pallet_z>station.board+.035&&std::abs(s.q-station.q_lift)<.009&&steady)
                enter(Phase::Retract,s.time);
            else if(age>4.)hold("FORK_SUPPORT_HOLD",s);
            break;
        case Phase::Retract:
            if(!truck_load||s.pallet_z<station.board+.018)return hold("RETRACT_SUPPORT_HOLD",s);
            if(std::abs(s.y-clear_y)<.010&&stopped&&clear_of_rack(s))enter(Phase::TravelHeight,s.time);
            else if(age>16.)hold("RETRACT_TIMEOUT",s);
            break;
        case Phase::TravelHeight:
            if(!truck_load||!clear_of_rack(s)||std::abs(s.y-clear_y)>.025)return hold("DESCENT_HOLD",s);
            if(std::abs(s.q-travel_q)<.008&&steady&&stopped)enter(Phase::Carry,s.time);
            else if(age>std::abs(station.q_lift-travel_q)/mast_slew+4.)hold("TRAVEL_HEIGHT_TIMEOUT",s);
            break;
        case Phase::Carry:
            if(!truck_load||!clear_of_rack(s)||s.pallet_z<stand_top+.018)return hold("CARRY_SUPPORT_HOLD",s);
            if(std::abs(s.y-drop_y)<.010&&stopped&&receiver_aligned)enter(Phase::Lower,s.time);
            else if(age>15.)hold("CARRY_TIMEOUT",s);
            break;
        case Phase::Lower:
            if(!receiver_aligned||(!both&&!s.receiver))return hold("RECEIVER_HOLD",s);
            if(s.receiver)loaded=false;
            if(on_stand&&!s.left&&!s.right&&std::abs(s.q-release_q)<.008&&steady)enter(Phase::Withdraw,s.time);
            else if(age>4.)hold("SETDOWN_TIMEOUT",s);
            break;
        case Phase::Withdraw:
        case Phase::Stow:
        case Phase::Parked:
            if(!on_stand||s.left||s.right)return hold("RECEIVER_HOLD",s);
            if(phase==Phase::Withdraw){
                if(std::abs(s.y-park_y)<.010&&stopped)enter(Phase::Stow,s.time);
                else if(age>9.)hold("WITHDRAW_TIMEOUT",s);
            }else if(phase==Phase::Stow){
                if(std::abs(s.q-.020)<.007&&steady&&stopped)enter(Phase::Parked,s.time);
                else if(age>5.)hold("STOW_TIMEOUT",s);
            }else if(!stopped)hold("PARK_HOLD",s);
            break;
        default:break;
        }
    }
    void reply(const Sample& s){
        double y=station.start_y,q=0.;
        switch(phase){
        case Phase::Prelift:q=station.q_entry;break;
        case Phase::Approach:y=pick_y;q=station.q_entry;break;
        case Phase::Lift:y=pick_y;q=station.q_lift;break;
        case Phase::Retract:y=clear_y;q=station.q_lift;break;
        case Phase::TravelHeight:y=clear_y;q=travel_q;break;
        case Phase::Carry:y=drop_y;q=travel_q;break;
        case Phase::Lower:y=drop_y;q=release_q;break;
        case Phase::Withdraw:y=park_y;q=release_q;break;
        case Phase::Stow:case Phase::Parked:y=park_y;q=.020;break;
        case Phase::Hold:y=stop_y;q=stop_q;break;
        default:break;
        }
        const double limit=s.q>travel_q+.020||phase==Phase::Retract?high_speed:speed_limit;
        const double target=std::clamp(1.65*(y-s.y),-limit,limit);
        const double mass=truck_mass+(loaded?payload_mass:0.);
        const double request=(target-s.speed)*mass/.15;
        const double cap=std::min(request*s.speed<0?brake_limit:drive_limit,station.tip_accel*mass);
        const double force=refused_at_start?0.:std::clamp(request,-cap,cap);
        const double rate=std::clamp((q-q_reference)/period,-mast_slew,mast_slew);
        q_reference+=rate*period;
        const double moving=loaded?loaded_mass:fork_mass;
        const double damping=std::min(570.,.90*moving/period);
        const double lift=std::clamp(moving*gravity+10500.*(q_reference-s.q)+damping*(rate-s.dq),-mast_limit,mast_limit);
        std::cout<<(reason?reason:names[static_cast<unsigned>(phase)])<<' '<<y<<' '<<q_reference<<' '<<force<<' '<<lift;
    }
};
}

int main(int argc,char** argv){
    if(argc!=3)return 6;
    const std::string run=argv[1],world=argv[2];
    if(run.empty()||run.size()>80||run.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-")!=std::string::npos)return 6;
    auto found=std::find_if(models.begin(),models.end(),[&](auto& v){return world==v.digest;});
    if(found==models.end())return 6;
#ifdef __QNXNTO__
    const int pid=getpid();
#else
    const int pid=0;
#endif
    std::cout<<std::setprecision(17)<<"LWPM1 READY "<<run<<' '<<world<<' '<<pid<<std::endl;
    Governor g(*found);
    int previous=0;
    for(std::string line;std::getline(std::cin,line);){
        Sample s{};
        std::string prefix,id,sha,trailing;
        std::istringstream input(line);
        int seq;
        if(line.size()>650 || !(input>>prefix>>id>>sha>>seq>>s.time>>s.slot>>s.gap>>s.x>>s.y>>s.speed>>s.yaw
            >>s.q>>s.dq>>s.box_x>>s.box_y>>s.pallet_z>>s.left>>s.right>>s.donor>>s.receiver>>s.wheels
            >>s.box_contact>>s.pallet_x>>s.pallet_y>>s.box_z) || input>>trailing ||
            prefix!="LWPM1"||id!=run||sha!=world||seq!=previous+1||seq>samples||!s.valid()
            ||std::abs(s.time-seq*period)>1e-8)return 3;
        g.update(s);
        std::cout<<"LWPM1 C "<<run<<' '<<seq<<' ';g.reply(s);std::cout<<std::endl;
        previous=seq;
    }
    std::cout<<"LWPM1 END "<<run<<' '<<previous<<std::endl;
}
