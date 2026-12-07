# TEMPORARY (Russell, 10 Nov 2026): refill the Ceramics - Retail list BACKWARDS from the newest Sage rows, while the
# scheduled price sync works forwards. Same row rules as get-additional-prices-for-erpnext: the incl price as Sage
# holds it, sheet-stamped rows left alone, and a Ceramics item's retail fields and Ardmore - Retail follow.
# Params: start (offset of the first page to read), pages (pages of 100, read backwards). Disable when done.
if not frappe.db.exists("Has Role", {"parent": frappe.session.user, "parenttype": "User", "role": "System Manager"}):
    frappe.throw("Not permitted")

COMPANY = "Ceramics"
PL = "Ceramics - Retail"
TILL = "Ardmore - Retail"
VAT = 1.15
TIME_LIMIT = 50

started = frappe.utils.now_datetime()
start = int(frappe.form_dict.get("start") or 0)
pages = int(frappe.form_dict.get("pages") or 3)
sage_pl_id = str(frappe.db.get_value("Price List", PL, "custom_sage_pricelist_id"))

sage = frappe.get_doc("Company Sage Integration", COMPANY)
apikey = sage.get_password("api_key")
creds = {"loginName": sage.username, "loginPwd": sage.get_password("password"), "useOAuth": False, "sessionToken": None, "provider": None}

skip = start
pages_read = 0
created = 0
updated = 0
unchanged = 0
not_in_erp = 0
sheet_owned = 0
items_retail = 0
stopped = ""

while pages_read < pages and skip >= 0:
    if frappe.utils.time_diff_in_seconds(frappe.utils.now_datetime(), started) > TIME_LIMIT:
        stopped = "time limit"
        break
    try:
        resp = frappe.make_post_request("https://pharoh.co.za/api/AdditionalItemPricesSync/get-additional-prices-for-erpnext?apikey=" + apikey + "&pricelistID=" + sage_pl_id + "&skipQty=" + str(skip), json=creds) or {}
    except Exception as e:
        stopped = ("fetch failed at " + str(skip) + ": " + str(e)[:200]).replace(apikey, "***")
        break
    rows = resp.get("items") or []
    for row in rows:
        rate = round(float(row.get("priceListRate") or 0), 2)
        sel_id = str(row.get("itemCode") or "")
        if sel_id[:5] == "ITEM-":
            sel_id = sel_id[5:]
        sel_id = sel_id.strip()
        erp_item = frappe.db.get_value("Sage Item Selection", {"selection_id": sel_id, "company": COMPANY}, "item_code") if sel_id else None
        if not erp_item:
            not_in_erp = not_in_erp + 1
            continue
        existing = frappe.db.get_value("Item Price", {"item_code": erp_item, "price_list": PL, "selling": 1}, ["name", "price_list_rate", "custom_from_sheet"], as_dict=True)
        if existing and existing.custom_from_sheet:
            sheet_owned = sheet_owned + 1
            continue
        if existing:
            if float(existing.price_list_rate or 0) != rate:
                frappe.db.set_value("Item Price", existing.name, "price_list_rate", rate)
                updated = updated + 1
            else:
                unchanged = unchanged + 1
        else:
            ip = frappe.new_doc("Item Price")
            ip.item_code = erp_item
            ip.price_list = PL
            ip.price_list_rate = rate
            ip.selling = 1
            ip.currency = "ZAR"
            ip.insert(ignore_permissions=True)
            created = created + 1
        if rate > 0:
            it = frappe.db.get_value("Item", erp_item, ["custom_category", "disabled", "custom_retail_price_incl_vat"], as_dict=True)
            if it and it.custom_category == COMPANY and not it.disabled:
                if float(it.custom_retail_price_incl_vat or 0) != rate:
                    frappe.db.set_value("Item", erp_item, {"custom_retail_price_incl_vat": rate, "custom_retail_price_excl_vat": round(rate / VAT, 2)}, update_modified=False)
                    items_retail = items_retail + 1
                till_rows = frappe.get_all("Item Price", filters={"item_code": erp_item, "price_list": TILL, "selling": 1}, fields=["name", "price_list_rate"])
                if till_rows:
                    for tr in till_rows:
                        if float(tr.price_list_rate or 0) != rate:
                            frappe.db.set_value("Item Price", tr.name, "price_list_rate", rate)
                else:
                    tp = frappe.new_doc("Item Price")
                    tp.item_code = erp_item
                    tp.price_list = TILL
                    tp.price_list_rate = rate
                    tp.selling = 1
                    tp.currency = "ZAR"
                    tp.insert(ignore_permissions=True)
    frappe.db.commit()
    pages_read = pages_read + 1
    skip = skip - 100

frappe.response["message"] = {"next_start": skip, "pages_read": pages_read, "stopped": stopped, "created": created,
    "updated": updated, "unchanged": unchanged, "not_in_erpnext": not_in_erp, "sheet_owned": sheet_owned,
    "items_retail": items_retail, "forward_sync_offset": frappe.db.get_value("Price List", PL, "custom_sage_sync_offset")}
