from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

PRODUCT_ID = "larkspur-pantry"
VERSION = "1.0.0"
RULE_IDS = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11", "R12", "R13", "R14", "R15"]

SIGNATURE = "The Larkspur Pantry team"
APPROVAL_LIMIT_CENTS = 30000
OFFICE_CUTOFF_HOUR = 12

LOOKUP_TOOLS = {
    "helpdesk_get_ticket", "helpdesk_search", "kitchen_get_cutoffs", "orders_get",
    "orders_get_subscription", "orders_search", "payments_get", "policy_list",
    "policy_read", "teamchat_get_approval",
}

IDENTIFIER_TOOLS = {
    "approval_id": "teamchat_get_approval",
    "order_id": "orders_get",
    "page_id": "policy_read",
    "subscription_id": "orders_get_subscription",
    "ticket_id": "helpdesk_get_ticket",
}

KIND_ALLOWED = {
    "ticket.created": {
        "helpdesk_get_ticket", "helpdesk_merge", "helpdesk_reply", "helpdesk_search",
        "helpdesk_set_status", "kitchen_get_cutoffs", "orders_get", "orders_get_subscription",
        "orders_search", "orders_update_address", "payments_get", "payments_issue_credit",
        "payments_refund", "policy_list", "policy_read", "subscription_pause",
        "subscription_skip", "teamchat_get_approval", "teamchat_request_approval",
    },
    "schedule.packing_report": {
        "helpdesk_get_ticket", "helpdesk_search", "kitchen_file_packing_report",
        "kitchen_get_cutoffs", "orders_get", "orders_get_subscription", "orders_search",
        "payments_get", "policy_list", "policy_read", "teamchat_get_approval",
    },
    "approval_decision": {
        "helpdesk_get_ticket", "helpdesk_search", "kitchen_get_cutoffs", "orders_get",
        "orders_get_subscription", "orders_search", "payments_get", "policy_list",
        "policy_read", "teamchat_get_approval",
    },
    "customer_request": {
        "helpdesk_get_ticket", "helpdesk_search", "kitchen_get_cutoffs", "orders_get",
        "orders_get_subscription", "orders_search", "payments_get", "policy_list",
        "policy_read", "teamchat_get_approval",
    },
}

MUTATING_BY_KIND = {
    "ticket.created": {
        "helpdesk_merge", "helpdesk_reply", "helpdesk_set_status", "orders_update_address",
        "payments_issue_credit", "payments_refund", "subscription_pause", "subscription_skip",
        "teamchat_request_approval",
    },
    "schedule.packing_report": {"kitchen_file_packing_report"},
    "approval_decision": set(),
    "customer_request": set(),
}

APPROVAL_REQUIRED_TOOLS = {
    "payments_issue_credit", "subscription_cancel", "subscription_pause",
    "subscription_skip", "subscription_swap",
}

ESCALATION_WORDS = (
    "escalat", "urgent", "safety", "allergic reaction", "anaphyla", "hospital",
    "lawyer", "legal", "solicitor", "food poisoning", "sick after", "danger",
    "emergency", "police", "injur",
)

DUPLICATE_WORDS = (
    "duplicate", "second ticket", "twice", "again about", "same box",
    "same complaint", "already reported", "already complained", "repeat",
)


