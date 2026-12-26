import sys; sys.path.insert(0,'.')
from core.engine import clamp
assert clamp(50) == 10 and clamp(3) == 3
