"""Capacity of a gNB from its bandwidth."""
SPECTRAL_EFFICIENCY = 4  # bps/Hz


def get_datarate(bandwidth=float):
    """Calculate the maximum datarate expected from a ns-3/5G-LENA connection with a given bandwidth.
    
    Args:
        bandwidth (float): The bandwidth in Hz.
        
    Returns:
        float: The maximum datarate in bits per second.
    """
    return SPECTRAL_EFFICIENCY * bandwidth
