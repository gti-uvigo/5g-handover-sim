/* -*-  Mode: C++; c-file-style: "gnu"; indent-tabs-mode:nil; -*- */
// One UE-gNB pair of the handover scenario: the handover simulator (handover-simulator/src) runs this
// program once per UE and gNB and reads the traces.csv each run writes.
//
// Files: scenario.{h,cc} (sc.txt), waypoints.{h,cc} (wp.txt and the waypoint mobility),
// simulation.{h,cc} (the ns-3 / 5G-LENA network), traces.{h,cc} (traces.csv and progress lines).
#include "scenario.h"
#include "simulation.h"
#include "traces.h"
#include "waypoints.h"

#include "ns3/core-module.h"

#include <cstdlib>
#include <fstream>
#include <iostream>

using namespace ns3;

int
main(int argc, char* argv[])
{
    SimulationParameters params;
    std::string path = ".";
    std::string scFile = "../handover-simulator/scenario/sc.txt";
    std::string wpFile = "";

    CommandLine cmd(__FILE__);
    cmd.AddValue("path", "traces directory (traces.csv is appended to it as is)", path);
    cmd.AddValue("scenario",
                 "Propagation scenario: 'RMa', 'UMa', 'UMi_StreetCanyon', 'InH_OfficeMixed', "
                 "'InH_OfficeOpen', ... with an optional '_LoS' / '_nLoS' suffix",
                 params.scenario);
    cmd.AddValue("logging", "If set to 1, UdpClient/UdpServer log components are enabled.",
                 params.logging);
    cmd.AddValue("simTime", "The simulation time in seconds.", params.simTime);
    cmd.AddValue("speed", "The speed of the UE in m/s (random walk).", params.speed);
    cmd.AddValue("trayectoryTime",
                 "Time between direction changes in seconds (random walk).",
                 params.trayectoryTime);
    cmd.AddValue("MaxPackets", "The maximum number of packets (0: unlimited).", params.MaxPackets);
    cmd.AddValue("packetSize", "Packet size in bytes.", params.packetSize);
    cmd.AddValue("bitRate", "Bitrate in bits/s.", params.bitRate);
    cmd.AddValue("gnb", "Index of the gNB of this simulation in the scenario file", params.selectedGnb);
    cmd.AddValue("seed", "Random number generator seed", params.randomSeed);
    cmd.AddValue("int", "The sample time interval in microseconds.", params.timeInterval);
    cmd.AddValue("errorModel",
                 "Error model type: ns3::NrEesmCcT1, ns3::NrEesmCcT2, ns3::NrEesmIrT1, "
                 "ns3::NrEesmIrT2, ns3::NrLteMiErrorModel",
                 params.errorModel);
    cmd.AddValue("sc", "Scenario definition file path", scFile);
    cmd.AddValue("wp", "Waypoints definition file path (empty: random walk)", wpFile);
    cmd.AddValue("tolerance", "Distance in m at which a waypoint is reached.", params.tolerance);
    cmd.Parse(argc, argv);

    // rand() drives the waypoint choices, the ns-3 streams everything else
    RngSeedManager::SetSeed(params.randomSeed);
    srand(params.randomSeed);

    params.sc = ReadScenario(scFile);
    if (params.selectedGnb < 0 || params.selectedGnb >= static_cast<int>(params.sc.gnbs.size()))
    {
        std::cout << "selected g-nodeB is out of range" << std::endl;
        return -1;
    }

    std::ofstream traceFile;
    OpenTraceFile(traceFile, path + "traces.csv");
    if (!wpFile.empty())
    {
        Movement movement = ReadWaypoints(wpFile);
        std::cout << "Waypoints loaded" << std::endl;
        int spawnPoint = movement.spawnPoints[rand() % movement.spawnPoints.size()];
        std::cout << "Spawn point: " << spawnPoint << std::endl;
        params.walker =
            std::make_unique<WaypointWalker>(std::move(movement), spawnPoint, params.tolerance);
        std::cout << "Initial position: " << params.walker->StartPosition() << std::endl;
    }
    Simulate(std::move(params), traceFile);
    return 0;
}
