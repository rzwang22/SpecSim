"""Wide branching case, CPU wall time only."""

import json
from time import perf_counter_ns
from specsim.budget import Offer, Option
from specsim.forest import Forest, MemberTime, select
from specsim.policy import Node
from specsim.pricing import Prices
from specsim.shape import Tariff


def benchmark():
    nodes = tuple(
        Option(Node(str(i), "A", chr(0x4E00 + i), chr(0x4E00 + i), None, "D", 1), 3) for i in range(256)
    )
    view = Forest(
        33,
        (Offer("A", 0, "", 2, 1, "D", 33, 0, 0, nodes),),
        0,
        2,
        (MemberTime("A", 0, 0, 7, 1, 0, True),),
    )
    price = Prices(2, 0, 0, Tariff("fixed", 5))
    stats = {}
    start = perf_counter_ns()
    picks, trace = select("deadline_tree", view, price, stats=stats)
    elapsed = perf_counter_ns() - start
    assert len(trace["choices"]) == 33 and len(picks) == 32 and picks[-1].option.node == nodes[31].node
    return dict(stats, width=len(nodes), k=len(picks), selection_wall_ns=elapsed)


if __name__ == "__main__":
    print(json.dumps(benchmark()))
