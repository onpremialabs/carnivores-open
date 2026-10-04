"""New dinosaurs and weapons for Carnivores 2 from an image, with TRELLIS 2.

image --(trellis.generate)--> .glb --(convert.make_dino / make_weapon)--> .CAR
--(project.Project.add_species / add_weapon)--> HUNTDAT and _RES.TXT
"""
import os
import sys

# carfile.py lives in tools/, next to this package
_TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
