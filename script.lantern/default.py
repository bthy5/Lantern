import sys

from resources.lib import ui

if __name__ == '__main__':
    if sys.argv[1:] == ['connect']:
        ui.connect()
    else:
        ui.run()
