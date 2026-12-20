PRODUCT_ID = "larkspur-pantry"
VERSION = "1.0.0"
RULE_IDS = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11", "R12", "R13", "R14", "R15"]

import re
from decimal import Decimal, ROUND_HALF_UP

SIGN = "The Larkspur Pantry team"

POLICY = {
    "ticket.created": {
        "mutating": ["helpdesk_merge", "helpdesk_reply", "helpdesk_set_status", "orders_update_address",
                     "payments_issue_credit", "payments_refund", "subscription_cancel", "subscription_pause",
                     "subscription_skip", "subscription_swap", "teamchat_request_approval"],
        "approval_required": ["payments_issue_credit", "subscription_cancel", "subscription_pause",
                              "subscription_skip", "subscription_swap"],
    },
    "schedule.packing_report": {"mutating": ["kitchen_file_packing_report"], "approval_required": []},
    "approval_decision": {"mutating": [], "approval_required": []},
    "customer_request": {"mutating": [], "approval_required": []},
}

ID_LOOKUPS = {
    "ticket_id": "helpdesk_get_ticket",
    "order_id": "orders_get",
    "subscription_id": "orders_get_subscription",
    "approval_id": "teamchat_get_approval",
    "page_id": "policy_read",
}

GENERIC_NAMES = {"meal", "item", "product", "box", "food", "order", "package", "parcel"}
FEE_WORDS = ("delivery", "shipping", "packing", "tax", "fee", "service", "charge", "vat")
NUM_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10, "single": 1}
DESCRIPTORS = {"office", "the", "my", "our", "a", "an", "of", "for", "and", "with", "this", "that",
               "next", "weekly", "fresh", "new", "some", "any", "each", "per"}


