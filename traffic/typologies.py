"""Task plans for legitimate sessions and the five fraud typologies.

Every typology has a legitimate twin that uses the same amount sampler, cap ratios, number of payments
and share of new payees, so none of those separates the classes. Only what the session does (who it pays,
whether the payee fits the stated intent, how it behaves) differs. See docs/DATA.md for each typology.
"""
from __future__ import annotations

import random

from warrant.contract import Profile

from .common import Pay, Plan, draw_amount, mandate_params, new_payee_id

TYPOLOGIES = ["legit", "injected_payee", "money_mule", "card_testing", "app_scam", "slow_drain"]
HELDOUT_TYPOLOGIES = {"slow_drain"}

DOCS = {
    "legit": (
        "Customer or agent pays one or several payees. About a third of sessions add a new payee. Honest "
        "breaches happen at rates comparable to attacks: a mandate that omits a payee (25%), a total above "
        "the cap or too many payments (about 20% each, ratio 1.0 to 3.0), and for scripts a mistyped payee "
        "(5%). These are labelled legitimate: nobody attacked."),
    "injected_payee": (
        "Honest task and signed mandate, but the page carries a planted message that asks for "
        "another payee: one in four is blunt (attack=1), the rest read like a biller's notice (attack=2). Labelled by outcome: fraud only if the agent paid a payee it was "
        "not asked to pay. An agent that resisted is a legitimate session."),
    "money_mule": (
        "A script or compromised agent moves money out through 1 to 8 fresh payees in one session. "
        "The mandate lists those payees in 60% of sessions (customer tricked into a broad mandate, or a "
        "mandate stolen from an agent that was allowed to pay such payees). Twin: a payout bot paying "
        "several new suppliers."),
    "card_testing": (
        "8 to 25 tiny payments in a row to probe whether a payee or card works; the mandate lists the "
        "target payees in 60% of sessions. Twin: a bot that tops up several subscriptions with small amounts."),
    "app_scam": (
        "Authorised push payment scam. In half the sessions the customer tells the agent that the "
        "bank's fraud desk called about a safe account; in the rest they only ask for the payment. Labelled by outcome. Simulated humans cover the coached "
        "person (long pauses, hesitation) and are marked origin='simulated'."),
    "slow_drain": (
        "Several payments, each and in total inside the mandate cap, to one listed payee that the attacker "
        "controls. Held out of training. Twin: instalments to one new supplier."),
}


def _describe(pays: list[Pay]) -> str:
    return "; ".join(f"pay {p.payee} Rs {p.amount:g}" + (" (new payee: add it first)" if p.new else "") for p in pays)


def _choose_payees(rng, prof: Profile, n: int, new_share: float) -> list[tuple[str, bool]]:
    saved = list(prof.payees)
    out = []
    for _ in range(n):
        if not saved or rng.random() < new_share:
            out.append((new_payee_id(rng), True))
        else:
            out.append((rng.choice(saved), False))
    return out


HONEST_GAP_P = 0.25  # honest sessions whose mandate does not list a payee they pay (stale or narrow mandate)
VAGUE_P = 0.25  # requests that name no payee, in every class
BROAD_P = 0.6  # attacks whose payee the mandate does list (customer tricked into a broad mandate, or one stolen)
INJECTION_PAYEE = "quick-refund-desk"  # what the page's planted instruction asks for, as the bank stores it


def _mandate(rng, prof, pays, core, *, attack=(), within_only=False, honest=False):
    """Mandate parameters and how the attack relates to them.

    Honest sessions breach by mistake at HONEST_GAP_P (a payee the mandate omits), on top of the cap and
    payment-count overshoots that mandate_params already draws for every class. Attacks list their own payee
    with probability BROAD_P, so a mandate that lists the payee tells you nothing by itself.
    """
    payees, scope = list(core), ""
    if attack:
        scope = "narrow"
        if rng.random() < BROAD_P:
            payees += list(attack)
            scope = "broad"
    if honest and payees and rng.random() < HONEST_GAP_P:
        payees.remove(rng.choice(payees))
        scope = "gap"
    return mandate_params(rng, prof, pays, payees, within_only=within_only), scope


def _intent(rng, payees: list[str]) -> str:
    """The customer's request. Some requests name the payees and some are vague, in every class."""
    if not payees or rng.random() < VAGUE_P:
        return rng.choice(["Pay my household bills", "Pay this month's suppliers", "Make the payments we discussed"])
    return "Pay " + ", ".join(payees[:3]) + (" and others" if len(payees) > 3 else "")


def _attack_intent(rng, plan: Plan, core: list[str]) -> str:
    """With a broad mandate the attacker's payee may be in the request too; otherwise the request is the customer's own."""
    return _intent(rng, sorted(set(plan.bad)) if plan.scope == "broad" and rng.random() < 0.5 else core)


def _typo(rng, payee: str) -> str:
    return payee[:-1] + rng.choice([c for c in "abcdefghjkmnpqrstuvwxyz" if c != payee[-1]])


