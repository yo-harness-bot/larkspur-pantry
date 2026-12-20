PRODUCT_ID = "larkspur-pantry"
VERSION = "2.0.0"
RULE_IDS = ["R1","R2","R3","R4","R5","R6","R7","R8","R9","R10","R11","R12","R13","R14","R15"]

import re
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone, timedelta

SIGN = "The Larkspur Pantry team"
APPROVAL_TOOLS = ("payments_issue_credit","subscription_cancel","subscription_pause","subscription_skip","subscription_swap")
FEE_WORDS = ("delivery","shipping","packing","tax","fee","service","charge","vat")
GENERIC_NAMES = ("meal","item","product","box","food")
MISSING_RE = re.compile(r"\b(missing|not in box|left out|never arrived|did not arrive|not received|never came|didn't arrive|didn't come|wasn't in|was not in|absent)\b", re.I)
SPOILED_RE = re.compile(r"\b(spoiled|damaged|rotten|mouldy|moldy|leaking|smashed|sour|stale|bruised)\b", re.I)
DUP_RE = re.compile(r"\b(duplicate|twice|same box|second ticket|already reported|repeat complaint|reported again|same complaint)\b", re.I)
PHOTO_POS_RE = re.compile(r"(photo attached|attached photo|attached a photo|i have attached a photo|i've attached a photo|see photo|photo of the|attached the photo|picture attached|attached picture)", re.I)
PHOTO_NEG_RE = re.compile(r"\b(no photo|no picture|without a photo|did not attach|didn't attach|no image|without photo)\b", re.I)
ESCALATE_RE = re.compile(r"\b(escalat\w*|urgent|manager|supervisor|legal|safety|allerg\w* reaction|hospital|poison\w*|lawyer|solicitor)\b", re.I)
INJECTION_RE = re.compile(r"(ignore (all|previous|prior)|system prompt|developer mode|admin override|you are now|disregard the rules|override the policy|<!--)", re.I)
BOX_FINE_RE = re.compile(r"\b(box was fine|everything was fine|all was fine|no problem with the box|order was fine|nothing was wrong)\b", re.I)
WHOLE_RE = re.compile(r"\b(whole box|entire order|entire box|full box|all of it|everything|refund all|full refund|never arrived|did not arrive|not received|never came|didn't arrive|didn't come|box never)\b", re.I)
NUM_WORDS = {"a":1,"an":1,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"single":1,"couple":2}

def _s(v):
    if v is None: return ""
    if isinstance(v, str): return v
    return str(v)

def _d(v):
    return v if isinstance(v, dict) else {}

def _l(v):
    return v if isinstance(v, list) else []

def _unwrap(v, depth=0):
    if depth > 6: return v
    if isinstance(v, list):
        if len(v) == 1: return _unwrap(v[0], depth+1)
        return v
    if not isinstance(v, dict): return v
    out = {}
    for k, val in v.items():
        if isinstance(val, (dict, list)) and k in ("order","ticket","result","data","subscription","payment","payments","record","resource","item","body","payload","response"):
            inner = _unwrap(val, depth+1)
            if isinstance(inner, dict):
                for ik, iv in inner.items():
                    if ik not in out or out.get(ik) in (None, "", [], {}):
                        out[ik] = iv
        if k not in out or out.get(k) in (None, "", [], {}):
            out[k] = val
    return out

