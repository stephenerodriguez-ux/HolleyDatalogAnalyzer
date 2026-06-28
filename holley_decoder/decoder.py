#!/usr/bin/env python3
"""
Holley DL/DLZ Log File Decoder

Converts Holley Digital Dash log files (.dl, .dlz) to CSV format.
Supports batch processing of multiple files.
"""

import struct
import csv
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Tuple, List, Optional
import argparse
import sys


class HolleyLogDecoder:
    """Decoder for Holley Digital Dash log files."""
    
    # CSV column headers (excluding Point Number which isn't in binary)
    HEADERS = [
        "Point Number",
        "RTC", "RPM", "Inj PW", "Duty Cycle", "CL Comp", "Target AFR", "AFR",
        "Air Temp Enr", "Coolant Enr", "Coolant AFR Offset", "Afterstart Enr",
        "Current Learn", "CL Status", "Learn Status", "Fuel Flow", "MAP RoC",
        "TPS RoC", "Estimated VE", "Ignition Timing", "Main Rev Limit",
        "Rev Limit #1", "Launch Retard", "IAC Position", "MAP", "TPS", "MAT",
        "CTS", "Battery", "Custom 1", "Custom 2", "Custom 3", "AC Kick",
        "Fan #1", "Fan #2", "#2 Fuel Pump", "AC Shutdown", "Sensor Warning",
        "Sensor Caution", "Base Fuel lb/hr", "Base Fuel VE", "Base Timing",
        "Base Target AFR", "Base Ign Dwell", "Vol Comp Ign Dwell",
        "Timing vs Air", "Timing vs Cool", "Status 1", "Status 2", "Status 3",
        "Status 4", "Status 5", "Status 6", "Status 7", "Status 8",
        "Inj Set#1 PPH", "Inj Set#2 PPH", "Inj Set#1 PW", "Inj Set#2 PW",
        "Boost PSIG", "Boost Time", "Target Boost", "Trans Brake",
        "Boost Solenoid Duty", "Boost Safety", "Boost Master Enbl",
        "Boost Fill Sol DC", "Boost Vent Sol DC", "N2O Stage 1", "N2O Enabled",
        "N2O Input #1", "N2O Lean Cutoff", "N2O Rich Cutoff", "N2O RPM Cutoff",
        "N2O MAP Cutoff", "N2O Dry Fuel #1", "N2O Tmg Mod #1", "N2O Timer #1",
        "Diag #1", "Diag #2", "Diag #3", "Diag #4", "Diag #5", "Diag #6",
        "Diag #7", "Diag #8", "Diag #9", "Diag #10", "Diag #11", "Diag #12",
        "Diag #13", "Diag #14", "Diag #15", "Diag #16", "Diag #17", "Diag #18",
        "Diag #19", "Diag #20", "AT Launch Input", "AT 1D #1", "AT 1D #2",
        "AT 1D #3", "AT 1D #4", "AT 2D #1", "AT 2D #2",
    ]
    
    # Units row for CSV
    UNITS = [
        "",  # Point Number
        "[sec]", "[RPM]", "[msec]", "[%]", "[%]", "[A/F]", "[A/F]",
        "[%]", "[%]", "[A/F]", "[%]", "[%]", "", "", "[lb/hr]", "[kpa/sec x10]",
        "[%/sec]", "[%]", "[°]", "", "", "[°]", "[%]", "[kPa]", "[%]", "[°F]",
        "[°F]", "[Volts]", "", "", "", "", "", "", "", "", "", "", "", "",
        "[lb/hr]", "[%]", "[°]", "[A/F]", "[msec]", "[msec]", "[%°]", "[%°]",
        "", "", "", "", "", "", "", "", "[lb/hr]", "[lb/hr]", "[msec]", "[msec]",
        "[psig]", "[sec]", "[psig]", "", "[%]", "", "", "[%]", "[%]", "[%]", "",
        "", "", "[lb/hr]", "[°]", "[sec]", "", "", "", "", "", "", "", "", "",
        "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "",
        "[lb/hr]", "[lb/hr]", "[lb/hr]", "[lb/hr]", "[lb/hr]", "[lb/hr]", ""
    ]
    
    def __init__(self):
        """Initialize the decoder."""
        self.record_size = 105 * 4  # 105 floats, 4 bytes each
        self.float_count = 105
        
    def _find_record_start(self, data: bytes) -> int:
        """Find where the data records start in the file."""
        # Based on reverse engineering, data records appear to start at offset 0x204c
        # This has been verified across multiple log files
        
        # As a fallback, search for the first record with non-zero RPM data
        # (RPM is typically in the 500-8000 range)
        
        # Try the known offset first
        try:
            floats = struct.unpack('<' + 'f' * self.float_count, data[0x204c:0x204c + self.record_size])
            # Check if this looks like valid data (has RPM-like values)
            data_vals = [floats[i] for i in range(2, 105, 2)]
            if any(500 < v < 8000 for v in data_vals[:3]):  # Check first few values
                return 0x204c
        except:
            pass
        
        # Fallback search
        for offset in range(0x1000, min(len(data) - self.record_size, 0x100000), 0x100):
            try:
                floats = struct.unpack('<' + 'f' * self.float_count, data[offset:offset + self.record_size])
                data_vals = [floats[i] for i in range(2, 105, 2)]
                # Look for RPM-like values (600-8000 typical range)
                if any(600 < v < 8000 for v in data_vals[:5]) and sum(1 for v in data_vals[:10] if abs(v) > 0.1) > 3:
                    return offset
            except:
                continue
        
        # If still not found, return known default
        return 0x204c
    
    def decode_dl(self, filepath: str) -> Tuple[List[List[float]], int]:
        """
        Decode a .dl file and return records.
        
        Binary format discovered:
        - Each record is 105 32-bit floats (420 bytes)
        - Record layout: [0]=~0, [1]=~0, [2::2]=data_values, [3::2]=0_padding
        - Data values (indices 2,4,6,...,104 = 52 values) = CSV columns [2:54]
        - CSV column 0 (Point Number) and 1 (RTC) need special handling
        - Missing columns 54-104 are all zeros
        
        Args:
            filepath: Path to .dl file
            
        Returns:
            Tuple of (records, num_records)
        """
        with open(filepath, 'rb') as f:
            data = f.read()
        
        record_start = self._find_record_start(data)
        records = []
        point_num = 1
        
        # Extract records
        offset = record_start
        while offset + self.record_size <= len(data):
            try:
                record_data = data[offset:offset + self.record_size]
                floats = struct.unpack('<' + 'f' * self.float_count, record_data)
                
                # Extract data values: indices 2, 4, 6, ..., 104 (every other starting from 2)
                data_vals = [floats[i] for i in range(2, 105, 2)]  # 52 values
                
                # Skip if all zeros (padding records)
                if any(abs(f) > 0.001 for f in data_vals):
                    # CSV layout: [Point Number, RTC, data_vals[0:52], zeros...]
                    # Point Number is auto-generated
                    # RTC is not clear in binary, use 0 or extract from elsewhere
                    record = [float(point_num), 0.0] + data_vals + [0.0] * (105 - 54)
                    records.append(record)
                    point_num += 1
                
                offset += self.record_size
            except struct.error:
                break
        
        return records, point_num - 1
    
    # ------------------------------------------------------------------
    # DLZ decoding via Holley.Efi.Datalog.dll reflection
    # ------------------------------------------------------------------

    _DUMP_EXE_NAME = "DumpDecoded.exe"
    _DUMP_CS_NAME  = "DumpDecoded.cs"

    def _package_dir(self) -> Path:
        return Path(__file__).parent

    def _find_dump_exe(self) -> Optional[Path]:
        """Return path to DumpDecoded.exe, compiling it first if necessary."""
        exe = self._package_dir() / self._DUMP_EXE_NAME
        if exe.exists():
            return exe

        cs = self._package_dir() / self._DUMP_CS_NAME
        if not cs.exists():
            return None

        # Locate the .NET 4 compiler that ships with Windows
        fw_root = Path(r"C:\Windows\Microsoft.NET\Framework64")
        csc = None
        if fw_root.exists():
            candidates = sorted(fw_root.glob("v4*\\csc.exe"))
            if candidates:
                csc = candidates[-1]
        if csc is None:
            fw_root32 = Path(r"C:\Windows\Microsoft.NET\Framework")
            if fw_root32.exists():
                candidates = sorted(fw_root32.glob("v4*\\csc.exe"))
                if candidates:
                    csc = candidates[-1]
        if csc is None:
            return None

        try:
            subprocess.run(
                [str(csc), "/nologo", f"/out:{exe}", str(cs)],
                check=True, capture_output=True
            )
        except (subprocess.CalledProcessError, OSError):
            return None

        return exe if exe.exists() else None

    def _decode_dlz_via_dll(self, dlz_path: str) -> Tuple[Optional[Path], Optional[str]]:
        """
        Decode a DLZ file using the Holley DLL helper.
        Returns (temp_dl_path, None) on success or (None, error_message) on failure.
        The caller is responsible for deleting the temp file.
        """
        exe = self._find_dump_exe()
        if exe is None:
            return None, (
                "DumpDecoded.exe could not be found or compiled.\n"
                "  Ensure DumpDecoded.cs is present in the holley_decoder package directory\n"
                "  and that the .NET 4 C# compiler (csc.exe) is available."
            )

        fd, tmp = tempfile.mkstemp(suffix=".dl", prefix="holley_dlz_")
        os.close(fd)
        tmp_path = Path(tmp)
        try:
            result = subprocess.run(
                [str(exe), dlz_path, str(tmp_path)],
                capture_output=True, text=True, timeout=60
            )
            if result.returncode == 2:
                tmp_path.unlink(missing_ok=True)
                return None, (
                    "Holley EFI Log Viewer is not installed (Holley.Efi.Datalog.dll not found).\n"
                    "  Install Holley EFI Log Viewer from https://www.holley.com/ to decode .dlz files."
                )
            if result.returncode != 0:
                tmp_path.unlink(missing_ok=True)
                stderr = result.stderr.strip()
                return None, f"DumpDecoded.exe failed (exit {result.returncode}): {stderr}"
        except subprocess.TimeoutExpired:
            tmp_path.unlink(missing_ok=True)
            return None, "DLZ decoding timed out after 60 seconds."
        except OSError as e:
            tmp_path.unlink(missing_ok=True)
            return None, f"Failed to run DumpDecoded.exe: {e}"

        return tmp_path, None

    def decode_file(self, filepath: str) -> Tuple[List[List[float]], int, Optional[str]]:
        """
        Decode either a .dl or .dlz file and return records.

        .dlz decoding uses Holley.Efi.Datalog.dll (via DumpDecoded.exe) to
        reconstruct the DL record layout from the proprietary channel-pair encoding.
        Requires Holley EFI Log Viewer to be installed.

        Args:
            filepath: Path to .dl or .dlz file

        Returns:
            Tuple of (records, num_records, error_message)
            error_message is None if successful.
        """
        filepath_obj = Path(filepath)

        if filepath_obj.suffix.lower() == '.dlz':
            tmp_dl, err = self._decode_dlz_via_dll(filepath)
            if err:
                return [], 0, err
            try:
                records, num_records = self.decode_dl(str(tmp_dl))
                return records, num_records, None
            except Exception as e:
                return [], 0, f"Error decoding decoded DLZ stream: {e}"
            finally:
                if tmp_dl and tmp_dl.exists():
                    tmp_dl.unlink()
        else:
            try:
                records, num_records = self.decode_dl(filepath)
                return records, num_records, None
            except Exception as e:
                return [], 0, f"Error decoding .dl file: {e}"
    
    def convert_to_csv(self, records: List[List[float]], output_filepath: str) -> None:
        """
        Convert records to CSV file.
        
        Args:
            records: List of record rows
            output_filepath: Path to output CSV file
        """
        with open(output_filepath, 'w', newline='') as f:
            writer = csv.writer(f)
            
            # Write headers
            writer.writerow(self.HEADERS)
            # Write units
            writer.writerow(self.UNITS)
            # Write records
            writer.writerows(records)


