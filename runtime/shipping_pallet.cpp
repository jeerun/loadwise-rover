// Intact Shipping F shelf. The carton, timber pallet, wheel-driven truck and shelf are separate bodies.
#include "shipping_pallet_registration.inc"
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
struct Observation {
    std::string slot;
    double t, channel, x, y, speed, yaw, mast, mast_rate, carton_x, carton_y, bottom;
    int left, right, donor, receiver, wheels, carton_on_pallet;
    double pallet_x,pallet_y,carton_bottom;

    bool valid() const {
        std::array<double,14> metrics{t,channel,x,y,speed,yaw,mast,mast_rate,carton_x,carton_y,bottom,
                                      pallet_x,pallet_y,carton_bottom};
        std::array<int,5> supports{left,right,donor,receiver,carton_on_pallet};
        return std::all_of(metrics.begin(),metrics.end(),[](double v){return std::isfinite(v);})
            && std::all_of(supports.begin(),supports.end(),[](int v){return v==0||v==1;})
            && channel>=0 && channel<=.60 && std::abs(speed)<2 && mast>=-.012 && mast<.55
            && std::abs(mast_rate)<1 && wheels>=0 && wheels<=15 && std::abs(x)<100 && std::abs(y)<100
            && std::abs(carton_x)<100 && std::abs(carton_y)<100 && bottom>=-.05 && bottom<5;
    }
};

enum class Phase { Check, Prelift, Approach, Lift, Carry, Lower, Withdraw, Stow, Parked, Hold };
constexpr std::array<const char*,9> phases{
    "CHECK","PRELIFT","APPROACH","LIFT","CARRY","LOWER","WITHDRAW","STOW","PARKED"};

// The solver can stop publishing a stationary contact pair. Remember its
// measured seat only while the free pallet still occupies that same position.
struct SeatedSupport {
    bool observed=false;
    double x=0.,y=0.,z=0.;
    bool update(const Observation& o,bool contact,double station_y,double station_x) {
        const bool aligned=std::abs(o.pallet_y-station_y)<.055 && std::abs(o.pallet_x-station_x)<.04
            && std::abs(o.bottom-shelf_top)<.003 && o.carton_on_pallet;
        if(!aligned || o.left || o.right) {observed=false;return false;}
        if(contact){x=o.pallet_x;y=o.pallet_y;z=o.bottom;observed=true;}
        if(std::hypot(o.pallet_x-x,o.pallet_y-y)>.003 || std::abs(o.bottom-z)>.003)observed=false;
        return observed;
    }
};

struct Forklift {
    const Registration& model;
    Phase state=Phase::Check;
    std::string refusal;
    double entered=0., last_floor=0., mast_reference=0., stop_y=0., stop_q=0.;
    bool loaded=false;
    bool refused_before_motion=false;
    SeatedSupport donor_seat{},receiver_seat{};

    explicit Forklift(const Registration& registered):model(registered){}