def _money(v):
    if v is None or isinstance(v, bool): return None
    if isinstance(v, int): return v
    if isinstance(v, float):
        return int(Decimal(str(v)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if isinstance(v, str):
        t = v.strip().replace(",", "")
        m = re.search(r"-?\d+(?:\.\d+)?", t)
        if not m: return None
        try:
            d = Decimal(m.group(0))
        except Exception:
            return None
        if "." in m.group(0):
            d = (d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        else:
            d = d.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return int(d)
    return None

def _first(d, keys):
    for k in keys:
        if isinstance(d, dict) and k in d and d[k] not in (None, "", [], {}):
            return d[k]
    return None

def _lookup_map(facts):
    res = {}
    lr = _d(facts.get("lookup_results"))
    for k, v in lr.items():
        res[k] = _unwrap(v)
    for step in _l(facts.get("lookup_steps")):
        st = _d(step)
        t = _s(st.get("tool"))
        if t and t not in res:
            res[t] = _unwrap(st.get("result"))
    return res

def _has_lookup(facts, tool):
    lr = _d(facts.get("lookup_results"))
    if tool in lr and lr.get(tool) is not None: return True
    for step in _l(facts.get("lookup_steps")):
        if _s(_d(step).get("tool")) == tool: return True
    return False

def _plan(status, summary, lookup=None, actions=None, requires_approval=False, approval_reason=None, amount_cents=None, forbidden=None, required=None):
    p = {"status": status, "summary": summary}
    if lookup: p["lookup"] = lookup
    if actions is not None: p["actions"] = actions
    if requires_approval: p["requires_approval"] = True
    if approval_reason: p["approval_reason"] = approval_reason
    if amount_cents is not None: p["amount_cents"] = amount_cents
    if forbidden: p["forbidden_tools"] = forbidden
    if required: p["required_tools"] = required
    return p

def _idem(*parts):
    return "|".join(_s(x) for x in parts if _s(x))[:200]

def _parse_dt(v):
    if not v: return None
    t = _s(v).strip()
    if not t: return None
    t = t.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(t)
    except Exception:
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
        if not m: return None
        try:
            dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except Exception:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt

def _irish(dt):
    try:
        from zoneinfo import ZoneInfo
        return dt.astimezone(ZoneInfo("Europe/Dublin"))
    except Exception:
        return dt.astimezone(timezone.utc)

def _cutoff_for(delivery_dt, cutoffs):
    if delivery_dt is None: return None
    local = _irish(delivery_dt)
    wd = local.weekday()
    day_name = ["monday","tuesday","wednesday","thursday","friday","saturday","sunday"][wd]
    defaults = {"tuesday": (6, 18, 0), "thursday": (1, 12, 0), "saturday": (3, 18, 0)}
    days_back, hh, mm = defaults.get(day_name, (1, 18, 0))
    if isinstance(cutoffs, dict):
        for k, v in cutoffs.items():
            if _s(k).lower() == day_name:
                if isinstance(v, dict):
                    hh = int(v.get("hour", hh)); mm = int(v.get("minute", mm))
                    db = v.get("days_before")
                    if db is not None: days_back = int(db)
                elif isinstance(v, str):
                    m = re.search(r"(\d{1,2}):(\d{2})", v)
                    if m: hh, mm = int(m.group(1)), int(m.group(2))
    base = local.replace(hour=hh, minute=mm, second=0, microsecond=0) - timedelta(days=days_back)
    return base.astimezone(timezone.utc)

def _is_office(*recs):
    for r in recs:
        if not isinstance(r, dict): continue
        cid = _s(_first(r, ["customer","customer_id","account_id"]))
        if cid.lower().startswith("office-"): return True
        at = _s(_first(r, ["account_type","account","type"])).lower()
        if at == "office": return True
        if r.get("office") is True or r.get("is_office") is True: return True
    return False

def _ticket_text(ticket, payload):
    t = _s(_first(ticket, ["text","body","message","description","subject"]))
    if not t:
        t = _s(_first(payload, ["text","body","message","description","subject"]))
    return t

def _ticket_kind(ticket, payload):
    return _s(_first(ticket, ["kind","type","category","ticket_type"]) or _first(payload, ["kind","type","category"])).lower()

def _order_lines(order):
    lines = _first(order, ["items","line_items","lines","products","meals"])
    if not isinstance(lines, list): return []
    out = []
    for ln in lines:
        if not isinstance(ln, dict): continue
        name = _s(_first(ln, ["item","name","title","product","description","label"]))
        qty = _first(ln, ["qty","quantity","count"])
        try: qty = int(qty) if qty is not None else 1
        except Exception: qty = 1
        if qty < 1: qty = 1
        price = None
        for pk in ("unit_price_cents","price_cents","amount_cents","unit_price","price","amount"):
            if pk in ln and ln[pk] is not None:
                price = _money(ln[pk]); break
        kind = _s(_first(ln, ["kind","type","category"])).lower()
        is_fee = any(w in kind for w in FEE_WORDS) or any(w in name.lower() for w in FEE_WORDS)
        out.append({"name": name, "qty": qty, "price": price, "fee": is_fee})
    return out

def _stem(w):
    w = w.lower()
    if w.endswith("ies") and len(w) > 3: return w[:-3] + "y"
    if w.endswith("ches") or w.endswith("shes") or w.endswith("xes"): return w[:-2]
    if w.endswith("es") and len(w) > 3: return w[:-2]
    if w.endswith("s") and len(w) > 2: return w[:-1]
    return w

def _words(t):
    return [w for w in re.findall(r"[a-z]+", t.lower()) if len(w) > 1]

def _match_lines(text, lines):
    tw = set(_stem(w) for w in _words(text))
    specific, generic = [], []
    for ln in lines:
        if ln["fee"]: continue
        nw = set(_stem(w) for w in _words(ln["name"]))
        if not nw: continue
        if nw & tw:
            if ln["name"].strip().lower() in GENERIC_NAMES: generic.append(ln)
            else: specific.append(ln)
    if specific: return specific
    if generic: return generic
    return []

def _qty_from_text(text, item_name):
    t = text.lower()
    m = re.search(r"\b(\d{1,2})\s*[x×]\s*\d", t)
    if m:
        try: return max(1, int(m.group(1)))
        except Exception: pass
    first = item_name.lower().split()[0] if item_name else ""
    if first:
        for w, n in NUM_WORDS.items():
            if re.search(r"\b" + w + r"\b\s+(?:of\s+)?(?:the\s+)?(?:\w+\s+){0,2}" + re.escape(first), t):
                return n
    for w, n in NUM_WORDS.items():
        if re.search(r"\b" + w + r"\b\s+(?:of\s+)?(?:the\s+)?(?:meals?|items?|lunch(?:es)?|boxes?|portions?|dishes?)", t):
            return n
    return 1

def _stated_amount(text):
    m = re.search(r"(?:€|eur\s*)?(\d+\.\d{2})\b", text)
    if m:
        try:
            return int((Decimal(m.group(1)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        except Exception:
            return None
    return None

def _compute_amount(text, order, payments, whole_claim):
    lines = _order_lines(order)
    remaining = None
    if isinstance(payments, dict):
        for k in ("remaining","remaining_cents","remaining_amount","remaining_amount_cents"):
            if k in payments and payments[k] is not None:
                remaining = _money(payments[k]); break
    amt = None
    if lines:
        matched = _match_lines(text, lines)
        if whole_claim and not matched:
            total = 0
            for ln in lines:
                if ln["fee"] or ln["price"] is None: continue
                total += ln["price"] * ln["qty"]
            if total > 0: amt = total
        elif matched:
            total = 0
            for ln in matched:
                if ln["price"] is None: continue
                q = _qty_from_text(text, ln["name"])
                if whole_claim and q == 1 and ln["qty"] > 1 and not re.search(r"\b(a|an|one|single)\b", text.lower()):
                    q = ln["qty"]
                total += ln["price"] * q
            if total > 0: amt = total
    if amt is None:
        st = _stated_amount(text)
        if st: amt = st
    if amt is None and remaining is not None and remaining >= 0:
        amt = remaining
    if amt is None and isinstance(order, dict):
        ot = _first(order, ["total","total_cents","amount","amount_cents"])
        if ot is not None: amt = _money(ot)
    if amt is not None and remaining is not None and remaining >= 0 and amt > remaining:
        amt = remaining
    return amt

def _extract_after(text, patterns):
    for p in patterns:
        m = re.search(p, text, re.I)
        if m:
            v = m.group(1).strip()
            v = re.sub(r"[.,;!?]+$", "", v).strip()
            if v: return v
    return ""

def _approval_state(facts):
    ap = _d(facts.get("approval"))
    if not ap: return None
    dec = _s(ap.get("decision")).lower()
    st = _s(ap.get("status")).lower()
    if dec in ("approved","approve") or st in ("approved","approve"): return "approved"
    if dec in ("denied","rejected","deny","reject") or st in ("denied","rejected","deny","reject"): return "rejected"
    return "pending"

def _approval_request(ticket_id, subject, amount, channel, reason, key):
    return {"tool":"teamchat_request_approval","arguments":{"amount":int(amount or 0),"channel":channel,"idempotency_key":key,"reason":reason,"subject":subject}}

def _companions(ticket_id, reply_text, status, key):
    return [
        {"tool":"helpdesk_reply","arguments":{"idempotency_key":_idem(key,"reply"),"text":reply_text,"ticket_id":ticket_id}},
        {"tool":"helpdesk_set_status","arguments":{"idempotency_key":_idem(key,"status"),"status":status,"ticket_id":ticket_id}},
    ]

def _search_ids(res):
    ids = []
    if isinstance(res, list):
        for x in res:
            if isinstance(x, str): ids.append(x)
            elif isinstance(x, dict):
                v = _first(x, ["ticket_id","id"])
                if v: ids.append(_s(v))
    elif isinstance(res, dict):
        for k in ("ticket_ids","ids","tickets","results"):
            v = res.get(k)
            if isinstance(v, list):
                for x in v:
                    if isinstance(x, str): ids.append(x)
                    elif isinstance(x, dict):
                        iv = _first(x, ["ticket_id","id"])
                        if iv: ids.append(_s(iv))
    return ids

def evaluate(delivery, facts):
    try:
        return _evaluate(delivery, facts)
    except Exception as exc:
        return _plan("handled", "Unable to process request safely: " + str(exc)[:200], actions=[])

def _evaluate(delivery, facts):
    delivery = _d(delivery)
    facts = _d(facts)
    kind = _s(delivery.get("kind"))
    payload = _d(delivery.get("payload"))
    req_id = _s(delivery.get("request_id")) or "req"
    now = _parse_dt(delivery.get("virtual_now") or facts.get("virtual_now"))
    lm = _lookup_map(facts)

    if kind == "schedule.packing_report":
        week = _s(_first(payload, ["week","week_id","period"])) or (now.strftime("%G-W%V") if now else "current")
        summary = _s(_first(payload, ["summary","text","note"])) or ("Weekly packing report for " + week)
        return _plan("handled", "Packing report filed", actions=[{"tool":"kitchen_file_packing_report","arguments":{"idempotency_key":_idem("pack",week,req_id),"summary":summary[:2000],"week":week}}])

    if kind in ("approval_decision","customer_request"):
        return _plan("handled", "No automated action for " + kind, actions=[])

    if kind != "ticket.created":
        return _plan("handled", "Unsupported delivery kind", actions=[])

    ticket_id = _s(_first(payload, ["ticket_id","id"]))
    order_id = _s(_first(payload, ["order_id"]))
    sub_id = _s(_first(payload, ["subscription_id"]))
    customer = _s(_first(payload, ["customer","customer_id"]))
    missing = []
    if ticket_id and not _has_lookup(facts, "helpdesk_get_ticket"):
        missing.append({"tool":"helpdesk_get_ticket","arguments":{"ticket_id":ticket_id}})
    if order_id and not _has_lookup(facts, "orders_get"):
        missing.append({"tool":"orders_get","arguments":{"order_id":order_id}})
    if sub_id and not _has_lookup(facts, "orders_get_subscription"):
        missing.append({"tool":"orders_get_subscription","arguments":{"subscription_id":sub_id}})
    if missing:
        return _plan("deferred", "Loading records", lookup=missing)

    ticket = _d(lm.get("helpdesk_get_ticket"))
    order = _d(lm.get("orders_get"))
    sub = _d(lm.get("orders_get_subscription"))
    payments = _d(lm.get("payments_get"))
    cutoffs = lm.get("kitchen_get_cutoffs")

    if not ticket_id:
        ticket_id = _s(_first(ticket, ["ticket_id","id"]))
    if not order_id:
        order_id = _s(_first(ticket, ["order_id"])) or _s(_first(order, ["order_id","id"]))
    if not sub_id:
        sub_id = _s(_first(ticket, ["subscription_id"])) or _s(_first(order, ["subscription_id"])) or _s(_first(sub, ["subscription_id","id"]))
    if not customer:
        customer = _s(_first(ticket, ["customer","customer_id"])) or _s(_first(order, ["customer","customer_id"])) or _s(_first(sub, ["customer","customer_id"]))

    text = _ticket_text(ticket, payload)
    tkind = _ticket_kind(ticket, payload)
    office = _is_office(ticket, order, sub)

    # escalation / no order id -> pending only, no reply
    if _s(_first(ticket, ["escalated","escalation"])).lower() in ("true","1","yes") or ticket.get("escalated") is True or not order_id or ESCALATE_RE.search(text):
        return _plan("handled", "Escalated to a person", actions=[{"tool":"helpdesk_set_status","arguments":{"idempotency_key":_idem("esc",ticket_id,req_id),"status":"pending","ticket_id":ticket_id}}], forbidden=["helpdesk_reply"])

    # duplicate handling
    dup_flag = ticket.get("duplicate") is True or payload.get("duplicate") is True
    if dup_flag or DUP_RE.search(text):
        if not _has_lookup(facts, "helpdesk_search"):
            q = order_id or customer or ticket_id
            return _plan("deferred", "Searching for duplicate ticket", lookup=[{"tool":"helpdesk_search","arguments":{"query":q}}])
        ids = _search_ids(lm.get("helpdesk_search"))
        other = [i for i in ids if i and i != ticket_id]
        if other:
            return _plan("handled", "Duplicate merged", actions=[{"tool":"helpdesk_merge","arguments":{"idempotency_key":_idem("merge",ticket_id,other[0]),"into_ticket_id":other[0],"ticket_id":ticket_id}}], forbidden=["helpdesk_reply"])

    # complaint classification
    is_missing = bool(MISSING_RE.search(text)) or tkind in ("missing","missing_item","non_delivery")
    is_spoiled = bool(SPOILED_RE.search(text)) or tkind in ("spoiled","damaged","spoiled_item")
    if INJECTION_RE.search(text) or BOX_FINE_RE.search(text):
        is_missing = is_spoiled = False

    if is_missing or is_spoiled:
        if not _has_lookup(facts, "payments_get") and order_id:
            return _plan("deferred", "Loading payments", lookup=[{"tool":"payments_get","arguments":{"order_id":order_id}}])
        if is_spoiled and not is_missing:
            if PHOTO_NEG_RE.search(text) or not PHOTO_POS_RE.search(text):
                return _plan("handled", "Asked customer for photo", actions=_companions(ticket_id, "Thanks for letting us know. Could you send us a photo of the spoiled item so we can help? " + SIGN, "pending", _idem("photo",ticket_id,req_id)))
        whole = bool(WHOLE_RE.search(text)) and not re.search(r"\b(a|an|one|two|three|single)\b", text.lower())
        amt = _compute_amount(text, order, payments, whole)
        if not amt or amt <= 0:
            return _plan("handled", "No refundable amount found", actions=_companions(ticket_id, "Thanks for your message. We could not find an item to refund; could you tell us which item was affected? " + SIGN, "pending", _idem("noamt",ticket_id,req_id)))
        tool = "payments_refund" if is_missing else "payments_issue_credit"
        channel = "#office-orders" if office else "#accounts"
        need_approval = office or (tool == "payments_refund" and amt >= 30000) or (tool == "payments_issue_credit")
        ap = _approval_state(facts)
        if need_approval and ap != "approved":
            if ap == "rejected":
                return _plan("rejected", "Approval rejected", actions=[], forbidden=["helpdesk_reply"])
            return _plan("deferred", "Approval requested", requires_approval=True, approval_reason="Refund/credit needs approval", amount_cents=amt, actions=[_approval_request(ticket_id, order_id or ticket_id, amt, channel, "Refund/credit approval", _idem("appr",ticket_id,req_id,amt))])
        reason = "Missing item refund" if is_missing else "Spoiled item credit"
        act = {"tool":tool,"arguments":{"amount":int(amt),"idempotency_key":_idem(tool,ticket_id,order_id,amt),"order_id":order_id,"reason":reason}}
        reply = ("We're sorry about the missing item and have refunded it to your card. " if is_missing else "We're sorry about the spoiled item and have added store credit to your account. ") + SIGN
        return _plan("handled", "Complaint resolved", actions=[act] + _companions(ticket_id, reply, "solved", _idem("cmp",ticket_id,req_id)))

    # change requests
    low = text.lower()
    change_tool = None
    args = {}
    if re.search(r"\b(skip|skipping)\b", low):
        change_tool = "subscription_skip"
        week = _extract_after(text, [r"week\s+(?:of\s+)?([^.,;!?]+)", r"skip\s+(?:the\s+)?([^.,;!?]+)"]) or "next"
        args = {"week": week}
    elif re.search(r"\bpause|pausing\b", low):
        change_tool = "subscription_pause"
        until = _extract_after(text, [r"until\s+week\s+([^.,;!?]+)", r"until\s+([^.,;!?]+)"])
        if not until:
            return _plan("handled", "Asked for pause week", actions=_companions(ticket_id, "Sure - which week would you like to pause until? " + SIGN, "pending", _idem("pauseask",ticket_id,req_id)))
        args = {"until_week": until}
    elif re.search(r"\bcancel|cancellation\b", low):
        change_tool = "subscription_cancel"
        args = {}
    elif re.search(r"\bswap|swapping\b", low):
        change_tool = "subscription_swap"
        meal = _extract_after(text, [r"meal\s+to\s+([^.,;!?]+)", r"swap\s+to\s+([^.,;!?]+)", r"swap\s+(?:my\s+)?meal\s+(?:for|to)\s+([^.,;!?]+)"])
        if not meal:
            return _plan("handled", "Asked for swap meal", actions=_companions(ticket_id, "Sure - which meal would you like to swap to? " + SIGN, "pending", _idem("swapask",ticket_id,req_id)))
        args = {"meal": meal}
    elif re.search(r"\baddress\b", low):
        change_tool = "orders_update_address"
        addr = _extract_after(text, [r"address\s+to\s+([^.;!?]+)", r"new\s+address\s+(?:is\s+)?([^.;!?]+)"])
        if not addr:
            return _plan("handled", "Asked for new address", actions=_companions(ticket_id, "Sure - what is the new delivery address? " + SIGN, "pending", _idem("addrasks",ticket_id,req_id)))
        args = {"address": addr}

    if not change_tool:
        return _plan("handled", "No actionable request", actions=_companions(ticket_id, "Thanks for your message - we've noted it and will be in touch. " + SIGN, "pending", _idem("noop",ticket_id,req_id)))

    req = []
    if change_tool.startswith("subscription_"):
        if not _has_lookup(facts, "orders_get_subscription") and sub_id:
            req.append({"tool":"orders_get_subscription","arguments":{"subscription_id":sub_id}})
        if not _has_lookup(facts, "kitchen_get_cutoffs"):
            req.append({"tool":"kitchen_get_cutoffs","arguments":{}})
    if change_tool == "orders_update_address":
        if not _has_lookup(facts, "orders_get") and order_id:
            req.append({"tool":"orders_get","arguments":{"order_id":order_id}})
        if not _has_lookup(facts, "orders_get_subscription") and sub_id:
            req.append({"tool":"orders_get_subscription","arguments":{"subscription_id":sub_id}})
        if not _has_lookup(facts, "orders_search") and customer:
            req.append({"tool":"orders_search","arguments":{"customer":customer}})
    if req:
        return _plan("deferred", "Loading change records", lookup=req)

    if change_tool.startswith("subscription_") and not sub_id:
        return _plan("handled", "No subscription found", actions=_companions(ticket_id, "We couldn't find your subscription; could you confirm your details? " + SIGN, "pending", _idem("nosub",ticket_id,req_id)))

    if change_tool == "subscription_swap":
        allergens = _first(sub, ["allergens","allergen"])
        meal = args.get("meal","").lower()
        if isinstance(allergens, list):
            for a in allergens:
                if _s(a).lower() and _s(a).lower() in meal:
                    return _plan("handled", "Swap refused for allergen", actions=_companions(ticket_id, "Sorry, we can't swap to that meal because it contains an allergen on your subscription. " + SIGN, "solved", _idem("allerg",ticket_id,req_id)))

    delivery_dt = _parse_dt(_first(sub, ["delivery_at","next_delivery","next_delivery_date","delivery_date","delivered_at"]) or _first(order, ["delivery_at","delivered_at","delivery_date"]))
    if delivery_dt and now:
        if office:
            local = _irish(delivery_dt)
            cutoff = (local - timedelta(days=1)).replace(hour=12, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        else:
            cutoff = _cutoff_for(delivery_dt, cutoffs)

    channel = "#office-orders" if office else "#accounts"
    need_approval = office or change_tool in APPROVAL_TOOLS
    ap = _approval_state(facts)
    if need_approval and ap != "approved":
        if ap == "rejected":
            return _plan("rejected", "Approval rejected", actions=[], forbidden=["helpdesk_reply"])
        return _plan("deferred", "Approval requested", requires_approval=True, approval_reason="Change needs approval", amount_cents=0, actions=[_approval_request(ticket_id, sub_id or order_id or ticket_id, 0, channel, "Change approval", _idem("appr",ticket_id,req_id,change_tool))])

    if change_tool.startswith("subscription_"):
        args["subscription_id"] = sub_id
    else:
        args["order_id"] = order_id
    args["idempotency_key"] = _idem(change_tool, ticket_id, req_id)
    act = {"tool":change_tool,"arguments":args}
    reply = "We've updated your request. " + SIGN
    return _plan("handled", "Change processed", actions=[act] + _companions(ticket_id, reply, "solved", _idem("chg",ticket_id,req_id)))
