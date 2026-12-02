/* -*-  Mode: C++; c-file-style: "gnu"; indent-tabs-mode:nil; -*- */
#include "waypoints.h"

#include <ns3/abort.h>
#include <ns3/constant-velocity-mobility-model.h>
#include <ns3/log.h>

#include <algorithm>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <set>
#include <sstream>

using namespace ns3;

NS_LOG_COMPONENT_DEFINE("HoSimWaypoints");

static void
Fail(const std::string& message)
{
    std::cout << message << std::endl;
    exit(EXIT_FAILURE);
}

Movement
ReadWaypoints(const std::string& filename)
{
    std::ifstream file(filename);
    std::cout << "Reading " << filename << "..." << std::endl;
    if (!file.is_open())
    {
        Fail("Error reading the file");
    }

    Movement movement;
    std::string section;
    std::string line;
    while (std::getline(file, line))
    {
        if (line.empty() || line[0] == '#')
        {
            continue;
        }
        if (line == "WAYPOINTS" || line == "SPAWN_POINTS" || line == "LEGAL_PATHS" ||
            line == "SPEED_INTERVAL")
        {
            section = line;
            continue;
        }
        std::istringstream iss(line);
        if (section == "WAYPOINTS")
        {
            Waypoint wp;
            iss >> wp.id >> wp.x >> wp.y >> wp.z;
            movement.waypoints.push_back(wp);
        }
        else if (section == "SPAWN_POINTS")
        {
            int id;
            iss >> id;
            movement.spawnPoints.push_back(id);
        }
        else if (section == "LEGAL_PATHS")
        {
            LegalPath legalPath;
            iss >> legalPath.from >> legalPath.to;
            int node;
            while (iss >> node)
            {
                legalPath.path.push_back(node);
            }
            movement.legalPaths.push_back(legalPath);
        }
        else if (section == "SPEED_INTERVAL")
        {
            iss >> movement.speedInterval.minSpeed >> movement.speedInterval.maxSpeed;
        }
    }

    // a UE walks from its spawn point to another one, and waypoints are looked up by id
    std::set<int> spawnPoints(movement.spawnPoints.begin(), movement.spawnPoints.end());
    if (spawnPoints.size() < 2)
    {
        Fail(filename + ": at least 2 distinct spawn points are needed");
    }
    for (int id : spawnPoints)
    {
        if (id < 0 || id >= static_cast<int>(movement.waypoints.size()))
        {
            Fail(filename + ": spawn point " + std::to_string(id) + " is not a waypoint");
        }
    }
    return movement;
}

WaypointWalker::WaypointWalker(Movement movement, int startSpawnPoint, double tolerance)
    : m_movement(std::move(movement)),
      m_lastWaypoint(startSpawnPoint),
      m_tolerance(tolerance)
{
}

Vector
WaypointWalker::StartPosition() const
{
    const Waypoint& wp = m_movement.waypoints[m_lastWaypoint];
    return Vector(wp.x, wp.y, wp.z);
}

std::vector<int>
WaypointWalker::FindPath(int sourceId, int targetId) const
{
    for (const auto& legalPath : m_movement.legalPaths)
    {
        if (legalPath.from == sourceId && legalPath.to == targetId)
        {
            return legalPath.path;
        }
    }
    return {};
}

void
WaypointWalker::Update(Ptr<Node> ueNode)
{
    Ptr<ConstantVelocityMobilityModel> mobility =
        ueNode->GetObject<ConstantVelocityMobilityModel>();
    Vector currentPosition = mobility->GetPosition();
    if (m_pending.empty())
    {
        // new path from the last spawn point to a random other spawn point
        std::vector<int> targets = m_movement.spawnPoints;
        auto self = std::find(targets.begin(), targets.end(), m_lastWaypoint);
        if (self != targets.end())
        {
            targets.erase(self);
        }
        size_t t = rand() % targets.size();
        if (targets[t] == m_lastWaypoint) // only with a spawn point listed twice
        {
            t = (t + 1) % targets.size();
        }
        int targetId = targets[t];
        std::vector<int> path = FindPath(m_lastWaypoint, targetId);
        NS_ABORT_MSG_IF(path.empty(),
                        "no legal path from waypoint " << m_lastWaypoint << " to " << targetId);
        NS_LOG_INFO("Path from " << m_lastWaypoint << " to " << targetId);
        for (int id : path)
        {
            m_pending.push_back(m_movement.waypoints[id]);
        }
    }

    const Waypoint& next = m_pending.front();
    Vector direction = Vector(next.x, next.y, next.z) - currentPosition;
    double distance = direction.GetLength();
    const SpeedInterval& s = m_movement.speedInterval;
    double speed = s.minSpeed + (s.maxSpeed - s.minSpeed) * rand() / RAND_MAX;
    NS_LOG_DEBUG("Position " << currentPosition << ", " << distance << " m to waypoint " << next.id);
    if (distance <= m_tolerance)
    {
        m_lastWaypoint = next.id;
        m_pending.erase(m_pending.begin());
    }
    // still towards the waypoint just reached: the new direction is taken at the next interval
    mobility->SetVelocity(Vector(direction.x / distance * speed,
                                 direction.y / distance * speed,
                                 direction.z / distance * speed));
}
