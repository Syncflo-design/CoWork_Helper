# TEMPORARY (Russell, 9 Nov 2026): one-off Sage cost correction for the items on KSI-00018, Sage Ceramics only.
# Modes: preview (no writes), apply (next batch), resend_in (a rate-limited IN only, and only if Sage holds 0).
# Re-running is safe: an item whose average cost already matches the sheet is left alone. Disable when done.
if not frappe.db.exists("Has Role", {"parent": frappe.session.user, "parenttype": "User", "role": "System Manager"}):
    frappe.throw("Not permitted")

SHEET = "KSI-00018"
COMPANY = "Ceramics"
BASE = "https://pharoh.co.za/api/InventorySync/"
C_CODE = 0
C_ITEM_COST = 40
TIME_LIMIT = 70  # seconds; no new item is started after this, so an OUT is never left without its IN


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


def sheet_num(v):
    if v is None:
        return 0.0
    s = str(v).strip()
    if s == "" or s == "-":
        return 0.0
    s = s.replace("R", "").replace("r", "").replace(" ", "").replace(u"\xa0", "").replace(",", ".")
    try:
        return float(s)
    except Exception:
        return 0.0


def fetch_feed(base, endpoint, key_field, apikey, creds, since):
    found = {}
    skip = 0
    pages = 0
    while pages < 40:
        r = frappe.make_post_request(base + endpoint + "?apikey=" + apikey + "&lastDate=" + since + "&InclZeroOnHand=true&skipQty=" + str(skip), json=creds) or {}
        pages = pages + 1
        items = r.get("items") or []
        for it in items:
            code = str(it.get(key_field) or "").strip()
            if code:
                found[code] = it
        returned = r.get("returnedResults") or len(items)
        if not items or not returned:
            break
        skip = skip + returned
        if skip >= int(r.get("totalResults") or 0):
            break
    return found


def post_adjustment(base, apikey, creds, body):
    out = {"ok": False, "throttled": False, "id": None, "error": ""}
    try:
        resp = frappe.make_post_request(base + "post-item-adjustment-to-sage?apikey=" + apikey, json={"credentials": creds, "adjustment": body}, headers={"Content-Type": "application/json"}) or {}
        out["ok"] = resp.get("success") == True
        out["id"] = resp.get("sageOrderId")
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


started = frappe.utils.now_datetime()
mode = frappe.form_dict.get("mode") or "preview"
since = frappe.form_dict.get("since") or "2026-11-06"
limit = int(frappe.form_dict.get("limit") or 10)

raw = frappe.db.get_value("Kiln Sheet Importer", SHEET, "sheet_data")
if not raw:
    frappe.throw("No sheet data on " + SHEET)
rows = json.loads(raw)[2:]
sheet = {}
order = []
for row in rows:
    code = str(row[C_CODE] if len(row) > C_CODE and row[C_CODE] is not None else "").strip()
    if len(code) < 2:
        continue
    if code not in sheet:
        order.append(code)
    sheet[code] = sheet_num(row[C_ITEM_COST] if len(row) > C_ITEM_COST else None)

items = {}
for r in frappe.get_all("Item", filters={"name": ["in", order]}, fields=["name", "custom_category", "custom_item_cost"], limit_page_length=1000):
    items[r.name] = r
selection = {}
for r in frappe.get_all("Sage Item Selection", filters={"company": COMPANY, "item_code": ["in", order]}, fields=["item_code", "selection_id"], limit_page_length=1000):
    selection[r.item_code] = r.selection_id

sage = frappe.get_doc("Company Sage Integration", COMPANY)
apikey = sage.get_password("api_key")
creds = {"loginName": sage.username, "loginPwd": sage.get_password("password"), "useOAuth": False, "sessionToken": None, "provider": None}

feed_item = fetch_feed(BASE, "get-inventory-for-erpnext", "item_code", apikey, creds, since)
feed_qoh = fetch_feed(BASE, "get-inventory-qtyonhand-for-erpnext", "code", apikey, creds, since)