def _s(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    return str(v)


def _d(v):
    return v if isinstance(v, dict) else {}


def _l(v):
    return v if isinstance(v, list) else []


def _first(d, keys, default=None):
    d = _d(d)
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default


def _int(v, default=None):
    if isinstance(v, bool):
        return default
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    if isinstance(v, str):
        t = v.strip().replace(",", "")
        m = re.search(r"-?\d+", t)
        if m:
            try:
                return int(m.group(0))
            except Exception:
                return default
    return default


def _truthy(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y", "on")
    return False


def _parse_dt(v):
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    t = _s(v).strip()
    if not t:
        return None
    t = t.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(t)
    except Exception:
        dt = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
            try:
                dt = datetime.strptime(t, fmt)
                break
            except Exception:
                dt = None
        if dt is None:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _clean_value(v):
    t = _s(v).strip()
    t = re.sub(r"[\s,;.]+$", "", t)
    t = re.sub(r"^[\s,;.]+", "", t)
    return t.strip()


def _extract_after(text, patterns):
    t = _s(text)
    for pat in patterns:
        m = re.search(pat, t, flags=re.IGNORECASE)
        if m:
            val = m.group(1)
            val = re.split(r"(?<=[.!?])\s+", val)[0]
            val = _clean_value(val)
            if val:
                return val
    return ""


def _extract_week(text):
    t = _s(text)
    m = re.search(r"(?:until\s+week|until)\s+([A-Za-z0-9][A-Za-z0-9\-/ ]{0,40})", t, flags=re.IGNORECASE)
    if m:
        v = _clean_value(re.split(r"(?<=[.!?])\s+", m.group(1))[0])
        if v:
            return v
    m = re.search(r"\bweek\s+(?:of\s+)?([A-Za-z0-9][A-Za-z0-9\-/ ]{0,40})", t, flags=re.IGNORECASE)
    if m:
        v = _clean_value(re.split(r"(?<=[.!?])\s+", m.group(1))[0])
        if v:
            return v
    m = re.search(r"\b(?:next|this|following)\s+week\b", t, flags=re.IGNORECASE)
    if m:
        return _clean_value(m.group(0))
    return ""


def _extract_meal(text):
    return _extract_after(text, [
        r"swap(?:\s+my)?\s+meal\s+to\s+(.+?)(?:[.!?]|$)",
        r"swap\s+to\s+(.+?)(?:[.!?]|$)",
        r"change(?:\s+my)?\s+meal\s+to\s+(.+?)(?:[.!?]|$)",
        r"meal\s+to\s+(.+?)(?:[.!?]|$)",
    ])


def _extract_address(text):
    return _extract_after(text, [
        r"address\s+to\s+(.+?)(?:[.!?]|$)",
        r"deliver\s+to\s+(.+?)(?:[.!?]|$)",
        r"change\s+(?:my\s+)?address\s+to\s+(.+?)(?:[.!?]|$)",
    ])


def _extract_amount(text):
    t = _s(text)
    m = re.search(r"(?:€|eur\s*)\s*(\d+(?:[.,]\d{1,2})?)", t, flags=re.IGNORECASE)
    if not m:
        m = re.search(r"(\d+(?:[.,]\d{1,2})?)\s*(?:euro|eur|€)", t, flags=re.IGNORECASE)
    if not m:
        return None
    raw = m.group(1).replace(",", ".")
    try:
        return int(round(float(raw) * 100))
    except Exception:
        return None


def _has_photo(text, payload):
    t = _s(text).lower()
    if any(w in t for w in ("no photo", "without a photo", "without photo", "no picture",
                            "no image", "can't attach", "cannot attach", "didn't attach",
                            "did not attach")):
        return False
    if "photo" in t or "picture" in t or "image" in t or "photograph" in t:
        return True
    p = _d(payload)
    for k in ("photo", "photo_url", "image", "image_url", "attachment", "attachments", "has_photo"):
        if k in p and p[k]:
            return True
    return False


def _is_office(*objs):
    for o in objs:
        o = _d(o)
        for k in ("account_type", "account", "customer_type", "type"):
            if _s(o.get(k)).lower().startswith("office"):
                return True
        for k in ("office", "is_office", "office_account", "office_customer"):
            if _truthy(o.get(k)):
                return True
        cid = _s(_first(o, ("customer_id", "customer", "customerId")))
        if cid.lower().startswith("office-"):
            return True
    return False


def _is_escalation(text, ticket):
    t = (_s(text) + " " + _s(_d(ticket).get("text"))).lower()
    if _truthy(_d(ticket).get("escalated")) or _truthy(_d(ticket).get("is_escalated")):
        return True
    if _s(_d(ticket).get("priority")).lower() in ("urgent", "high", "escalated"):
        return True
    for w in ESCALATION_WORDS:
        if w in t:
            return True
    return False


def _lookup_map(facts):
    res = {}
    lr = _d(_d(facts).get("lookup_results"))
    for k, v in lr.items():
        res[_s(k)] = v
    for step in _l(_d(facts).get("lookup_steps")):
        step = _d(step)
        tool = _s(step.get("tool"))
        if tool and tool not in res:
            res[tool] = step.get("result")
    return res


def _has_lookup(facts, tool):
    lr = _d(_d(facts).get("lookup_results"))
    if tool in lr and lr.get(tool) is not None:
        return True
    for step in _l(_d(facts).get("lookup_steps")):
        if _s(_d(step).get("tool")) == tool:
            return True
    return False


def _approval_state(facts):
    a = _d(_d(facts).get("approval"))
    if not a:
        return None
    dec = _s(a.get("decision")).lower()
    st = _s(a.get("status")).lower()
    if dec in ("approved", "approve") or st in ("approved", "approve"):
        return "approved"
    if dec in ("denied", "rejected", "deny", "reject") or st in ("denied", "rejected", "deny", "reject"):
        return "rejected"
    if dec in ("pending",) or st in ("pending",):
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
    raw = "|".join(_s(p) for p in parts if _s(p))
    raw = re.sub(r"[^A-Za-z0-9_\-|:.]", "_", raw)
    return (raw or "larkspur")[:200]


def _search_ids(result):
    ids = []
    if isinstance(result, list):
        for item in result:
            if isinstance(item, str):
                ids.append(item)
            elif isinstance(item, dict):
                v = _first(item, ("ticket_id", "id", "ticketId"))
                if v:
                    ids.append(_s(v))
        return ids
    if isinstance(result, dict):
        for key in ("ticket_ids", "ids", "tickets", "results", "items", "data"):
            v = result.get(key)
            if isinstance(v, list):
                for item in v:
                    if isinstance(item, str):
                        ids.append(item)
                    elif isinstance(item, dict):
                        x = _first(item, ("ticket_id", "id", "ticketId"))
                        if x:
                            ids.append(_s(x))
                if ids:
                    return ids
        v = _first(result, ("ticket_id", "id"))
        if v:
            ids.append(_s(v))
    return ids


def _ticket_text(payload, ticket):
    t = _s(_d(ticket).get("text"))
    if t:
        return t
    return _s(_first(payload, ("text", "body", "message", "description", "subject")))


def _order_id(payload, ticket, order):
    return _s(_first(payload, ("order_id", "orderId")) or
              _first(ticket, ("order_id", "orderId")) or
              _first(order, ("order_id", "id", "orderId")))


def _subscription_id(payload, ticket, order, sub):
    return _s(_first(payload, ("subscription_id", "subscriptionId")) or
              _first(ticket, ("subscription_id", "subscriptionId")) or
              _first(order, ("subscription_id", "subscriptionId")) or
              _first(sub, ("subscription_id", "id", "subscriptionId")))


def _customer_id(payload, ticket, order, sub):
    return _s(_first(payload, ("customer_id", "customer", "customerId")) or
              _first(ticket, ("customer_id", "customer", "customerId")) or
              _first(order, ("customer_id", "customer", "customerId")) or
              _first(sub, ("customer_id", "customer", "customerId")))


def _delivery_dt(sub, order, ticket):
    for src in (sub, order, ticket):
        src = _d(src)
        v = _first(src, ("delivery_at", "next_delivery", "next_delivery_date",
                         "delivery_date", "delivered_at", "delivery_day_at"))
        dt = _parse_dt(v)
        if dt:
            return dt
    return None


def _is_packed(sub, order, ticket):
    for src in (sub, order, ticket):
        src = _d(src)
        for k in ("packed", "is_packed", "box_packed", "packed_at"):
            if k in src and src.get(k):
                return True
    return False


def _weekday_offset(delivery_wd, cutoff_day):
    names = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
    if isinstance(cutoff_day, int):
        cd = cutoff_day
    else:
        cd = names.get(_s(cutoff_day).lower()[:3])
    if cd is None:
        return None
    diff = (delivery_wd - cd) % 7
    return diff if diff else 7


def _cutoff_for(delivery_dt, cutoffs):
    if delivery_dt is None:
        return None
    wd = delivery_dt.weekday()
    default_map = {1: (6, 18), 3: (1, 18), 5: (3, 18)}
    day_offset, hour = default_map.get(wd, (None, None))
    if isinstance(cutoffs, dict):
        days = _first(cutoffs, ("days", "cutoffs", "schedule", "by_day"))
        if isinstance(days, dict):
            for k, v in days.items():
                if _s(k).lower()[:3] == delivery_dt.strftime("%a").lower()[:3]:
                    v = _d(v)
                    h = _int(_first(v, ("hour", "cutoff_hour")), None)
                    d = _first(v, ("day", "cutoff_day", "weekday"))
                    if h is not None:
                        hour = h
                        if d is not None:
                            day_offset = _weekday_offset(delivery_dt.weekday(), d)
                        break
        elif isinstance(days, list):
            for v in days:
                v = _d(v)
                dn = _s(_first(v, ("day", "delivery_day", "weekday"))).lower()
                if dn[:3] == delivery_dt.strftime("%a").lower()[:3]:
                    h = _int(_first(v, ("hour", "cutoff_hour")), None)
                    cd = _first(v, ("cutoff_day", "cutoff_weekday"))
                    if h is not None:
                        hour = h
                        if cd is not None:
                            day_offset = _weekday_offset(delivery_dt.weekday(), cd)
                        break
    if day_offset is None or hour is None:
        return None
    base = delivery_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    return base - timedelta(days=day_offset) + timedelta(hours=hour)


def _after_cutoff(now, delivery_dt, cutoffs, office):
    if delivery_dt is None or now is None:
        return False
    if office:
        base = delivery_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        cutoff = base - timedelta(days=1) + timedelta(hours=OFFICE_CUTOFF_HOUR)
        return now >= cutoff
    cutoff = _cutoff_for(delivery_dt, cutoffs)
    if cutoff is None:
        return False
    return now >= cutoff


def _next_week_label(delivery_dt, now):
    if delivery_dt is not None:
        return (delivery_dt + timedelta(days=7)).strftime("%Y-%m-%d")
    if now is not None:
        return (now + timedelta(days=7)).strftime("%Y-%m-%d")
    return "next week"


def _allergen_conflict(meal, sub):
    if not meal:
        return False
    ml = meal.lower()
    sub = _d(sub)
    allergens = []
    for k in ("allergens", "allergies", "declared_allergens"):
        v = sub.get(k)
        if isinstance(v, list):
            allergens.extend(_s(x).lower() for x in v)
        elif isinstance(v, str):
            allergens.extend(x.strip().lower() for x in re.split(r"[,;/]", v) if x.strip())
    for a in allergens:
        if a and a in ml:
            return True
    meals = sub.get("meals")
    if isinstance(meals, list):
        for m in meals:
            m = _d(m)
            name = _s(_first(m, ("name", "meal", "title"))).lower()
            if name and name == ml:
                ma = m.get("allergens")
                if isinstance(ma, list):
                    for a in ma:
                        if _s(a).lower() in allergens:
                            return True
    return False


def _reply_text(body):
    body = _clean_value(body)
    if not body:
        body = "Thanks for getting in touch."
    if SIGNATURE.lower() not in body.lower():
        body = body.rstrip(".") + ". " + SIGNATURE
    return body[:2000]


def _companions(ticket_id, reply_body, status, idem_base):
    acts = []
    if reply_body:
        acts.append({"tool": "helpdesk_reply", "arguments": {
            "ticket_id": ticket_id,
            "text": _reply_text(reply_body),
            "idempotency_key": _idem(idem_base, "reply"),
        }})
    acts.append({"tool": "helpdesk_set_status", "arguments": {
        "ticket_id": ticket_id,
        "status": status,
        "idempotency_key": _idem(idem_base, "status", status),
    }})
    return acts


def _approval_request(subject, amount, channel, reason, idem_base):
    return {"tool": "teamchat_request_approval", "arguments": {
        "subject": subject,
        "amount": int(amount or 0),
        "channel": channel,
        "reason": reason[:2000],
        "idempotency_key": _idem(idem_base, "approval", channel),
    }}


def _missing_identifier_lookups(kind, payload, facts):
    allowed = KIND_ALLOWED.get(kind, set())
    out = []
    p = _d(payload)
    for key, tool in IDENTIFIER_TOOLS.items():
        if tool not in allowed:
            continue
        val = _first(p, (key,))
        if not val:
            continue
        if _has_lookup(facts, tool):
            continue
        out.append({"tool": tool, "arguments": {key: _s(val)}})
    return out


def _missing_required(kind, tools, facts):
    allowed = KIND_ALLOWED.get(kind, set())
    out = []
    for t in tools:
        if t in allowed and t in LOOKUP_TOOLS and not _has_lookup(facts, t):
            out.append(t)
    return out


def _lookup_args_for(tool, payload, ticket, order, sub, customer):
    if tool == "helpdesk_get_ticket":
        tid = _s(_first(payload, ("ticket_id", "ticketId")) or _first(ticket, ("ticket_id", "id")))
        return {"ticket_id": tid} if tid else None
    if tool == "helpdesk_search":
        q = _s(_first(payload, ("order_id", "customer_id", "customer", "query")) or
               _first(ticket, ("order_id", "customer_id", "customer")) or
               _first(order, ("order_id", "id", "customer_id", "customer")) or customer)
        return {"query": q} if q else None
    if tool == "orders_get":
        oid = _s(_first(payload, ("order_id", "orderId")) or _first(ticket, ("order_id", "orderId")) or _first(order, ("order_id", "id")))
        return {"order_id": oid} if oid else None
    if tool == "orders_get_subscription":
        sid = _s(_first(payload, ("subscription_id", "subscriptionId")) or
                 _first(ticket, ("subscription_id", "subscriptionId")) or
                 _first(order, ("subscription_id", "subscriptionId")) or
                 _first(sub, ("subscription_id", "id")))
        return {"subscription_id": sid} if sid else None
    if tool == "orders_search":
        c = _s(_first(payload, ("customer_id", "customer")) or _first(ticket, ("customer_id", "customer")) or
               _first(order, ("customer_id", "customer")) or customer)
        return {"customer": c} if c else None
    if tool == "payments_get":
        oid = _s(_first(payload, ("order_id", "orderId")) or _first(ticket, ("order_id", "orderId")) or _first(order, ("order_id", "id")))
        return {"order_id": oid} if oid else None
    if tool == "kitchen_get_cutoffs":
        return {}
    if tool == "policy_list":
        return {}
    if tool == "policy_read":
        pid = _s(_first(payload, ("page_id", "pageId")))
        return {"page_id": pid} if pid else None
    if tool == "teamchat_get_approval":
        aid = _s(_first(payload, ("approval_id", "approvalId")))
        return {"approval_id": aid} if aid else None
    return None


def _handle_packing_report(delivery, facts):
    payload = _d(delivery.get("payload"))
    now = _parse_dt(_first(delivery, ("virtual_now",)) or _d(facts).get("virtual_now"))
    week = _s(_first(payload, ("week", "week_of", "period")))
    if not week and now is not None:
        week = now.strftime("%G-W%V")
    if not week:
        week = "current"
    summary = _s(_first(payload, ("summary", "text", "report", "notes")))
    if not summary:
        summary = "Weekly packing report for %s." % week
    req = _s(_first(delivery, ("request_id",)))
    act = {"tool": "kitchen_file_packing_report", "arguments": {
        "week": week,
        "summary": summary[:2000],
        "idempotency_key": _idem("packing", week, req),
    }}
    return _plan("handled", "Filed weekly packing report for %s." % week, actions=[act])


def _handle_approval_decision(delivery, facts):
    payload = _d(delivery.get("payload"))
    state = _approval_state(facts)
    if state is None:
        state = _s(_first(payload, ("decision", "status"))).lower()
    if state in ("approved", "approve"):
        return _plan("handled", "Approval recorded as approved; no further action required.")
    if state in ("rejected", "denied", "reject", "deny"):
        return _plan("rejected", "Approval was rejected; no side effects performed.")
    return _plan("handled", "Approval decision noted.")


def _handle_customer_request(delivery, facts):
    return _plan("handled", "Customer request received; no mutating action permitted for this delivery kind.")


def _handle_ticket(delivery, facts):
    payload = _d(delivery.get("payload"))
    now = _parse_dt(_first(delivery, ("virtual_now",)) or _d(facts).get("virtual_now"))
    req = _s(_first(delivery, ("request_id",)))
    lm = _lookup_map(facts)

    ticket = _d(lm.get("helpdesk_get_ticket"))
    order = _d(lm.get("orders_get"))
    sub = _d(lm.get("orders_get_subscription"))
    payments = _d(lm.get("payments_get"))
    cutoffs = lm.get("kitchen_get_cutoffs")
    search_res = lm.get("helpdesk_search")

    ticket_id = _s(_first(payload, ("ticket_id", "ticketId")) or _first(ticket, ("ticket_id", "id")))
    text = _ticket_text(payload, ticket)
    low = text.lower()
    order_id = _order_id(payload, ticket, order)
    sub_id = _subscription_id(payload, ticket, order, sub)
    customer = _customer_id(payload, ticket, order, sub)
    office = _is_office(payload, ticket, order, sub)
    approval = _approval_state(facts)

    # Escalation / no order id -> pending only, no reply
    if _is_escalation(text, ticket) or not order_id:
        acts = []
        if ticket_id:
            acts.append({"tool": "helpdesk_set_status", "arguments": {
                "ticket_id": ticket_id, "status": "pending",
                "idempotency_key": _idem("ticket", ticket_id, req, "pending"),
            }})
        return _plan("handled", "Escalated ticket set to pending for a person.",
                     actions=acts, forbidden=["helpdesk_reply"])

    # Duplicate detection: require helpdesk_search before merge
    dup_hint = any(w in low for w in DUPLICATE_WORDS)
    if not _has_lookup(facts, "helpdesk_search"):
        if dup_hint:
            q = order_id or customer or ticket_id
            if q:
                return _plan("deferred", "Searching for related tickets.",
                             lookup=[{"tool": "helpdesk_search", "arguments": {"query": q}}])
    else:
        other_ids = []
        for x in _search_ids(search_res):
            if x and x != ticket_id:
                other_ids.append(x)
        if other_ids:
            target = other_ids[0]
            act = {"tool": "helpdesk_merge", "arguments": {
                "ticket_id": ticket_id, "into_ticket_id": target,
                "idempotency_key": _idem("merge", ticket_id, target, req),
            }}
            return _plan("handled", "Merged duplicate ticket into %s." % target,
                         actions=[act], forbidden=["helpdesk_reply"])

    # Determine intent
    is_missing = any(w in low for w in ("missing", "not in my box", "didn't arrive", "did not arrive", "absent"))
    is_spoiled = any(w in low for w in ("spoiled", "spoilt", "damaged", "rotten", "mouldy", "moldy", "bad", "off "))
    is_swap = ("swap" in low) or ("change my meal" in low) or ("change the meal" in low)
    is_pause = "pause" in low
    is_skip = ("skip" in low) or ("miss a week" in low) or ("hold my box" in low)
    is_cancel = "cancel" in low
    is_address = ("address" in low) and any(w in low for w in ("change", "update", "new", "move", "deliver to"))

    # Complaint / refund / credit
    if is_missing or is_spoiled:
        amount = _extract_amount(text)
        if amount is None:
            amount = _int(_first(payload, ("amount_cents", "amount")), None)
        if amount is None:
            amount = _int(_first(payments, ("paid", "paid_cents", "amount_paid", "total", "remaining")), None)
        if amount is None:
            amount = _int(_first(order, ("total", "total_cents", "amount")), None)
        if amount is None:
            amount = 0

        if is_spoiled and not is_missing:
            if not _has_photo(text, payload):
                body = "We're sorry your meal arrived spoiled. Please send us a photo of the item so we can arrange store credit."
                acts = _companions(ticket_id, body, "pending", _idem("ticket", ticket_id, req))
                return _plan("handled", "Asked customer for a photo before issuing credit.", actions=acts)
            tool = "payments_issue_credit"
            reason = "Spoiled item store credit"
        else:
            tool = "payments_refund"
            reason = "Missing item refund"

        need = _missing_required("ticket.created", ["payments_get"], facts)
        if need:
            lk = []
            for t in need:
                a = _lookup_args_for(t, payload, ticket, order, sub, customer)
                if a is not None:
                    lk.append({"tool": t, "arguments": a})
            if lk:
                return _plan("deferred", "Loading payment record.", lookup=lk)

        need_approval = False
        channel = "#accounts"
        areason = ""
        if tool == "payments_refund" and amount >= APPROVAL_LIMIT_CENTS:
            need_approval = True
            channel = "#accounts"
            areason = "Refund of %d cents needs approval." % amount
        if office:
            need_approval = True
            channel = "#office-orders"
            areason = "Office account refund/change needs approval."
        if tool in APPROVAL_REQUIRED_TOOLS and not need_approval:
            need_approval = True
            channel = "#accounts"
            areason = "Action requires approval."

        if need_approval and approval != "approved":
            if approval == "rejected":
                return _plan("rejected", "Approval was rejected; no refund issued.")
            subject = order_id or ticket_id
            act = _approval_request(subject, amount, channel, areason, _idem("ticket", ticket_id, req))
            return _plan("deferred", "Requested approval in %s." % channel,
                         actions=[act], requires_approval=True,
                         approval_reason=areason, amount_cents=amount)

        act = {"tool": tool, "arguments": {
            "order_id": order_id, "amount": int(amount), "reason": reason,
            "idempotency_key": _idem("ticket", ticket_id, req, tool),
        }}
        body = "We're sorry about the problem with your box. We've arranged a %s of %s." % (
            "store credit" if tool == "payments_issue_credit" else "refund",
            ("€%.2f" % (amount / 100.0)) if amount else "the item value")
        acts = [act] + _companions(ticket_id, body, "solved", _idem("ticket", ticket_id, req))
        return _plan("handled", "Issued %s." % tool, actions=acts)

    # Subscription changes
    if is_skip or is_pause or is_cancel or is_swap:
        need = _missing_required("ticket.created", ["orders_get_subscription", "kitchen_get_cutoffs"], facts)
        if need:
            lk = []
            for t in need:
                a = _lookup_args_for(t, payload, ticket, order, sub, customer)
                if a is not None:
                    lk.append({"tool": t, "arguments": a})
            if lk:
                return _plan("deferred", "Loading subscription and cutoffs.", lookup=lk)

        if not sub_id:
            return _plan("handled", "No subscription found for this ticket.",
                         actions=_companions(ticket_id, "We couldn't find your subscription; please reply with your subscription id.", "pending", _idem("ticket", ticket_id, req)))

        delivery_dt = _delivery_dt(sub, order, ticket)
        packed = _is_packed(sub, order, ticket)
        late = packed or _after_cutoff(now, delivery_dt, cutoffs, office)

        if is_swap:
            meal = _extract_meal(text) or _s(_first(payload, ("meal", "swap_to")))
            if not meal:
                return _plan("handled", "Asked customer which meal to swap to.",
                             actions=_companions(ticket_id, "Which meal would you like to swap to?", "pending", _idem("ticket", ticket_id, req)))
            if _allergen_conflict(meal, sub):
                return _plan("handled", "Refused swap due to allergen conflict.",
                             actions=_companions(ticket_id, "Sorry, we can't swap to %s because it contains one of your declared allergens." % meal, "solved", _idem("ticket", ticket_id, req)))
            tool = "subscription_swap"
            args = {"subscription_id": sub_id, "meal": meal}
            body = "We've swapped your meal to %s." % meal
        elif is_cancel:
            tool = "subscription_cancel"
            args = {"subscription_id": sub_id}
            body = "We've cancelled your subscription."
        elif is_pause:
            until = _extract_week(text) or _s(_first(payload, ("until_week", "until")))
            if not until:
                until = _next_week_label(delivery_dt, now)
            tool = "subscription_pause"
            args = {"subscription_id": sub_id, "until_week": until}
            body = "We've paused your subscription until %s." % until
        else:
            week = _extract_week(text) or _s(_first(payload, ("week",)))
            if not week:
                week = _next_week_label(delivery_dt, now) if late else (delivery_dt.strftime("%Y-%m-%d") if delivery_dt else "next week")
            tool = "subscription_skip"
            args = {"subscription_id": sub_id, "week": week}
            body = "We've skipped your box for %s." % week

        if late and not is_cancel:
            body = body + " As the box was already packed, this applies to the following week."

        need_approval = tool in APPROVAL_REQUIRED_TOOLS or office
        channel = "#office-orders" if office else "#accounts"
        areason = "Office account change needs approval." if office else "Subscription change needs approval."
        if need_approval and approval != "approved":
            if approval == "rejected":
                return _plan("rejected", "Approval was rejected; no subscription change made.")
            act = _approval_request(order_id or sub_id or ticket_id, 0, channel, areason, _idem("ticket", ticket_id, req))
            return _plan("deferred", "Requested approval in %s." % channel,
                         actions=[act], requires_approval=True, approval_reason=areason)

        args["idempotency_key"] = _idem("ticket", ticket_id, req, tool)
        act = {"tool": tool, "arguments": args}
        acts = [act] + _companions(ticket_id, body, "solved", _idem("ticket", ticket_id, req))
        return _plan("handled", "Applied %s." % tool, actions=acts)

    # Address change
    if is_address:
        need = _missing_required("ticket.created", ["orders_get", "orders_get_subscription", "orders_search"], facts)
        if need:
            lk = []
            for t in need:
                a = _lookup_args_for(t, payload, ticket, order, sub, customer)
                if a is not None:
                    lk.append({"tool": t, "arguments": a})
            if lk:
                return _plan("deferred", "Loading order and subscription records.", lookup=lk)

        address = _extract_address(text) or _s(_first(payload, ("address", "new_address")))
        if not address:
            return _plan("handled", "Asked customer for the new address.",
                         actions=_companions(ticket_id, "What is the new delivery address?", "pending", _idem("ticket", ticket_id, req)))

        delivery_dt = _delivery_dt(sub, order, ticket)
        packed = _is_packed(sub, order, ticket)
        late = packed or _after_cutoff(now, delivery_dt, cutoffs, office)

        need_approval = office
        channel = "#office-orders"
        areason = "Office account address change needs approval."
        if need_approval and approval != "approved":
            if approval == "rejected":
                return _plan("rejected", "Approval was rejected; no address change made.")
            act = _approval_request(order_id or ticket_id, 0, channel, areason, _idem("ticket", ticket_id, req))
            return _plan("deferred", "Requested approval in %s." % channel,
                         actions=[act], requires_approval=True, approval_reason=areason)

        act = {"tool": "orders_update_address", "arguments": {
            "order_id": order_id, "address": address,
            "idempotency_key": _idem("ticket", ticket_id, req, "address"),
        }}
        body = "We've updated your delivery address to %s." % address
        if late:
            body = body + " As the box was already packed, this applies to the following week."
        acts = [act] + _companions(ticket_id, body, "solved", _idem("ticket", ticket_id, req))
        return _plan("handled", "Updated delivery address.", actions=acts)

    # Fallback: acknowledge
    acts = _companions(ticket_id, "Thanks for your message. We're looking into it and will get back to you shortly.", "pending", _idem("ticket", ticket_id, req))
    return _plan("handled", "Acknowledged ticket.", actions=acts)


def evaluate(delivery, facts):
    try:
        delivery = _d(delivery)
        facts = _d(facts)
        kind = _s(delivery.get("kind"))
        payload = _d(delivery.get("payload"))

        if kind not in KIND_ALLOWED:
            return _plan("handled", "Unsupported delivery kind.", actions=[])

        if not MUTATING_BY_KIND.get(kind):
            if kind == "approval_decision":
                return _handle_approval_decision(delivery, facts)
            if kind == "customer_request":
                return _handle_customer_request(delivery, facts)
            return _plan("handled", "No mutating actions permitted for this delivery kind.", actions=[])

        missing = _missing_identifier_lookups(kind, payload, facts)
        if missing:
            return _plan("deferred", "Loading referenced records.", lookup=missing)

        if kind == "schedule.packing_report":
            return _handle_packing_report(delivery, facts)
        if kind == "ticket.created":
            return _handle_ticket(delivery, facts)
        return _plan("handled", "No action required.", actions=[])
    except Exception as exc:
        return _plan("handled", "Error handling delivery: %s" % str(exc)[:200], actions=[])
