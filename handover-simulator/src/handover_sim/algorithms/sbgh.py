"""Score based gNB handover (SBGH) and its ideal variant without decision delay."""
import logging
import math

import pandas as pd

from handover_sim.console import print_progress
from handover_sim.engine.event_loop import apply_penalty, interval_metrics
from handover_sim.inputs import get_gnb_data
from handover_sim.network.capacity import get_datarate
from handover_sim.network.scoring import calculate_score


ALGORITHM = "SBGH"

DELAY_INTERVALS = 1

SCORE_THRESHOLD = 1.25





HANDOVER_INTERVAL = 100 # The interval for the handover calculation, in multiples of the t_interval


def simulate_sbgh_users(nUEs=int ,simDataframes=None ,intervals=None, interval=None ,scenario=None, alpha=float, beta=float,delay = 0,penalty_dict=None,penalty_time=float):
    """Simulate the SBGH/GTI handover algorithm for the UEs.

    Args:
        nUEs (int): The number of UEs.
        interval (float): The interval of the simulation.
        simDataframes (list): A list of lists of dataframes.
        intervals (list): A list of intervals.
        scenario (dict): The scenario data.
        alpha (float): The alpha parameter for the score calculation.
        beta (float): The beta parameter for the score calculation.
        delay (int): The delay in intervals for the handover decision.
        penalty_dict (dict): A dictionary containing the penalty values for each gNB.
        penalty_time (float): The penalty time for the handover, the time the connection gets degraded after each handover.

    Returns:
        list: A list of dataframes containing the simulation results (one per UE).
    """
    if  delay == 0:
        algorithm = "ideal-SBGH"
    else:
        algorithm = "SBGH"
    logging.info(f"Starting  {algorithm} Algorithm Handover Simulation")
    gnbs = scenario['gnbs']
    bands = scenario['bands']
    # create a structure to store the UEs connected to each gNB
    connected_ues = {}
    ues_connected_gnbs = [-1] * nUEs
    handover_counts = [0] * nUEs
    handover_flag = False
    
        
    timers = [0] * nUEs  
    penalty_timers = [0] * nUEs  
    # create the value Remaining bandwidth for each gNB
    for gnb in gnbs:
        # create a list of connected UEs for each gNB
        connected_ues[gnb["GNB_ID"]] = []
        for band in bands:
            if band['Band_ID'] == gnb['Band_ID']:
                gnb['RemainingThroughput'] = get_datarate(band['GNB_Bandwidth_Hz']) 
                gnb["GnBBandwidth"] = band['GNB_Bandwidth_Hz']
                gnb["UserBandwidth"] = band['User_Bandwidth_Hz']
                gnb["MaxUsers"] = math.floor(band['GNB_Bandwidth_Hz'] / band['User_Bandwidth_Hz'])
                gnb['GnBThroughput'] = get_datarate(band['GNB_Bandwidth_Hz'])
                gnb['UserThroughput'] = get_datarate(band['User_Bandwidth_Hz'])
                gnb["connected_ues"] = 0
                break
            
                
                
    # Create a list of pandas dataframes for each user
    results = []
    accumulators = []
    for user in range(nUEs):
        results.append([])
        accumulators.append((0, 0, 0, 0))
        
        
    for index,match_interval in enumerate(intervals):
        if index < delay:
            delay_index = 0 
        else:
            delay_index = index - delay # delay the decision by DELAY_INTERVALS
        
        print_progress(index+1, len(intervals), prefix = 'UE Simulation Progress:', suffix = 'Complete')
        # reset the gNB remaining throughput
        for gnb in gnbs:
            for band in bands:
                if band['Band_ID'] == gnb['Band_ID']:
                    connected_ues_count = sum([1 for y in ues_connected_gnbs if y == gnb["GNB_ID"]])
                    #print(f"Index: {index} - gnb {gnb['GNB_ID']} - Connected UEs: {connected_ues_count} - Max Users: {gnb['MaxUsers']}")
                    break
        interval_scores = []
        for user in range(nUEs):

            dataframes = simDataframes[user]
            t_handover = 0

            previous_gnb = None
            previous_gnb_id = None

            connected_gnb = None
            connected_gnb_id = None
            
            connected_gnb_delay = None
            
            
            candidates = []
            scores = []
            position = None
            sysTime = None
            
            # if the UE is already connected to a gNB, calculate if the interval is a handover interval (index % HANDOVER_INTERVAL == 0)
            # - if so calculate the score for the gNBs
            # - if not, continue with the current gNB
            # if the UE is not connected to a gNB, calculate the score for the gNBs
            
            if ues_connected_gnbs[user] != -1:
                connected_gnb_id = ues_connected_gnbs[user]
                
            for gnb in gnbs:
                for band in bands:
                    if band['Band_ID'] == gnb['Band_ID']:
                        connected_ues_count = sum([1 for y in ues_connected_gnbs if y == gnb["GNB_ID"]])
                        gnb['connected_ues'] = connected_ues_count
                        break
            
            if connected_gnb_id is  None or index % HANDOVER_INTERVAL == 0:
                for file_id, df in enumerate(dataframes):
                    gnb_data = get_gnb_data(file_id, dataframes, delay_index)
                    score = calculate_score(gnb_data, scenario, file_id, alpha, beta)
                    scores.append({"GNB_ID": file_id, "score": score})
                scores = sorted(scores, key=lambda x: x["score"], reverse=True)
                interval_scores.append(scores)
                # Candidate criteria: the gNB has a positive score and the gNB has enough bandwidth for the UE considering a ideal scenario
                
                for score in scores:
                    gnb = gnbs[score["GNB_ID"]]
                    # Eq. 11 of the paper: (n_j + 1) * beta_ue < beta_j, where n_j counts the other
                    # UEs of gNB j and the 1 is this UE (already counted if it is connected to j)
                    others = sum([1 for ue, y in enumerate(ues_connected_gnbs) if y == gnb["GNB_ID"] and ue != user])
                    if score["score"] > 0 and (others + 1) * gnb["UserThroughput"] < gnb["GnBThroughput"]:
                        candidates.append(score)
                if len(candidates) > 0:
                    #print(f"Best candidate is {candidates}")

                        best_candidate = candidates[0]["GNB_ID"]

                else:
                    best_candidate = None
                    
                
                
                
                # Possible options:
                    #-------------------------------|
                    # There is not a best candidate: - nothing happens
                    #-------------------------------|
                    #                                - If the UE is connected to the best candidate, nothing happens, the UE remains connected to the same gNB
                    # There is a best candidate:     - If the UE is connected to a different gNB,
                    #                                       -  if the best candidate is better than a SCORE_THRESHOLD of the current gNB, the UE initiates the handover process
                    #                                       -  if the best candidate is not better than a SCORE_THRESHOLD of the current gNB, nothing happens
                    #                                - If the UE is disconnected, the UE initiates the connection process
                    #-------------------------------|
                previous_gnb = connected_gnb
                previous_gnb_id = connected_gnb_id
                if best_candidate is None:
                    if connected_gnb_id is not None:
                        # nothing happens
                        connected_gnb_id = connected_gnb_id
                else: 
                    # directly connect to the best candidate
                    if connected_gnb_id is None:
                        connected_gnb_id = best_candidate
                        
                    else:
                        # if the UE is connected to a different gNB and has a candidate
                        if connected_gnb_id != best_candidate:
                            
                            connected_scores = next((score for score in scores if score["GNB_ID"] == connected_gnb_id), None)
                            best_scores = next((score for score in scores if score["GNB_ID"] == best_candidate), None)
                            timers[user] = HANDOVER_INTERVAL
                            # evaluate the best candidate
                            if best_scores["score"] > SCORE_THRESHOLD * connected_scores["score"]:
                                # it is a better candidate than the current gNB, initiate the handover
                                connected_gnb_id = best_candidate
                                handover_counts[user] += 1
                                penalty_timers[user] = penalty_time
                                
                            
            
                        
            ues_connected_gnbs[user] = connected_gnb_id
            if connected_gnb_id is not None:
                connected_gnb = get_gnb_data(connected_gnb_id,dataframes, delay_index)
                # copy: the penalty must not be written into the trace (iloc can return a view)
                connected_gnb_delay = get_gnb_data(connected_gnb_id,dataframes, index).copy()
                if penalty_timers[user] > 0:
                    # apply the penalty
                    apply_penalty(connected_gnb_delay, penalty_dict, penalty_timers[user], interval)
                    penalty_timers[user] -= interval
            else:
                connected_gnb = None
                connected_gnb_delay = None
                    # take the data for the connected gNB
            for gnb in gnbs:
                for band in bands:
                    if band['Band_ID'] == gnb['Band_ID']:
                        # number of UEs connected to the gNB
                        # 1 if the UE is connected to the gNB, 0 otherwise for each y = ues_connected_gnbs[user] == gnb["GNB_ID"]
                        # the sum of the y values is the number of UEs connected to the gNB
                        connected_ues_count = sum([1 for y in ues_connected_gnbs if y == gnb["GNB_ID"]])
                        gnb['connected_ues'] = connected_ues_count
                        break            
                        
                            
            if connected_gnb_id is not None:
                ue_row = None
            else:
                # not connected: the position comes from the last gNB trace at the decision interval
                ue_row = get_gnb_data(len(dataframes) - 1, dataframes, delay_index)
            metrics, accumulators[user] = interval_metrics(
                match_interval, connected_gnb_id, connected_gnb_delay, ue_row, handover_counts[user],
                accumulators[user])
            results[user].append(metrics)
    return [pd.DataFrame(user_results) for user_results in results]


def simulate_sbgh(ctx, delay=DELAY_INTERVALS):
    """SBGH with the decision delayed delay intervals (1 = SBGH, 0 = ideal SBGH): the traces of the UEs."""
    return simulate_sbgh_users(ctx.nUEs, ctx.simDataframes, ctx.intervals, ctx.interval, ctx.scenario, ctx.alpha,
                               ctx.beta, delay=delay, penalty_dict=ctx.penalty_dict, penalty_time=ctx.penalty_time)


def simulate_ideal_sbgh(ctx):
    return simulate_sbgh(ctx, delay=0)
