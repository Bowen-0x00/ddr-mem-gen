# ecc.py
# ECC Calculation Module

# The COMPLETE and CORRECT Parity Matrix, derived directly from the
# Syndrome Table provided in the Cadence DDR controller documentation.
# The value at index `i` is the syndrome for a single-bit error in `Data[i]`.
CORRECT_PARITY_MATRIX = [
    # Data[0] to Data[15]
    0xf4, 0xf1, 0xec, 0xea, 0xe9, 0xe6, 0xe5, 0xe3,
    0xdc, 0xda, 0xd9, 0xd6, 0xd5, 0xd3, 0xce, 0xcb,
    # Data[16] to Data[31]
    0xb5, 0xb0, 0xad, 0xab, 0xa8, 0xa7, 0xa4, 0xa2,
    0x9d, 0x9b, 0x98, 0x97, 0x94, 0x92, 0x8f, 0x8a,
    # Data[32] to Data[47]
    0x75, 0x70, 0x6d, 0x6b, 0x68, 0x67, 0x64, 0x62,
    0x5e, 0x5b, 0x58, 0x57, 0x54, 0x52, 0x4f, 0x4a,
    # Data[48] to Data[63]
    0x34, 0x31, 0x2c, 0x2a, 0x29, 0x26, 0x25, 0x23,
    0x1c, 0x1a, 0x19, 0x16, 0x15, 0x13, 0x0e, 0x0b
]

# The fixed XOR offset, verified from the (data=0, ecc=0x22) case.
ECC_OFFSET = 0x22

def calculate_ecc(data_hex: str) -> str:
    """
    Calculates the 8-bit ECC for a 64-bit data word.

    Args:
        data_hex: A 16-character hexadecimal string representing the 64-bit data.

    Returns:
        A 2-character hexadecimal string for the calculated 8-bit ECC.
    """
    if not isinstance(data_hex, str) or len(data_hex) != 16:
        raise ValueError("Input must be a 16-character hex string.")

    try:
        data_int = int(data_hex, 16)
    except ValueError:
        raise ValueError("Input string is not a valid hexadecimal number.")

    base_ecc = 0
    for i in range(64):
        if (data_int >> i) & 1:
            base_ecc ^= CORRECT_PARITY_MATRIX[i]

    final_ecc = base_ecc ^ ECC_OFFSET

    return f"{final_ecc:02x}"