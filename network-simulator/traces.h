/* -*-  Mode: C++; c-file-style: "gnu"; indent-tabs-mode:nil; -*- */
#ifndef HOSIM_TRACES_H
#define HOSIM_TRACES_H

#include "waypoints.h"

#include <ns3/flow-monitor.h>
#include <ns3/net-device-container.h>
#include <ns3/node-container.h>

#include <fstream>
#include <memory>
#include <string>

// What MeasureFlowStats needs at every interval
struct MeasureContext
{
    double interval; // s
    double simTime;  // s
    ns3::Ptr<ns3::Node> ue;
    ns3::Ptr<ns3::Node> gnb; // the selected gNB
    ns3::Ptr<ns3::NetDevice> ueDevice;
    std::ofstream* file;
    std::unique_ptr<WaypointWalker> walker; // null with the random walk mobility
};

// Opens path and writes the CSV header of traces.csv (the handover simulator reads these columns)
void OpenTraceFile(std::ofstream& file, const std::string& path);

/**
 * Writes one traces.csv line per flow with the FlowMonitor counters, the UE-gNB distance and the RSRP,
 * moves the UE on its waypoints, and schedules itself again after ctx->interval until ctx->simTime.
 */
void MeasureFlowStats(ns3::Ptr<ns3::FlowMonitor> monitor, std::shared_ptr<MeasureContext> ctx);

/**
 * Prints "Time elapsed:<t> Progress: <p>%" every simTime / 100; the handover simulator parses these
 * lines to show the progress of every ns-3 process.
 */
void LogProgress(double simTime);

#endif // HOSIM_TRACES_H