def main():
    """Command-line interface for the decoder."""
    parser = argparse.ArgumentParser(
        description='Convert Holley Digital Dash log files (.dl/.dlz) to CSV'
    )
    parser.add_argument(
        'input_files',
        nargs='+',
        help='Input .dl or .dlz files (supports wildcards)'
    )
    parser.add_argument(
        '-o', '--output-dir',
        default='.',
        help='Output directory for CSV files (default: current directory)'
    )
    parser.add_argument(
        '--force',
        action='store_true',
        help='Overwrite existing output files'
    )
    
    args = parser.parse_args()
    
    # Expand file patterns
    input_files = []
    for pattern in args.input_files:
        p = Path(pattern)
        if p.is_file():
            input_files.append(p)
        else:
            # Try glob from current directory
            input_files.extend(Path('.').glob(p.name if p.parent == Path('.') else pattern))
    
    if not input_files:
        print("Error: No input files found", file=sys.stderr)
        sys.exit(1)
    
    decoder = HolleyLogDecoder()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    for input_file in input_files:
        input_file = Path(input_file)
        print(f"Processing: {input_file}")
        
        try:
            # Decode file (handles both .dl and .dlz)
            records, num_records, error_msg = decoder.decode_file(str(input_file))
            
            if error_msg:
                print(f"  Error: {error_msg}")
                continue
            
            if not records:
                print(f"  Error: No records found in {input_file}")
                continue
            
            # Generate output filename
            output_file = output_dir / f"{input_file.stem}.csv"
            
            if output_file.exists() and not args.force:
                print(f"  Error: Output file exists: {output_file} (use --force to overwrite)")
                continue
            
            # Write CSV
            decoder.convert_to_csv(records, str(output_file))
            print(f"  Converted {num_records} records")
            print(f"  Output: {output_file}")
            
        except Exception as e:
            print(f"  Error: {e}", file=sys.stderr)


if __name__ == '__main__':
    main()
