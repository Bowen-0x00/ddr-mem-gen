#!/usr/bin/env python3
# Copyright (c) 2025 Bowen

import sys
import os
import re
import argparse
import math
from ecc import calculate_ecc

class DDRConfig:
    """
    Manages DDR4 configuration and calculates address mapping.
    """
    def __init__(self, capacity_str, device_width, bus_width, burst_length, ranks, bg_rotate, ecc_enabled):
        # --- Store user-provided parameters ---
        self.capacity_str = capacity_str
        self.device_width = device_width
        self.bus_width = bus_width
        self.burst_length = burst_length
        self.ranks = ranks
        self.bg_rotate = bg_rotate
        self.ecc_enabled = ecc_enabled

        # --- Fixed DDR4 parameters ---
        self.COL_BITS_TOTAL = 10
        self.BANK_BITS = 2
        self.BANK_GROUP_BITS = 2

        # --- Calculate derived parameters ---
        self.capacity_bytes = self._parse_capacity(capacity_str)
        self.total_address_bits = int(math.log2(self.capacity_bytes))
        
        self.bus_width_bytes = self.bus_width // 8
        self.num_data_devices = self.bus_width // self.device_width
        self.num_total_devices = self.num_data_devices + 1 if self.ecc_enabled else self.num_data_devices
        
        # --- Calculate address bit widths ---
        self.offset_bits = int(math.log2(self.bus_width_bytes))
        self.burst_internal_bits = int(math.log2(self.burst_length))
        self.col_addr_bits = self.COL_BITS_TOTAL - self.burst_internal_bits
        self.rank_bits = int(math.log2(self.ranks)) if self.ranks > 1 else 0

        # --- Calculate dynamic address map ---
        self.address_map = self._calculate_address_map()
        
    def _parse_capacity(self, cap_str):
        """Parses capacity string like '16GB', '8Gb', '512MB' into bytes."""
        cap_str = cap_str.upper().strip()
        match = re.match(r'(\d+)\s*(GB|MB|KB|G|M|K)(IT|B)?', cap_str)
        if not match:
            raise ValueError(f"Invalid capacity format: {self.capacity_str}")
            
        val = int(match.group(1))
        unit = match.group(2)
        is_bit = 'IT' in cap_str or (match.group(3) is None and unit in ['G', 'M', 'K'])
        
        multipliers = {'G': 1024**3, 'M': 1024**2, 'K': 1024}
        
        total_bytes = val * multipliers[unit[0]]
        if is_bit:
            total_bytes //= 8
            
        return total_bytes

    def _calculate_address_map(self):
        """
        Calculates the bit positions for each component of the system address.
        This is the core logic for parameterization.
        """
        addr_map = {}
        current_bit = 0

        # LSBs are for byte offset within a data word
        addr_map['offset'] = {'lsb': current_bit, 'width': self.offset_bits}
        current_bit += self.offset_bits

        # Next bits are for burst transaction (internal to controller, e.g., C0-C2 for BL8)
        addr_map['col_low'] = {'lsb': current_bit, 'width': self.burst_internal_bits}
        current_bit += self.burst_internal_bits

        # --- Address mapping depends on Bank Group Rotation ---
        if self.bg_rotate:
            # BG0 is interleaved for performance (placed at the 64-byte boundary for BL8)
            addr_map['bg0'] = {'lsb': current_bit, 'width': 1}
            current_bit += 1
            
            addr_map['col_high'] = {'lsb': current_bit, 'width': self.col_addr_bits}
            current_bit += self.col_addr_bits
            
            addr_map['bank'] = {'lsb': current_bit, 'width': self.BANK_BITS}
            current_bit += self.BANK_BITS
            
            addr_map['bg1'] = {'lsb': current_bit, 'width': 1}
            current_bit += 1
        else: # Standard mapping
            addr_map['col_high'] = {'lsb': current_bit, 'width': self.col_addr_bits}
            current_bit += self.col_addr_bits
            
            addr_map['bank'] = {'lsb': current_bit, 'width': self.BANK_BITS}
            current_bit += self.BANK_BITS
            
            addr_map['bank_group'] = {'lsb': current_bit, 'width': self.BANK_GROUP_BITS}
            current_bit += self.BANK_GROUP_BITS

        # Ranks are typically at the higher address bits
        if self.rank_bits > 0:
            addr_map['rank'] = {'lsb': current_bit, 'width': self.rank_bits}
            current_bit += self.rank_bits
            
        # The remaining MSBs are for the row address
        row_bits = self.total_address_bits - current_bit
        addr_map['row'] = {'lsb': current_bit, 'width': row_bits}
        
        return addr_map

    def _get_bits(self, address, component_name):
        """Extracts a field from an address using the calculated map."""
        if component_name not in self.address_map:
            return 0
        comp_map = self.address_map[component_name]
        mask = (1 << comp_map['width']) - 1
        return (address >> comp_map['lsb']) & mask

    def decompose_address(self, system_address):
        """
        Decomposes a system address into its physical DDR components based on the dynamic map.
        """
        if system_address.bit_length() > self.total_address_bits:
            print(f"Warning: Address {hex(system_address)} is wider than configured "
                  f"{self.total_address_bits} bits and will be truncated.")

        row = self._get_bits(system_address, 'row')
        rank = self._get_bits(system_address, 'rank')
        
        if self.bg_rotate:
            bg0 = self._get_bits(system_address, 'bg0')
            bg1 = self._get_bits(system_address, 'bg1')
            bank = self._get_bits(system_address, 'bank')
        else:
            bank_group_val = self._get_bits(system_address, 'bank_group')
            bg0 = bank_group_val & 1
            bg1 = (bank_group_val >> 1) & 1
            bank = self._get_bits(system_address, 'bank')

        col_low = self._get_bits(system_address, 'col_low')
        col_high = self._get_bits(system_address, 'col_high')
        
        # Reconstruct the full 10-bit column address
        column = (col_high << self.burst_internal_bits) | col_low
        
        return {
            'rank': rank,
            'row': row,
            'bg1': bg1,
            'bg0': bg0,
            'bank': bank,
            'col': column # This is the full column address
        }
        
    def display(self):
        """Prints a summary of the DDR configuration."""
        print("--- DDR Configuration Summary ---")
        print(f"  Capacity:          {self.capacity_str} ({self.capacity_bytes} bytes)")
        print(f"  Device/Bus Width:  x{self.device_width} / {self.bus_width}-bit")
        print(f"  Ranks:             {self.ranks}")
        print(f"  Burst Length (BL): {self.burst_length}")
        print(f"  ECC Enabled:       {'Yes' if self.ecc_enabled else 'No'}")
        print(f"  BG Rotate Enabled: {'Yes' if self.bg_rotate else 'No'}")
        print(f"  Data Devices:      {self.num_data_devices}")
        print(f"  Total Devices:     {self.num_total_devices}")
        print("\n--- System Address Map (bit positions) ---")
        for name, spec in sorted(self.address_map.items(), key=lambda item: item[1]['lsb']):
             msb = spec['lsb'] + spec['width'] - 1
             print(f"  {name:<12}: [{msb}:{spec['lsb']}] (width: {spec['width']})")
        print("-" * 33)


