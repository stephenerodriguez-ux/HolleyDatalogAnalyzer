"""Holley Digital Dash Log Decoder

Convert Holley .dl and .dlz log files to CSV format for analysis.
"""

__version__ = "0.1.0"
__author__ = "Holley Decoder Contributors"

from holley_decoder.decoder import HolleyLogDecoder

__all__ = ["HolleyLogDecoder"]