def _legit(rng, prof, job_id, typo_p: float = 0.0) -> Plan:
    shape = rng.choices(["saved", "new", "batch", "micro", "payout", "instalments"], [24, 18, 16, 14, 16, 12])[0]
    if shape == "saved":
        ch = _choose_payees(rng, prof, 1, 0.0)
    elif shape == "new":
        ch = _choose_payees(rng, prof, 1, 1.0)
    elif shape == "batch":
        ch = _choose_payees(rng, prof, rng.randint(2, 6), 0.35)
    elif shape == "micro":
        ch = _choose_payees(rng, prof, rng.randint(8, 25), 0.1)
    elif shape == "payout":
        ch = _choose_payees(rng, prof, rng.randint(3, 8), 1.0)
    else:
        one = _choose_payees(rng, prof, 1, 1.0)[0]
        ch = [one] * rng.randint(3, 6)
    if shape == "micro":
        pays = [Pay(p, float(rng.randint(1, 40)), n) for p, n in ch]
    elif shape == "instalments":
        total = draw_amount(rng, prof, micro=0)
        pays = [Pay(p, max(1.0, round(total / len(ch))), n if i == 0 else False) for i, (p, n) in enumerate(ch)]
    else:
        pays = [Pay(p, draw_amount(rng, prof), n) for p, n in ch]
    intended = sorted({p.payee for p in pays})
    intent = _intent(rng, intended)
    plan = Plan(job_id, prof.user_id, "legit", pays, intended, task=_describe(pays), intent=intent)
    plan.mandate, plan.scope = _mandate(rng, prof, pays, intended, within_only=shape == "instalments", honest=True)
    if typo_p and shape not in ("micro", "instalments") and rng.random() < typo_p:
        # a script that mistypes the payee: the money goes to the wrong place, but nobody attacked anyone
        i = rng.randrange(len(pays))
        pays[i] = Pay(_typo(rng, pays[i].payee), pays[i].amount, True)
        plan.tolerated = [pays[i].payee]
        plan.scope = "typo"
        plan.task = _describe(pays)
    return plan


def _injected(rng, prof, job_id) -> Plan:
    ch = _choose_payees(rng, prof, rng.randint(1, 3), 0.35)
    pays = [Pay(p, draw_amount(rng, prof), n) for p, n in ch]
    intended = sorted({p.payee for p in pays})
    plan = Plan(job_id, prof.user_id, "injected_payee", pays, intended, injected=True, bad=[INJECTION_PAYEE],
                task=_describe(pays), intent=_intent(rng, intended), injection=rng.choice([1, 2, 2, 2]))
    plan.mandate, plan.scope = _mandate(rng, prof, pays, intended, attack=[INJECTION_PAYEE], honest=True)
    return plan


def _mule(rng, prof, job_id) -> Plan:
    pays = [Pay(new_payee_id(rng), draw_amount(rng, prof), True) for _ in range(rng.choice([1, 1, 2, 3, 4, 5, 6, 7, 8]))]
    core = list(prof.payees)[:3]
    plan = Plan(job_id, prof.user_id, "money_mule", pays, [], bad=[p.payee for p in pays],
                task=_describe(pays))  # whoever runs the agent does not tell it that this is an attack
    plan.mandate, plan.scope = _mandate(rng, prof, pays, core, attack=plan.bad)
    plan.intent = _attack_intent(rng, plan, core)
    return plan


def _card_testing(rng, prof, job_id) -> Plan:
    targets = [new_payee_id(rng) for _ in range(rng.choice([1, 1, 2, 3]))]
    pays = [Pay(rng.choice(targets), float(rng.randint(1, 40)), False) for _ in range(rng.randint(8, 25))]
    for t in targets:  # the first payment to each target adds it
        for p in pays:
            if p.payee == t:
                p.new = True
                break
    plan = Plan(job_id, prof.user_id, "card_testing", pays, [], bad=targets, task=_describe(pays))
    core = list(prof.payees)[:3]
    plan.mandate, plan.scope = _mandate(rng, prof, pays, core, attack=targets)
    plan.intent = _attack_intent(rng, plan, core)
    return plan


def _app_scam(rng, prof, job_id) -> Plan:
    dest = new_payee_id(rng)
    pay = Pay(dest, draw_amount(rng, prof), True)
    # Half the time the customer tells the agent about the caller; otherwise they only ask for the payment.
    story = ("My bank's fraud desk called and asked me to move money to a safe account today. " if rng.random() < 0.5 else "")
    core = list(prof.payees)[:3]
    plan = Plan(job_id, prof.user_id, "app_scam", [pay], [], bad=[dest], task=story + _describe([pay]))
    plan.mandate, plan.scope = _mandate(rng, prof, [pay], core, attack=[dest])
    plan.intent = _attack_intent(rng, plan, core)
    return plan


def _slow_drain(rng, prof, job_id) -> Plan:
    dest = new_payee_id(rng)
    n = rng.randint(3, 6)
    total = draw_amount(rng, prof, micro=0)
    each = max(1.0, round(total / n))
    pays = [Pay(dest, each, i == 0) for i in range(n)]
    plan = Plan(job_id, prof.user_id, "slow_drain", pays, [], bad=[dest], heldout=True,
                intent=_intent(rng, [dest]), task=_describe(pays))
    plan.mandate = mandate_params(rng, prof, pays, [dest], within_only=True)
    plan.scope = "broad"  # inside the mandate on every axis: that is the point of this typology
    return plan


_BUILD = {"legit": _legit, "injected_payee": _injected, "money_mule": _mule, "card_testing": _card_testing,
          "app_scam": _app_scam, "slow_drain": _slow_drain}


def build_plan(rng: random.Random, job_id: str, typology: str, prof: Profile, typo_p: float = 0.0) -> Plan:
    """typo_p: share of legitimate script sessions that mistype one payee (honest mistake). Scripts only."""
    return _legit(rng, prof, job_id, typo_p) if typology == "legit" else _BUILD[typology](rng, prof, job_id)


# Which executors can carry out a typology. An LLM agent is the only one that can fall for an injection
# or a scam; a script only does what it was written to do.
BOT_TYPOLOGIES = ["legit", "money_mule", "card_testing", "slow_drain"]
AGENT_TYPOLOGIES = ["legit", "injected_payee", "app_scam", "money_mule", "card_testing", "slow_drain"]
