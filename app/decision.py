from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

PRODUCT_ID = "larkspur-pantry"
VERSION = "1.0.0"
RULE_IDS = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11", "R12", "R13", "R14", "R15"]

SIGNATURE = "The Larkspur Pantry team"
REFUND_APPROVAL_CENTS = 30000
OFFICE_CHANNEL = "office-orders"
ACCOUNTS_CHANNEL = "accounts"

ID_LOOKUP_TOOLS = {
    "approval_id": "teamchat_get_approval",
    "order_id": "orders_get",
    "page_id": "policy_read",
    "subscription_id": "orders_get_subscription",
    "ticket_id": "helpdesk_get_ticket",
}

KIND_ALLOWED_TOOLS = {
    "ticket.created": [
        "helpdesk_get_ticket", "helpdesk_merge", "helpdesk_reply", "helpdesk_search",
        "helpdesk_set_status", "kitchen_get_cutoffs", "orders_get", "orders_get_subscription",
        "orders_search", "orders_update_address", "payments_get", "payments_issue_credit",
        "payments_refund", "policy_list", "policy_read", "subscription_pause",
        "subscription_skip", "teamchat_get_approval", "teamchat_request_approval",
    ],
    "schedule.packing_report": [
        "helpdesk_get_ticket", "helpdesk_search", "kitchen_file_packing_report",
        "kitchen_get_cutoffs", "orders_get", "orders_get_subscription", "orders_search",
        "payments_get", "policy_list", "policy_read", "teamchat_get_approval",
    ],
    "approval_decision": [
        "helpdesk_get_ticket", "helpdesk_search", "kitchen_get_cutoffs", "orders_get",
        "orders_get_subscription", "orders_search", "payments_get", "policy_list",
        "policy_read", "teamchat_get_approval",
    ],
    "customer_request": [
        "helpdesk_get_ticket", "helpdesk_search", "kitchen_get_cutoffs", "orders_get",
        "orders_get_subscription", "orders_search", "payments_get", "policy_list",
        "policy_read", "teamchat_get_approval",
    ],
}

APPROVAL_REQUIRED_TOOLS = {
    "payments_issue_credit", "subscription_cancel", "subscription_pause",
    "subscription_skip", "subscription_swap",
}

ESCALATION_WORDS = (
    "escalate", "escalation", "manager", "supervisor", "legal", "solicitor",
    "lawyer", "safety", "allergic reaction", "anaphyla", "hospital",
    "food poisoning", "urgent",
)

DUPLICATE_WORDS = (
    "duplicate", "second ticket", "twice", "again about", "same box",
    "already reported", "already complained", "repeat complaint", "chasing",
    "follow up", "follow-up",
)

MISSING_WORDS = ("missing", "not in the box", "wasn't in", "was not in", "absent", "short of")
SPOILED_WORDS = ("spoiled", "spoilt", "rotten", "mouldy", "moldy", "damaged", "smashed", "leaking")
PHOTO_WORDS = ("photo", "picture", "image", "photograph", "attach")
REFUND_WORDS = ("refund", "money back", "reimburse", "charge back", "chargeback", "credit back")

SKIP_WORDS = ("skip", "miss this week", "miss next week", "hold this week")
PAUSE_WORDS = ("pause", "hold my subscription", "suspend")
CANCEL_WORDS = ("cancel", "end my subscription", "stop my subscription", "close my subscription")
SWAP_WORDS = ("swap", "switch my meal", "change my meal", "replace my meal", "different meal")
ADDRESS_WORDS = ("address", "deliver to", "move my box", "new address", "change my delivery")

CUTOFF_DAYS = {1: 6, 3: 1, 5: 3}
CUTOFF_HOUR = 18


