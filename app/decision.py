from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

PRODUCT_ID = "larkspur-pantry"
VERSION = "1.0.0"
RULE_IDS = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11", "R12", "R13", "R14", "R15"]

SIGN = "The Larkspur Pantry team"
APPROVAL_LIMIT_CENTS = 30000
OFFICE_PREFIX = "office-"

ID_LOOKUPS = {
    "approval_id": "teamchat_get_approval",
    "order_id": "orders_get",
    "page_id": "policy_read",
    "subscription_id": "orders_get_subscription",
    "ticket_id": "helpdesk_get_ticket",
}

KIND_POLICY = {
    "approval_decision": {
        "mutating": [],
        "allowed": ["helpdesk_get_ticket", "helpdesk_search", "kitchen_get_cutoffs", "orders_get",
                    "orders_get_subscription", "orders_search", "payments_get", "policy_list",
                    "policy_read", "teamchat_get_approval"],
    },
    "customer_request": {
        "mutating": [],
        "allowed": ["helpdesk_get_ticket", "helpdesk_search", "kitchen_get_cutoffs", "orders_get",
                    "orders_get_subscription", "orders_search", "payments_get", "policy_list",
                    "policy_read", "teamchat_get_approval"],
    },
    "schedule.packing_report": {
        "mutating": ["kitchen_file_packing_report"],
        "allowed": ["helpdesk_get_ticket", "helpdesk_search", "kitchen_file_packing_report",
                    "kitchen_get_cutoffs", "orders_get", "orders_get_subscription", "orders_search",
                    "payments_get", "policy_list", "policy_read", "teamchat_get_approval"],
    },
    "ticket.created": {
        "mutating": ["helpdesk_merge", "helpdesk_reply", "helpdesk_set_status", "orders_update_address",
                     "payments_issue_credit", "payments_refund", "subscription_pause", "subscription_skip",
                     "teamchat_request_approval"],
        "allowed": ["helpdesk_get_ticket", "helpdesk_merge", "helpdesk_reply", "helpdesk_search",
                    "helpdesk_set_status", "kitchen_get_cutoffs", "orders_get", "orders_get_subscription",
                    "orders_search", "orders_update_address", "payments_get", "payments_issue_credit",
                    "payments_refund", "policy_list", "policy_read", "subscription_pause",
                    "subscription_skip", "teamchat_get_approval", "teamchat_request_approval"],
    },
}

APPROVAL_REQUIRED_TOOLS = {"payments_issue_credit", "subscription_cancel", "subscription_pause",
                           "subscription_skip", "subscription_swap"}

ESCALATION_WORDS = ("escalat", "manager", "supervisor", "urgent", "legal", "safety", "allergic reaction",
                    "anaphyla", "hospital", "lawyer", "solicitor", "ombudsman", "complaint about staff",
                    "unacceptable", "disgusting", "food poisoning", "sick after")

DUPLICATE_WORDS = ("duplicate", "second ticket", "twice", "again about", "same box", "already reported",
                   "already contacted", "repeat complaint", "chasing", "following up on my")

MISSING_WORDS = ("missing", "not in my box", "wasn't in", "was not in", "didn't arrive", "did not arrive",
                 "absent", "left out", "never arrived", "short of")

SPOILED_WORDS = ("spoiled", "spoilt", "rotten", "mouldy", "moldy", "damaged", "smashed", "crushed",
                 "leaking", "stale", "bruised", "broken")

PHOTO_WORDS = ("photo", "picture", "image", "attach", "attachment", "screenshot", "photograph")

SKIP_WORDS = ("skip", "miss next", "miss a week", "pause next week", "hold next week", "not next week",
              "cancel next week", "leave out next week")

PAUSE_WORDS = ("pause", "hold my subscription", "suspend", "freeze", "stop deliveries for")

CANCEL_WORDS = ("cancel my subscription", "cancel the subscription", "cancel subscription", "end my subscription",
                "stop my subscription", "close my subscription", "cancel my plan")

SWAP_WORDS = ("swap", "switch my meal", "change my meal", "replace my meal", "different meal", "swap out")

ADDRESS_WORDS = ("address", "deliver to", "delivery to", "move my box", "new address", "change my address",
                 "send it to", "redirect")

