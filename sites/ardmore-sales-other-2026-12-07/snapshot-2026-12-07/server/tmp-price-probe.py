# TEMPORARY (Russell, 10 Nov 2026): read-only look at Pharoh's additional-price feed for one Sage price list.
# Params: company, list_id, skips (comma list of offsets), targets (comma list of Sage item ids). Disable after use.
if not frappe.db.exists("Has Role", {"parent": frappe.session.user, "parenttype": "User", "role": "System Manager"}):
    frappe.throw("Not permitted")

company = frappe.form_dict.get("company") or "Ceramics"
list_id = str(frappe.form_dict.get("list_id") or "").strip()
skips = [int(x) for x in str(frappe.form_dict.get("skips") or "0").split(",") if x.strip()]
targets = ["ITEM-" + x.strip() for x in str(frappe.form_dict.get("targets") or "").split(",") if x.strip()]
if not list_id:
    frappe.throw("list_id is required")

sage = frappe.get_doc("Company Sage Integration", company)
apikey = sage.get_password("api_key")
creds = {"loginName": sage.username, "loginPwd": sage.get_password("password"), "useOAuth": False, "sessionToken": None, "provider": None}

pages = []
hits = []
for skip in skips:
    r = frappe.make_post_request("https://pharoh.co.za/api/AdditionalItemPricesSync/get-additional-prices-for-erpnext?apikey=" + apikey + "&pricelistID=" + list_id + "&skipQty=" + str(skip), json=creds) or {}
    items = r.get("items") or []
    page = {"skip": skip, "total": r.get("totalResults"), "returned": r.get("returnedResults"), "first": None, "last": None}
    if items:
        page["first"] = items[0]
        page["last"] = items[len(items) - 1]
    pages.append(page)
    for it in items:
        if str(it.get("itemCode") or "") in targets:
            hits.append({"skip": skip, "row": it})

frappe.response["message"] = {"company": company, "list_id": list_id, "pages": pages, "hits": hits}
