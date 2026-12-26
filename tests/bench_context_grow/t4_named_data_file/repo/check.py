import sys; sys.path.insert(0,'.')
from cfg import settings
expected = open('data/expected.txt').read().strip().split('=')[1]
assert settings.NAME == expected
