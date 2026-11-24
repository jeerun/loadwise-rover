#include "endurance_law.hpp"
#include <iostream>

int main() try {
    using namespace loadwise;
    EnduranceGovernor gov("fixture", "adaptive");
    const auto identity = EnduranceLaw::identity();
    const auto wrong = std::string(" endurance-v2 ") + std::string(64, '0');
    auto expect = [](bool ok, const char* label) {
        if (!ok) throw std::runtime_error(label);
        std::cout << "PASS " << label << '\n';
    };
    expect(gov.hello("LW3 H fixture adaptive" + identity), "exact model handshake");
    expect(!gov.hello("LW3 H fixture adaptive" + wrong) && !gov.hello("LW2 H fixture adaptive")
           && !gov.hello("LW3 H fixture adaptive"), "old, wrong and missing model handshakes rejected");
    gov.probe(1);
    int seq = 0;
    auto sample = [&](int generation, const std::string& suffix, const char* reason) {
        ++seq;
        gov.receive("LW3 S fixture " + std::to_string(seq) + " " + std::to_string(seq) +
                    " 1 100 100 0 0 1 " + std::to_string(generation) + " low_centered 1 .8 4 3.15 .8 0 1 1 0" + suffix, 2*seq);
        const auto response = gov.command(2*seq + 1);
        expect(response.find(std::string(" ") + reason + " ") != std::string::npos &&
               response.substr(response.size()-identity.size()) == identity, reason);
    };
    sample(1, wrong, "INVALID");
    sample(1, identity, "REARM");
    sample(2, identity, "REARM");
    sample(2, identity, "TURN");
    sample(2, "", "INVALID");
    sample(2, identity, "REARM");
    sample(3, identity, "REARM");
    sample(3, identity, "TURN");
    std::cout << "LW3 native model " << model_id << ' ' << model_digest << '\n';
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
