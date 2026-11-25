// Receiving-station interlock. Positive target drives cargo toward the left-hand shelf.
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include "endurance_config.inc"

namespace {
constexpr double position_band_m=.12, speed_band_mps=.04, height_band_m=.012;
constexpr double command_speed_mps=.13, stop_progress_m=.693;
struct Observation {
    double position_error{}, speed{}, height_error{}, progress{}, age{};
    int clear{}, contact{}, retained{}, pusher_clear{}, downstream_clear{1}, downstream_received{};
};
struct Decision {
    const char *phase, *reason;
    double speed{}, belt_speed{};
};
bool flag(int n) { return n==0 || n==1; }
bool valid(const Observation& o) {
    return std::isfinite(o.position_error) && o.position_error>=0 && o.position_error<=10 &&
           std::isfinite(o.speed) && std::abs(o.speed)<=8 && std::isfinite(o.height_error) &&
           std::abs(o.height_error)<=3 && std::isfinite(o.progress) && o.progress>=-.2 &&
           o.progress<=2 && std::isfinite(o.age) && o.age>=0 && o.age<=10000 &&
           flag(o.clear) && flag(o.contact) && flag(o.retained) && flag(o.pusher_clear) &&
           flag(o.downstream_clear) && flag(o.downstream_received);
}
class Interlock {
    enum Stage { waiting, transferring, settling, withdrawing, conveying, complete, fault } stage=waiting;
    bool conveyor;
    int docked_samples=0, retained_samples=0;
    Decision inhibit(const char* reason) {
        docked_samples=retained_samples=0;
        if (stage!=waiting) stage=fault;
        return {stage==fault ? "FAULT" : "WAIT",reason};
    }
public:
    explicit Interlock(bool powered=false):conveyor(powered) {}
    Decision invalid() { return inhibit("INVALID"); }
    Decision decide(const Observation& o) {
        if (stage==fault) return {"FAULT","RESET_REQUIRED"};
        if (o.age>100.) return inhibit("STALE");
        // A completed deposit is latched when the workcell releases the empty rover.
        if (stage==complete) return {"COMPLETE",conveyor ? "OUTBOUND_RECEIVED" : "SHELF_RETAINED"};
        if (stage==conveying) {
            if (o.downstream_received) {
                stage=complete;
                return {"COMPLETE","OUTBOUND_RECEIVED"};
            }
            if (!o.pusher_clear || !o.downstream_clear || !o.contact) return inhibit("OUTFEED_INTERLOCK");
            return {"CONVEY","OUTFEED_DRIVE",0.,.11};
        }
        if (o.position_error>position_band_m) return inhibit("DOCK_POSITION");
        if (std::abs(o.speed)>speed_band_mps) return inhibit("VEHICLE_MOVING");
        if (std::abs(o.height_error)>height_band_m) return inhibit("DECK_HEIGHT");
        if (stage==waiting) {
            if (!o.clear) return inhibit("SHELF_OCCUPIED");
            if (conveyor && !o.downstream_clear) return inhibit("OUTFEED_OCCUPIED");
            if (++docked_samples<6) return {"WAIT","DOCK_SETTLING"};
            stage=transferring;
        }
        if (stage==transferring) {
            if (!o.clear && !o.contact) return inhibit("SHELF_OBSTRUCTED");
            if (o.progress>=stop_progress_m) {
                if (!o.contact) return inhibit("NO_SHELF_CONTACT");
                stage=settling;
            } else return {"TRANSFER","DRIVE_RECEIVER",command_speed_mps};
        }
        if (!o.contact) return inhibit("SUPPORT_LOST");
        if (stage==withdrawing) {
            if (!o.retained) return inhibit("LOAD_LOST");
            if (!o.pusher_clear) return {"SETTLE","WITHDRAW_PUSHER"};
            if (!o.downstream_clear) return inhibit("OUTFEED_OCCUPIED");
            stage=conveying;
            return {"CONVEY","OUTFEED_DRIVE",0.,.11};
        }
        retained_samples=o.retained ? retained_samples+1 : 0;
        if (retained_samples>=11) {
            if (conveyor) {
                stage=withdrawing;
                return {"SETTLE","WITHDRAW_PUSHER"};
            }
            stage=complete;
            return {"COMPLETE","SHELF_RETAINED"};
        }
        return {"SETTLE","VERIFY_RETENTION"};
    }
};
void test(bool ok) { if (!ok) throw std::runtime_error("handoff fixture failed"); }
void fixtures() {
    Observation o{0.,0.,0.,0.,0.,1,0,0};
    Interlock r;
    o.clear=0; test(std::string(r.decide(o).reason)=="SHELF_OCCUPIED");
    o.clear=1; o.height_error=.09; test(std::string(r.decide(o).reason)=="DECK_HEIGHT");
    o.height_error=0.; o.position_error=.2; test(std::string(r.decide(o).reason)=="DOCK_POSITION");
    o.position_error=0.; o.speed=.08; test(std::string(r.decide(o).reason)=="VEHICLE_MOVING");
    o.speed=0.; o.age=101; test(std::string(r.decide(o).reason)=="STALE");
    o.age=0.; for (int i=0;i<5;++i) test(r.decide(o).speed==0.);
    test(r.decide(o).speed==command_speed_mps);
    Interlock stale=r, unsupported=r;
    o.age=101; test(std::string(stale.decide(o).phase)=="FAULT");
    o.age=0.; test(std::string(stale.decide(o).reason)=="RESET_REQUIRED");
    o.progress=.70; test(std::string(unsupported.decide(o).reason)=="NO_SHELF_CONTACT");
    o.contact=1; test(std::string(r.decide(o).phase)=="SETTLE");
    o.retained=1;
    for (int i=0;i<10;++i) test(std::string(r.decide(o).phase)=="SETTLE");
    test(std::string(r.decide(o).phase)=="COMPLETE");
    o.position_error=.8; test(std::string(r.decide(o).reason)=="SHELF_RETAINED");
    Interlock belt(true);
    o=Observation{}; o.clear=1; o.downstream_clear=0;
    test(std::string(belt.decide(o).reason)=="OUTFEED_OCCUPIED");
    o.downstream_clear=1;
    for (int i=0;i<6;++i) belt.decide(o);
    o.contact=1; o.progress=.71; o.retained=1;
    for (int i=0;i<11;++i) test(belt.decide(o).belt_speed==0.);
    test(std::string(belt.decide(o).reason)=="WITHDRAW_PUSHER");
    o.pusher_clear=1; test(belt.decide(o).belt_speed==.11);
    Interlock obstructed=belt;
    o.downstream_clear=0; test(std::string(obstructed.decide(o).phase)=="FAULT");
    o.downstream_clear=1; o.downstream_received=1;
    test(std::string(belt.decide(o).reason)=="OUTBOUND_RECEIVED");
    std::cout<<"PASS dock pose, speed, height, occupation, age, transfer, support, retention, fault latch, outfeed lock and receive\n";
}
}

