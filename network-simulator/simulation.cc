/* -*-  Mode: C++; c-file-style: "gnu"; indent-tabs-mode:nil; -*- */
// Based on the example cttc-3gpp-channel-example from 5G LENA
#include "simulation.h"

#include "traces.h"

#include "ns3/applications-module.h"
#include "ns3/core-module.h"
#include "ns3/flow-monitor-module.h"
#include "ns3/internet-module.h"
#include "ns3/mobility-module.h"
#include "ns3/network-module.h"
#include "ns3/nr-module.h"
#include "ns3/point-to-point-helper.h"
#include <ns3/antenna-module.h>

#include <iostream>
#include <vector>

using namespace ns3;

namespace
{

// The gNBs of every band. Nodes and devices are grouped per band, so node j of nodes[b] is the
// scenario gNB ids[b][j], not gNB j: every per-gNB property is looked up through ids.
struct GnbNodes
{
    std::vector<NodeContainer> nodes;
    std::vector<std::vector<int>> ids;
    std::vector<NetDeviceContainer> devices;
};

GnbNodes
CreateGnbNodes(const Scenario& sc)
{
    GnbNodes gnbs;
    for (const auto& band : sc.bands)
    {
        std::vector<int> ids;
        for (size_t g = 0; g < sc.gnbs.size(); g++)
        {
            if (sc.gnbs[g].bandID == band.bandID)
            {
                ids.push_back(g);
            }
        }
        NodeContainer nodes;
        nodes.Create(ids.size());
        std::cout << "Creating " << ids.size() << " GNBs for band " << band.bandID << std::endl;
        gnbs.nodes.push_back(nodes);
        gnbs.ids.push_back(ids);
    }
    return gnbs;
}

void
PlaceGnbs(const Scenario& sc, GnbNodes& gnbs, bool logging)
{
    MobilityHelper mobility;
    mobility.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    for (size_t b = 0; b < gnbs.nodes.size(); b++)
    {
        Ptr<ListPositionAllocator> positions = CreateObject<ListPositionAllocator>();
        for (int g : gnbs.ids[b])
        {
            const GnbConfig& gnb = sc.gnbs[g];
            if (logging)
            {
                std::cout << "[(debug)]: Positioning base station in (" << gnb.x << "," << gnb.y
                          << "," << gnb.z << ") m" << " on band" << gnb.bandID << " with "
                          << gnb.txPower << " dbm" << std::endl;
            }
            positions->Add(Vector(gnb.x, gnb.y, gnb.z));
        }
        mobility.SetPositionAllocator(positions);
        mobility.Install(gnbs.nodes[b]);
    }
}

// Waypoints if there is a walker, otherwise a random walk inside the scenario limits; z = 1.5 m
void
PlaceUe(const SimulationParameters& params, NodeContainer& ueNodes)
{
    MobilityHelper mobility;
    if (params.walker)
    {
        mobility.SetMobilityModel("ns3::ConstantVelocityMobilityModel");
        mobility.Install(ueNodes);
        ueNodes.Get(0)->GetObject<ConstantVelocityMobilityModel>()->SetPosition(
            params.walker->StartPosition());
    }
    else
    {
        const ScenarioLimits& l = params.sc.limits;
        std::cout << "Limits: " << l.MinX << " " << l.MaxX << " " << l.MinY << " " << l.MaxY
                  << std::endl;
        mobility.SetMobilityModel(
            "ns3::RandomWalk2dMobilityModel",
            "Bounds",
            RectangleValue(Rectangle(l.MinX, l.MaxX, l.MinY, l.MaxY)),
            "Mode",
            StringValue("Time"),
            "Time",
            StringValue(std::to_string(params.trayectoryTime) + "s"),
            "Speed",
            StringValue("ns3::ConstantRandomVariable[Constant=" + std::to_string(params.speed) +
                        "]"),
            "Direction",
            StringValue("ns3::UniformRandomVariable[Min=0.0|Max=6.283185307]"));
        mobility.SetPositionAllocator(
            "ns3::RandomRectanglePositionAllocator",
            "X",
            StringValue("ns3::UniformRandomVariable[Min=" + std::to_string(l.MinX) +
                        "|Max=" + std::to_string(l.MaxX) + "]"),
            "Y",
            StringValue("ns3::UniformRandomVariable[Min=" + std::to_string(l.MinY) +
                        "|Max=" + std::to_string(l.MaxY) + "]"));
        mobility.Install(ueNodes);
    }

    for (auto it = ueNodes.Begin(); it != ueNodes.End(); ++it)
    {
        Ptr<MobilityModel> model = (*it)->GetObject<MobilityModel>();
        Vector pos = model->GetPosition();
        pos.z = 1.5;
        model->SetPosition(pos);
    }
}

Ptr<NrHelper>
CreateNrHelper(const SimulationParameters& params,
               Ptr<NrPointToPointEpcHelper> epcHelper,
               Ptr<IdealBeamformingHelper> beamformingHelper)
{
    Ptr<NrHelper> nrHelper = CreateObject<NrHelper>();
    nrHelper->SetSchedulerTypeId(NrMacSchedulerTdmaRR::GetTypeId());
    nrHelper->SetBeamformingHelper(beamformingHelper);
    nrHelper->SetEpcHelper(epcHelper);
    nrHelper->SetDlErrorModel(params.errorModel);
    nrHelper->SetUlErrorModel(params.errorModel);
    return nrHelper;
}

// Since 5G-LENA v4.0 the channel (scenario, condition, fading) is built by NrChannelHelper and then
// assigned to the operation bands.
Ptr<NrChannelHelper>
CreateChannelHelper(const PropagationConfig& propagation)
{
    Config::SetDefault("ns3::ThreeGppChannelModel::UpdatePeriod", TimeValue(MilliSeconds(0)));
    Ptr<NrChannelHelper> channelHelper = CreateObject<NrChannelHelper>();
    channelHelper->ConfigureFactories(propagation.scenario, propagation.condition, "ThreeGpp");
    // LOS/NLOS/Buildings condition models have no UpdatePeriod attribute, so it is set as a default
    // of the 3GPP condition model instead of through the channel helper.
    Config::SetDefault("ns3::ThreeGppChannelConditionModel::UpdatePeriod",
                       TimeValue(MilliSeconds(0)));
    channelHelper->SetPathlossAttribute("ShadowingEnabled", BooleanValue(false));
    return channelHelper;
}

void
ConfigureScheduler(const SimulationParameters& params, Ptr<NrHelper> nrHelper)
{
    nrHelper->SetSchedulerAttribute("FixedMcsDl", BooleanValue(params.useFixedMcs));
    nrHelper->SetSchedulerAttribute("FixedMcsUl", BooleanValue(params.useFixedMcs));
    if (params.useFixedMcs)
    {
        nrHelper->SetSchedulerAttribute("StartingMcsDl", UintegerValue(params.fixedMcs));
        nrHelper->SetSchedulerAttribute("StartingMcsUl", UintegerValue(params.fixedMcs));
    }
    nrHelper->SetGnbDlAmcAttribute("AmcModel", EnumValue(NrAmc::ErrorModel));
    nrHelper->SetGnbUlAmcAttribute("AmcModel", EnumValue(NrAmc::ErrorModel));
}

// One operation band with one component carrier per scenario band; returns the BWPs of each band
std::vector<BandwidthPartInfoPtrVector>
CreateBands(const Scenario& sc,
            Ptr<NrChannelHelper> channelHelper,
            std::vector<std::unique_ptr<OperationBandInfo>>& operationBands,
            bool logging)
{
    if (logging)
    {
        for (const auto& band : sc.bands)
        {
            std::cout << "Band ID: " << band.bandID << ", Central Frequency: "
                      << band.centralFrequency << ", Bandwidth: " << band.gnbBandwidth
                      << std::endl;
        }
    }
    std::vector<BandwidthPartInfoPtrVector> bwps;
    CcBwpCreator ccBwpCreator;
    const uint8_t numCcPerBand = 1;
    for (const auto& band : sc.bands)
    {
        CcBwpCreator::SimpleOperationBandConf bandConfig(band.centralFrequency,
                                                         band.gnbBandwidth,
                                                         numCcPerBand);
        auto operationBand = std::make_unique<OperationBandInfo>(
            ccBwpCreator.CreateOperationBandContiguousCc(bandConfig));
        channelHelper->AssignChannelsToBands({std::ref(*operationBand)});
        bwps.push_back(CcBwpCreator::GetAllBwps({std::ref(*operationBand)}));
        operationBands.push_back(std::move(operationBand));
    }
    return bwps;
}

// One node at a time: the antenna element is a helper attribute read at install time, so it is set
// just before each gNB ('I' isotropic, 'H' 3GPP).
void
InstallGnbDevices(const Scenario& sc,
                  Ptr<NrHelper> nrHelper,
                  const std::vector<BandwidthPartInfoPtrVector>& bwps,
                  GnbNodes& gnbs)
{
    nrHelper->SetGnbAntennaAttribute("NumRows", UintegerValue(8));
    nrHelper->SetGnbAntennaAttribute("NumColumns", UintegerValue(8));
    for (size_t b = 0; b < gnbs.nodes.size(); b++)
    {
        NetDeviceContainer devices;
        for (size_t j = 0; j < gnbs.ids[b].size(); j++)
        {
            const GnbConfig& gnb = sc.gnbs[gnbs.ids[b][j]];
            NS_ABORT_MSG_UNLESS(gnb.gnbType == 'I' || gnb.gnbType == 'H',
                                "unknown gNB type '" << gnb.gnbType << "' for gNB " << gnb.id);
            Ptr<AntennaModel> element;
            if (gnb.gnbType == 'I')
            {
                element = CreateObject<IsotropicAntennaModel>();
            }
            else
            {
                element = CreateObject<ThreeGppAntennaModel>();
            }
            nrHelper->SetGnbAntennaAttribute("AntennaElement", PointerValue(element));
            devices.Add(nrHelper->InstallGnbDevice(NodeContainer(gnbs.nodes[b].Get(j)), bwps[b]));
        }
        gnbs.devices.push_back(devices);
    }
}

// NrGnbPhy::TxPower is in dBm, as in the scenario file
void
SetGnbTxPower(const Scenario& sc, Ptr<NrHelper> nrHelper, const GnbNodes& gnbs)
{
    for (size_t b = 0; b < gnbs.devices.size(); b++)
    {
        for (uint32_t j = 0; j < gnbs.devices[b].GetN(); j++)
        {
            nrHelper->GetGnbPhy(gnbs.devices[b].Get(j), 0)
                ->SetTxPower(sc.gnbs[gnbs.ids[b][j]].txPower);
        }
    }
}

// One line per gNB read back from the installed objects; tests/test_ns3_geometry.py checks it against
// sc.txt (the handover simulator only parses the lines starting with "Time").
void
PrintGnbConfig(Ptr<NrHelper> nrHelper, const GnbNodes& gnbs)
{
    for (size_t b = 0; b < gnbs.devices.size(); b++)
    {
        for (uint32_t j = 0; j < gnbs.devices[b].GetN(); j++)
        {
            Ptr<NrGnbPhy> phy = nrHelper->GetGnbPhy(gnbs.devices[b].Get(j), 0);
            Ptr<PhasedArrayModel> array =
                DynamicCast<PhasedArrayModel>(phy->GetSpectrumPhy()->GetAntenna());
            Vector p = gnbs.nodes[b].Get(j)->GetObject<MobilityModel>()->GetPosition();
            std::cout << "GNB_CONFIG id=" << gnbs.ids[b][j] << " band=" << b << " pos=" << p.x
                      << ":" << p.y << ":" << p.z << " txPower=" << phy->GetTxPower()
                      << " antenna=" << array->GetAntennaElement()->GetInstanceTypeId().GetName()
                      << std::endl;
        }
    }
}

// Remote host behind the PGW (100 Gb/s, 10 ms link) and IP stack on the UE; returns the remote host
Ptr<Node>
CreateCoreNetwork(Ptr<NrPointToPointEpcHelper> epcHelper,
                  NodeContainer& ueNodes,
                  const NetDeviceContainer& ueDevices,
                  Ipv4InterfaceContainer& ueIpIfaces)
{
    Ptr<Node> pgw = epcHelper->GetPgwNode();
    NodeContainer remoteHostContainer;
    remoteHostContainer.Create(1);
    Ptr<Node> remoteHost = remoteHostContainer.Get(0);
    InternetStackHelper internet;
    internet.Install(remoteHostContainer);

    PointToPointHelper p2ph;
    p2ph.SetDeviceAttribute("DataRate", DataRateValue(DataRate("100Gb/s")));
    p2ph.SetDeviceAttribute("Mtu", UintegerValue(2500));
    p2ph.SetChannelAttribute("Delay", TimeValue(Seconds(0.010)));
    NetDeviceContainer internetDevices = p2ph.Install(pgw, remoteHost);

    Ipv4AddressHelper ipv4h;
    ipv4h.SetBase("1.0.0.0", "255.0.0.0");
    ipv4h.Assign(internetDevices);
    Ipv4StaticRoutingHelper routing;
    routing.GetStaticRouting(remoteHost->GetObject<Ipv4>())
        ->AddNetworkRouteTo(Ipv4Address("7.0.0.0"), Ipv4Mask("255.0.0.0"), 1);
    internet.Install(ueNodes);
    ueIpIfaces = epcHelper->AssignUeIpv4Address(ueDevices);
    return remoteHost;
}

// Downlink UDP flow at params.bitRate from the remote host to every UE, for the whole simulation
void
InstallApplications(const SimulationParameters& params,
                    Ptr<NrPointToPointEpcHelper> epcHelper,
                    Ptr<Node> remoteHost,
                    NodeContainer& ueNodes,
                    const Ipv4InterfaceContainer& ueIpIfaces)
{
    const uint16_t dlPort = 1234;
    double packetsPerSecond = double(params.bitRate) / (params.packetSize * 8);
    double packetInterval = 1 / packetsPerSecond;
    Ipv4StaticRoutingHelper routing;
    ApplicationContainer clientApps;
    ApplicationContainer serverApps;
    for (uint32_t u = 0; u < ueNodes.GetN(); ++u)
    {
        routing.GetStaticRouting(ueNodes.Get(u)->GetObject<Ipv4>())
            ->SetDefaultRoute(epcHelper->GetUeDefaultGatewayAddress(), 1);
        UdpServerHelper server(dlPort);
        serverApps.Add(server.Install(ueNodes.Get(u)));
        UdpClientHelper client(ueIpIfaces.GetAddress(u), dlPort);
        client.SetAttribute("Interval", TimeValue(Seconds(packetInterval)));
        client.SetAttribute("MaxPackets", UintegerValue(params.MaxPackets));
        client.SetAttribute("PacketSize", UintegerValue(params.packetSize));
        clientApps.Add(client.Install(remoteHost));
    }
    std::cout << "Simulation runnning\n" << std::endl;
    serverApps.Start(Seconds(0));
    serverApps.Stop(Seconds(params.simTime));
    clientApps.Start(Seconds(0));
    clientApps.Stop(Seconds(params.simTime));
}

} // namespace