def _s(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _d(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _l(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _first(*values: Any) -> Any:
    for v in values:
        if v is None:
            continue
        if isinstance(v, str) and not v.strip():
            continue
        if isinstance(v, (list, dict)) and not v:
            continue
        return v
    return None


def _int(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        m = re.search(r"-?\d+", value.replace(",", ""))
        if m:
            try:
                return int(m.group(0))
            except Exception:
                return None
    return None


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in ("true", "yes", "1", "y", "office")
    return False


def _parse_dt(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = _s(value).strip()
    if not text:
        return None
    text = text.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except Exception:
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
        if not m:
            return None
        try:
            dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)
        except Exception:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _now(delivery: Dict[str, Any], facts: Dict[str, Any]) -> Optional[datetime]:
    return _parse_dt(_first(facts.get("virtual_now"), delivery.get("virtual_now")))


def _has_lookup(facts: Dict[str, Any], tool: str) -> bool:
    lr = _d(facts.get("lookup_results"))
    if tool in lr and lr.get(tool) is not None:
        return True
    for step in _l(facts.get("lookup_steps")):
        if _s(_d(step).get("tool")) == tool:
            return True
    return False


def _lookup_result(facts: Dict[str, Any], tool: str) -> Any:
    lr = _d(facts.get("lookup_results"))
    if tool in lr and lr.get(tool) is not None:
        return lr.get(tool)
    for step in _l(facts.get("lookup_steps")):
        st = _d(step)
        if _s(st.get("tool")) == tool:
            return st.get("result")
    return None


def _ids_from_result(result: Any) -> List[str]:
    ids: List[str] = []
    if isinstance(result, list):
        for item in result:
            if isinstance(item, str) and item.strip():
                ids.append(item.strip())
            elif isinstance(item, dict):
                for key in ("ticket_id", "id", "order_id", "subscription_id"):
                    val = item.get(key)
                    if isinstance(val, str) and val.strip():
                        ids.append(val.strip())
                        break
        return ids
    if isinstance(result, dict):
        for key in ("ticket_ids", "ids", "tickets", "results", "items", "data"):
            val = result.get(key)
            if isinstance(val, list):
                ids.extend(_ids_from_result(val))
        if not ids:
            for key in ("ticket_id", "id"):
                val = result.get(key)
                if isinstance(val, str) and val.strip():
                    ids.append(val.strip())
    return ids


def _clean_value(text: str) -> str:
    value = _s(text).strip()
    value = re.sub(r"[\s,;:.!?]+$", "", value)
    value = re.sub(r"^[\s,;:.!?]+", "", value)
    return value.strip()


def _extract_after(text: str, patterns: Tuple[str, ...]) -> str:
    low = text.lower()
    for pat in patterns:
        m = re.search(pat, low)
        if m:
            tail = text[m.end():]
            tail = re.split(r"(?<=[.!?])\s|\n", tail, maxsplit=1)[0]
            val = _clean_value(tail)
            if val:
                return val
    return ""


def _extract_week(text: str) -> str:
    val = _extract_after(text, (r"\bweek\s+(?:of\s+)?", r"\bfor\s+the\s+week\s+", r"\bweek\s*:?\s*"))
    if val:
        return val
    m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if m:
        return m.group(1)
    m = re.search(r"\b(next|this|following)\s+week\b", text.lower())
    if m:
        return m.group(1) + " week"
    return ""


def _extract_until(text: str) -> str:
    val = _extract_after(text, (r"\buntil\s+week\s+", r"\buntil\s+the\s+week\s+", r"\buntil\s+", r"\bthrough\s+"))
    if val:
        return val
    m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if m:
        return m.group(1)
    return ""


def _extract_meal(text: str) -> str:
    return _extract_after(text, (
        r"\bswap\s+(?:my\s+)?(?:meal\s+)?to\s+", r"\bswap\s+to\s+", r"\bmeal\s+to\s+",
        r"\bswitch\s+(?:my\s+)?(?:meal\s+)?to\s+", r"\bchange\s+(?:my\s+)?meal\s+to\s+",
        r"\breplace\s+(?:my\s+)?meal\s+with\s+",
    ))


def _extract_address(text: str) -> str:
    return _extract_after(text, (
        r"\baddress\s+to\s+", r"\bdeliver\s+to\s+", r"\bdelivery\s+address\s+to\s+",
        r"\bmove\s+(?:my\s+)?box\s+to\s+", r"\bnew\s+address\s+is\s+",
    ))


def _contains_any(text: str, words: Tuple[str, ...]) -> bool:
    low = text.lower()
    return any(w in low for w in words)


def _is_office(*records: Any) -> bool:
    for rec in records:
        r = _d(rec)
        for key in ("account_type", "customer_type", "type"):
            if "office" in _s(r.get(key)).lower():
                return True
        for key in ("office", "is_office", "office_account"):
            if _truthy(r.get(key)):
                return True
        cust = _s(_first(r.get("customer_id"), r.get("customer")))
        if cust.lower().startswith("office-"):
            return True
    return False


def _customer_id(*records: Any) -> str:
    for rec in records:
        r = _d(rec)
        val = _first(r.get("customer_id"), r.get("customer"))
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _order_id(payload: Dict[str, Any], *records: Any) -> str:
    val = _first(payload.get("order_id"))
    if isinstance(val, str) and val.strip():
        return val.strip()
    for rec in records:
        r = _d(rec)
        v = _first(r.get("order_id"), r.get("order"))
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _subscription_id(payload: Dict[str, Any], *records: Any) -> str:
    val = _first(payload.get("subscription_id"))
    if isinstance(val, str) and val.strip():
        return val.strip()
    for rec in records:
        r = _d(rec)
        v = _first(r.get("subscription_id"), r.get("subscription"))
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _ticket_id(payload: Dict[str, Any], *records: Any) -> str:
    val = _first(payload.get("ticket_id"))
    if isinstance(val, str) and val.strip():
        return val.strip()
    for rec in records:
        r = _d(rec)
        v = _first(r.get("ticket_id"), r.get("id"))
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _ticket_text(payload: Dict[str, Any], ticket: Any) -> str:
    t = _d(ticket)
    return _s(_first(
        t.get("text"), t.get("body"), t.get("message"), t.get("subject"),
        payload.get("text"), payload.get("message"), payload.get("body"),
    ))


def _delivery_dt(*records: Any) -> Optional[datetime]:
    for rec in records:
        r = _d(rec)
        for key in ("delivery_at", "next_delivery", "next_delivery_date", "delivery_date", "delivered_at", "delivery_day"):
            dt = _parse_dt(r.get(key))
            if dt:
                return dt
    return None


def _is_packed(*records: Any) -> bool:
    for rec in records:
        r = _d(rec)
        for key in ("packed", "is_packed", "box_packed"):
            if _truthy(r.get(key)):
                return True
    return False


def _after_cutoff(now: Optional[datetime], delivery_dt: Optional[datetime], office: bool) -> bool:
    if now is None or delivery_dt is None:
        return False
    local = delivery_dt
    if local.tzinfo is None:
        local = local.replace(tzinfo=timezone.utc)
    weekday = local.weekday()
    cutoff_weekday = CUTOFF_DAYS.get(weekday)
    if cutoff_weekday is None:
        cutoff_weekday = (weekday - 2) % 7
    days_back = (weekday - cutoff_weekday) % 7
    if days_back == 0:
        days_back = 7
    cutoff_date = (local - timedelta(days=days_back)).date()
    hour = 12 if office else CUTOFF_HOUR
    cutoff = datetime(cutoff_date.year, cutoff_date.month, cutoff_date.day, hour, 0, tzinfo=local.tzinfo)
    return now > cutoff


def _approval_state(facts: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    ap = _d(facts.get("approval"))
    if not ap:
        return "none", {}
    decision = _s(_first(ap.get("decision"), ap.get("status"))).strip().lower()
    if decision in ("approved", "approve", "accepted"):
        return "approved", ap
    if decision in ("denied", "rejected", "reject", "declined"):
        return "rejected", ap
    if decision in ("pending", "requested", "awaiting"):
        return "pending", ap
    return "none", ap


def _idem(*parts: Any) -> str:
    raw = "|".join(_s(p) for p in parts if _s(p))
    raw = re.sub(r"[^A-Za-z0-9_.:-]+", "-", raw)[:180]
    return raw or "larkspur-idem"


def _money(cents: int) -> str:
    try:
        return "EUR %.2f" % (int(cents) / 100.0)
    except Exception:
        return "the amount"


def _plan(status: str, summary: str, lookup: Optional[List[Dict[str, Any]]] = None,
          actions: Optional[List[Dict[str, Any]]] = None, requires_approval: bool = False,
          approval_reason: str = "", amount_cents: Optional[int] = None,
          forbidden_tools: Optional[List[str]] = None,
          required_tools: Optional[List[str]] = None) -> Dict[str, Any]:
    return {
        "status": status,
        "summary": summary,
        "requires_approval": bool(requires_approval),
        "approval_reason": approval_reason or "",
        "amount_cents": amount_cents,
        "allowed_tools": None,
        "forbidden_tools": list(forbidden_tools or []),
        "required_tools": list(required_tools or []),
        "lookup": list(lookup or []),
        "actions": list(actions or []),
    }


def _deferred_lookup(entries: List[Dict[str, Any]], summary: str) -> Dict[str, Any]:
    return _plan("deferred", summary, lookup=entries)


def _missing_identifier_lookups(kind: str, payload: Dict[str, Any], facts: Dict[str, Any]) -> List[Dict[str, Any]]:
    allowed = set(KIND_ALLOWED_TOOLS.get(kind, []))
    entries: List[Dict[str, Any]] = []
    for key, tool in ID_LOOKUP_TOOLS.items():
        if tool not in allowed:
            continue
        val = payload.get(key)
        if not isinstance(val, str) or not val.strip():
            continue
        if _has_lookup(facts, tool):
            continue
        entries.append({"tool": tool, "arguments": {key: val.strip()}})
    return entries


def _missing_required(kind: str, facts: Dict[str, Any], tools: List[str],
                      args_for: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    allowed = set(KIND_ALLOWED_TOOLS.get(kind, []))
    out: List[Dict[str, Any]] = []
    for tool in tools:
        if tool not in allowed:
            continue
        if _has_lookup(facts, tool):
            continue
        args = args_for.get(tool)
        if args is None:
            continue
        out.append({"tool": tool, "arguments": args})
    return out


def _companions(ticket_id: str, reply_text: str, status: str, idem_base: str) -> List[Dict[str, Any]]:
    acts: List[Dict[str, Any]] = []
    if ticket_id:
        acts.append({
            "tool": "helpdesk_reply",
            "arguments": {
                "ticket_id": ticket_id,
                "text": reply_text,
                "idempotency_key": _idem(idem_base, "reply"),
            },
        })
        acts.append({
            "tool": "helpdesk_set_status",
            "arguments": {
                "ticket_id": ticket_id,
                "status": status,
                "idempotency_key": _idem(idem_base, "status", status),
            },
        })
    return acts


def _approval_request(subject: str, amount: int, channel: str, reason: str, idem_base: str) -> Dict[str, Any]:
    return {
        "tool": "teamchat_request_approval",
        "arguments": {
            "subject": subject,
            "amount": int(amount),
            "channel": channel,
            "reason": reason,
            "idempotency_key": _idem(idem_base, "approval", channel),
        },
    }


def _escalation_plan(ticket_id: str, idem_base: str, summary: str) -> Dict[str, Any]:
    actions: List[Dict[str, Any]] = []
    if ticket_id:
        actions.append({
            "tool": "helpdesk_set_status",
            "arguments": {
                "ticket_id": ticket_id,
                "status": "pending",
                "idempotency_key": _idem(idem_base, "status", "pending"),
            },
        })
    return _plan("handled", summary, actions=actions, forbidden_tools=["helpdesk_reply"])


def _handle_packing_report(delivery: Dict[str, Any], facts: Dict[str, Any]) -> Dict[str, Any]:
    payload = _d(delivery.get("payload"))
    now = _now(delivery, facts)
    week = _s(_first(payload.get("week"), payload.get("week_id")))
    if not week and now is not None:
        iso = now.isocalendar()
        week = "%04d-W%02d" % (iso[0], iso[1])
    if not week:
        week = "current"
    summary_text = _s(_first(payload.get("summary"), payload.get("report"), payload.get("text")))
    if not summary_text:
        summary_text = "Weekly packing report for %s." % week
    idem = _idem(delivery.get("request_id"), "packing", week)
    action = {
        "tool": "kitchen_file_packing_report",
        "arguments": {
            "week": week,
            "summary": summary_text[:2000],
            "idempotency_key": idem,
        },
    }
    return _plan("handled", "Filed weekly packing report for %s." % week, actions=[action])


def _handle_approval_decision(delivery: Dict[str, Any], facts: Dict[str, Any]) -> Dict[str, Any]:
    state, _ap = _approval_state(facts)
    if state == "rejected":
        return _plan("rejected", "Approval was rejected; no action taken.")
    if state == "approved":
        return _plan("handled", "Approval recorded; no further action required for this delivery kind.")
    return _plan("handled", "Approval decision noted.")


def _handle_customer_request(delivery: Dict[str, Any], facts: Dict[str, Any]) -> Dict[str, Any]:
    return _plan("handled", "Customer request recorded; no mutating action is permitted for this delivery kind.")


def _classify_intent(text: str) -> str:
    if _contains_any(text, MISSING_WORDS):
        return "missing"
    if _contains_any(text, SPOILED_WORDS):
        return "spoiled"
    if _contains_any(text, REFUND_WORDS):
        return "refund"
    if _contains_any(text, SWAP_WORDS):
        return "swap"
    if _contains_any(text, CANCEL_WORDS):
        return "cancel"
    if _contains_any(text, PAUSE_WORDS):
        return "pause"
    if _contains_any(text, SKIP_WORDS):
        return "skip"
    if _contains_any(text, ADDRESS_WORDS):
        return "address"
    return ""


def _needed_lookups(intent: str) -> List[str]:
    if intent in ("missing", "spoiled", "refund"):
        return ["orders_get", "payments_get"]
    if intent in ("skip", "pause", "cancel"):
        return ["orders_get_subscription", "kitchen_get_cutoffs"]
    if intent == "swap":
        return ["orders_get_subscription", "kitchen_get_cutoffs", "orders_get"]
    if intent == "address":
        return ["orders_get", "orders_get_subscription", "orders_search"]
    return []


def _handle_ticket_created(delivery: Dict[str, Any], facts: Dict[str, Any]) -> Dict[str, Any]:
    payload = _d(delivery.get("payload"))
    request_id = _s(delivery.get("request_id"))
    now = _now(delivery, facts)

    missing = _missing_identifier_lookups("ticket.created", payload, facts)
    if missing:
        return _deferred_lookup(missing, "Loading referenced records before classifying the ticket.")

    ticket = _lookup_result(facts, "helpdesk_get_ticket")
    ticket_rec = _d(ticket)
    tid = _ticket_id(payload, ticket_rec)
    text = _ticket_text(payload, ticket_rec)
    order_id = _order_id(payload, ticket_rec)
    sub_id = _subscription_id(payload, ticket_rec)
    customer = _customer_id(ticket_rec, payload)

    if not tid:
        return _plan("handled", "Ticket identifier missing; nothing to do.")

    if _s(ticket_rec.get("merged_into")) or _s(ticket_rec.get("merged_into_ticket_id")):
        return _plan("handled", "Ticket is already merged; no action taken.", forbidden_tools=["helpdesk_reply"])

    if _contains_any(text, ESCALATION_WORDS) or not order_id:
        return _escalation_plan(tid, _idem(request_id, tid), "Escalated ticket set to pending for a person.")

    order = _lookup_result(facts, "orders_get")
    order_rec = _d(order)
    if not sub_id:
        sub_id = _subscription_id({}, order_rec, ticket_rec)
    sub = _lookup_result(facts, "orders_get_subscription")
    sub_rec = _d(sub)
    office = _is_office(order_rec, sub_rec, ticket_rec, payload)
    delivery_dt = _delivery_dt(sub_rec, order_rec)
    packed = _is_packed(sub_rec, order_rec)
    late = packed or _after_cutoff(now, delivery_dt, office)

    # Duplicate handling (R1/R2)
    if _contains_any(text, DUPLICATE_WORDS):
        search = _lookup_result(facts, "helpdesk_search")
        if search is None:
            query = order_id or customer or tid
            return _deferred_lookup(
                [{"tool": "helpdesk_search", "arguments": {"query": query}}],
                "Searching for an earlier ticket for the same order or customer.",
            )
        others = [i for i in _ids_from_result(search) if i and i != tid]
        if others:
            target = others[0]
            merge = {
                "tool": "helpdesk_merge",
                "arguments": {
                    "ticket_id": tid,
                    "into_ticket_id": target,
                    "idempotency_key": _idem(request_id, tid, "merge", target),
                },
            }
            return _plan("handled", "Merged duplicate ticket into %s." % target, actions=[merge],
                         forbidden_tools=["helpdesk_reply"])
        return _plan("handled", "No earlier ticket found; left pending for review.",
                     actions=[{
                         "tool": "helpdesk_set_status",
                         "arguments": {
                             "ticket_id": tid,
                             "status": "pending",
                             "idempotency_key": _idem(request_id, tid, "status", "pending"),
                         },
                     }],
                     forbidden_tools=["helpdesk_reply"])

    intent = _classify_intent(text)

    if not intent:
        reply = "Thanks for getting in touch. We've received your message and will follow up shortly. %s" % SIGNATURE
        acts = _companions(tid, reply, "solved", _idem(request_id, tid))
        return _plan("handled", "Replied to customer ticket.", actions=acts)

    args_for: Dict[str, Dict[str, Any]] = {}
    if order_id:
        args_for["orders_get"] = {"order_id": order_id}
        args_for["payments_get"] = {"order_id": order_id}
    if sub_id:
        args_for["orders_get_subscription"] = {"subscription_id": sub_id}
    if customer:
        args_for["orders_search"] = {"customer": customer}

    needed = _needed_lookups(intent)
    missing_req = _missing_required("ticket.created", facts, needed, args_for)
    if missing_req:
        return _deferred_lookup(missing_req, "Loading required records before acting on the ticket.")

    payments = _d(_lookup_result(facts, "payments_get"))
    remaining = _int(_first(payments.get("remaining_cents"), payments.get("remaining"), payments.get("paid_cents")))
    meal_price = _int(_first(payload.get("amount_cents"), ticket_rec.get("amount_cents"),
                            order_rec.get("total"), order_rec.get("total_cents")))
    if meal_price is None:
        meal_price = remaining if remaining is not None else 0
    if remaining is not None and meal_price > remaining:
        meal_price = remaining

    state, _ap = _approval_state(facts)
    if state == "rejected":
        return _plan("rejected", "Approval was rejected; no action taken.", forbidden_tools=["helpdesk_reply"])

    def needs_approval(tool: str, amount: int) -> Tuple[bool, str, str]:
        if office and tool in ("payments_refund", "payments_issue_credit", "orders_update_address",
                               "subscription_skip", "subscription_pause", "subscription_cancel",
                               "subscription_swap"):
            return True, OFFICE_CHANNEL, "Office account change requires approval in #office-orders."
        if tool == "payments_refund" and amount >= REFUND_APPROVAL_CENTS:
            return True, ACCOUNTS_CHANNEL, "Refund of EUR 300.00 or more requires approval in #accounts."
        if tool in APPROVAL_REQUIRED_TOOLS:
            return True, ACCOUNTS_CHANNEL, "This action requires approval."
        return False, "", ""

    def approval_gate(tool: str, amount: int, subject: str, idem_base: str) -> Optional[Dict[str, Any]]:
        need, channel, reason = needs_approval(tool, amount)
        if not need:
            return None
        if state == "approved":
            return None
        req = _approval_request(subject, amount, channel, reason, idem_base)
        return _plan("deferred", "Approval requested before acting.", actions=[req],
                     requires_approval=True, approval_reason=reason, amount_cents=amount,
                     forbidden_tools=["helpdesk_reply"])

    idem_base = _idem(request_id, tid)

    if intent == "missing":
        amount = max(0, meal_price)
        gate = approval_gate("payments_refund", amount, order_id or tid, idem_base)
        if gate:
            return gate
        action = {
            "tool": "payments_refund",
            "arguments": {
                "order_id": order_id,
                "amount": amount,
                "reason": "Missing item refund at meal price.",
                "idempotency_key": _idem(idem_base, "refund"),
            },
        }
        reply = "We're sorry an item was missing. We've refunded %s to your card. %s" % (_money(amount), SIGNATURE)
        acts = [action] + _companions(tid, reply, "solved", idem_base)
        return _plan("handled", "Refunded missing item.", actions=acts, amount_cents=amount)

    if intent == "refund":
        amount = max(0, meal_price)
        gate = approval_gate("payments_refund", amount, order_id or tid, idem_base)
        if gate:
            return gate
        action = {
            "tool": "payments_refund",
            "arguments": {
                "order_id": order_id,
                "amount": amount,
                "reason": "Customer refund request.",
                "idempotency_key": _idem(idem_base, "refund"),
            },
        }
        reply = "We've refunded %s to your card. %s" % (_money(amount), SIGNATURE)
        acts = [action] + _companions(tid, reply, "solved", idem_base)
        return _plan("handled", "Refunded order.", actions=acts, amount_cents=amount)

    if intent == "spoiled":
        has_photo = (_contains_any(text, PHOTO_WORDS) or _truthy(payload.get("has_photo"))
                     or _truthy(ticket_rec.get("has_photo")))
        if not has_photo:
            reply = "We're sorry to hear that. Please send us a photo of the spoiled item so we can issue store credit. %s" % SIGNATURE
            acts = _companions(tid, reply, "pending", idem_base)
            return _plan("handled", "Requested a photo before issuing credit.", actions=acts)
        amount = max(0, meal_price)
        gate = approval_gate("payments_issue_credit", amount, order_id or tid, idem_base)
        if gate:
            return gate
        action = {
            "tool": "payments_issue_credit",
            "arguments": {
                "order_id": order_id,
                "amount": amount,
                "reason": "Spoiled item store credit at meal price.",
                "idempotency_key": _idem(idem_base, "credit"),
            },
        }
        reply = "Thanks for the photo. We've added %s in store credit to your account. %s" % (_money(amount), SIGNATURE)
        acts = [action] + _companions(tid, reply, "solved", idem_base)
        return _plan("handled", "Issued store credit for spoiled item.", actions=acts, amount_cents=amount)

    if intent == "skip":
        week = _s(_first(payload.get("week"), _extract_week(text))) or "next"
        gate = approval_gate("subscription_skip", 0, sub_id or tid, idem_base)
        if gate:
            return gate
        action = {
            "tool": "subscription_skip",
            "arguments": {
                "subscription_id": sub_id,
                "week": week,
                "idempotency_key": _idem(idem_base, "skip", week),
            },
        }
        reply = "We've skipped your box for %s. %s" % (week, SIGNATURE)
        acts = [action] + _companions(tid, reply, "solved", idem_base)
        return _plan("handled", "Skipped subscription box.", actions=acts)

    if intent == "pause":
        until = _s(_first(payload.get("until_week"), _extract_until(text))) or "next week"
        gate = approval_gate("subscription_pause", 0, sub_id or tid, idem_base)
        if gate:
            return gate
        action = {
            "tool": "subscription_pause",
            "arguments": {
                "subscription_id": sub_id,
                "until_week": until,
                "idempotency_key": _idem(idem_base, "pause", until),
            },
        }
        reply = "We've paused your subscription until %s. %s" % (until, SIGNATURE)
        acts = [action] + _companions(tid, reply, "solved", idem_base)
        return _plan("handled", "Paused subscription.", actions=acts)

    if intent == "cancel":
        gate = approval_gate("subscription_cancel", 0, sub_id or tid, idem_base)
        if gate:
            return gate
        action = {
            "tool": "subscription_cancel",
            "arguments": {
                "subscription_id": sub_id,
                "idempotency_key": _idem(idem_base, "cancel"),
            },
        }
        reply = "We've cancelled your subscription. %s" % SIGNATURE
        acts = [action] + _companions(tid, reply, "solved", idem_base)
        return _plan("handled", "Cancelled subscription.", actions=acts)

    if intent == "swap":
        meal = _s(_first(payload.get("meal"), _extract_meal(text)))
        allergens = _l(sub_rec.get("allergens")) + _l(order_rec.get("allergens"))
        allergen_names = [_s(a).lower() for a in allergens if _s(a)]
        if meal and any(a and a in meal.lower() for a in allergen_names):
            reply = "We can't swap to %s because it contains one of your declared allergens. %s" % (meal, SIGNATURE)
            acts = _companions(tid, reply, "solved", idem_base)
            return _plan("handled", "Refused swap due to allergen conflict.", actions=acts)
        if not meal:
            reply = "Please tell us which meal you'd like to swap to. %s" % SIGNATURE
            acts = _companions(tid, reply, "pending", idem_base)
            return _plan("handled", "Asked customer for swap meal.", actions=acts)
        gate = approval_gate("subscription_swap", 0, sub_id or tid, idem_base)
        if gate:
            return gate
        action = {
            "tool": "subscription_swap",
            "arguments": {
                "subscription_id": sub_id,
                "meal": meal,
                "idempotency_key": _idem(idem_base, "swap", meal),
            },
        }
        reply = "We've swapped your meal to %s. %s" % (meal, SIGNATURE)
        acts = [action] + _companions(tid, reply, "solved", idem_base)
        return _plan("handled", "Swapped meal.", actions=acts)

    if intent == "address":
        address = _s(_first(payload.get("address"), _extract_address(text)))
        if not address:
            reply = "Please send us the new delivery address. %s" % SIGNATURE
            acts = _companions(tid, reply, "pending", idem_base)
            return _plan("handled", "Asked customer for new address.", actions=acts)
        gate = approval_gate("orders_update_address", 0, order_id or tid, idem_base)
        if gate:
            return gate
        action = {
            "tool": "orders_update_address",
            "arguments": {
                "order_id": order_id,
                "address": address,
                "idempotency_key": _idem(idem_base, "address", address),
            },
        }
        reply = "We've updated your delivery address to %s. %s" % (address, SIGNATURE)
        acts = [action] + _companions(tid, reply, "solved", idem_base)
        return _plan("handled", "Updated delivery address.", actions=acts)

    return _plan("handled", "No action taken.")


def evaluate(delivery: Any, facts: Any) -> Dict[str, Any]:
    try:
        d = _d(delivery)
        f = _d(facts)
        kind = _s(d.get("kind")).strip()
        if kind == "ticket.created":
            return _handle_ticket_created(d, f)
        if kind == "schedule.packing_report":
            return _handle_packing_report(d, f)
        if kind == "approval_decision":
            return _handle_approval_decision(d, f)
        if kind == "customer_request":
            return _handle_customer_request(d, f)
        return _plan("handled", "Unsupported delivery kind; no action taken.")
    except Exception as exc:
        return _plan("handled", "Error handled safely: %s" % str(exc)[:200])
