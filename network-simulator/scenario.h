/* -*-  Mode: C++; c-file-style: "gnu"; indent-tabs-mode:nil; -*- */
#ifndef HOSIM_SCENARIO_H
#define HOSIM_SCENARIO_H

#include <string>
#include <vector>

// Scenario limits in metres
struct ScenarioLimits
{
    double MaxX;
    double MinX;
    double MaxY;
    double MinY;
};

struct GnbConfig
{
    int id;
    double x;
    double y;
    double z;
    int bandID;     // index of its band in Scenario::bands
    double txPower; // dBm
    char gnbType;   // 'I' isotropic antenna element, 'H' 3GPP antenna element
};

struct Band
{
    int bandID;
    double centralFrequency;
    double gnbBandwidth;
};

struct Scenario
{
    ScenarioLimits limits;
    std::vector<Band> bands;    // bands[b].bandID == b
    std::vector<GnbConfig> gnbs; // gNB g is the g-th gNB line of the file (the --gnb index)
};

/**
 * Reads a scenario file (sc.txt):
 * - lines starting with '#' and empty lines are ignored;
 * - "!MinX MaxX MinY MaxY": scenario limits;
 * - "*bandID centralFrequency gnbBandwidth": a band, listed in bandID order 0, 1, ...;
 * - "id x y z bandID txPower type": a gNB.
 * Exits on a malformed file.
 */
Scenario ReadScenario(const std::string& filename);

// Propagation scenario and channel condition of NrChannelHelper::ConfigureFactories()
struct PropagationConfig
{
    std::string scenario;  // e.g. "UMi"
    std::string condition; // "LOS", "NLOS", "Buildings" or "Default"
};

/**
 * Since 5G-LENA v4.0 the propagation scenario and the channel condition are configured separately in
 * the channel helper, so the old BandwidthPartInfo::Scenario names are split in two,
 * e.g. "UMi_StreetCanyon_LoS" -> {"UMi", "LOS"}. Throws std::invalid_argument for an unknown name.
 */
PropagationConfig GetPropagationConfig(const std::string& scenarioModel);

#endif // HOSIM_SCENARIO_H
