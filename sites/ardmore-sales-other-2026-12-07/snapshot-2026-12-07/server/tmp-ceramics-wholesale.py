# TEMPORARY (Russell, 10 Nov 2026): one-off fill of every Ceramics item's WHOLESALE from Sage Ceramics.
# Ceramics keeps Wholesale on the Sage item itself, so its own price (incl VAT) is the wholesale: it goes to the item's
# wholesale fields (ex VAT worked backwards) and every Ceramics - Wholesale row. Active items only.
# Params: skip (offset into Sage's item feed), pages (pages of 100 per call). Disable when done.
if not frappe.db.exists("Has Role", {"parent": frappe.session.user, "parenttype": "User", "role": "System Manager"}):
    frappe.throw("Not permitted")

VAT = 1.15
LIST = "Ceramics - Wholesale"
TIME_LIMIT = 75


def sage_number(val):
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


started = frappe.utils.now_datetime()
skip = int(frappe.form_dict.get("skip") or 0)
pages = int(frappe.form_dict.get("pages") or 15)

ceramics = {}
for r in frappe.get_all("Item", filters={"custom_category": "Ceramics"}, fields=["name", "custom_wholesale_price_incl_vat"], limit_page_length=200000):
    ceramics[r.name] = float(r.custom_wholesale_price_incl_vat or 0)

sage = frappe.get_doc("Company Sage Integration", "Ceramics")
apikey = sage.get_password("api_key")
creds = {"loginName": sage.username, "loginPwd": sage.get_password("password"), "useOAuth": False, "sessionToken": None, "provider": None}

seen = 0
items_set = 0
rows_set = 0
rows_added = 0
inactive = 0
not_ceramics = 0
no_price = 0
done = False
stopped = ""
pages_read = 0

while pages_read < pages:
    if frappe.utils.time_diff_in_seconds(frappe.utils.now_datetime(), started) > TIME_LIMIT:
        stopped = "time limit"
        break
    try:
        r = frappe.make_post_request("https://pharoh.co.za/api/InventorySync/get-inventory-for-erpnext?apikey=" + apikey + "&lastDate=1970-01-01&InclZeroOnHand=true&skipQty=" + str(skip), json=creds) or {}
    except Exception as e:
        stopped = ("fetch failed at " + str(skip) + ": " + str(e)[:200]).replace(apikey, "***")
        break
    pages_read = pages_read + 1
    items = r.get("items") or []
    if not items:
        done = True
        break
    for d in items:
        seen = seen + 1
        code = str(d.get("item_code") or "").strip()
        if code not in ceramics:
            not_ceramics = not_ceramics + 1
            continue
        if d.get("disabled", 0):
            inactive = inactive + 1
            continue
        incl = sage_number(d.get("standard_rate_incl"))
        if incl <= 0:
            no_price = no_price + 1
            continue
        if ceramics[code] != incl:
            frappe.db.set_value("Item", code, {"custom_wholesale_price_incl_vat": incl, "custom_wholesesale_price_ex_vat": round(incl / VAT, 2)}, update_modified=False)
            items_set = items_set + 1
        w_rows = frappe.get_all("Item Price", filters={"item_code": code, "price_list": LIST, "selling": 1}, fields=["name", "price_list_rate"])
        if w_rows:
            for wr in w_rows:
                if float(wr.price_list_rate or 0) != incl:
                    frappe.db.set_value("Item Price", wr.name, "price_list_rate", incl)
                    rows_set = rows_set + 1
        else:
            wp = frappe.new_doc("Item Price")
            wp.item_code = code
            wp.price_list = LIST
            wp.price_list_rate = incl
            wp.selling = 1
            wp.currency = "ZAR"
            wp.insert(ignore_permissions=True)
            rows_added = rows_added + 1
    frappe.db.commit()
    skip = skip + len(items)

frappe.response["message"] = {"next_skip": skip, "done": done, "stopped": stopped, "pages_read": pages_read, "seen": seen,
    "items_set": items_set, "rows_set": rows_set, "rows_added": rows_added, "inactive": inactive,
    "not_ceramics": not_ceramics, "no_price": no_price}
