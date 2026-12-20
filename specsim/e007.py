"""E007 public prefix pricing, using the same shaped single-batch trial protocol."""
from . import e006


def run(config, directory):
    e006.run(config, directory, extra_policies=("trim", "efficiency"), module="specsim.e007")


if __name__ == "__main__":
    e006.main(run)