CUTOFF_DAYS = {"tuesday": (6, 18), "thursday": (1, 18), "saturday": (3, 18)}
DEFAULT_CUTOFF = (6, 18)


def _s(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _d(value):
    return value if isinstance(value, dict) else {}


def _l(value):
    return value if isinstance(value, list) else []


def _int(value, default=0):
    try:
        if isinstance(value, bool):
            return default
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(value)
        if isinstance(value, str):
            text = value.strip().replace(",", "")
            if text:
                return int(float(text))
    except Exception:
        return default
    return default


def _first(mapping, keys, default=None):
    for key in keys:
        if isinstance(mapping, dict) and key in mapping and mapping[key] not in (None, ""):
            return mapping[key]
    return default


def _parse_dt(value):
    text = _s(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except Exception:
        dt = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
            try:
                dt = datetime.strptime(text, fmt)
                break
            except Exception:
                dt = None
        if dt is None:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _now(delivery, facts):
    return (_parse_dt(_first(facts, ["virtual_now"], None))
            or _parse_dt(_first(delivery, ["virtual_now"], None))
            or datetime.now(timezone.utc))


def _clean(value):
    text = _s(value).strip()
    text = re.sub(r"[\s,;:.!?]+$", "", text)
    return text.strip()


def _extract(text, patterns):
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            value = _clean(match.group(1))
            if value:
                return value
    return ""


def _has(text, words):
    low = text.lower()
    return any(word in low for word in words)


def _lookup_map(facts):
    results = _d(_first(facts, ["lookup_results"], {}))
    steps = _l(_first(facts, ["lookup_steps"], []))
    merged = {}
    for step in steps:
        if isinstance(step, dict):
            tool = _s(step.get("tool"))
            if tool and tool not in merged:
                merged[tool] = step.get("result")
    for tool, result in results.items():
        if isinstance(tool, str):
            merged[tool] = result
    return merged


def _has_lookup(facts, tool):
    results = _d(_first(facts, ["lookup_results"], {}))
    if tool in results and results.get(tool) is not None:
        return True
    for step in _l(_first(facts, ["lookup_steps"], [])):
        if isinstance(step, dict) and _s(step.get("tool")) == tool and step.get("result") is not None:
            return True
    return False


def _ids_from_search(result):
    out = []
    if isinstance(result, list):
        for item in result:
            if isinstance(item, str) and item:
                out.append(item)
            elif isinstance(item, dict):
                for key in ("ticket_id", "id", "ticket"):
                    if item.get(key):
                        out.append(_s(item.get(key)))
                        break
    elif isinstance(result, dict):
        for key in ("ticket_ids", "ids", "tickets", "results"):
            value = result.get(key)
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, str) and item:
                        out.append(item)
                    elif isinstance(item, dict):
                        for sub in ("ticket_id", "id", "ticket"):
                            if item.get(sub):
                                out.append(_s(item.get(sub)))
                                break
    seen = []
    for item in out:
        if item and item not in seen:
            seen.append(item)
    return seen


def _plan(status, summary, lookup=None, actions=None, requires_approval=False, approval_reason=None,
          amount_cents=None, forbidden=None, required=None):
    plan = {
        "status": status,
        "summary": summary,
        "requires_approval": bool(requires_approval),
        "lookup": lookup if isinstance(lookup, list) else [],
        "actions": actions if isinstance(actions, list) else [],
    }
    if approval_reason:
        plan["approval_reason"] = approval_reason
    if amount_cents is not None:
        plan["amount_cents"] = int(amount_cents)
    if forbidden:
        plan["forbidden_tools"] = list(forbidden)
    if required:
        plan["required_tools"] = list(required)
    return plan


def _key(*parts):
    raw = "|".join(_s(p) for p in parts if _s(p))
    raw = re.sub(r"[^A-Za-z0-9_.:-]+", "-", raw)[:180]
    return raw or "larkspur-key"


def _approval_state(facts):
    approval = _d(_first(facts, ["approval"], None))
    if not approval:
        return "none", approval
    decision = _s(approval.get("decision")).lower()
    status = _s(approval.get("status")).lower()
    if decision in ("approved", "approve", "accepted") or status in ("approved", "approve", "accepted"):
        return "approved", approval
    if decision in ("denied", "rejected", "declined") or status in ("denied", "rejected", "declined"):
        return "rejected", approval
    if decision in ("pending",) or status in ("pending",):
        return "pending", approval
    return "none", approval


def _is_office(*records):
    for record in records:
        if not isinstance(record, dict):
            continue
        customer = _s(_first(record, ["customer_id", "customer", "customerId"], ""))
        if customer.lower().startswith(OFFICE_PREFIX):
            return True
        account_type = _s(_first(record, ["account_type", "accountType", "type"], "")).lower()
        if account_type in ("office", "business", "corporate"):
            return True
        for flag in ("office", "is_office", "office_account", "officeAccount"):
            if record.get(flag) is True:
                return True
    return False


def _delivery_dt(*records):
    for record in records:
        if not isinstance(record, dict):
            continue
        value = _first(record, ["delivery_at", "next_delivery", "next_delivery_date", "delivery_date",
                                "delivered_at", "delivery_day", "deliveryDate"], None)
        dt = _parse_dt(value)
        if dt is not None:
            return dt
    return None


def _packed(*records):
    for record in records:
        if not isinstance(record, dict):
            continue
        for flag in ("packed", "is_packed", "packed_flag", "box_packed"):
            if record.get(flag) is True:
                return True
        status = _s(_first(record, ["status", "box_status"], "")).lower()
        if status in ("packed", "dispatched", "shipped", "in_packing"):
            return True
    return False


def _cutoff_for(delivery_dt, cutoffs):
    if delivery_dt is None:
        return None
    day_name = delivery_dt.strftime("%A").lower()
    weekday, hour = CUTOFF_DAYS.get(day_name, DEFAULT_CUTOFF)
    if isinstance(cutoffs, dict):
        days = _d(_first(cutoffs, ["days", "cutoffs", "schedule"], {}))
        entry = days.get(day_name) or days.get(day_name.capitalize())
        if isinstance(entry, dict):
            hour = _int(_first(entry, ["hour", "cutoff_hour"], hour), hour)
            weekday = _int(_first(entry, ["weekday", "day_offset"], weekday), weekday)
        elif isinstance(entry, str):
            match = re.search(r"(\d{1,2}):(\d{2})", entry)
            if match:
                hour = _int(match.group(1), hour)
    local = delivery_dt
    try:
        local = delivery_dt.astimezone(timezone.utc)
    except Exception:
        local = delivery_dt
    days_back = (local.weekday() - weekday) % 7
    if days_back == 0:
        days_back = 7
    cutoff_day = (local - timedelta(days=days_back)).date()
    return datetime(cutoff_day.year, cutoff_day.month, cutoff_day.day, hour, 0, tzinfo=timezone.utc)


def _after_cutoff(now, delivery_dt, cutoffs, office):
    if delivery_dt is None:
        return False
    if office:
        cutoff = datetime(delivery_dt.year, delivery_dt.month, delivery_dt.day, 12, 0, tzinfo=timezone.utc) - timedelta(days=1)
        return now >= cutoff
    cutoff = _cutoff_for(delivery_dt, cutoffs)
    if cutoff is None:
        return False
    return now >= cutoff


def _ticket_record(lookups):
    record = lookups.get("helpdesk_get_ticket")
    return record if isinstance(record, dict) else {}


def _order_record(lookups):
    record = lookups.get("orders_get")
    return record if isinstance(record, dict) else {}


def _sub_record(lookups):
    record = lookups.get("orders_get_subscription")
    return record if isinstance(record, dict) else {}


def _payments_record(lookups):
    record = lookups.get("payments_get")
    return record if isinstance(record, dict) else {}


def _ticket_text(payload, ticket):
    return " ".join([_s(_first(ticket, ["text", "body", "message", "subject"], "")),
                     _s(_first(payload, ["text", "body", "message", "subject"], ""))]).strip()


def _ticket_id(payload, ticket):
    return _s(_first(payload, ["ticket_id", "ticketId"], "")) or _s(_first(ticket, ["ticket_id", "id"], ""))


def _order_id(payload, ticket, order):
    return (_s(_first(payload, ["order_id", "orderId"], "")) or _s(_first(ticket, ["order_id", "orderId"], ""))
            or _s(_first(order, ["order_id", "id"], "")))


def _subscription_id(payload, ticket, order, sub):
    return (_s(_first(payload, ["subscription_id", "subscriptionId"], ""))
            or _s(_first(ticket, ["subscription_id", "subscriptionId"], ""))
            or _s(_first(order, ["subscription_id", "subscriptionId"], ""))
            or _s(_first(sub, ["subscription_id", "id"], "")))


def _customer_id(payload, ticket, order, sub):
    return (_s(_first(payload, ["customer_id", "customerId", "customer"], ""))
            or _s(_first(ticket, ["customer_id", "customerId", "customer"], ""))
            or _s(_first(order, ["customer_id", "customerId", "customer"], ""))
            or _s(_first(sub, ["customer_id", "customerId", "customer"], "")))


def _meal_price(payload, ticket, order, payments, text):
    for source in (payload, ticket, order, payments):
        if isinstance(source, dict):
            for key in ("meal_price_cents", "meal_price", "item_price_cents", "price_cents", "amount_cents"):
                value = source.get(key)
                if value not in (None, ""):
                    amount = _int(value, 0)
                    if amount > 0:
                        return amount
    match = re.search(r"(?:€|eur\s*)(\d+(?:[.,]\d{1,2})?)", text, re.IGNORECASE)
    if match:
        try:
            return int(round(float(match.group(1).replace(",", ".")) * 100))
        except Exception:
            return 0
    return 0


def _remaining(payments, order):
    for source in (payments, order):
        if isinstance(source, dict):
            for key in ("remaining_cents", "remaining", "refundable_cents", "paid_cents", "total_cents", "total"):
                value = source.get(key)
                if value not in (None, ""):
                    amount = _int(value, 0)
                    if amount > 0:
                        return amount
    return 0


def _allergen_conflict(sub, meal):
    if not meal:
        return False
    allergens = _first(sub, ["allergens", "allergen", "declared_allergens"], [])
    if isinstance(allergens, str):
        allergens = [part.strip() for part in re.split(r"[,;/]", allergens) if part.strip()]
    if not isinstance(allergens, list):
        return False
    low_meal = meal.lower()
    for allergen in allergens:
        name = _s(allergen).strip().lower()
        if name and name in low_meal:
            return True
    return False


def _companions(ticket_id, text, complete):
    return [{
        "tool": "helpdesk_reply",
        "arguments": {
            "ticket_id": ticket_id,
            "text": text,
            "idempotency_key": _key("reply", ticket_id, text[:40]),
        },
    }, {
        "tool": "helpdesk_set_status",
        "arguments": {
            "ticket_id": ticket_id,
            "status": "solved" if complete else "pending",
            "idempotency_key": _key("status", ticket_id, "solved" if complete else "pending"),
        },
    }]


def _approval_request(subject, amount, reason, channel, key):
    return {
        "tool": "teamchat_request_approval",
        "arguments": {
            "subject": subject,
            "amount": int(amount),
            "reason": reason,
            "channel": channel,
            "idempotency_key": key,
        },
    }


def _missing_identifier_lookups(kind, payload, facts):
    allowed = set(KIND_POLICY.get(kind, {}).get("allowed", []))
    lookup = []
    for field, tool in ID_LOOKUPS.items():
        if tool not in allowed:
            continue
        value = _first(payload, [field, field.replace("_id", "Id")], None)
        if value in (None, ""):
            continue
        if _has_lookup(facts, tool):
            continue
        lookup.append({"tool": tool, "arguments": {field: _s(value)}})
    return lookup


def _required_lookups(tools, payload, ticket, order, sub, facts):
    lookup = []
    for tool in tools:
        if _has_lookup(facts, tool):
            continue
        if tool == "helpdesk_get_ticket":
            tid = _ticket_id(payload, ticket)
            if tid:
                lookup.append({"tool": tool, "arguments": {"ticket_id": tid}})
        elif tool == "helpdesk_search":
            query = _order_id(payload, ticket, order) or _customer_id(payload, ticket, order, sub)
            if query:
                lookup.append({"tool": tool, "arguments": {"query": query}})
        elif tool == "orders_get":
            oid = _order_id(payload, ticket, order)
            if oid:
                lookup.append({"tool": tool, "arguments": {"order_id": oid}})
        elif tool == "orders_get_subscription":
            sid = _subscription_id(payload, ticket, order, sub)
            if sid:
                lookup.append({"tool": tool, "arguments": {"subscription_id": sid}})
        elif tool == "orders_search":
            cid = _customer_id(payload, ticket, order, sub)
            if cid:
                lookup.append({"tool": tool, "arguments": {"customer": cid}})
        elif tool == "payments_get":
            oid = _order_id(payload, ticket, order)
            if oid:
                lookup.append({"tool": tool, "arguments": {"order_id": oid}})
        elif tool == "kitchen_get_cutoffs":
            lookup.append({"tool": tool, "arguments": {}})
    return lookup


def _dedupe_lookup(entries):
    out = []
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        tool = _s(entry.get("tool"))
        args = _d(entry.get("arguments"))
        marker = tool + "|" + "|".join(sorted(_s(k) + "=" + _s(v) for k, v in args.items()))
        if tool and marker not in seen:
            seen.add(marker)
            out.append(entry)
    return out


def _handle_packing_report(delivery, facts, payload):
    if not _has_lookup(facts, "kitchen_get_cutoffs"):
        return _plan("deferred", "Loading kitchen cutoffs before filing the packing report.",
                     lookup=[{"tool": "kitchen_get_cutoffs", "arguments": {}}])
    week = _s(_first(payload, ["week", "week_id", "period"], ""))
    if not week:
        week = _now(delivery, facts).strftime("%G-W%V")
    summary = _s(_first(payload, ["summary", "text", "report"], "")) or ("Weekly packing report for " + week)
    action = {
        "tool": "kitchen_file_packing_report",
        "arguments": {
            "week": week,
            "summary": summary[:2000],
            "idempotency_key": _key("packing", week, _s(_first(delivery, ["request_id"], ""))),
        },
    }
    return _plan("handled", "Filed the weekly packing report for " + week + ".", actions=[action])


def _handle_approval_decision(delivery, facts, payload):
    state, approval = _approval_state(facts)
    if state == "rejected":
        return _plan("rejected", "The approval was rejected; no action was taken.")
    if state == "approved":
        return _plan("handled", "The approval was approved; the approved action may proceed.")
    return _plan("handled", "Approval decision recorded.")


def _handle_ticket(delivery, facts, payload):
    lookups = _lookup_map(facts)
    ticket = _ticket_record(lookups)
    order = _order_record(lookups)
    sub = _sub_record(lookups)
    payments = _payments_record(lookups)
    cutoffs = lookups.get("kitchen_get_cutoffs")
    now = _now(delivery, facts)
    tid = _ticket_id(payload, ticket)
    oid = _order_id(payload, ticket, order)
    sid = _subscription_id(payload, ticket, order, sub)
    cid = _customer_id(payload, ticket, order, sub)
    text = _ticket_text(payload, ticket)
    state, approval = _approval_state(facts)
    office = _is_office(payload, ticket, order, sub)
    delivery_dt = _delivery_dt(sub, order, ticket)
    packed = _packed(sub, order, ticket)
    late = _after_cutoff(now, delivery_dt, cutoffs, office)

    if not tid:
        return _plan("handled", "No ticket identifier was supplied; nothing to do.")

    if state == "rejected":
        return _plan("rejected", "The approval for this ticket was rejected; no action was taken.")

    escalated = (_has(text, ESCALATION_WORDS)
                 or _s(_first(ticket, ["escalated", "priority"], "")).lower() in ("high", "urgent", "escalated"))
    if escalated or not oid:
        action = {
            "tool": "helpdesk_set_status",
            "arguments": {
                "ticket_id": tid,
                "status": "pending",
                "idempotency_key": _key("status", tid, "pending"),
            },
        }
        return _plan("handled", "Escalated to a person; ticket left pending.", actions=[action],
                     forbidden=["helpdesk_reply"])

    if _s(_first(ticket, ["merged_into", "merged_into_ticket_id"], "")).strip():
        return _plan("handled", "Ticket is already merged; no further action.")

    if _has(text, DUPLICATE_WORDS):
        if not _has_lookup(facts, "helpdesk_search"):
            query = oid or cid or tid
            return _plan("deferred", "Searching for the earlier ticket before merging.",
                         lookup=[{"tool": "helpdesk_search", "arguments": {"query": query}}])
        others = [item for item in _ids_from_search(lookups.get("helpdesk_search")) if item != tid]
        if others:
            target = others[0]
            action = {
                "tool": "helpdesk_merge",
                "arguments": {
                    "ticket_id": tid,
                    "into_ticket_id": target,
                    "idempotency_key": _key("merge", tid, target),
                },
            }
            return _plan("handled", "Merged the duplicate ticket into the earlier ticket.", actions=[action],
                         forbidden=["helpdesk_reply"])
        return _plan("handled", "No earlier ticket found to merge into; ticket left pending.",
                     actions=[{
                         "tool": "helpdesk_set_status",
                         "arguments": {"ticket_id": tid, "status": "pending",
                                       "idempotency_key": _key("status", tid, "pending")},
                     }])

    intent = None
    if _has(text, CANCEL_WORDS):
        intent = "cancel"
    elif _has(text, PAUSE_WORDS):
        intent = "pause"
    elif _has(text, SKIP_WORDS):
        intent = "skip"
    elif _has(text, SWAP_WORDS):
        intent = "swap"
    elif _has(text, ADDRESS_WORDS):
        intent = "address"
    elif _has(text, SPOILED_WORDS):
        intent = "spoiled"
    elif _has(text, MISSING_WORDS):
        intent = "missing"

    if intent in ("skip", "pause", "cancel", "swap"):
        needed = []
        if not _has_lookup(facts, "orders_get_subscription") and sid:
            needed.append({"tool": "orders_get_subscription", "arguments": {"subscription_id": sid}})
        if not _has_lookup(facts, "kitchen_get_cutoffs"):
            needed.append({"tool": "kitchen_get_cutoffs", "arguments": {}})
        if needed:
            return _plan("deferred", "Loading subscription and kitchen cutoffs.", lookup=needed)
        if not sid:
            return _plan("handled", "No subscription found for this ticket; left pending.",
                         actions=[{"tool": "helpdesk_set_status",
                                   "arguments": {"ticket_id": tid, "status": "pending",
                                                 "idempotency_key": _key("status", tid, "pending")}}])

        if intent == "swap":
            meal = _extract(text, [r"swap(?:\s+my)?\s+meal\s+to\s+([^.;\n]+)", r"swap\s+to\s+([^.;\n]+)",
                                   r"switch\s+my\s+meal\s+to\s+([^.;\n]+)", r"change\s+my\s+meal\s+to\s+([^.;\n]+)"])
            if not meal:
                return _plan("handled", "Asked the customer which meal they would like.",
                             actions=_companions(tid, "Happy to help with a swap. Which meal would you like instead? " + SIGN, False))
            if _allergen_conflict(sub, meal):
                return _plan("handled", "Refused the swap because the meal contains a declared allergen.",
                             actions=_companions(tid, "Sorry, we cannot swap to " + meal + " because it contains one of your declared allergens. " + SIGN, True))
            if state != "approved":
                channel = "office-orders" if office else "accounts"
                reason = "Office account swap needs approval" if office else "Meal swap needs approval"
                return _plan("deferred", reason + " in #" + channel + ".",
                             requires_approval=True, approval_reason=reason, amount_cents=0,
                             actions=[_approval_request(oid or tid, 0, reason, channel,
                                                        _key("approval", tid, "swap"))])
            action = {"tool": "subscription_swap",
                      "arguments": {"subscription_id": sid, "meal": meal,
                                    "idempotency_key": _key("swap", sid, meal)}}
            return _plan("handled", "Swapped the meal to " + meal + ".",
                         actions=[action] + _companions(tid, "We have swapped your meal to " + meal + ". " + SIGN, True))

        if intent == "skip":
            week = _extract(text, [r"week\s+([^.;\n]+)", r"skip\s+([^.;\n]+)"]) or _s(_first(payload, ["week"], ""))
            if not week:
                week = (delivery_dt + timedelta(days=7)).strftime("%G-W%V") if delivery_dt else now.strftime("%G-W%V")
            if state != "approved":
                channel = "office-orders" if office else "accounts"
                reason = "Office account skip needs approval" if office else "Subscription skip needs approval"
                return _plan("deferred", reason + " in #" + channel + ".",
                             requires_approval=True, approval_reason=reason, amount_cents=0,
                             actions=[_approval_request(oid or tid, 0, reason, channel,
                                                        _key("approval", tid, "skip"))])
            action = {"tool": "subscription_skip",
                      "arguments": {"subscription_id": sid, "week": week,
                                    "idempotency_key": _key("skip", sid, week)}}
            note = "We have skipped your box for " + week + ". " + SIGN
            if late or packed:
                note = "That box was already packed, so we have skipped the following week instead. " + SIGN
            return _plan("handled", "Skipped the box for " + week + ".", actions=[action] + _companions(tid, note, True))

        if intent == "pause":
            until = _extract(text, [r"until\s+week\s+([^.;\n]+)", r"until\s+([^.;\n]+)"]) or _s(_first(payload, ["until_week"], ""))
            if not until:
                until = (delivery_dt + timedelta(days=14)).strftime("%G-W%V") if delivery_dt else now.strftime("%G-W%V")
            if state != "approved":
                channel = "office-orders" if office else "accounts"
                reason = "Office account pause needs approval" if office else "Subscription pause needs approval"
                return _plan("deferred", reason + " in #" + channel + ".",
                             requires_approval=True, approval_reason=reason, amount_cents=0,
                             actions=[_approval_request(oid or tid, 0, reason, channel,
                                                        _key("approval", tid, "pause"))])
            action = {"tool": "subscription_pause",
                      "arguments": {"subscription_id": sid, "until_week": until,
                                    "idempotency_key": _key("pause", sid, until)}}
            return _plan("handled", "Paused the subscription until " + until + ".",
                         actions=[action] + _companions(tid, "We have paused your subscription until " + until + ". " + SIGN, True))

        if intent == "cancel":
            if state != "approved":
                channel = "office-orders" if office else "accounts"
                reason = "Office account cancellation needs approval" if office else "Subscription cancellation needs approval"
                return _plan("deferred", reason + " in #" + channel + ".",
                             requires_approval=True, approval_reason=reason, amount_cents=0,
                             actions=[_approval_request(oid or tid, 0, reason, channel,
                                                        _key("approval", tid, "cancel"))])
            action = {"tool": "subscription_cancel",
                      "arguments": {"subscription_id": sid, "idempotency_key": _key("cancel", sid)}}
            return _plan("handled", "Cancelled the subscription.",
                         actions=[action] + _companions(tid, "We have cancelled your subscription. " + SIGN, True))

    if intent == "address":
        needed = _required_lookups(["orders_get", "orders_get_subscription", "orders_search"], payload, ticket, order, sub, facts)
        if needed:
            return _plan("deferred", "Loading order and subscription details before changing the address.", lookup=needed)
        address = _extract(text, [r"address\s+to\s+([^.;\n]+)", r"deliver\s+to\s+([^.;\n]+)", r"delivery\s+to\s+([^.;\n]+)",
                                  r"send\s+it\s+to\s+([^.;\n]+)", r"move\s+my\s+box\s+to\s+([^.;\n]+)"]) or _s(_first(payload, ["address"], ""))
        if not address:
            return _plan("handled", "Asked the customer for the new address.",
                         actions=_companions(tid, "Please send us the new delivery address and we will update it. " + SIGN, False))
        if office and state != "approved":
            return _plan("deferred", "Office account address change needs approval in #office-orders.",
                         requires_approval=True, approval_reason="Office account change needs approval", amount_cents=0,
                         actions=[_approval_request(oid or tid, 0, "Office account address change needs approval", "office-orders",
                                                    _key("approval", tid, "address"))])
        action = {"tool": "orders_update_address",
                  "arguments": {"order_id": oid, "address": address,
                                "idempotency_key": _key("address", oid, address)}}
        note = "We have updated your delivery address to " + address + ". " + SIGN
        if late or packed:
            note = "That box was already packed, so the new address applies from the following week. " + SIGN
        return _plan("handled", "Updated the delivery address.", actions=[action] + _companions(tid, note, True))

    if intent in ("missing", "spoiled"):
        needed = _required_lookups(["orders_get", "payments_get"], payload, ticket, order, sub, facts)
        if needed:
            return _plan("deferred", "Loading order and payment details.", lookup=needed)
        amount = _meal_price(payload, ticket, order, payments, text)
        if amount <= 0:
            amount = _remaining(payments, order)
        if intent == "spoiled":
            if not _has(text, PHOTO_WORDS):
                return _plan("handled", "Asked the customer for a photo before issuing credit.",
                             actions=_companions(tid, "We are sorry about that. Please send us a photo of the spoiled item and we will arrange store credit. " + SIGN, False))
            if state != "approved":
                channel = "office-orders" if office else "accounts"
                reason = "Office account credit needs approval" if office else "Store credit needs approval"
                return _plan("deferred", reason + " in #" + channel + ".",
                             requires_approval=True, approval_reason=reason, amount_cents=amount,
                             actions=[_approval_request(oid or tid, amount, reason, channel,
                                                        _key("approval", tid, "credit", amount))])
            action = {"tool": "payments_issue_credit",
                      "arguments": {"order_id": oid, "amount": amount, "reason": "Spoiled item credit",
                                    "idempotency_key": _key("credit", oid, amount)}}
            return _plan("handled", "Issued store credit for the spoiled item.",
                         actions=[action] + _companions(tid, "We have added store credit for the spoiled item. " + SIGN, True))
        if office and state != "approved":
            return _plan("deferred", "Office account refund needs approval in #office-orders.",
                         requires_approval=True, approval_reason="Office account refund needs approval",
                         amount_cents=amount,
                         actions=[_approval_request(oid or tid, amount, "Office account refund needs approval", "office-orders",
                                                    _key("approval", tid, "refund", amount))])
        if amount >= APPROVAL_LIMIT_CENTS and state != "approved":
            return _plan("deferred", "Refund of EUR 300.00 or more needs approval in #accounts.",
                         requires_approval=True, approval_reason="Refund of EUR 300.00 or more needs approval",
                         amount_cents=amount,
                         actions=[_approval_request(oid or tid, amount, "Refund of EUR 300.00 or more needs approval", "accounts",
                                                    _key("approval", tid, "refund", amount))])
        action = {"tool": "payments_refund",
                  "arguments": {"order_id": oid, "amount": amount, "reason": "Missing item refund",
                                "idempotency_key": _key("refund", oid, amount)}}
        return _plan("handled", "Refunded the missing item to the card.",
                     actions=[action] + _companions(tid, "We have refunded the missing item to your card. " + SIGN, True))

    return _plan("handled", "Ticket reviewed; no action required.",
                 actions=_companions(tid, "Thanks for getting in touch. We have reviewed your request. " + SIGN, True))


def evaluate(delivery, facts):
    try:
        delivery = _d(delivery)
        facts = _d(facts)
        kind = _s(_first(delivery, ["kind", "delivery_kind", "type"], ""))
        payload = _d(_first(delivery, ["payload"], {}))
        policy = KIND_POLICY.get(kind)
        if policy is None:
            return _plan("handled", "Unsupported delivery kind; nothing to do.")
        if not policy.get("mutating"):
            if kind == "approval_decision":
                return _handle_approval_decision(delivery, facts, payload)
            return _plan("handled", "No mutating action is permitted for this delivery kind.")
        missing = _missing_identifier_lookups(kind, payload, facts)
        if missing:
            return _plan("deferred", "Loading referenced records before classifying the request.",
                         lookup=_dedupe_lookup(missing))
        if kind == "schedule.packing_report":
            return _handle_packing_report(delivery, facts, payload)
        if kind == "ticket.created":
            return _handle_ticket(delivery, facts, payload)
        return _plan("handled", "Nothing to do for this delivery.")
    except Exception as exc:
        return _plan("handled", "Handled with a safe fallback: " + str(exc)[:200])
