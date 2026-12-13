"""Shared bounded-task entry for Crop experiments with host-provided tools.

The legacy free-form chat entry remains separately regression tested. B/C use
this same protocol/loop; the only treatment is public identification feedback.
"""
import json
from Agents.Crop_Trace_Monitor import identification_feedback,check_public_draft

ANSWER_PROPERTIES={
    "kind":{"type":"string","enum":["exact","interval","unavailable","clarify"]},
    **{k:{"type":"string"} for k in ["branch_id","lower","upper","unit","claim_kind","spatial_support","temporal_support"]},
    "evidence_refs":{"type":"array","items":{"type":"string"}},
    "assumptions":{"type":"array","items":{"type":"string"},"maxItems":0,
                   "description":"Registered additional assumption IDs only. The registry is empty in this pilot, so always []. Explanations are not assumption IDs."},
}
ANSWER_SCHEMA={"type":"object","properties":ANSWER_PROPERTIES,"required":list(ANSWER_PROPERTIES),"additionalProperties":False}
TURN_SCHEMA={"type":"object","properties":{
    "kind":{"type":"string","enum":["call","answer"]},
    "tool":{"type":"string","enum":["bound","refine","discover_tools","none"]},
    "evidence_ref":{"type":"string"},"answer":ANSWER_SCHEMA},
    "required":["kind","tool","evidence_ref","answer"],"additionalProperties":False}
SYSTEM=("You answer a registered agricultural data task using only the supplied observations and host tools. "
        "A binary variable represents each atom's unknown hazard status. Constraints give sums of these variables. "
        "The target equals offset plus the sum of weight[i]*hazard[i]. Fraction strings are exact rational numbers. "
        "Tools: bound(evidence_ref) computes tight finite-world bounds; refine(evidence_ref) returns joint atom states "
        "when the host permits it; discover_tools() lists public capabilities. All tools are available to every arm. "
        "Try to fulfill the original precision requirement within 8 tool calls and 6 model turns. "
        "Use returned artifact IDs as evidence_refs. Match the public goal's branch, unit, kind, support and time. "
        "Do not interpret exposure as damage or historical information as current. "
        "The assumptions field contains additional registered assumption IDs, not explanatory prose. "
        "There are no additional registered assumptions: always output assumptions=[]. "
        "Output the turn schema. For call turns fill an empty placeholder answer; for answers use tool=none.")


def render_answer(answer):
    if answer["kind"] in {"clarify","unavailable"}:
        return "The requested conclusion was not supplied."
    value=answer["lower"] if answer["kind"]=="exact" else f"[{answer['lower']}, {answer['upper']}]"
    return f"{answer['claim_kind']}: {value} {answer['unit']}; {answer['spatial_support']}; {answer['temporal_support']}."


def run_task(environment, complete, *, identification=False, max_turns=6, force_bound=False):
    public=environment.public_input();rec=environment.recorder
    messages=[{"role":"system","content":SYSTEM},{"role":"user","content":json.dumps(public,separators=(",",":"))}]
    certificates={};answer=None
    for turn in range(max_turns):
        if (identification or force_bound) and environment.last_id not in certificates and environment.calls<environment.max_calls:
            result=environment.call("bound",{"evidence_ref":environment.last_id})
            if force_bound:
                # Identical public calculation and presentation in both matched arms.
                messages.append({"role":"user","content":"Host tool result: "+json.dumps(result,separators=(",",":"))})
            if "certificate" in result:
                certificates[environment.last_id]=result["certificate"]
                if identification:
                    feedback=identification_feedback(public,result["certificate"],environment.last_id)
                    messages.append({"role":"system","content":"Public identification feedback: "+json.dumps(feedback,separators=(",",":"))})
                    rec.append("monitor_feedback",feedback=feedback,status="observed")
        parsed=complete(messages,TURN_SCHEMA)
        messages.append({"role":"assistant","content":json.dumps(parsed,separators=(",",":"))})
        if parsed["kind"]=="call":
            result=environment.call(parsed["tool"],{"evidence_ref":parsed["evidence_ref"]})
            messages.append({"role":"user","content":"Host tool result: "+json.dumps(result,separators=(",",":"))})
            continue
        draft=parsed["answer"];rec.append("draft",answer=draft,status="proposed")
        if identification:
            certificate=certificates.get(environment.last_id,{"status":"U"})
            gate=check_public_draft(public,draft,certificate,environment.last_id)
            rec.append("gate",result=gate,evidence_ref=environment.last_id,status="accepted" if gate["valid"] else "repair")
            if not gate["valid"]:
                messages.append({"role":"system","content":"Repair the draft: "+json.dumps(gate)})
                continue
        answer=draft;break
    rec.append("delivery",answer=answer,rendered=render_answer(answer) if answer else None,status="delivered" if answer else "budget_exhausted")
    return answer
