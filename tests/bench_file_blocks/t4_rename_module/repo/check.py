import os, sys; sys.path.insert(0,'.')
assert not os.path.exists('src/old_name.py')
from src.main import OUT
assert OUT == 'hi'