int main(int argc,char** argv) try {
    if (argc==2 && std::string(argv[1])=="--self-test") { fixtures(); return 0; }
    if (argc!=4) return 2;
    const std::string run=argv[1],source=argv[2],kind=argv[3];
    if (kind!="shelf" && kind!="conveyor") return 2;
    std::cout<<std::setprecision(17)<<"LWHANDOFF1 READY "<<run<<" "<<source<<" "<<kind<<" "<<model_id<<" "<<model_digest<<std::endl;
    int last_seq=0, last_tick=-1;
    Interlock interlock(kind=="conveyor");
    for (std::string line;std::getline(std::cin,line);) {
        std::istringstream in(line);
        std::string protocol,type,session,digest,origin,extra;
        int seq=0,tick=-1;
        Observation o;
        const bool ok=line.size()<=512 &&
            (in>>protocol>>type>>session>>seq>>tick>>digest>>origin>>o.position_error>>o.speed>>
             o.height_error>>o.clear>>o.contact>>o.retained>>o.progress>>o.age>>
             o.pusher_clear>>o.downstream_clear>>o.downstream_received) && !(in>>extra) &&
             protocol=="LWHANDOFF1" && type=="S" && session==run && origin==source && digest==model_digest &&
             seq==last_seq+1 && seq<1000000 && tick>last_tick && tick<=100000000 && valid(o);
        if (!ok) {
            interlock.invalid();
            std::cout<<"LWHANDOFF1 STOP "<<run<<' '<<seq<<" INVALID 0"<<std::endl;
            continue;
        }
        last_seq=seq; last_tick=tick;
        const auto d=interlock.decide(o);
        std::cout<<"LWHANDOFF1 C "<<run<<' '<<seq<<' '<<tick<<' '<<source<<' '
                 <<d.phase<<' '<<(d.speed>0)<<' '<<d.speed<<' '<<d.reason<<' '
                 <<(d.belt_speed>0)<<' '<<d.belt_speed<<' '<<model_digest<<std::endl;
    }
    return 0;
} catch (const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
