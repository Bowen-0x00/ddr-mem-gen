# DDR Memory Generator (`ddr-mem-gen`)

A versatile Python tool for generating parameterized DDR4 memory content files, designed for fast backdoor initialization in digital IC simulations.

## Motivation

In complex System-on-Chip (SoC) simulations, initializing the entire DDR memory through the standard DDR controller and PHY is a time-consuming process. This can significantly slow down simulations, especially in regression testing scenarios where fast turnaround is critical.

This tool addresses that pain point. It allows users to pre-generate memory data files based on jejich specific DDR configuration (capacity, data width, address mapping, etc.). These files can then be loaded directly into the DDR memory model in the simulation environment using a "backdoor" mechanism (e.g., UVM's `uvm_mem::write()` or Verilog `force` statements). This approach bypasses the lengthy hardware initialization sequence, dramatically accelerating simulation startup.

## Key Features

- **Parameterized**: Easily customize your DDR configuration:
  - Memory Capacity (e.g., `16GB`, `8Gb`)
  - Device Width (x4, x8, x16)
  - Bus Width (64-bit, 32-bit, etc.)
  - Number of Ranks
  - Burst Length (BL8)
- **Address Mapping**: Supports standard DDR4 address mapping and includes an option for **Bank Group Rotate** mode to match modern controller behavior.
- **ECC Support**: Automatically calculates and generates 8-bit ECC for 64-bit data, creating a separate memory file for the ECC device.
- **Flexible Data Sources**:
  - Load initial data from a hexadecimal (HEX) file.
  - Fill a specified memory region with a repeating pattern.
- **Simulator-Friendly Output**: Generates `.mem` files with a clear format (`rank bg ba row col data`), which can be easily parsed by backdoor loading tasks in your testbench.

## Installation and Requirements

No complex installation is needed. Just clone the repository and ensure you have Python 3.6+ installed.

```bash
git clone https://github.com/your-username/ddr-mem-gen.git
cd ddr-mem-gen
```

## Usage

The script is configured via command-line arguments. The basic syntax is:

```bash
python generate_ddr_data.py [DDR_CONFIG_OPTIONS] [DATA_SOURCE_OPTIONS] <output_folder>
```

### Argument Details

#### DDR Configuration Options

| Argument | Description | Default |
| :--- | :--- | :--- |
| `--capacity` | Total DDR capacity, e.g., `16GB`, `8Gb`, `512MB`. | `16GB` |
| `--device-width` | Data width of each DDR device (x4, x8, x16). | `8` |
| `--bus-width` | Width of the data bus. | `64` |
| `--bl` | Burst Length (currently supports BL8, common for DDR4). | `8` |
| `--ranks` | Number of ranks. | `1` |
| `--bg-rotate` | Enable this flag for the Bank Group Rotate addressing scheme. | Enabled |
| `--no-ecc` | Disable ECC generation. | ECC Enabled |

#### Data Source Options

| Argument | Description | Default |
| :--- | :--- | :--- |
| `--input-file` | Path to the input hexadecimal data file. | `None` |
| `--start-addr` | Starting system address for data from the `input-file`. | `0x0` |
| `--fill-addr` | Starting address for a memory fill operation. | `None` |
| `--fill-length` | Length of the memory region to fill, in bytes. | `None` |
| `--fill-value` | Hex pattern to fill the region with (repeated to fit bus width). | `00` |

#### Output Argument

| Argument | Description |
| :--- | :--- |
| `folder` | **(Required)** The output directory to store the generated `.mem` files. |

## Examples

### Example 1: 16GB, x8, BG Rotate, with ECC

This scenario matches the original use case: a 16GB module using x8 devices on a 64-bit bus, with both ECC and Bank Group Rotate enabled. We load a program from `app.hex` and place it at system address `0x80000000`.

```bash
python hex2ddr.py \
    --capacity 16GB \
    --device-width 8 \
    --bus-width 64 \
    --ranks 1 \
    --bg-rotate \
    --input-file app.hex \
    --start-addr 0x80000000 \
    ./output_16G_x8_bgr
```

The script will print the calculated address map for verification:
```
--- DDR Configuration Summary ---
  Capacity:          16GB (17179869184 bytes)
  ...
  BG Rotate Enabled: Yes
  Total Devices:     9
--- System Address Map (bit positions) ---
  offset        : [2:0] (width: 3)
  col_low       : [5:3] (width: 3)
  bg0           : [6:6] (width: 1)
  col_high      : [13:7] (width: 7)
  bank          : [15:14] (width: 2)
  bg1           : [16:16] (width: 1)
  row           : [33:17] (width: 17)
---------------------------------
```

### Example 2: 8GB, x16, 2 Ranks, No ECC

A different configuration: an 8GB system with x16 devices, a 64-bit bus, two ranks, standard address mapping (no BG Rotate), and ECC disabled. We will fill the first 4KB of memory with the pattern `A5`.

```bash
python hex2ddr.py \
    --capacity 8GB \
    --device-width 16 \
    --bus-width 64 \
    --ranks 2 \
    --no-ecc \
    --fill-addr 0x0 \
    --fill-length 4096 \
    --fill-value A5 \
    ./output_8G_x16_2R
```
In this case, a 64-bit bus requires only 4 x16 data devices. Since ECC is disabled, the script will generate 4 files per rank (`rk0.u0`...`rk0.u3` and `rk1.u0`...`rk1.u3`).

## Output File Format

The script generates multiple `.mem` files following the naming convention `rk<rank_id>.u<device_id>_r<rank_id>.mem`.

- `u0` to `u(N-1)` are the data device files.
- If ECC is enabled, `uN` is the ECC device file.

Each line in the file represents one burst transaction and has the following format (all values are in hex):

`rank bank_group bank_address row_address column_address data`

For example:
```
0 1 0 1f a0 0011223344556677
```
- `rank`: 0
- `bank_group`: 1
- `bank_address`: 0
- `row_address`: 0x1f
- `column_address`: 0xa0 (This is the burst column address, i.e., the full column address divided by the burst length)
- `data`: 64-bit data payload for that device (16 hex characters)

## Contributing

Contributions are welcome! Please feel free to submit issues and pull requests. If you have a feature suggestion or have found a bug, please let us know.

## License

This project is licensed under the [MIT License](LICENSE).