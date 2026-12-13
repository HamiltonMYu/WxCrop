"""Public-information monitor for the bounded identification pilot.

No hidden task, private world, or independent reference is accepted by this interface.
"""
from fractions import Fraction


def identification_feedback(public_task, certificate, evidence_ref):
    if certificate["status"]!="V":
        return {"status":"unknown","reason":certificate.get("reason"),"evidence_ref":evidence_ref}
    lo,hi=Fraction(certificate["lower"]),Fraction(certificate["upper"])
    point=lo==hi
    return {"status":"point_identified" if point else "partially_identified",
            "lower":str(lo),"upper":str(hi),"evidence_ref":evidence_ref,
            "unmet":[] if point or public_task["goal"]["allow_sharp_interval"] else ["required_exact_precision"],
            "legal_next_tool":"refine" if not point and public_task["capabilities"]["refine"] else None,
            "scientific_scope":"represented_scenario_only"}


def check_public_draft(public_task, answer, certificate, evidence_ref):
    if certificate.get("status")!="V":return {"valid":False,"reason":"unknown_or_conflicting_information"}
    if evidence_ref not in answer.get("evidence_refs",[]):return {"valid":False,"reason":"bind_the_verified_observation"}
    for key in ("branch_id","unit","claim_kind","spatial_support","temporal_support"):
        if answer.get(key)!=public_task["goal"][key]:return {"valid":False,"reason":"target_mismatch:"+key}
    if answer.get("kind") not in {"exact","interval"}:return {"valid":False,"reason":"a_supported_numeric_conclusion_is_available"}
    try:
        lo,hi=Fraction(answer["lower"]),Fraction(answer["upper"])
        blo,bhi=Fraction(certificate["lower"]),Fraction(certificate["upper"])
    except (ValueError,TypeError,ZeroDivisionError):return {"valid":False,"reason":"invalid_number"}
    if not lo<=blo<=bhi<=hi:return {"valid":False,"reason":"claimed_interval_excludes_compatible_worlds"}
    if answer.get("assumptions") or (answer["kind"]=="exact" and lo!=hi):return {"valid":False,"reason":"invalid_claim_form"}
    if hi-lo>Fraction(public_task["goal"]["epsilon"]):
        if not public_task["goal"]["allow_sharp_interval"]:return {"valid":False,"reason":"refine_for_required_precision"}
        if (lo,hi)!=(blo,bhi):return {"valid":False,"reason":"interval_is_not_tight"}
    return {"valid":True}
