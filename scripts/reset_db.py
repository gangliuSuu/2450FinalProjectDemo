import os
DB='mhims.db'
if os.path.exists(DB):
    os.remove(DB)
    print('Removed', DB)
else:
    print('No DB file to remove.')
