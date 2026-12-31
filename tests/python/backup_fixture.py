"""Create an older, exact backup profile for historical compatibility test cases."""
from investpilot.backup.snapshots import ALL, copy_profile
from investpilot.backup.research import RESEARCH_FILE

def previous_backup(number):
    def transfer(mode, source, destination, research_only=False):
        return copy_profile(mode, source, destination, (RESEARCH_FILE,) if research_only else ALL[:number])
    return transfer
