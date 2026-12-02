/* -*-  Mode: C++; c-file-style: "gnu"; indent-tabs-mode:nil; -*- */
#include "scenario.h"

#include <cstdlib>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>

static void
Fail(const std::string& message)
{
    std::cout << message << std::endl;
    exit(EXIT_FAILURE);
}

Scenario
ReadScenario(const std::string& filename)
{
    std::ifstream file(filename);
    std::cout << "Reading " << filename << "..." << std::endl;
    if (!file.is_open())
    {
        Fail("Error reading the file");
    }

    Scenario scenario;
    std::string line;
    while (std::getline(file, line))
    {
        if (line.empty() || line[0] == '#' || line[0] == '\n')
        {
            continue;
        }
        if (line[0] == '!')
        {
            std::istringstream iss(line.substr(1));
            ScenarioLimits& l = scenario.limits;
            if (!(iss >> l.MinX >> l.MaxX >> l.MinY >> l.MaxY))
            {
                Fail("Error parsing dimensions line: " + line);
            }
        }
        else if (line[0] == '*')
        {
            std::istringstream iss(line.substr(1));
            Band band;
            if (!(iss >> band.bandID >> band.centralFrequency >> band.gnbBandwidth))
            {
                Fail("Error parsing band line: " + line);
            }
            // gNBs, nodes and devices are grouped by the band index, so the ids must be 0, 1, ...
            if (band.bandID != static_cast<int>(scenario.bands.size()))
            {
                Fail("Bands must be listed in bandID order 0, 1, ...: " + line);
            }
            scenario.bands.push_back(band);
        }
        else
        {
            std::istringstream iss(line);
            GnbConfig gnb;
            if (!(iss >> gnb.id >> gnb.x >> gnb.y >> gnb.z >> gnb.bandID >> gnb.txPower >>
                  gnb.gnbType))
            {
                Fail("Failed to parse line: " + line);
            }
            scenario.gnbs.push_back(gnb);
        }
    }

    for (const auto& gnb : scenario.gnbs)
    {
        if (gnb.bandID < 0 || gnb.bandID >= static_cast<int>(scenario.bands.size()))
        {
            Fail("gNB " + std::to_string(gnb.id) + " uses an undefined band");
        }
    }
    for (const auto& band : scenario.bands)
    {
        std::cout << "Band ID: " << band.bandID << ", Central Frequency: " << band.centralFrequency
                  << ", Bandwidth: " << band.gnbBandwidth << std::endl;
    }
    return scenario;
}

PropagationConfig
GetPropagationConfig(const std::string& scenarioModel)
{
    static const std::map<std::string, PropagationConfig> configs = {
        {"InH_OfficeMixed", {"InH-OfficeMixed", "Default"}},
        {"InH_OfficeMixed_LoS", {"InH-OfficeMixed", "LOS"}},
        {"InH_OfficeMixed_nLoS", {"InH-OfficeMixed", "NLOS"}},
        {"InH_OfficeOpen", {"InH-OfficeOpen", "Default"}},
        {"InH_OfficeOpen_LoS", {"InH-OfficeOpen", "LOS"}},
        {"InH_OfficeOpen_nLoS", {"InH-OfficeOpen", "NLOS"}},
        {"RMa", {"RMa", "Default"}},
        {"RMa_LoS", {"RMa", "LOS"}},
        {"RMa_nLoS", {"RMa", "NLOS"}},
        {"UMa", {"UMa", "Default"}},
        {"UMa_Buildings", {"UMa", "Buildings"}},
        {"UMa_LoS", {"UMa", "LOS"}},
        {"UMa_nLoS", {"UMa", "NLOS"}},
        {"UMi_Buildings", {"UMi", "Buildings"}},
        {"UMi_StreetCanyon", {"UMi", "Default"}},
        {"UMi_StreetCanyon_LoS", {"UMi", "LOS"}},
        {"UMi_StreetCanyon_nLoS", {"UMi", "NLOS"}},
    };

    auto it = configs.find(scenarioModel);
    if (it == configs.end())
    {
        throw std::invalid_argument("Invalid scenario model");
    }
    return it->second;
}
