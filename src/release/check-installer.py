"""Only the installer booting the old OS needs an unmodified legacy image tree."""
from pathlib import Path
import runpy
import sys

fingerprint = runpy.run_path(str(Path(__file__).with_name('inputs.py')))['fingerprint']
tree = Path(sys.argv[1]).resolve(strict=True)
if fingerprint(tree) != '5a63dd908a7d4c01a0ffd3bf9f53c73545afbe6d5a2d5f5e451f09a05dfa28db':
    sys.exit('Installer tree differs from verified historical base')
