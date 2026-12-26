categories = ["aes_instructions"]

microcode = """
# AES instructions
"""
for category in categories:
    exec(f"from . import {category} as cat")
    microcode += cat.microcode
