"""Terminal output helpers of the CLI."""
import os


def clear_terminal():
    """Clear the terminal screen.
    
    Args:
        None
    Returns:
        None
    """
    if os.name == 'nt':  # For Windows
        _ = os.system('cls')
    else:  # For Linux and Mac
        _ = os.system('clear')


def format_frequency(frequency):
    """Format a frequency in Hz, kHz, MHz or GHz.
    Args:
        frequency (int, float): The frequency to be formatted.

    Returns:
        str: The formatted frequency.
    """
    if isinstance(frequency, (int, float)):
        if frequency < 1e3:
            return f"{frequency:.2f} Hz"
        elif frequency < 1e6:
            return f"{frequency/1e3:.2f} kHz"
        elif frequency < 1e9:
            return f"{frequency/1e6:.2f} MHz"
        else:
            return f"{frequency/1e9:.2f} GHz"
    else:
        return "Invalid input. Please provide a numeric value."


def print_progress(iteration=int, total=int, prefix='', suffix='', decimals=1, length=100, fill='█'):
    """
    Call in a loop to create terminal progress bar
    
    Args:
        iteration   - Required  : current iteration (Int)
        total       - Required  : total iterations (Int)
        prefix      - Optional  : prefix string (Str)
        suffix      - Optional  : suffix string (Str)
        decimals    - Optional  : positive number of decimals in percent complete (Int)
        length      - Optional  : character length of bar (Int)
        fill        - Optional  : bar fill character (Str)
    
    """
    percent = ("{0:." + str(decimals) + "f}").format(100 * (iteration / float(total)))
    filled_length = int(length * iteration // total)
    bar = fill * filled_length + '-' * (length - filled_length)
    print('\r%s |%s| (%s/%s) %s%% %s' % (prefix, bar, iteration, total ,percent, suffix), end = '\r')
    if iteration == total: 
        print()
