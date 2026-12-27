"""Primary chat protocol entry; implementation travels with the standalone runtime."""
import sys
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent/'runtime'))
from protocol_bridge import *
if __name__ == '__main__':
    main()
