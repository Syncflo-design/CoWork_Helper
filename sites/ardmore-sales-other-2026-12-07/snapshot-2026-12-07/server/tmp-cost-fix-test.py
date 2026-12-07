# TEMPORARY (Russell, 9 Nov 2026): one-item live test of the Sage cost correction. THO435NOV26 in Sage Ceramics only.
# Modes: read (no writes), apply (OUT, confirm 0, IN, read back), in_only (send the IN again only if Sage holds 0).
# Disable after the test.
if not frappe.db.exists("Has Role", {"parent": frappe.session.user, "parenttype": "User", "role": "System Manager"}):
    frappe.throw("Not permitted")

CODE = "THO435NOV26"
COMPANY = "Ceramics"
EXPECTED_SAGE_ID = 103962269
BASE = "https://pharoh.co.za/api/InventorySync/"


def to_num(val):
    # Sage sends decimals with a comma ("208,696" = 208.696).
    if val is None:
        return 0.0
    s = str(val).strip().replace(" ", "").replace(u"\xa0", "")
    if not s:
        return 0.0
    if ("," in s) and ("." in s):
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except Exception:
        return 0.0


def lookup(base, endpoint, key_field, apikey, creds, since, code):
    skip = 0
    pages = 0
    total = None
    while pages < 40:
        r = frappe.make_post_request(base + endpoint + "?apikey=" + apikey + "&lastDate=" + since + "&InclZeroOnHand=true&skipQty=" + str(skip), json=creds) or {}
        pages = pages + 1
        items = r.get("items") or []
        total = r.get("totalResults")
        for it in items:
            if str(it.get(key_field) or "").strip() == code:
                return {"row": it, "pages": pages, "total": total}
        returned = r.get("returnedResults") or len(items)
        if not items or not returned:
            break
        skip = skip + returned
        if skip >= int(total or 0):
            break
    return {"row": None, "pages": pages, "total": total}


def post_adjustment(base, apikey, creds, body):
    out = {"sent": body, "ok": False, "throttled": False, "response": None, "error": ""}
    try:
        resp = frappe.make_post_request(base + "post-item-adjustment-to-sage?apikey=" + apikey, json={"credentials": creds, "adjustment": body}, headers={"Content-Type": "application/json"}) or {}
        out["response"] = resp
        out["ok"] = resp.get("success") == True
        msg = str(resp.get("errorMessage") or "")
        out["error"] = msg[:400]
        if "rate-limit" in msg.lower() or "pacing limit" in msg.lower():
            out["throttled"] = True
    except Exception as e:
        status = None
        text = ""
        try:
            status = e.response.status_code
            text = str(e.response.text)[:300]
        except Exception:
            text = str(e)[:300]
        out["error"] = (str(status or "") + " " + text).replace(apikey, "***")
        if status == 503 or status == 429:
            out["throttled"] = True
    return out


sage = frappe.get_doc("Company Sage Integration", COMPANY)
apikey = sage.get_password("api_key")
creds = {"loginName": sage.username, "loginPwd": sage.get_password("password"), "useOAuth": False, "sessionToken": None, "provider": None}
mode = frappe.form_dict.get("mode") or "read"
since = frappe.form_dict.get("since") or "2026-11-08"
sheet_cost = float(frappe.db.get_value("Item", CODE, "custom_item_cost") or 0)
stamp = frappe.utils.format_datetime(frappe.utils.now_datetime(), "yyyy-MM-dd'T'HH:mm:ss")

info = lookup(BASE, "get-inventory-for-erpnext", "item_code", apikey, creds, since, CODE)
qoh = lookup(BASE, "get-inventory-qtyonhand-for-erpnext", "code", apikey, creds, since, CODE)
result = {"mode": mode, "sheet_cost": sheet_cost, "item_feed": info, "qoh_feed": qoh, "steps": [], "stopped": ""}

if mode != "read":
    row_i = info.get("row")
    row_q = qoh.get("row")
    sage_id = 0
    if row_i:
        sage_id = int(row_i.get("SelectionID") or row_i.get("selectionId") or row_i.get("custom_sage_selection_id") or row_i.get("id") or 0)
    qty = to_num(row_q.get("quantityOnHand")) if row_q else -1.0
    avg = to_num(row_q.get("averageCost")) if row_q else 0.0

    if not row_i or not row_q:
        result["stopped"] = "Item not found in the Sage feeds, nothing posted"
    elif sage_id != EXPECTED_SAGE_ID:
        result["stopped"] = "Sage ID " + str(sage_id) + " is not the expected one, nothing posted"
    elif row_i.get("disabled"):
        result["stopped"] = "Item is inactive in Sage, nothing posted"
    elif sheet_cost <= 0:
        result["stopped"] = "Sheet cost is blank or zero, nothing posted"
    elif mode == "apply" and qty != 1:
        result["stopped"] = "Sage quantity is " + str(qty) + ", expected 1, nothing posted"
    elif mode == "apply" and abs(avg - sheet_cost) < 0.01:
        result["stopped"] = "Sage average cost already matches the sheet, nothing posted"
    elif mode == "in_only" and qty != 0:
        result["stopped"] = "Sage quantity is " + str(qty) + ", expected 0, nothing posted"
    else:
        go_in = True
        if mode == "apply":
            out_step = post_adjustment(BASE, apikey, creds, {"id": 0, "date": stamp, "itemID": sage_id, "averageCost": avg, "quantity": -qty, "reason": "Kiln sheet cost correction - out", "created": stamp})
            result["steps"].append({"step": "OUT", "result": out_step})
            if not out_step.get("ok"):
                go_in = False
                result["stopped"] = "OUT was not accepted, IN not sent"
            else:
                after_out = lookup(BASE, "get-inventory-qtyonhand-for-erpnext", "code", apikey, creds, since, CODE)
                result["after_out"] = after_out
                check = after_out.get("row")
                if not check or to_num(check.get("quantityOnHand")) != 0:
                    go_in = False
                    result["stopped"] = "OUT accepted but Sage quantity is not 0, IN not sent"
        if go_in:
            in_step = post_adjustment(BASE, apikey, creds, {"id": 0, "date": stamp, "itemID": sage_id, "averageCost": sheet_cost, "quantity": 1, "reason": "Kiln sheet cost correction - in", "created": stamp})
            result["steps"].append({"step": "IN", "result": in_step})
            if not in_step.get("ok"):
                result["stopped"] = "IN failed: item is at 0 in Sage, quantity 1, cost " + str(sheet_cost)
            result["after_in"] = lookup(BASE, "get-inventory-qtyonhand-for-erpnext", "code", apikey, creds, since, CODE)

frappe.response["message"] = result
