/* -*-  Mode: C++; c-file-style: "gnu"; indent-tabs-mode:nil; -*- */
#include "traces.h"

#include <ns3/mobility-model.h>
#include <ns3/nr-ue-net-device.h>
#include <ns3/nr-ue-phy.h>
#include <ns3/simulator.h>

#include <cmath>
#include <ctime>
#include <iostream>

using namespace ns3;

void
OpenTraceFile(std::ofstream& file, const std::string& path)
{
    file.open(path);
    if (file.is_open())
    {
        file << "Time,TxBytes,TxPackets,RxBytes,RxPackets,LatencySum,LatencyLast,JitterSum,"
                "LostPackets,Distance,Rsrp,UE Position,System Time\n";
    }
}

void
MeasureFlowStats(Ptr<FlowMonitor> monitor, std::shared_ptr<MeasureContext> ctx)
{
    double currentTime = Simulator::Now().GetSeconds();
    monitor->CheckForLostPackets(Seconds(ctx->simTime));
    FlowMonitor::FlowStatsContainer stats = monitor->GetFlowStats();
    if (ctx->walker)
    {
        ctx->walker->Update(ctx->ue);
    }

    Vector uePos = ctx->ue->GetObject<MobilityModel>()->GetPosition();
    Vector gnbPos = ctx->gnb->GetObject<MobilityModel>()->GetPosition();
    double distance = CalculateDistance(uePos, gnbPos);
    double rsrp = ctx->ueDevice->GetObject<NrUeNetDevice>()->GetPhy(0)->GetRsrp();

    for (const auto& [flowId, flow] : stats)
    {
        uint64_t rxBytes = 0;
        uint64_t rxPackets = 0;
        double latencySum = 0;
        double latencyLast = 0;
        double jitterSum = 0;
        uint32_t lostPackets = 0;
        if (flow.rxPackets > 0)
        {
            rxBytes = flow.rxBytes;
            rxPackets = flow.rxPackets;
            // per-packet means, despite the column names
            latencySum = double(flow.delaySum.GetSeconds() / rxPackets);
            latencyLast = flow.lastDelay.GetSeconds();
            jitterSum = double(flow.jitterSum.GetSeconds() / rxPackets);
            lostPackets = flow.lostPackets;
        }
        else
        {
            // no packet received yet: the gNB is treated as out of reach
            rsrp = -INFINITY;
        }

        std::time_t now = std::time(nullptr);
        char timeBuffer[100];
        std::strftime(timeBuffer, sizeof(timeBuffer), "%Y-%m-%d %H:%M:%S", std::localtime(&now));

        *ctx->file << currentTime << "," << flow.txBytes << "," << flow.txPackets << "," << rxBytes
                   << "," << rxPackets << "," << latencySum << "," << latencyLast << ","
                   << jitterSum << "," << lostPackets << "," << distance << "," << rsrp << ","
                   << uePos << "," << timeBuffer << "\n";
        ctx->file->flush();
    }

    if (currentTime + ctx->interval <= ctx->simTime)
    {
        Simulator::Schedule(Seconds(ctx->interval), &MeasureFlowStats, monitor, ctx);
    }
}

void
LogProgress(double simTime)
{
    double currentTime = Simulator::Now().GetSeconds();
    int currentPercentage = 100 * (currentTime / simTime);
    std::cout << "Time elapsed:" << currentTime << " Progress: " << currentPercentage << "%"
              << std::endl;
    Simulator::Schedule(Seconds(simTime / 100), &LogProgress, simTime);
}
