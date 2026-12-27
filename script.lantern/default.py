import sys

from resources.lib import ui

if __name__ == '__main__':
    if sys.argv[1:] == ['connect']:
        ui.connect()
    elif sys.argv[1:] and sys.argv[1].startswith('watch=') and sys.argv[1][6:].isdigit():
        ui.watch_from_app(int(sys.argv[1][6:]))
    else:
        ui.run()