to_fix = []
already = []
skipped = []
for code in order:
    cost = sheet[code]
    it = items.get(code)
    fi = feed_item.get(code)
    fq = feed_qoh.get(code)
    if not it:
        skipped.append({"code": code, "reason": "not an item in ERPNext"})
    elif it.custom_category != COMPANY:
        skipped.append({"code": code, "reason": "not Ceramics"})
    elif cost <= 0:
        skipped.append({"code": code, "reason": "blank or zero cost on the sheet"})
    elif abs(float(it.custom_item_cost or 0) - cost) >= 0.01:
        skipped.append({"code": code, "reason": "sheet cost " + str(cost) + " differs from ERPNext " + str(it.custom_item_cost)})
    elif not fi or not fq:
        skipped.append({"code": code, "reason": "not found in Sage Ceramics"})
    else:
        sid = int(fi.get("custom_sage_selection_id") or 0)
        qty = to_num(fq.get("quantityOnHand"))
        avg = to_num(fq.get("averageCost"))
        if sid == 0 or sid != int(selection.get(code) or 0):
            skipped.append({"code": code, "reason": "Sage ID " + str(sid) + " does not match ERPNext " + str(selection.get(code))})
        elif fi.get("disabled"):
            skipped.append({"code": code, "reason": "inactive in Sage"})
        elif qty <= 0:
            skipped.append({"code": code, "reason": "quantity in Sage is " + str(qty)})
        elif abs(avg - cost) < 0.01:
            already.append(code)
        else:
            to_fix.append({"code": code, "sage_id": sid, "qty": qty, "avg": avg, "cost": cost})

total_change = 0.0
for f in to_fix:
    total_change = total_change + ((f["avg"] - f["cost"]) * f["qty"])

result = {
    "mode": mode,
    "sheet_items": len(order),
    "feed_sizes": [len(feed_item), len(feed_qoh)],
    "to_fix": len(to_fix),
    "already_right": len(already),
    "skipped": skipped,
    "stock_value_drop": round(total_change, 2),
    "fixed": [],
    "failed_out": [],
    "stopped": "",
    "pending_in": None,
}

if mode == "preview":
    result["preview"] = to_fix
    result["already_right_codes"] = already

elif mode == "apply":
    batch = to_fix[:limit]
    for f in batch:
        if frappe.utils.time_diff_in_seconds(frappe.utils.now_datetime(), started) > TIME_LIMIT:
            result["stopped"] = "time limit, call again"
            break
        stamp = frappe.utils.format_datetime(frappe.utils.now_datetime(), "yyyy-MM-dd'T'HH:mm:ss")
        out_step = post_adjustment(BASE, apikey, creds, {"id": 0, "date": stamp, "itemID": f["sage_id"], "averageCost": f["avg"], "quantity": -f["qty"], "reason": "Kiln sheet cost correction - out", "created": stamp})
        if not out_step.get("ok"):
            if out_step.get("throttled"):
                result["stopped"] = "rate limited on an OUT, nothing changed for " + f["code"] + ", call again"
                break
            result["failed_out"].append({"code": f["code"], "error": out_step.get("error")})
            continue
        in_step = post_adjustment(BASE, apikey, creds, {"id": 0, "date": stamp, "itemID": f["sage_id"], "averageCost": f["cost"], "quantity": f["qty"], "reason": "Kiln sheet cost correction - in", "created": stamp})
        if in_step.get("ok"):
            result["fixed"].append({"code": f["code"], "qty": f["qty"], "old_avg": f["avg"], "cost": f["cost"], "out_id": out_step.get("id"), "in_id": in_step.get("id")})
        elif in_step.get("throttled"):
            result["pending_in"] = {"code": f["code"], "qty": f["qty"], "cost": f["cost"], "old_avg": f["avg"], "out_id": out_step.get("id"), "error": in_step.get("error")}
            result["stopped"] = "IN rate limited, re-send with resend_in"
            break
        else:
            result["pending_in"] = {"code": f["code"], "qty": f["qty"], "cost": f["cost"], "old_avg": f["avg"], "out_id": out_step.get("id"), "error": in_step.get("error")}
            result["stopped"] = "IN FAILED: a person must fix this item, do not retry"
            break
    result["remaining_after_batch"] = len(to_fix) - len(result["fixed"]) - len(result["failed_out"])

elif mode == "resend_in":
    code = str(frappe.form_dict.get("code") or "").strip()
    qty = to_num(frappe.form_dict.get("qty"))
    fi = feed_item.get(code)
    fq = feed_qoh.get(code)
    if code not in sheet or not fi or not fq:
        result["stopped"] = "item not on the sheet or not in Sage, nothing sent"
    elif to_num(fq.get("quantityOnHand")) != 0:
        result["stopped"] = "Sage quantity is not 0, nothing sent"
    elif qty <= 0 or sheet[code] <= 0:
        result["stopped"] = "bad quantity or cost, nothing sent"
    else:
        stamp = frappe.utils.format_datetime(frappe.utils.now_datetime(), "yyyy-MM-dd'T'HH:mm:ss")
        result["resend"] = post_adjustment(BASE, apikey, creds, {"id": 0, "date": stamp, "itemID": int(fi.get("custom_sage_selection_id") or 0), "averageCost": sheet[code], "quantity": qty, "reason": "Kiln sheet cost correction - in", "created": stamp})

frappe.response["message"] = result
