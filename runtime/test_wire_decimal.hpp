#pragma once
// Test-only bound for non-dyadic decimal constants after text parsing, formatting and re-parsing.
#include <cmath>
#include <iomanip>
#include <iostream>
#include <limits>

inline bool wire_decimal_matches(double actual, double expected) {
    const double ulp = std::nextafter(expected, std::numeric_limits<double>::infinity()) - expected;
    if (std::abs(actual - expected) <= 2 * ulp) return true;
    std::cerr << std::setprecision(17) << "decimal readback actual=" << actual
              << " expected=" << expected << " two_ulp_tolerance=" << 2 * ulp << '\n';
    return false;
}
