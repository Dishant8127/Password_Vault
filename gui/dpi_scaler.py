import os

# In PyQt6, high DPI scaling is native.
# We can just return the values as-is to maintain compatibility with existing code during migration.
SCALE_FACTOR = 1.0

def scale(value):
    return int(value)

def scale_tuple(*args):
    return tuple(int(val) for val in args)
