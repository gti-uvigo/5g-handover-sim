/* -*-  Mode: C++; c-file-style: "gnu"; indent-tabs-mode:nil; -*- */
#ifndef HOSIM_WAYPOINTS_H
#define HOSIM_WAYPOINTS_H

#include <ns3/node.h>
#include <ns3/ptr.h>
#include <ns3/vector.h>

#include <string>
#include <vector>

struct Waypoint
{
    int id;
    double x;
    double y;
    double z;
};

struct LegalPath
{
    int from;
    int to;
    std::vector<int> path; // waypoint ids
};

struct SpeedInterval
{
    double minSpeed;
    double maxSpeed;
};

// Contents of a waypoints file (wp.txt)
struct Movement
{
    std::vector<Waypoint> waypoints; // waypoints[id].id == id
    std::vector<int> spawnPoints;    // waypoint ids where a UE can start and end a path
    std::vector<LegalPath> legalPaths;
    SpeedInterval speedInterval;
};

/**
 * Reads a waypoints file: sections WAYPOINTS ("id x y z"), SPAWN_POINTS ("id"),
 * LEGAL_PATHS ("from to id id ...") and SPEED_INTERVAL ("min max"); '#' starts a comment line.
 */
Movement ReadWaypoints(const std::string& filename);

/**
 * Moves a UE with a ConstantVelocityMobilityModel along the legal paths: from its last spawn point
 * to a random other spawn point, then on to the next one. Random draws use rand(), seeded in main.
 */
class WaypointWalker
{
  public:
    WaypointWalker(Movement movement, int startSpawnPoint, double tolerance);

    // Position of the start spawn point
    ns3::Vector StartPosition() const;

    // Points the velocity of ueNode towards the next waypoint (called once per measurement interval)
    void Update(ns3::Ptr<ns3::Node> ueNode);

  private:
    std::vector<int> FindPath(int sourceId, int targetId) const;

    Movement m_movement;
    std::vector<Waypoint> m_pending; // waypoints left on the current path
    int m_lastWaypoint;              // last waypoint reached
    double m_tolerance;              // distance (m) at which a waypoint counts as reached
};

#endif // HOSIM_WAYPOINTS_H
