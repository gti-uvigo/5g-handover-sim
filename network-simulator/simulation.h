/* -*-  Mode: C++; c-file-style: "gnu"; indent-tabs-mode:nil; -*- */
#ifndef HOSIM_SIMULATION_H
#define HOSIM_SIMULATION_H

#include "scenario.h"
#include "waypoints.h"

#include <cstdint>
#include <fstream>
#include <memory>
#include <string>

// Command line options of sim.cc plus the files they point to
struct SimulationParameters
{
    std::string scenario = "InH_OfficeOpen_LoS"; // propagation scenario, see GetPropagationConfig
    double simTime = 10;                         // s
    double speed = 10;                           // m/s, random walk
    double trayectoryTime = 5;                   // s between direction changes, random walk
    bool logging = false;                        // UdpClient/UdpServer log components
    std::string errorModel = "ns3::NrEesmCcT1";
    int packetSize = 1000; // bytes
    int bitRate = 380000000; // bit/s of the downlink UDP flow
    int selectedGnb = 0;   // index of the gNB in the scenario file
    int randomSeed = 1234;
    double tolerance = 1;          // m, see WaypointWalker
    bool useFixedMcs = false;
    int fixedMcs = 28;
    uint64_t timeInterval = 100000; // us between two traces.csv lines
    uint64_t MaxPackets = 0;       // 0: unlimited
    Scenario sc;
    std::unique_ptr<WaypointWalker> walker; // null: random walk inside the scenario limits
};

/**
 * One UE attached to the selected gNB, with every gNB of the scenario transmitting on its band, and a
 * downlink UDP flow from a remote host; writes traces.csv to file for params.simTime seconds.
 */
void Simulate(SimulationParameters params, std::ofstream& file);

#endif // HOSIM_SIMULATION_H
