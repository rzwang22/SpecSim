from pathlib import Path
import json, sys
from .bounds import certificate, witness
from .matrix import evaluate
from .gaps import sample
from specsim.outcomes import outcomes


def main(dest):
    print("cut", outcomes(sample()[0]))
    c = certificate("R", "S08", 4902)
    for t in (37, 38):
        print("S08", t, witness(c, t, dest))
    masks = json.loads(Path("results/E015/masks.json").read_bytes())
    for r, w in (("A", 0), ("mask", masks["3000"]["mask"])):
        v = evaluate((0, 3000, "equal", "S02", 0, r), w, dest)
        print("S02", r, v["modes"], v["drain"], v["ok"])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
