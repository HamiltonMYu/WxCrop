"""Exact dynamic program for registered finite binary-area models, N <= 12.

The independent exhaustive oracle is in research/, outside this implementation.
These are bounds on a represented scenario, not a calibrated crop damage model.
"""
from fractions import Fraction


def finite_bounds(observation):
    weights = tuple(Fraction(str(x)) for x in observation["weights"])
    constraints = observation["constraints"]
    n = len(weights)
    if not 0 < n <= 12:
        return {"status": "U", "reason": "unsupported_atom_count"}
    for c in constraints:
        if len(c["indices"]) != len(set(c["indices"])) or any(type(i) is not int or i < 0 or i >= n for i in c["indices"]):
            return {"status": "U", "reason": "invalid_constraint"}
        if type(c["total"]) is not int or not 0 <= c["total"] <= len(c["indices"]):
            return {"status": "U", "reason": "empty_world_conflict"}
    target = tuple(c["total"] for c in constraints)
    offset = Fraction(str(observation.get("offset", 0)))
    states = {tuple(0 for c in constraints): (offset,offset,(),())}
    states_visited = 1
    for i,weight in enumerate(weights):
        next_states = {}
        for state,(lo,hi,lw,hw) in states.items():
            for bit in (0,1):
                key = tuple(v + (bit if i in c["indices"] else 0) for v,c in zip(state,constraints))
                if any(v > t for v,t in zip(key,target)):
                    continue
                candidate = (lo+bit*weight,hi+bit*weight,lw+(bit,),hw+(bit,))
                old = next_states.get(key)
                if old:
                    candidate = (min(old[0],candidate[0]),max(old[1],candidate[1]),
                                 old[2] if old[0] <= candidate[0] else candidate[2],
                                 old[3] if old[1] >= candidate[1] else candidate[3])
                next_states[key] = candidate
        states = next_states
        states_visited += len(states)
    if target not in states:
        return {"status": "U", "reason": "empty_world_conflict", "states_visited": states_visited}
    lo,hi,lw,hw = states[target]
    return {"status": "V", "lower": str(lo), "upper": str(hi), "lower_witness": lw,
            "upper_witness": hw, "states_visited": states_visited,
            "assurance": "finite_binary_area_exact_dp", "physical_validity": "not_established"}
