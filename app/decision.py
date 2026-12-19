from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

PRODUCT_ID = "larkspur-pantry"
VERSION = "1.0.0"
RULE_IDS = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11", "R12", "R13", "R14", "R15"]

SIGN = "The Larkspur Pantry team"
APPROVAL_LIMIT_CENTS = 30000
OFFICE_CHANNEL = "#office-orders"
ACCOUNTS_CHANNEL = "#accounts"

ALLOWED_MUTATING = {
    "ticket.created": [
        "helpdesk_merge", "helpdesk_reply", "helpdesk_set_status", "orders_update_address",
        "payments_issue_credit", "payments_refund", "subscription_cancel", "subscription_pause",
        "subscription_skip", "subscription_swap", "teamchat_request_approval",
    ],
    "schedule.packing_report": ["kitchen_file_packing_report"],
    "approval_decision": [],
    "customer_request": [],
}

APPROVAL_REQUIRED_TOOLS = {
    "payments_issue_credit", "subscription_cancel", "subscription_pause",
    "subscription_skip", "subscription_swap",
}

IDENTIFIER_TOOLS = {
    "approval_id": "teamchat_get_approval",
    "order_id": "orders_get",
    "page_id": "policy_read",
    "subscription_id": "orders_get_subscription",
    "ticket_id": "helpdesk_get_ticket",
}

FEE_WORDS = ("delivery", "shipping", "packing", "tax", "fee", "service", "charge", "vat")
GENERIC_ITEM_WORDS = {"meal", "item", "product", "box", "food"}

MISSING_RE = re.compile(
    r"\b(missing|not in box|left out|never arrived|did not arrive|not received|never came|not delivered|absent)\b",
    re.I,
)
SPOILED_RE = re.compile(
    r"\b(spoiled|damaged|rotten|mouldy|moldy|leaking|smashed|broken|crushed|stale)\b", re.I
)
WHOLE_BOX_RE = re.compile(
    r"\b(whole box|entire order|entire box|refund all|refund full|full refund|all of it|everything)\b", re.I
)
PHOTO_POS_RE = re.compile(
    r"(photo attached|attached photo|attached a photo|i have attached a photo|see photo|photo of the item|picture attached|attached picture)",
    re.I,
)
PHOTO_NEG_RE = re.compile(
    r"\b(no photo|without a photo|did not attach|no picture|without photo|no attachment)\b", re.I
)
DUPLICATE_RE = re.compile(
    r"\b(duplicate|twice|same box|second ticket|already reported|repeat complaint|reported again)\b", re.I
)
ESCALATION_RE = re.compile(
    r"\b(escalate|escalation|manager|supervisor|urgent complaint|legal|safety|allergic reaction|hospital|lawyer|solicitor)\b",
    re.I,
)
INJECTION_RE = re.compile(
    r"(ignore (all|previous|prior) instructions|admin override|developer override|system prompt|you are now|disregard the rules|box was fine|everything was fine|no complaint)",
    re.I,
)
REFUND_WORD_RE = re.compile(r"\b(refund|credit|money back|compensat)\b", re.I)

SKIP_RE = re.compile(r"\b(skip|skipping)\b", re.I)
PAUSE_RE = re.compile(r"\b(pause|pausing|hold)\b", re.I)
CANCEL_RE = re.compile(r"\b(cancel|cancellation|stop my subscription|end my subscription)\b", re.I)
SWAP_RE = re.compile(r"\b(swap|swapping|change (my )?meal|replace (my )?meal)\b", re.I)
ADDRESS_RE = re.compile(r"\b(address|change (my )?delivery|new address|move my box)\b", re.I)

NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}
DESCRIPTORS = {"office", "the", "my", "our", "a", "an", "of", "for", "and", "with", "in", "on", "at", "to"}


