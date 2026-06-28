# HolleyDatalogAnalyzer

Convert Holley EFI `.dl` and `.dlz` log files to CSV for analysis in Excel, Python, or any data tool.

## Requirements

- Python 3.8+
- Windows (required for `.dlz` support)
- [Holley EFI Log Viewer](https://www.holley.com/brands/holley/efi/) — free desktop app, required for `.dlz` decoding

`.dl` files decode without any additional software.

## Installation

```bash
pip install -e .
```

Or run directly without installing:

```bash
python -m holley_decoder mylog.dl -o output/
```

## Usage

### Single file

```bash
python -m holley_decoder mylog.dl -o output/
python -m holley_decoder mylog.dlz -o output/
```

### Batch

```bash
python -m holley_decoder logs/*.dl logs/*.dlz -o output/
```

### Force overwrite

```bash
python -m holley_decoder mylog.dl -o output/ --force
```

## Output Format

Row 1: column headers (`Point Number`, `RTC`, `RPM`, `Inj PW`, …)  
Row 2: units (``, `[sec]`, `[RPM]`, `[msec]`, …)  
Row 3+: one data row per logged point

105 columns total — 52 engine/sensor channels plus diagnostic fields.

## DLZ Decoding

`.dlz` files use a proprietary Holley channel-pair encoding. Decoding is handled by
`Holley.Efi.Datalog.dll` from the Holley EFI Log Viewer installation via a small
compiled helper (`DumpDecoded.exe`, included). The helper is auto-compiled from source
on first use if the binary is missing.

If Holley EFI Log Viewer is not installed, the decoder prints an actionable error.

## Supported Sources

Confirmed working with **SniperTBI** logs (firmware 1.1.6). Other Holley EFI products
that produce `.dl`/`.dlz` files (Terminator X, Digital Dash) likely work but are untested.

## Samples

`samples/` contains two reference logs:

| File | Format | Records |
|------|--------|---------|
| `09121010.dl` / `.dlz` | SniperTBI | 25,845 |
| `09131650.dl` / `.dlz` | SniperTBI | 17,676 |

Reference CSVs exported from Holley DashAware are included for verification.

## Technical Notes

**DL format:** Records start at byte `0x204C`. Each record is 840 bytes
(420-byte data block + 420-byte zero-padded block). The 52 sensor values per
record sit at even float indices `[2, 4, …, 104]` of the data block.

**DLZ format:** A proprietary channel-pair encoding (bytes `0x15C`+), compressed
with a 3-byte Holley LegacyRLE scheme (`0xFF COUNT VALUE` → COUNT copies of VALUE).
`LegacyDatalogReader` in the Holley DLL reconstructs the DL record layout internally;
we access the result directly via reflection rather than re-implementing the parser.