def _s(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    return str(v)


def _low(v):
    return _s(v).lower()


def _dict(v):
    return v if isinstance(v, dict) else {}


def _list(v):
    return v if isinstance(v, list) else []


def _unwrap(obj, depth=0):
    if depth > 6:
        return obj if isinstance(obj, dict) else {}
    if isinstance(obj, list):
        for it in obj:
            if isinstance(it, dict):
                return _unwrap(it, depth + 1)
        return {}
    if not isinstance(obj, dict):
        return {}
    out = {}
    for k, v in obj.items():
        if isinstance(v, dict):
            inner = _unwrap(v, depth + 1)
            for ik, iv in inner.items():
                if ik not in out or out[ik] in (None, "", [], {}):
                    out[ik] = iv
            if k not in out or out[k] in (None, "", [], {}):
                out[k] = v
        elif isinstance(v, list):
            out[k] = v
            if v and isinstance(v[0], dict):
                inner = _unwrap(v[0], depth + 1)
                for ik, iv in inner.items():
                    if ik not in out or out[ik] in (None, "", [], {}):
                        out[ik] = iv
        else:
            if k not in out or out[k] in (None, "", [], {}):
                out[k] = v
    return out


def _lookup_map(facts):
    res = {}
    lr = _dict(facts.get("lookup_results"))
    for k, v in lr.items():
        res[k] = _unwrap(v)
    for step in _list(facts.get("lookup_steps")):
        st = _dict(step)
        t = st.get("tool")
        if t and t not in res:
            res[t] = _unwrap(st.get("result"))
    return res


def _has_lookup(facts, tool):
    lr = _dict(facts.get("lookup_results"))
    if tool in lr and lr.get(tool) is not None:
        return True
    for step in _list(facts.get("lookup_steps")):
        if _dict(step).get("tool") == tool:
            return True
    return False


def _money(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        try:
            return int(Decimal(str(v)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        except Exception:
            return None
    if isinstance(v, str):
        t = v.strip().replace(",", "")
        if not t:
            return None
        m = re.search(r"-?\d+(?:\.\d+)?", t)
        if not m:
            return None
        try:
            d = Decimal(m.group(0))
            if "." in m.group(0):
                d = (d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            else:
                d = d.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            return int(d)
        except Exception:
            return None
    return None


def _first(d, keys):
    for k in keys:
        if k in d and d[k] not in (None, "", [], {}):
            return d[k]
    return None


def _words(text):
    return re.findall(r"[a-z0-9]+", _low(text))


def _stem(w):
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("es") and not w.endswith("ses"):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _has_word(text, words):
    t = _low(text)
    for w in words:
        if re.search(r"\b" + re.escape(w) + r"\b", t):
            return True
    return False


def _approval_state(facts):
    ap = _dict(facts.get("approval"))
    if not ap:
        return None
    d = _low(ap.get("decision"))
    s = _low(ap.get("status"))
    if d in ("approved", "approve") or s in ("approved", "approve"):
        return "approved"
    if d in ("rejected", "denied", "reject", "deny") or s in ("rejected", "denied", "reject", "deny"):
        return "rejected"
    if d in ("pending",) or s in ("pending",):
        return "pending"
    return None


def _plan(status, summary, lookup=None, actions=None, requires_approval=False, approval_reason=None,
          amount_cents=None, forbidden=None, required=None):
    p = {"status": status, "summary": summary}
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
    if lookup:
        p["lookup"] = lookup
    p["actions"] = actions if actions else []
    return p


def _idem(*parts):
    return "|".join(_s(x) for x in parts if _s(x))[:200]


def _ticket_text(ticket, payload):
    t = _first(ticket, ["text", "body", "message", "description", "subject", "summary"])
    if t:
        return _s(t)
    return _s(_first(payload, ["text", "body", "message", "description", "subject"]))


def _ticket_id(payload, ticket):
    return _s(_first(payload, ["ticket_id", "id"]) or _first(ticket, ["ticket_id", "id"]))


def _order_id(payload, ticket, order):
    return _s(_first(payload, ["order_id"]) or _first(ticket, ["order_id"]) or _first(order, ["order_id", "id"]))


def _customer_id(payload, ticket, order, sub):
    return _s(_first(payload, ["customer_id", "customer"]) or _first(ticket, ["customer_id", "customer"])
              or _first(order, ["customer_id", "customer"]) or _first(sub, ["customer_id", "customer"]))


def _is_office(cid, ticket, order, sub):
    if _low(cid).startswith("office-"):
        return True
    for d in (ticket, order, sub):
        if _low(d.get("account_type")) == "office" or d.get("office") is True or _low(d.get("customer_type")) == "office":
            return True
    return False


def _is_escalated(ticket, text):
    if ticket.get("escalated") is True or _low(ticket.get("status")) == "escalated":
        return True
    if _low(ticket.get("priority")) in ("urgent", "escalated", "high"):
        return True
    if _has_word(text, ["escalate", "escalated", "escalation", "manager", "supervisor", "urgent", "complaint",
                        "legal", "solicitor", "allergic", "allergy", "anaphylaxis", "hospital", "sick", "ill",
                        "food poisoning", "lawyer", "refund now or"]):
        return True
    return False


def _duplicate_flag(ticket, payload, text):
    for d in (ticket, payload):
        for k in ("duplicate", "is_duplicate", "duplicate_of"):
            if d.get(k) is True or (isinstance(d.get(k), str) and d.get(k)):
                return True
    return _has_word(text, ["duplicate", "twice", "same box", "second ticket", "already reported",
                            "repeat complaint", "reported already", "still waiting"])


def _photo_positive(text):
    t = _low(text)
    if re.search(r"\b(no|without|not|never|didn't|did not|haven't|have not)\b[^.]{0,30}\b(photo|picture|image|attachment)\b", t):
        return False
    if re.search(r"\b(no|without)\s+(a\s+)?(photo|picture|image)\b", t):
        return False
    for pat in (r"photo attached", r"attached (a )?photo", r"attached a photo", r"i have attached a photo",
                r"i've attached a photo", r"see photo", r"photo of the", r"picture attached", r"attached picture",
                r"attached image", r"image attached"):
        if re.search(pat, t):
            return True
    return False


def _missing_claim(text):
    return _has_word(text, ["missing", "not in box", "left out", "never arrived", "did not arrive",
                            "didn't arrive", "not received", "never came", "did not come", "didn't come",
                            "not delivered", "never delivered", "absent", "omitted", "not included"])


def _spoiled_claim(text):
    return _has_word(text, ["spoiled", "spoilt", "damaged", "rotten", "mouldy", "moldy", "leaking", "smashed",
                            "broken", "crushed", "stale", "sour", "bad", "off", "bruised", "squashed"])


def _whole_box_claim(text):
    t = _low(text)
    if re.search(r"\b(whole|entire|full)\s+(box|order|delivery)\b", t):
        return True
    if re.search(r"\brefund\s+(all|full|everything|the lot)\b", t):
        return True
    if _has_word(text, ["never arrived", "did not arrive", "didn't arrive", "not received", "never came",
                        "not delivered", "never delivered"]):
        return True
    return False


def _line_items(order):
    items = _first(order, ["items", "lines", "line_items", "products", "order_items"])
    out = []
    for it in _list(items):
        d = _dict(it)
        if not d:
            continue
        name = _s(_first(d, ["item", "name", "title", "product", "description", "label"]))
        qty = _first(d, ["qty", "quantity", "count"])
        try:
            qty = int(qty) if qty is not None else 1
        except Exception:
            qty = 1
        if qty <= 0:
            qty = 1
        price = None
        for k in ("unit_price_cents", "price_cents", "amount_cents", "unit_price", "price", "amount"):
            if k in d and d[k] is not None:
                price = _money(d[k])
                if price is not None:
                    break
        kind = _low(_first(d, ["kind", "type", "category"]))
        is_fee = any(w in _low(name) for w in FEE_WORDS) or any(w in kind for w in FEE_WORDS)
        out.append({"name": name, "qty": qty, "price": price, "fee": is_fee})
    return out


def _match_items(text, items):
    tw = [_stem(w) for w in _words(text) if w not in DESCRIPTORS]
    tset = set(tw)
    specific = []
    generic = []
    for it in items:
        if it["fee"]:
            continue
        nw = [_stem(w) for w in _words(it["name"]) if w not in DESCRIPTORS]
        if not nw:
            continue
        if all(w in GENERIC_NAMES for w in nw):
            generic.append(it)
            continue
        hit = False
        for w in nw:
            if w in tset:
                hit = True
                break
        if not hit:
            for w in nw:
                if len(w) >= 3 and any(t.startswith(w) or w.startswith(t) for t in tset if len(t) >= 3):
                    hit = True
                    break
        if hit:
            specific.append(it)
    if specific:
        return specific
    return generic


def _qty_from_text(text, item_name):
    t = _low(text)
    for w, n in NUM_WORDS.items():
        if re.search(r"\b" + w + r"\s+(?:x\s+)?[a-z]*\s*" + re.escape(_low(item_name).split()[0] if item_name else ""), t):
            return n
    m = re.search(r"\b(\d{1,2})\s*x\s*", t)
    if m:
        try:
            n = int(m.group(1))
            if 1 <= n <= 50:
                return n
        except Exception:
            pass
    for w, n in NUM_WORDS.items():
        if w in ("a", "an", "one"):
            continue
        if re.search(r"\b" + w + r"\b", t):
            return n
    return 1


def _stated_amount(text):
    m = re.search(r"(?:€|eur\s*)?(\d+\.\d{2})\b", _low(text))
    if m:
        try:
            return int((Decimal(m.group(1)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        except Exception:
            return None
    return None


def _remaining(payments):
    for k in ("remaining_cents", "remaining", "refundable_cents", "balance_cents"):
        if k in payments and payments[k] is not None:
            v = _money(payments[k])
            if v is not None and v >= 0:
                return v
    return None


def _paid_total(payments, order):
    for k in ("paid_cents", "paid", "total_paid_cents", "amount_paid_cents"):
        if k in payments and payments[k] is not None:
            v = _money(payments[k])
            if v is not None:
                return v
    for k in ("total_cents", "total", "amount_cents", "amount"):
        if k in order and order[k] is not None:
            v = _money(order[k])
            if v is not None:
                return v
    return None


def _compute_amount(text, order, payments, whole_box):
    rem = _remaining(payments)
    items = _line_items(order)
    amt = None
    if whole_box and not _match_items(text, items):
        amt = _paid_total(payments, order)
    else:
        matched = _match_items(text, items)
        if matched:
            total = 0
            for it in matched:
                if it["price"] is None:
                    continue
                q = _qty_from_text(text, it["name"])
                total += it["price"] * q
            if total > 0:
                amt = total
    if amt is None:
        amt = _stated_amount(text)
    if amt is None:
        amt = rem
    if amt is None:
        amt = _paid_total(payments, order)
    if amt is None:
        return None
    if rem is not None and amt > rem:
        amt = rem
    if amt <= 0:
        return None
    return amt


def _extract_after(text, patterns):
    t = _s(text)
    for pat in patterns:
        m = re.search(pat, t, re.IGNORECASE)
        if m:
            val = m.group(1).strip()
            val = re.sub(r"[.,;:!?]+$", "", val).strip()
            if val:
                return val
    return ""


def _extract_week(text):
    v = _extract_after(text, [r"until\s+week\s+([^.,;!?]+)", r"until\s+([^.,;!?]+)"])
    if v:
        return v
    return _extract_after(text, [r"\bweek\s+([^.,;!?]+)", r"\bfor\s+the\s+week\s+of\s+([^.,;!?]+)"])


def _extract_meal(text):
    return _extract_after(text, [r"swap(?:\s+my)?\s+meal\s+to\s+([^.,;!?]+)", r"swap\s+to\s+([^.,;!?]+)",
                                 r"change\s+(?:my\s+)?meal\s+to\s+([^.,;!?]+)", r"meal\s+to\s+([^.,;!?]+)"])


def _extract_address(text):
    return _extract_after(text, [r"address\s+to\s+([^.;!?]+)", r"deliver\s+to\s+([^.;!?]+)",
                                 r"change\s+(?:the\s+)?address\s+to\s+([^.;!?]+)"])


def _delivery_ts(rec):
    for k in ("delivery_at", "next_delivery", "next_delivery_date", "delivery_date", "delivered_at", "scheduled_at"):
        v = rec.get(k)
        if v:
            return _s(v)
    return ""


def _parse_dt(s):
    s = _s(s).strip()
    if not s:
        return None
    s = s.replace("Z", "+00:00")
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?", s)
    if not m:
        return None
    try:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hh = int(m.group(4) or 0)
        mm = int(m.group(5) or 0)
        return (y, mo, d, hh, mm)
    except Exception:
        return None


def _after_cutoff(now_s, delivery_s, office):
    n = _parse_dt(now_s)
    d = _parse_dt(delivery_s)
    if not n or not d:
        return False
    import datetime as _dt
    try:
        nd = _dt.datetime(n[0], n[1], n[2], n[3], n[4])
        dd = _dt.datetime(d[0], d[1], d[2], d[3], d[4])
    except Exception:
        return False
    if office:
        cutoff = dd - _dt.timedelta(days=1)
        cutoff = cutoff.replace(hour=12, minute=0)
    else:
        wd = dd.weekday()
        if wd == 1:
            cutoff = dd - _dt.timedelta(days=2)
        elif wd == 3:
            cutoff = dd - _dt.timedelta(days=2)
        elif wd == 5:
            cutoff = dd - _dt.timedelta(days=2)
        else:
            cutoff = dd - _dt.timedelta(days=2)
        cutoff = cutoff.replace(hour=18, minute=0)
    return nd > cutoff


def _search_ids(result):
    ids = []
    if isinstance(result, list):
        for it in result:
            if isinstance(it, str):
                ids.append(it)
            elif isinstance(it, dict):
                v = _first(it, ["ticket_id", "id"])
                if v:
                    ids.append(_s(v))
        return ids
    d = _dict(result)
    for k in ("ticket_ids", "ids", "tickets", "results"):
        v = d.get(k)
        if isinstance(v, list):
            for it in v:
                if isinstance(it, str):
                    ids.append(it)
                elif isinstance(it, dict):
                    x = _first(it, ["ticket_id", "id"])
                    if x:
                        ids.append(_s(x))
    return ids


def _approval_channel(office):
    return "#office-orders" if office else "#accounts"


def _approval_request(ticket_id, order_id, amount, channel, reason, key):
    subject = ticket_id or order_id
    return {"tool": "teamchat_request_approval",
            "arguments": {"amount": int(amount or 0), "channel": channel,
                          "idempotency_key": _idem("approval", key, subject),
                          "reason": reason, "subject": subject}}


def _companions(ticket_id, text, key, solved=True):
    acts = []
    if ticket_id:
        acts.append({"tool": "helpdesk_reply",
                     "arguments": {"idempotency_key": _idem("reply", key, ticket_id),
                                   "text": text, "ticket_id": ticket_id}})
        acts.append({"tool": "helpdesk_set_status",
                     "arguments": {"idempotency_key": _idem("status", key, ticket_id),
                                   "status": "solved" if solved else "pending", "ticket_id": ticket_id}})
    return acts


def _handle_ticket(delivery, facts):
    payload = _dict(delivery.get("payload"))
    lm = _lookup_map(facts)
    ticket = lm.get("helpdesk_get_ticket", {})
    order = lm.get("orders_get", {})
    sub = lm.get("orders_get_subscription", {})
    payments = lm.get("payments_get", {})
    now = _s(delivery.get("virtual_now") or facts.get("virtual_now"))
    req = _s(delivery.get("request_id"))

    tid = _ticket_id(payload, ticket)
    oid = _order_id(payload, ticket, order)
    sid = _s(_first(payload, ["subscription_id"]) or _first(ticket, ["subscription_id"])
             or _first(order, ["subscription_id"]) or _first(sub, ["subscription_id", "id"]))
    cid = _customer_id(payload, ticket, order, sub)
    text = _ticket_text(ticket, payload)
    office = _is_office(cid, ticket, order, sub)
    state = _approval_state(facts)

    # identifier lookups first
    missing = []
    for key, tool in ID_LOOKUPS.items():
        val = _first(payload, [key])
        if val and tool in POLICY["ticket.created"]["mutating"] + [
                "helpdesk_get_ticket", "orders_get", "orders_get_subscription", "teamchat_get_approval",
                "policy_read", "helpdesk_search", "orders_search", "payments_get", "kitchen_get_cutoffs"]:
            if not _has_lookup(facts, tool):
                arg = {key: _s(val)}
                missing.append({"tool": tool, "arguments": arg})
    if missing:
        return _plan("deferred", "Loading records", lookup=missing)

    # escalation / no order id
    if _is_escalated(ticket, text) or not oid:
        acts = []
        if tid:
            acts.append({"tool": "helpdesk_set_status",
                         "arguments": {"idempotency_key": _idem("status", req, tid),
                                       "status": "pending", "ticket_id": tid}})
        return _plan("handled", "Escalated to a person", actions=acts,
                     forbidden=["helpdesk_reply"])

    # duplicate handling
    dup = _duplicate_flag(ticket, payload, text)
    if dup:
        if not _has_lookup(facts, "helpdesk_search"):
            q = oid or cid
            if q:
                return _plan("deferred", "Searching for duplicate tickets",
                             lookup=[{"tool": "helpdesk_search", "arguments": {"query": q}}])
        ids = _search_ids(_dict(facts.get("lookup_results")).get("helpdesk_search"))
        if not ids:
            for step in _list(facts.get("lookup_steps")):
                st = _dict(step)
                if st.get("tool") == "helpdesk_search":
                    ids = _search_ids(st.get("result"))
                    break
        other = [i for i in ids if i and i != tid]
        if other and tid:
            target = other[0]
            acts = [{"tool": "helpdesk_merge",
                     "arguments": {"idempotency_key": _idem("merge", req, tid, target),
                                   "into_ticket_id": target, "ticket_id": tid}}]
            return _plan("handled", "Merged duplicate ticket", actions=acts,
                         forbidden=["helpdesk_reply"])

    # change requests
    low = _low(text)
    is_skip = _has_word(text, ["skip"])
    is_pause = _has_word(text, ["pause"])
    is_cancel = _has_word(text, ["cancel"])
    is_swap = _has_word(text, ["swap"])
    is_addr = _has_word(text, ["address"]) and _has_word(text, ["change", "update", "new", "move", "deliver"])

    if is_skip or is_pause or is_cancel or is_swap or is_addr:
        if not sid and (is_skip or is_pause or is_cancel or is_swap):
            if oid and not _has_lookup(facts, "orders_get"):
                return _plan("deferred", "Loading order", lookup=[{"tool": "orders_get", "arguments": {"order_id": oid}}])
            if not sid:
                return _plan("handled", "Need subscription details",
                             actions=_companions(tid, "Thanks for your message. We couldn't find your subscription, so a member of the team will follow up. " + SIGN, req, solved=False))
        if is_skip or is_pause or is_cancel or is_swap:
            if not _has_lookup(facts, "orders_get_subscription") and sid:
                return _plan("deferred", "Loading subscription",
                             lookup=[{"tool": "orders_get_subscription", "arguments": {"subscription_id": sid}}])
            if not _has_lookup(facts, "kitchen_get_cutoffs"):
                return _plan("deferred", "Loading cutoffs", lookup=[{"tool": "kitchen_get_cutoffs", "arguments": {}}])
        if is_addr:
            need = []
            if oid and not _has_lookup(facts, "orders_get"):
                need.append({"tool": "orders_get", "arguments": {"order_id": oid}})
            if sid and not _has_lookup(facts, "orders_get_subscription"):
                need.append({"tool": "orders_get_subscription", "arguments": {"subscription_id": sid}})
            if cid and not _has_lookup(facts, "orders_search"):
                need.append({"tool": "orders_search", "arguments": {"customer": cid}})
            if need:
                return _plan("deferred", "Loading order details", lookup=need)

        tool = None
        args = {}
        if is_skip:
            week = _extract_week(text) or _s(_first(payload, ["week"]))
            if not week:
                return _plan("handled", "Need skip week",
                             actions=_companions(tid, "Happy to skip a box for you. Which week would you like to skip? " + SIGN, req, solved=False))
            tool = "subscription_skip"
            args = {"subscription_id": sid, "week": week}
        elif is_pause:
            until = _extract_week(text) or _s(_first(payload, ["until_week", "until"]))
            if not until:
                return _plan("handled", "Need pause week",
                             actions=_companions(tid, "Happy to pause your boxes. Until which week would you like to pause? " + SIGN, req, solved=False))
            tool = "subscription_pause"
            args = {"subscription_id": sid, "until_week": until}
        elif is_cancel:
            tool = "subscription_cancel"
            args = {"subscription_id": sid}
        elif is_swap:
            meal = _extract_meal(text) or _s(_first(payload, ["meal"]))
            if not meal:
                return _plan("handled", "Need meal name",
                             actions=_companions(tid, "Happy to swap a meal. Which meal would you like instead? " + SIGN, req, solved=False))
            allergens = _low(" ".join(_s(x) for x in _list(sub.get("allergens"))))
            if allergens and _low(meal) in allergens:
                return _plan("handled", "Allergen conflict",
                             actions=_companions(tid, "Sorry, we can't swap to that meal because it contains one of your declared allergens. " + SIGN, req, solved=False))
            tool = "subscription_swap"
            args = {"subscription_id": sid, "meal": meal}
        else:
            addr = _extract_address(text) or _s(_first(payload, ["address"]))
            if not addr:
                return _plan("handled", "Need new address",
                             actions=_companions(tid, "Happy to update your address. What is the new delivery address? " + SIGN, req, solved=False))
            tool = "orders_update_address"
            args = {"order_id": oid, "address": addr}

        if tool in POLICY["ticket.created"]["approval_required"] or office:
            if state == "rejected":
                return _plan("rejected", "Approval rejected", actions=[])
            if state != "approved":
                ch = _approval_channel(office)
                reason = "Office account change needs approval" if office else "Subscription change needs approval"
                return _plan("deferred", "Approval requested", requires_approval=True, approval_reason=reason,
                             actions=[_approval_request(tid, oid, 0, ch, reason, req)])
        args["idempotency_key"] = _idem(tool, req, tid or oid)
        acts = [{"tool": tool, "arguments": args}]
        acts += _companions(tid, "All done — your request has been actioned. " + SIGN, req)
        return _plan("handled", "Change applied", actions=acts)

    # money claims
    missing_claim = _missing_claim(text)
    spoiled_claim = _spoiled_claim(text)
    if not missing_claim and not spoiled_claim:
        return _plan("handled", "No actionable claim",
                     actions=_companions(tid, "Thanks for getting in touch. " + SIGN, req))

    if not _has_lookup(facts, "orders_get") and oid:
        return _plan("deferred", "Loading order", lookup=[{"tool": "orders_get", "arguments": {"order_id": oid}}])
    if not _has_lookup(facts, "payments_get") and oid:
        return _plan("deferred", "Loading payments", lookup=[{"tool": "payments_get", "arguments": {"order_id": oid}}])

    whole = _whole_box_claim(text)
    actions = []
    amounts = []
    if missing_claim:
        amt = _compute_amount(text, order, payments, whole)
        if amt:
            amounts.append(amt)
            actions.append({"tool": "payments_refund",
                            "arguments": {"amount": amt, "idempotency_key": _idem("refund", req, oid),
                                          "order_id": oid, "reason": "Missing item refund"}})
    if spoiled_claim:
        if not _photo_positive(text):
            return _plan("handled", "Photo required",
                         actions=_companions(tid, "Sorry to hear that. Could you send us a photo of the item so we can help? " + SIGN, req, solved=False))
        amt = _compute_amount(text, order, payments, whole)
        if amt:
            amounts.append(amt)
            actions.append({"tool": "payments_issue_credit",
                            "arguments": {"amount": amt, "idempotency_key": _idem("credit", req, oid),
                                          "order_id": oid, "reason": "Spoiled item credit"}})

    if not actions:
        return _plan("handled", "No amount to move",
                     actions=_companions(tid, "Thanks for getting in touch. " + SIGN, req))

    max_amt = max(amounts) if amounts else 0
    needs = office or any(a["tool"] in POLICY["ticket.created"]["approval_required"] for a in actions) or max_amt >= 30000
    if needs:
        if state == "rejected":
            return _plan("rejected", "Approval rejected", actions=[])
        if state != "approved":
            ch = _approval_channel(office)
            reason = "Office account refund needs approval" if office else "Refund of €300.00 or more needs approval"
            return _plan("deferred", "Approval requested", requires_approval=True, approval_reason=reason,
                         amount_cents=max_amt, actions=[_approval_request(tid, oid, max_amt, ch, reason, req)])

    acts = actions + _companions(tid, "We've sorted that for you. " + SIGN, req)
    return _plan("handled", "Money action applied", actions=acts,
                 amount_cents=amounts[0] if len(set(amounts)) == 1 else None)


def _handle_packing(delivery, facts):
    payload = _dict(delivery.get("payload"))
    req = _s(delivery.get("request_id"))
    week = _s(_first(payload, ["week", "week_id", "period"])) or "current"
    summary = _s(_first(payload, ["summary", "text", "description"])) or "Weekly packing report"
    acts = [{"tool": "kitchen_file_packing_report",
             "arguments": {"idempotency_key": _idem("packing", req, week), "summary": summary, "week": week}}]
    return _plan("handled", "Packing report filed", actions=acts)


def evaluate(delivery, facts):
    try:
        delivery = _dict(delivery)
        facts = _dict(facts)
        kind = _s(delivery.get("kind"))
        if kind == "ticket.created":
            return _handle_ticket(delivery, facts)
        if kind == "schedule.packing_report":
            return _handle_packing(delivery, facts)
        if kind in ("approval_decision", "customer_request"):
            return _plan("handled", "No action required", actions=[])
        return _plan("handled", "Unsupported delivery kind", actions=[])
    except Exception as exc:
        return _plan("handled", "Error: " + str(exc), actions=[])