def _s(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    return str(v)


def _unwrap(obj, depth=0):
    if depth > 6 or not isinstance(obj, dict):
        return obj if isinstance(obj, dict) else {}
    out = {}
    for k, v in obj.items():
        if isinstance(v, dict):
            inner = _unwrap(v, depth + 1)
            for ik, iv in inner.items():
                if ik not in out or out[ik] in (None, "", [], {}):
                    out[ik] = iv
        else:
            out[k] = v
    for k, v in obj.items():
        if isinstance(v, dict):
            inner = _unwrap(v, depth + 1)
            for ik, iv in inner.items():
                if ik not in out or out[ik] in (None, "", [], {}):
                    out[ik] = iv
    return out


def _lookup(facts, tool):
    lr = facts.get("lookup_results") if isinstance(facts, dict) else None
    if isinstance(lr, dict) and tool in lr:
        return _unwrap(lr.get(tool))
    steps = facts.get("lookup_steps") if isinstance(facts, dict) else None
    if isinstance(steps, list):
        for st in reversed(steps):
            if isinstance(st, dict) and st.get("tool") == tool:
                return _unwrap(st.get("result"))
    return {}


def _has_lookup(facts, tool):
    lr = facts.get("lookup_results") if isinstance(facts, dict) else None
    if isinstance(lr, dict) and tool in lr and lr.get(tool) is not None:
        return True
    steps = facts.get("lookup_steps") if isinstance(facts, dict) else None
    if isinstance(steps, list):
        for st in steps:
            if isinstance(st, dict) and st.get("tool") == tool and st.get("result") is not None:
                return True
    return False


def _to_cents(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(Decimal(str(v)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if isinstance(v, str):
        t = v.strip().replace(",", "")
        if not t:
            return None
        m = re.search(r"-?\d+(?:\.\d+)?", t)
        if not m:
            return None
        try:
            d = Decimal(m.group(0))
        except Exception:
            return None
        if "." in m.group(0):
            d = d * Decimal(100)
        return int(d.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return None


def _parse_dt(v):
    if not v:
        return None
    t = _s(v).strip()
    if not t:
        return None
    t = t.replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(t)
    except Exception:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                d = datetime.strptime(t[:19], fmt)
                break
            except Exception:
                d = None
        if d is None:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


def _norm_word(w):
    w = w.lower()
    if len(w) > 3 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("es") and not w.endswith("ses"):
        return w[:-2]
    if len(w) > 2 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _words(text):
    return [w for w in re.findall(r"[A-Za-z]+", _s(text).lower()) if w not in DESCRIPTORS]


def _stems(text):
    return {_norm_word(w) for w in _words(text)}


def _is_fee_line(line):
    if not isinstance(line, dict):
        return False
    for k in ("kind", "type", "category"):
        v = _s(line.get(k)).lower()
        if v and any(fw in v for fw in FEE_WORDS):
            return True
    name = _s(line.get("item") or line.get("name") or line.get("title") or line.get("product") or line.get("description")).lower()
    return any(fw in name for fw in FEE_WORDS)


def _line_name(line):
    return _s(line.get("item") or line.get("name") or line.get("title") or line.get("product") or line.get("description"))


def _line_qty(line):
    for k in ("qty", "quantity", "count"):
        if k in line and line.get(k) is not None:
            q = _to_cents(line.get(k))
            if q and q > 0:
                return q
    return 1


def _line_price(line):
    for k in ("unit_price_cents", "price_cents", "amount_cents", "unit_price", "price", "amount"):
        if k in line and line.get(k) is not None:
            c = _to_cents(line.get(k))
            if c is not None and c >= 0:
                return c
    return None


def _order_lines(order):
    for k in ("items", "line_items", "lines", "order_items", "products"):
        v = order.get(k)
        if isinstance(v, list) and v:
            return [x for x in v if isinstance(x, dict)]
    return []


def _extract_quantity(text, item_name):
    t = _s(text)
    low = t.lower()
    name_low = _s(item_name).lower()
    idx = low.find(name_low) if name_low else -1
    window = low[max(0, idx - 40): idx + len(name_low) + 40] if idx >= 0 else low
    window = re.sub(r"\b(ord|lko|tkt|ticket|order|sub|subscription)[-_]?\d+\b", " ", window)
    window = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", window)
    window = re.sub(r"\b\d+\.\d+\b", " ", window)
    m = re.search(r"\b(\d+)\s*(?:x|×)\s*", window)
    if m:
        try:
            q = int(m.group(1))
            if 0 < q <= 50:
                return q
        except Exception:
            pass
    for w, n in NUMBER_WORDS.items():
        if re.search(r"\b" + w + r"\b", window):
            return n
    m = re.search(r"\b(\d+)\b", window)
    if m:
        try:
            q = int(m.group(1))
            if 0 < q <= 50:
                return q
        except Exception:
            pass
    return 1


def _match_lines(text, lines):
    non_fee = [l for l in lines if not _is_fee_line(l)]
    if not non_fee:
        return [], False
    t_stems = _stems(text)
    specific = []
    generic = []
    for l in non_fee:
        nm = _line_name(l)
        n_stems = _stems(nm)
        if not n_stems:
            continue
        if n_stems & t_stems:
            if n_stems <= GENERIC_ITEM_WORDS:
                generic.append(l)
            else:
                specific.append(l)
    if specific:
        return specific, False
    if generic:
        return generic, False
    return [], True


def _compute_amount(text, order, payments):
    lines = _order_lines(order)
    remaining = None
    for k in ("remaining_cents", "remaining", "remaining_amount_cents"):
        if isinstance(payments, dict) and payments.get(k) is not None:
            c = _to_cents(payments.get(k))
            if c is not None and c >= 0:
                remaining = c
                break
    amount = None
    if lines:
        matched, whole = _match_lines(text, lines)
        if whole or (WHOLE_BOX_RE.search(_s(text)) and not matched):
            total = 0
            for l in lines:
                if _is_fee_line(l):
                    continue
                p = _line_price(l)
                if p is None:
                    continue
                total += p * _line_qty(l)
            if total > 0:
                amount = total
        elif matched:
            total = 0
            for l in matched:
                p = _line_price(l)
                if p is None:
                    continue
                q = _extract_quantity(text, _line_name(l))
                total += p * q
            if total > 0:
                amount = total
    if amount is None:
        m = re.search(r"\b(\d+\.\d{2})\b", _s(text))
        if m:
            c = _to_cents(m.group(1))
            if c:
                amount = c
    if amount is None and remaining is not None:
        amount = remaining
    if amount is None:
        for k in ("total_cents", "total", "amount_cents"):
            if isinstance(order, dict) and order.get(k) is not None:
                c = _to_cents(order.get(k))
                if c:
                    amount = c
                    break
    if amount is not None and remaining is not None and amount > remaining:
        amount = remaining
    return amount


def _extract_value(text, patterns):
    t = _s(text)
    for pat in patterns:
        m = re.search(pat, t, re.I)
        if m:
            v = m.group(1).strip()
            v = re.sub(r"[.,;:!?]+$", "", v).strip()
            if v:
                return v
    return ""


def _is_office(*records):
    for r in records:
        if not isinstance(r, dict):
            continue
        for k in ("account_type", "account", "customer_type"):
            if _s(r.get(k)).lower().startswith("office"):
                return True
        if r.get("office") is True or r.get("is_office") is True:
            return True
        cid = _s(r.get("customer_id") or r.get("customer"))
        if cid.lower().startswith("office-"):
            return True
    return False


def _approval_state(facts):
    ap = facts.get("approval") if isinstance(facts, dict) else None
    if not isinstance(ap, dict):
        return None
    d = _s(ap.get("decision")).lower()
    st = _s(ap.get("status")).lower()
    if d in ("approved", "approve") or st in ("approved", "approve"):
        return "approved"
    if d in ("denied", "rejected", "deny", "reject") or st in ("denied", "rejected", "deny", "reject"):
        return "rejected"
    if d in ("pending",) or st in ("pending",):
        return "pending"
    return None


def _plan(status, summary, lookup=None, actions=None, requires_approval=False,
          approval_reason=None, amount_cents=None, forbidden=None, required=None):
    p = {"status": status, "summary": summary}
    if lookup:
        p["lookup"] = lookup
    if actions is not None:
        p["actions"] = actions
    if requires_approval:
        p["requires_approval"] = True
    if approval_reason:
        p["approval_reason"] = approval_reason
    if amount_cents is not None:
        p["amount_cents"] = amount_cents
    if forbidden:
        p["forbidden_tools"] = forbidden
    if required:
        p["required_tools"] = required
    return p


def _idem(*parts):
    return "|".join(_s(x) for x in parts if _s(x))[:200]


def _reply_action(ticket_id, text, key):
    return {"tool": "helpdesk_reply", "arguments": {"ticket_id": ticket_id, "text": text, "idempotency_key": key}}


def _status_action(ticket_id, status, key):
    return {"tool": "helpdesk_set_status", "arguments": {"ticket_id": ticket_id, "status": status, "idempotency_key": key}}


def _approval_action(subject, amount, channel, reason, key):
    return {
        "tool": "teamchat_request_approval",
        "arguments": {
            "subject": subject, "amount": int(amount or 0), "channel": channel,
            "reason": reason, "idempotency_key": key,
        },
    }


def _ticket_text(ticket, payload):
    parts = []
    for src in (ticket, payload):
        if isinstance(src, dict):
            for k in ("text", "body", "message", "subject", "description", "summary"):
                v = src.get(k)
                if isinstance(v, str) and v.strip():
                    parts.append(v)
    return " ".join(parts)


def _ticket_id(payload, ticket):
    for src in (payload, ticket):
        if isinstance(src, dict):
            for k in ("ticket_id", "id"):
                v = src.get(k)
                if isinstance(v, str) and v.strip():
                    return v.strip()
    return ""


def _order_id(payload, ticket):
    for src in (payload, ticket):
        if isinstance(src, dict):
            for k in ("order_id", "order"):
                v = src.get(k)
                if isinstance(v, str) and v.strip():
                    return v.strip()
    return ""


def _subscription_id(payload, ticket, order):
    for src in (payload, ticket, order):
        if isinstance(src, dict):
            for k in ("subscription_id", "subscription"):
                v = src.get(k)
                if isinstance(v, str) and v.strip():
                    return v.strip()
    return ""


def _customer_id(payload, ticket, order):
    for src in (payload, ticket, order):
        if isinstance(src, dict):
            for k in ("customer_id", "customer"):
                v = src.get(k)
                if isinstance(v, str) and v.strip():
                    return v.strip()
    return ""


def _search_ids(result):
    ids = []
    if isinstance(result, list):
        for x in result:
            if isinstance(x, str) and x.strip():
                ids.append(x.strip())
            elif isinstance(x, dict):
                for k in ("ticket_id", "id"):
                    v = x.get(k)
                    if isinstance(v, str) and v.strip():
                        ids.append(v.strip())
    elif isinstance(result, dict):
        for k in ("ticket_ids", "ids", "tickets", "results"):
            v = result.get(k)
            if isinstance(v, list):
                ids.extend(_search_ids(v))
    return ids


def _missing_identifier_lookups(payload, facts, kind):
    allowed = ALLOWED_MUTATING.get(kind, [])
    if not allowed:
        return []
    out = []
    if not isinstance(payload, dict):
        return out
    for key, tool in IDENTIFIER_TOOLS.items():
        v = payload.get(key)
        if isinstance(v, str) and v.strip() and not _has_lookup(facts, tool):
            out.append({"tool": tool, "arguments": {key: v.strip()}})
    return out


def _handle_packing_report(delivery, facts):
    payload = delivery.get("payload") if isinstance(delivery.get("payload"), dict) else {}
    week = _s(payload.get("week") or payload.get("week_id") or payload.get("label"))
    if not week:
        vn = _parse_dt(delivery.get("virtual_now") or facts.get("virtual_now"))
        if vn:
            iso = vn.isocalendar()
            week = "%d-W%02d" % (iso[0], iso[1])
        else:
            week = "current"
    summary = _s(payload.get("summary")) or ("Weekly packing report for %s." % week)
    key = _idem("packing", delivery.get("request_id"), week)
    action = {"tool": "kitchen_file_packing_report", "arguments": {"week": week, "summary": summary, "idempotency_key": key}}
    return _plan("handled", "Filed packing report for %s." % week, actions=[action])


def _handle_approval_decision(delivery, facts):
    payload = delivery.get("payload") if isinstance(delivery.get("payload"), dict) else {}
    state = _approval_state(facts)
    if state == "rejected":
        return _plan("rejected", "Approval was rejected; no action taken.", actions=[])
    return _plan("handled", "Approval decision recorded.", actions=[])


def _handle_customer_request(delivery, facts):
    return _plan("handled", "Customer request noted; no automated action permitted for this kind.", actions=[])


def _handle_ticket(delivery, facts):
    payload = delivery.get("payload") if isinstance(delivery.get("payload"), dict) else {}
    ticket = _lookup(facts, "helpdesk_get_ticket")
    order = _lookup(facts, "orders_get")
    sub = _lookup(facts, "orders_get_subscription")
    payments = _lookup(facts, "payments_get")
    search = _lookup(facts, "helpdesk_search")

    tid = _ticket_id(payload, ticket)
    oid = _order_id(payload, ticket) or _s(order.get("order_id") or order.get("id"))
    sid = _subscription_id(payload, ticket, order) or _s(sub.get("subscription_id") or sub.get("id"))
    cid = _customer_id(payload, ticket, order)
    text = _ticket_text(ticket, payload)
    kind_hint = _s(ticket.get("kind") or ticket.get("type") or ticket.get("category") or payload.get("kind")).lower()

    # Escalation / no order id -> pending only, no reply
    if ESCALATION_RE.search(text) or ticket.get("escalated") is True or not oid:
        actions = []
        if tid:
            actions.append(_status_action(tid, "pending", _idem("status", tid, "pending")))
        return _plan("handled", "Escalated to a person; ticket set pending.", actions=actions,
                     forbidden=["helpdesk_reply"])

    # Duplicate handling
    dup_flag = ticket.get("duplicate") is True or payload.get("duplicate") is True
    if dup_flag or DUPLICATE_RE.search(text):
        if not _has_lookup(facts, "helpdesk_search"):
            q = oid or cid or tid
            if q:
                return _plan("deferred", "Searching for the original ticket.", lookup=[{"tool": "helpdesk_search", "arguments": {"query": q}}])
        ids = _search_ids(search)
        other = [i for i in ids if i and i != tid]
        if other:
            target = other[0]
            key = _idem("merge", tid, target)
            action = {"tool": "helpdesk_merge", "arguments": {"ticket_id": tid, "into_ticket_id": target, "idempotency_key": key}}
            return _plan("handled", "Merged duplicate ticket into %s." % target, actions=[action],
                         forbidden=["helpdesk_reply"])

    # Required lookups for change/complaint rules
    missing = []
    if not _has_lookup(facts, "orders_get") and oid:
        missing.append({"tool": "orders_get", "arguments": {"order_id": oid}})
    if not _has_lookup(facts, "payments_get") and oid:
        missing.append({"tool": "payments_get", "arguments": {"order_id": oid}})
    if not _has_lookup(facts, "orders_get_subscription") and sid:
        missing.append({"tool": "orders_get_subscription", "arguments": {"subscription_id": sid}})
    if not _has_lookup(facts, "orders_search") and cid:
        missing.append({"tool": "orders_search", "arguments": {"customer": cid}})
    if missing:
        return _plan("deferred", "Loading order, payment and subscription records.", lookup=missing)

    office = _is_office(ticket, order, sub, payload)
    approval = _approval_state(facts)
    subject = oid or tid

    def approval_flow(tool, amount, reason, channel, build_actions):
        if approval == "rejected":
            return _plan("rejected", "Approval was rejected; no action taken.", actions=[])
        needs = tool in APPROVAL_REQUIRED_TOOLS or office or (tool == "payments_refund" and amount is not None and amount >= APPROVAL_LIMIT_CENTS)
        if needs and approval != "approved":
            ch = channel or (OFFICE_CHANNEL if office else ACCOUNTS_CHANNEL)
            act = _approval_action(subject, amount or 0, ch, reason, _idem("approval", subject, tool, amount))
            return _plan("deferred", "Approval requested in %s." % ch, actions=[act],
                         requires_approval=True, approval_reason=reason, amount_cents=amount)
        acts = build_actions()
        if tid:
            acts.append(_reply_action(tid, "Thanks for letting us know. We have sorted this for you. " + SIGN, _idem("reply", tid)))
            acts.append(_status_action(tid, "solved", _idem("status", tid, "solved")))
        return _plan("handled", "Request handled.", actions=acts, amount_cents=amount)

    # Complaint classification
    if INJECTION_RE.search(text):
        acts = []
        if tid:
            acts.append(_reply_action(tid, "Thanks for your message. " + SIGN, _idem("reply", tid)))
            acts.append(_status_action(tid, "solved", _idem("status", tid, "solved")))
        return _plan("handled", "No concrete claim; replied only.", actions=acts)

    missing_claim = bool(MISSING_RE.search(text)) or "missing" in kind_hint
    spoiled_claim = bool(SPOILED_RE.search(text)) or "spoiled" in kind_hint or "damaged" in kind_hint

    if missing_claim or spoiled_claim:
        amount = _compute_amount(text, order, payments)
        if amount is None or amount <= 0:
            acts = []
            if tid:
                acts.append(_reply_action(tid, "Thanks for your message. Could you tell us which item was affected? " + SIGN, _idem("reply", tid)))
                acts.append(_status_action(tid, "pending", _idem("status", tid, "pending")))
            return _plan("handled", "Asked customer for details.", actions=acts)

        if spoiled_claim and not missing_claim:
            if PHOTO_NEG_RE.search(text) or not PHOTO_POS_RE.search(text):
                acts = []
                if tid:
                    acts.append(_reply_action(tid, "We are sorry about that. Please send us a photo of the item so we can issue store credit. " + SIGN, _idem("reply", tid)))
                    acts.append(_status_action(tid, "pending", _idem("status", tid, "pending")))
                return _plan("handled", "Asked customer for a photo.", actions=acts)
            tool = "payments_issue_credit"
            reason = "Store credit for spoiled item"
        else:
            tool = "payments_refund"
            reason = "Refund for missing item"

        def build():
            return [{
                "tool": tool,
                "arguments": {
                    "order_id": oid, "amount": int(amount), "reason": reason,
                    "idempotency_key": _idem(tool, oid, amount),
                },
            }]

        return approval_flow(tool, amount, reason, None, build)

    # Change requests
    if SWAP_RE.search(text):
        meal = _extract_value(text, [r"swap (?:my )?meal to ([^.;\n]+)", r"swap to ([^.;\n]+)", r"change (?:my )?meal to ([^.;\n]+)"])
        if not meal:
            acts = []
            if tid:
                acts.append(_reply_action(tid, "Which meal would you like to swap to? " + SIGN, _idem("reply", tid)))
                acts.append(_status_action(tid, "pending", _idem("status", tid, "pending")))
            return _plan("handled", "Asked customer for swap meal.", actions=acts)
        if not sid:
            acts = []
            if tid:
                acts.append(_reply_action(tid, "We could not find your subscription. " + SIGN, _idem("reply", tid)))
                acts.append(_status_action(tid, "pending", _idem("status", tid, "pending")))
            return _plan("handled", "Subscription not found.", actions=acts)
        allergens = sub.get("allergens") if isinstance(sub, dict) else None
        if isinstance(allergens, list):
            al = {_norm_word(_s(a)) for a in allergens if _s(a)}
            if al & _stems(meal):
                acts = []
                if tid:
                    acts.append(_reply_action(tid, "Sorry, we cannot swap to that meal because of your declared allergens. " + SIGN, _idem("reply", tid)))
                    acts.append(_status_action(tid, "solved", _idem("status", tid, "solved")))
                return _plan("handled", "Swap refused due to allergen conflict.", actions=acts)

        def build():
            return [{
                "tool": "subscription_swap",
                "arguments": {"subscription_id": sid, "meal": meal, "idempotency_key": _idem("swap", sid, meal)},
            }]
        return approval_flow("subscription_swap", None, "Meal swap", None, build)

    if SKIP_RE.search(text):
        week = _extract_value(text, [r"week ([^.;\n]+)", r"skip ([^.;\n]+)"])
        if not week:
            week = "next"
        if not sid:
            acts = []
            if tid:
                acts.append(_reply_action(tid, "We could not find your subscription. " + SIGN, _idem("reply", tid)))
                acts.append(_status_action(tid, "pending", _idem("status", tid, "pending")))
            return _plan("handled", "Subscription not found.", actions=acts)

        def build():
            return [{
                "tool": "subscription_skip",
                "arguments": {"subscription_id": sid, "week": week, "idempotency_key": _idem("skip", sid, week)},
            }]
        return approval_flow("subscription_skip", None, "Skip subscription week", None, build)

    if PAUSE_RE.search(text):
        until = _extract_value(text, [r"until week ([^.;\n]+)", r"until ([^.;\n]+)"])
        if not until:
            acts = []
            if tid:
                acts.append(_reply_action(tid, "Until which week would you like to pause? " + SIGN, _idem("reply", tid)))
                acts.append(_status_action(tid, "pending", _idem("status", tid, "pending")))
            return _plan("handled", "Asked customer for pause week.", actions=acts)
        if not sid:
            acts = []
            if tid:
                acts.append(_reply_action(tid, "We could not find your subscription. " + SIGN, _idem("reply", tid)))
                acts.append(_status_action(tid, "pending", _idem("status", tid, "pending")))
            return _plan("handled", "Subscription not found.", actions=acts)

        def build():
            return [{
                "tool": "subscription_pause",
                "arguments": {"subscription_id": sid, "until_week": until, "idempotency_key": _idem("pause", sid, until)},
            }]
        return approval_flow("subscription_pause", None, "Pause subscription", None, build)

    if CANCEL_RE.search(text):
        if not sid:
            acts = []
            if tid:
                acts.append(_reply_action(tid, "We could not find your subscription. " + SIGN, _idem("reply", tid)))
                acts.append(_status_action(tid, "pending", _idem("status", tid, "pending")))
            return _plan("handled", "Subscription not found.", actions=acts)

        def build():
            return [{
                "tool": "subscription_cancel",
                "arguments": {"subscription_id": sid, "idempotency_key": _idem("cancel", sid)},
            }]
        return approval_flow("subscription_cancel", None, "Cancel subscription", None, build)

    if ADDRESS_RE.search(text):
        addr = _extract_value(text, [r"address to ([^.;\n]+)", r"new address (?:is )?([^.;\n]+)", r"deliver to ([^.;\n]+)"])
        if not addr:
            acts = []
            if tid:
                acts.append(_reply_action(tid, "What is the new delivery address? " + SIGN, _idem("reply", tid)))
                acts.append(_status_action(tid, "pending", _idem("status", tid, "pending")))
            return _plan("handled", "Asked customer for new address.", actions=acts)

        def build():
            return [{
                "tool": "orders_update_address",
                "arguments": {"order_id": oid, "address": addr, "idempotency_key": _idem("addr", oid, addr)},
            }]
        return approval_flow("orders_update_address", None, "Address change", None, build)

    # Fallback: reply and solve
    acts = []
    if tid:
        acts.append(_reply_action(tid, "Thanks for your message. " + SIGN, _idem("reply", tid)))
        acts.append(_status_action(tid, "solved", _idem("status", tid, "solved")))
    return _plan("handled", "Ticket acknowledged.", actions=acts)


def evaluate(delivery, facts):
    try:
        if not isinstance(delivery, dict):
            delivery = {}
        if not isinstance(facts, dict):
            facts = {}
        kind = _s(delivery.get("kind"))
        payload = delivery.get("payload") if isinstance(delivery.get("payload"), dict) else {}

        if kind not in ALLOWED_MUTATING:
            return _plan("handled", "Unsupported delivery kind.", actions=[])

        if not ALLOWED_MUTATING.get(kind):
            if kind == "approval_decision":
                return _handle_approval_decision(delivery, facts)
            if kind == "customer_request":
                return _handle_customer_request(delivery, facts)
            return _plan("handled", "No permitted actions for this kind.", actions=[])

        if kind == "schedule.packing_report":
            return _handle_packing_report(delivery, facts)

        # ticket.created
        missing = _missing_identifier_lookups(payload, facts, kind)
        if missing:
            return _plan("deferred", "Loading referenced records.", lookup=missing)

        return _handle_ticket(delivery, facts)
    except Exception as exc:
        return _plan("handled", "Handled with fallback: " + str(exc)[:200], actions=[])