    void next(Phase value,double t){state=value;entered=t;}
    void hold(const char* reason,const Observation& o){
        stop_y=o.y;stop_q=o.mast;refusal=reason;next(Phase::Hold,o.t);
    }
    void update(const Observation& o){
        if(state==Phase::Hold)return;
        refused_before_motion=state==Phase::Check;
        if(o.slot!=model.slot)return hold("SLOT_HOLD",o);
        if(model.pocket_top+.035>model.max_fork_top)return hold("HEIGHT_HOLD",o);
        if(model.corridor_gap<.05)return hold("AISLE_HOLD",o);
        if(model.channel<min_channel || o.channel<min_channel)return hold("CLEARANCE_HOLD",o);
        if(!model.pallet)return hold("PALLET_REQUIRED_HOLD",o);
        if((fork_mass+carton_mass+pallet_mass)*gravity>=mast_cap)return hold("CAPACITY_HOLD",o);
        if(std::abs(o.x-model.source_x)>.045 || std::abs(std::remainder(o.yaw-start_yaw,6.283185307179586))>.08
           || std::abs(o.carton_x-model.source_x)>.05)return hold("ALIGNMENT_HOLD",o);
        // Require support under both axles. A contact can flicker between sensor messages.
        const bool grounded=(o.wheels&3) && (o.wheels&12);
        if(grounded)last_floor=o.t;
        if(o.t-last_floor>.35)return hold("WHEEL_SUPPORT_HOLD",o);
        const bool both=o.left && o.right;
        const bool seated=o.carton_on_pallet && std::abs(o.carton_x-o.pallet_x)<.055
            && std::abs(o.carton_y-o.pallet_y)<.055
            && std::abs((o.carton_bottom-o.bottom)-model.carton_above_pallet)<.015;
        if(!seated && (state!=Phase::Check || o.t>.3))return hold("CARTON_SUPPORT_HOLD",o);
        const bool source=std::abs(o.pallet_y-model.source_y)<.045;
        const bool receiver=std::abs(o.pallet_y-receiver_y)<.055;
        const bool on_surface=std::abs(o.bottom-shelf_top)<.012;
        const bool stopped=std::abs(o.speed)<.022;
        const bool mast_steady=std::abs(o.mast_rate)<.035;
        const double age=o.t-entered;
        const bool donor_stage=state==Phase::Check||state==Phase::Prelift||state==Phase::Approach;
        const bool receiver_stage=state==Phase::Lower||state==Phase::Withdraw||state==Phase::Stow||state==Phase::Parked;
        const bool stable_donor=donor_stage && donor_seat.update(o,o.donor,model.source_y,model.source_x);
        const bool stable_receiver=receiver_stage && receiver_seat.update(o,o.receiver,receiver_y,model.source_x);
        switch(state){
        case Phase::Check:
            if(!source || !on_surface)return hold("STOCK_HOLD",o);
            if(o.t>=.3 && grounded && o.donor && seated)next(Phase::Prelift,o.t);
            else if(o.t>1.)hold("DONOR_HOLD",o);
            break;
        case Phase::Prelift:
            if(!source || !(o.donor || stable_donor))return hold("DONOR_HOLD",o);
            if(std::abs(o.mast-entry_q)<.006 && mast_steady && stopped)next(Phase::Approach,o.t);
            else if(age>5.)hold("PRELIFT_TIMEOUT",o);
            break;
        case Phase::Approach:
            if(!source || !(o.donor || stable_donor) || !on_surface)return hold("DONOR_HOLD",o);
            if(std::abs(o.y-pick_y)<.010 && stopped)next(Phase::Lift,o.t);
            else if(age>16.)hold("APPROACH_TIMEOUT",o);
            break;
        case Phase::Lift:
            loaded=both;
            if(!source || std::abs(o.y-pick_y)>.04)return hold("ALIGNMENT_HOLD",o);
            if(both && !o.donor && o.bottom>shelf_top+.035 && std::abs(o.mast-carry_q)<.009 && mast_steady)
                next(Phase::Carry,o.t);
            else if(age>4.)hold("FORK_SUPPORT_HOLD",o);
            break;
        case Phase::Carry:
            if(!both || o.bottom<shelf_top+.018 || std::abs(o.pallet_y-o.y-(model.source_y-pick_y))>.085)
                return hold("CARGO_SUPPORT_HOLD",o);
            if(std::abs(o.y-drop_y)<.010 && stopped && receiver)next(Phase::Lower,o.t);
            else if(age>14.)hold("CARRY_TIMEOUT",o);
            break;
        case Phase::Lower:
            if(!receiver || (!both && !o.receiver && !stable_receiver))return hold("RECEIVER_HOLD",o);
            if(o.receiver)loaded=false;
            if((o.receiver || stable_receiver) && !o.left && !o.right && on_surface
                && std::abs(o.mast-release_q)<.008 && mast_steady)
                next(Phase::Withdraw,o.t);
            else if(age>4.)hold("SETDOWN_TIMEOUT",o);
            break;
        case Phase::Withdraw:
            if(!receiver || !(o.receiver || stable_receiver) || !on_surface)return hold("RECEIVER_HOLD",o);
            if(std::abs(o.y-park_y)<.010 && stopped)next(Phase::Stow,o.t);
            else if(age>7.)hold("WITHDRAW_TIMEOUT",o);
            break;
        case Phase::Stow:
            if(!receiver || !(o.receiver || stable_receiver))return hold("RECEIVER_HOLD",o);
            if(std::abs(o.mast-stow_q)<.007 && mast_steady && stopped)next(Phase::Parked,o.t);
            else if(age>5.)hold("STOW_TIMEOUT",o);
            break;
        case Phase::Parked:
            if(!receiver || !(o.receiver || stable_receiver) || !on_surface || !stopped)return hold("PARK_HOLD",o);
            break;
        default:break;
        }
    }
    void emit(const Observation& o) {
        double y=model.start_y,q=0;
        switch(state){
        case Phase::Prelift:q=entry_q;break;
        case Phase::Approach:y=pick_y;q=entry_q;break;
        case Phase::Lift:y=pick_y;q=carry_q;break;
        case Phase::Carry:y=drop_y;q=carry_q;break;
        case Phase::Lower:y=drop_y;q=release_q;break;
        case Phase::Withdraw:y=park_y;q=release_q;break;
        case Phase::Stow:case Phase::Parked:y=park_y;q=stow_q;break;
        case Phase::Hold:y=stop_y;q=stop_q;break;
        default:break;
        }
        const double v=std::clamp(1.65*(y-o.y),-speed_cap,speed_cap);
        const double mass=truck_mass+(loaded?carton_mass+pallet_mass:0.);
        const double raw=(v-o.speed)*mass/.15;
        const double cap=(raw*o.speed<0.)?brake_cap:drive_cap;
        const double force=state==Phase::Hold && refused_before_motion ? 0. : std::clamp(raw,-cap,cap);
        const double dq=std::clamp((q-mast_reference)/period,-mast_slew,mast_slew);
        mast_reference+=dq*period;
        const double weight=(fork_mass+(loaded?carton_mass+pallet_mass:0.))*gravity;
        // Bound sampled velocity feedback on the 6 kg empty fork as well as
        // on the 22 kg loaded assembly. One command is held for a full period.
        const double moving_mass=weight/gravity;
        const double damping=std::min(570.,.90*moving_mass/period);
        const double mast_force=std::clamp(weight+10500.*(mast_reference-o.mast)+damping*(dq-o.mast_rate),-mast_cap,mast_cap);
        std::cout<<(state==Phase::Hold?refusal.c_str():phases[static_cast<unsigned>(state)])
                 <<' '<<y<<' '<<mast_reference<<' '<<force<<' '<<mast_force;
    }
};
}

