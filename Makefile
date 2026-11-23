CXX ?= g++
CPPFLAGS += -Iinclude
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra -Wpedantic

.PHONY: all test test-cpp test-bench clean

all: build/governor_cli build/route_governor

build:
	mkdir -p build

build/governor_cli: src/governor.cpp src/governor_cli.cpp include/guardianlab/governor.hpp | build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) src/governor.cpp src/governor_cli.cpp -o $@

build/governor_tests: src/governor.cpp tests/governor_tests.cpp include/guardianlab/governor.hpp | build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) src/governor.cpp tests/governor_tests.cpp -o $@

build/route_governor: src/route_governor.cpp include/guardianlab/route_control.hpp | build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) $< -o $@

test-cpp: build/governor_cli build/governor_tests
	./build/governor_tests

test-bench: build/governor_cli
	python3 -m unittest discover -s bench/tests -p 'test_*.py' -v

test: test-cpp test-bench

clean:
	rm -rf build
