"""Resolve operator-selected aisle routes in the versioned factory centreline graph."""
from collections import defaultdict
import heapq
import math


def choices(spec, machine, destination):
    role=spec["roles"][machine]
    job=spec["stations"][destination]
    if job["kind"] not in role["station_types"]:
        return {}
    points=spec["nodes"]
    start=job.get("start",spec["starts"][machine])
    end=job["from"]
    graph=defaultdict(list)
    for a,b in spec["edges"]:
        weight=math.dist(points[a],points[b])
        if weight<=0 or not math.isfinite(weight):
            raise ValueError("Invalid aisle length")
        graph[a].append((b,weight))
        graph[b].append((a,weight))

    def shortest(origin,goal):
        todo=[(0,origin)];distance={origin:0};previous={}
        while todo:
            cost,here=heapq.heappop(todo)
            if cost!=distance[here]:
                continue
            if here==goal:
                sequence=[goal]
                while sequence[-1]!=origin:
                    sequence.append(previous[sequence[-1]])
                return sequence[::-1]
            for node,length in graph[here]:
                estimate=cost+length
                if estimate<distance.get(node,math.inf):
                    previous[node]=here
                    distance[node]=estimate
                    heapq.heappush(todo,(estimate,node))
        raise ValueError(f"No path from {origin} to {goal}")

    def describe(gates):
        xy=[points[k] for k in gates]
        return dict(gates=gates,xy_m=xy,metres=round(sum(math.dist(a,b) for a,b in zip(xy,xy[1:])),6))

    main=shortest(start,end)
    result={"main":describe(main)}
    if "e-entry" in main and main[-1]!="e-entry":
        # Select the closest downstream branch offered for this destination.
        branches=[node for node in main if node in spec["south_via"]]
        if branches:
            rejoin=branches[-1]
            via=spec["south_via"][rejoin]
            if via[0]!="e-entry" or via[-1]!=rejoin:
                raise ValueError("Southern aisle must connect its gates")
            path=main[:main.index("e-entry")]+via+main[main.index(rejoin)+1:]
            if len(path)!=len(set(path)):
                raise ValueError("Route doubles back through the same gate")
            result["south"]=describe(path)
    return result