int main(int argc,char** argv){
    if(argc!=3)return 6;
    const std::string run=argv[1],world=argv[2];
    if(run.empty() || run.size()>80 || run.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyz-")!=std::string::npos)return 6;
    auto model=std::find_if(models.begin(),models.end(),[&](const Registration& row){return world==row.digest;});
    if(model==models.end())return 6;
#ifdef __QNXNTO__
    const int pid=getpid();
#else
    const int pid=0;
#endif
    std::cout<<std::setprecision(17)<<"LWPP1 READY "<<run<<' '<<world<<' '<<pid<<std::endl;
    Forklift lift(*model);
    int previous=0;
    for(std::string line;std::getline(std::cin,line);){
        Observation o{};std::string prefix,id,digest,trailing;int seq;
        std::istringstream in(line);
        if(line.size()>650 || !(in>>prefix>>id>>digest>>seq>>o.t>>o.slot>>o.channel>>o.x>>o.y>>o.speed>>o.yaw
            >>o.mast>>o.mast_rate>>o.carton_x>>o.carton_y>>o.bottom>>o.left>>o.right>>o.donor>>o.receiver>>o.wheels
            >>o.carton_on_pallet>>o.pallet_x>>o.pallet_y>>o.carton_bottom)
            || in>>trailing || prefix!="LWPP1" || id!=run || digest!=world || seq!=previous+1 || seq>samples
            || !o.valid() || std::abs(o.t-seq*period)>1e-8)return 3;
        lift.update(o);
        std::cout<<"LWPP1 C "<<run<<' '<<seq<<' ';lift.emit(o);std::cout<<std::endl;
        previous=seq;
    }
    std::cout<<"LWPP1 END "<<run<<' '<<previous<<std::endl;
}