def main():
    parser = argparse.ArgumentParser(
        description="Generate DDR memory files (including ECC) from hex input or by filling a memory region. The script is parameterized for various DDR4 configurations.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    # --- DDR Configuration Arguments ---
    config_group = parser.add_argument_group('DDR Configuration Parameters')
    config_group.add_argument('--capacity', type=str, default="16GB", help="Total DDR capacity, e.g., '16GB', '8Gb', '512MB'. Default: 16GB")
    config_group.add_argument('--device-width', type=int, default=8, choices=[4, 8, 16], help="Width of each DDR device (x4, x8, x16). Default: 8")
    config_group.add_argument('--bus-width', type=int, default=64, choices=[16, 32, 64, 72], help="Width of the data bus. Default: 64")
    config_group.add_argument('--bl', type=int, default=8, choices=[8], help="Burst Length (only BL8 is typical for DDR4). Default: 8")
    config_group.add_argument('--ranks', type=int, default=1, help="Number of ranks. Default: 1")
    config_group.add_argument('--bg-rotate', action='store_true', help="Enable Bank Group Rotate addressing scheme.")
    config_group.add_argument('--no-ecc', action='store_false', dest='ecc', default=True, help="Disable ECC generation.")

    # --- Data Source Arguments ---
    data_group = parser.add_argument_group('Data Source Parameters')
    data_group.add_argument("--input-file", dest="input_file", default=None, help="Path to the input hex file (optional if fill parameters are used).")
    data_group.add_argument("--start-addr", dest="start_addr", default="0x0", help="Starting system address for the hex file data. Default: '0x0'.")
    data_group.add_argument("--fill-addr", dest="fill_addr", default=None, help="Optional: Starting address for the memory fill.")
    data_group.add_argument("--fill-length", dest="fill_length", default=None, help="Optional: Length of the memory region to fill, in bytes.")
    data_group.add_argument("--fill-value", dest="fill_value", default="00", help="Optional: Hex value to fill the region with (will be repeated to form a 64-bit word).")

    # --- Output Arguments ---
    parser.add_argument("folder", type=str, help="Output folder for the generated .mem files.")

    args = parser.parse_args()
    
    # --- Create DDR Config ---
    try:
        config = DDRConfig(
            capacity_str=args.capacity,
            device_width=args.device_width,
            bus_width=args.bus_width,
            burst_length=args.bl,
            ranks=args.ranks,
            bg_rotate=args.bg_rotate,
            ecc_enabled=args.ecc
        )
        config.display()
    except (ValueError, KeyError) as e:
        print(f"Error in DDR Configuration: {e}", file=sys.stderr)
        sys.exit(1)


    # --- Validate Data Source ---
    if args.input_file is None and args.fill_addr is None:
        parser.error("You must provide an input file or use the --fill-addr/--fill-length options.")
    if (args.fill_addr and not args.fill_length) or (not args.fill_addr and args.fill_length):
        parser.error("--fill-addr and --fill-length must be used together.")

    # --- Prepare Output Files ---
    os.makedirs(args.folder, exist_ok=True)
    ALL_OUTPUT_FILES = []
    # Loop through ranks and devices to create all necessary output files
    for r in range(config.ranks):
        for u in range(config.num_total_devices):
            fname = os.path.join(args.folder, f"rk{r}.u{u}_r{r}.mem")
            ALL_OUTPUT_FILES.append(fname)
            try:
                if os.path.exists(fname): os.remove(fname)
            except OSError as e:
                print(f"Warning: Could not remove existing file {fname}: {e}")

    # --- Memory Map Loading ---
    memory_map = {}
    word_hex_len = config.bus_width // 4

    # Stage 1: Fill specified memory region
    if args.fill_addr and args.fill_length:
        fill_start = int(args.fill_addr, 16)
        fill_len = int(args.fill_length, 0)
        val_str = args.fill_value.replace("0x", "")
        if not val_str: val_str = "00"
        fill_data_word = (val_str * (word_hex_len // len(val_str) + 1))[:word_hex_len].upper()
        
        print(f"Filling memory from {hex(fill_start)} for {fill_len} bytes with 0x{fill_data_word}...")
        for offset in range(0, fill_len, config.bus_width_bytes):
            addr = fill_start + offset
            memory_map[addr] = fill_data_word

    # Stage 2: Load data from input file
    if args.input_file:
        file_start_addr = int(args.start_addr, 16)
        current_addr = file_start_addr
        print(f"Reading data from '{args.input_file}' starting at address {hex(file_start_addr)}...")
        try:
            with open(args.input_file, 'r') as fi:
                for line in fi:
                    line = line.strip()
                    if not line: continue
                    data = line.ljust(word_hex_len, '0')[:word_hex_len].upper()
                    memory_map[current_addr] = data
                    current_addr += config.bus_width_bytes
        except IOError as e:
            print(f"Error: Can't open {args.input_file}: {e}")
            sys.exit(1)

    if not memory_map:
        print("No data to process. Exiting.")
        sys.exit(0)

    # --- Stage 3: Process memory map and write to files ---
    min_addr = min(memory_map.keys())
    max_addr = max(memory_map.keys())
    print(f"Writing data to output files for address range {hex(min_addr)} to {hex(max_addr)}...")
    
    # Open all output files in a dictionary for easy access
    # Format: fos[rank][device_unit]
    fos = {r: [open(os.path.join(args.folder, f"rk{r}.u{u}_r{r}.mem"), "a") for u in range(config.num_total_devices)] for r in range(config.ranks)}

    burst_size_bytes = config.bus_width_bytes * config.burst_length
    
    # Iterate through the address space, one burst at a time
    # Address must be aligned to the start of a burst
    start_addr = (min_addr // burst_size_bytes) * burst_size_bytes
    end_addr = max_addr

    for burst_start_addr in range(start_addr, end_addr + 1, burst_size_bytes):
        # Decompose the address of the START of the burst to get physical location
        components = config.decompose_address(burst_start_addr)
        
        # The column address for the command is the burst address
        phy_rank = components['rank']
        phy_row = components['row']
        phy_bank = components['bank']
        phy_bg = (components['bg1'] << 1) | components['bg0']
        phy_col_burst = components['col']

        # Buffers for accumulating data for the entire burst
        output_data_banks = [""] * config.num_data_devices
        output_ecc_bank = ""

        # Collect all data words within this burst
        for i in range(config.burst_length):
            addr = burst_start_addr + (i * config.bus_width_bytes)
            data_word = memory_map.get(addr, "0" * word_hex_len)
            
            # Calculate ECC if enabled (assuming 64-bit bus for now)
            ecc_hex_byte = ""
            if config.ecc_enabled:
                if config.bus_width == 64:
                    ecc_hex_byte = calculate_ecc(data_word)
                else:
                    # Placeholder for other bus widths
                    print(f"Warning: ECC calculation not implemented for bus width {config.bus_width}. Using 00.", file=sys.stderr)
                    ecc_hex_byte = "00"

            # Split data word into bytes for each device
            parts = re.findall('..', data_word)
            parts.reverse() # LSB byte goes to Device 0

            for dev in range(config.num_data_devices):
                output_data_banks[dev] = parts[dev] + output_data_banks[dev]

            if config.ecc_enabled:
                output_ecc_bank = ecc_hex_byte + output_ecc_bank

        # Write the complete burst data to the appropriate files
        fo_rank = fos[phy_rank]
        
        for dev in range(config.num_data_devices):
            fo_rank[dev].write(f"{phy_rank:x} {phy_bg:x} {phy_bank:x} "
                               f"{phy_row:x} {phy_col_burst:x} {output_data_banks[dev]}\n")
        
        if config.ecc_enabled:
            # The last file in the list for this rank is the ECC file
            fo_rank[-1].write(f"{phy_rank:x} {phy_bg:x} {phy_bank:x} "
                              f"{phy_row:x} {phy_col_burst:x} {output_ecc_bank}\n")


    # --- Cleanup ---
    for r in range(config.ranks):
        for fo in fos[r]:
            fo.close()
                  
    print("\nScript finished successfully.")


if __name__ == "__main__":
    main()