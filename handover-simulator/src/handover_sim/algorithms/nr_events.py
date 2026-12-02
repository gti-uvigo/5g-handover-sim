"""NR measurement event conditions (TS 38.331 5.5.4.4)."""

def check_A3_event(best_rsrp, connected_rsrp, A3Offset, Hys):
    # TS 38.331 5.5.4.4, Inequality A3-1 (strict): Mn - Hys > Mp + Off
    rsrp_a3 = connected_rsrp +(A3Offset + Hys)
    if best_rsrp > rsrp_a3:
        return True
    return False


def check_A3_2_event(target_rsrp, connected_rsrp, A3Offset, Hys):
    # RSRP_NEIGHBOR < RSRP_CONNECTED + A3Offset - Hys
    rsrp_a3 = connected_rsrp +(A3Offset - Hys)
    if target_rsrp < rsrp_a3:
        return True
    return False