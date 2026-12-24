"""Start Laze without a terminal window. laze.cmd runs this."""
import subprocess
import sys

import agent.main  # noqa: F401  a broken install fails here, where laze.cmd's window shows it

# The same python.exe, hidden. The firewall rule names it, so pythonw.exe would be blocked.
subprocess.Popen([sys.executable, "-m", "agent.main", *sys.argv[1:]],
                 creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
