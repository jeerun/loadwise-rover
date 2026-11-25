"""Crop three machine selectors from the registered native UHD shutters."""
from pathlib import Path
from PIL import Image

FOLDER=Path(__file__).resolve().parents[1]/"results/endurance-review/mixed-floor"
# Bounds in the full 3840 x 2160 optical images. Keep both the tires and handling tooling.
CROPS={"forklift":("fork.jpg",(650,235,3080,2040)),
       "endurance":("floor.jpg",(2225,318,3455,1130)),
       "scout":("floor.jpg",(1180,785,2480,1970))}
if __name__=="__main__":
    for name,(source,box) in CROPS.items():
        with Image.open(FOLDER/source) as original:
            if original.size!=(3840,2160):raise ValueError("Expected a native UHD camera")
            cut=original.crop(box);cut.thumbnail((256,192),Image.Resampling.LANCZOS)
            cut.save(FOLDER/"orbit"/(name+"-selector.jpg"),quality=89)