void
Simulate(SimulationParameters params, std::ofstream& file)
{
    const Scenario& sc = params.sc;
    PropagationConfig propagation = GetPropagationConfig(params.scenario);
    Config::SetDefault("ns3::NrRlcUm::MaxTxBufferSize", UintegerValue(1000 * 200));
    if (params.logging)
    {
        LogComponentEnable("UdpClient", LOG_LEVEL_INFO);
        LogComponentEnable("UdpServer", LOG_LEVEL_INFO);
    }

    // Node creation order fixes the node ids: gNBs band by band, then the UE
    GnbNodes gnbs = CreateGnbNodes(sc);
    NodeContainer ueNodes;
    ueNodes.Create(1);
    PlaceGnbs(sc, gnbs, params.logging);
    PlaceUe(params, ueNodes);

    Ptr<NrPointToPointEpcHelper> epcHelper = CreateObject<NrPointToPointEpcHelper>();
    Ptr<IdealBeamformingHelper> beamformingHelper = CreateObject<IdealBeamformingHelper>();
    Ptr<NrHelper> nrHelper = CreateNrHelper(params, epcHelper, beamformingHelper);
    Ptr<NrChannelHelper> channelHelper = CreateChannelHelper(propagation);
    ConfigureScheduler(params, nrHelper);
    std::vector<std::unique_ptr<OperationBandInfo>> operationBands; // the BWPs point into them
    std::vector<BandwidthPartInfoPtrVector> bwps =
        CreateBands(sc, channelHelper, operationBands, params.logging);
    beamformingHelper->SetAttribute("BeamformingMethod",
                                    TypeIdValue(DirectPathBeamforming::GetTypeId()));

    nrHelper->SetUeAntennaAttribute("NumRows", UintegerValue(2));
    nrHelper->SetUeAntennaAttribute("NumColumns", UintegerValue(4));
    nrHelper->SetUeAntennaAttribute("AntennaElement",
                                    PointerValue(CreateObject<IsotropicAntennaModel>()));
    InstallGnbDevices(sc, nrHelper, bwps, gnbs);

    // the selected gNB: band b, position j inside its band
    int b = sc.gnbs[params.selectedGnb].bandID;
    int j = 0;
    for (int g = 0; g < params.selectedGnb; g++)
    {
        if (sc.gnbs[g].bandID == b)
        {
            j++;
        }
    }
    std::cout << "Selected band: " << b << std::endl;
    NetDeviceContainer ueDevices = nrHelper->InstallUeDevice(ueNodes, bwps[b]);

    int64_t randomStream = 1;
    for (const auto& devices : gnbs.devices)
    {
        randomStream += nrHelper->AssignStreams(devices, randomStream);
    }
    randomStream += nrHelper->AssignStreams(ueDevices, randomStream);
    SetGnbTxPower(sc, nrHelper, gnbs);
    PrintGnbConfig(nrHelper, gnbs);

    Ipv4InterfaceContainer ueIpIfaces;
    Ptr<Node> remoteHost = CreateCoreNetwork(epcHelper, ueNodes, ueDevices, ueIpIfaces);
    std::cout << "Band " << b << " Selected GNB: " << j << std::endl;
    nrHelper->AttachToGnb(ueDevices.Get(0), gnbs.devices[b].Get(j));
    InstallApplications(params, epcHelper, remoteHost, ueNodes, ueIpIfaces);

    FlowMonitorHelper flowmonHelper;
    NodeContainer endpointNodes;
    endpointNodes.Add(remoteHost);
    endpointNodes.Add(ueNodes);
    Ptr<FlowMonitor> monitor = flowmonHelper.Install(endpointNodes);
    monitor->SetAttribute("DelayBinWidth", DoubleValue(0.001));
    monitor->SetAttribute("JitterBinWidth", DoubleValue(0.001));
    monitor->SetAttribute("PacketSizeBinWidth", DoubleValue(20));

    auto ctx = std::make_shared<MeasureContext>();
    ctx->interval = params.timeInterval / 1e6;
    ctx->simTime = params.simTime;
    ctx->ue = ueNodes.Get(0);
    ctx->gnb = gnbs.nodes[b].Get(j);
    ctx->ueDevice = ueDevices.Get(0);
    ctx->file = &file;
    ctx->walker = std::move(params.walker);
    Simulator::Schedule(MicroSeconds(params.timeInterval), &MeasureFlowStats, monitor, ctx);
    Simulator::Schedule(Seconds(params.simTime / 100), &LogProgress, params.simTime);

    Simulator::Stop(Seconds(params.simTime * 1.01));
    Simulator::Run();
    std::cout << "Simulation done" << std::endl;
    Simulator::Destroy();
}
