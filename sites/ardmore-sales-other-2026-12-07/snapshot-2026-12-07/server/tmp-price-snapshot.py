# TEMPORARY (Russell, 10 Nov 2026): snapshot every price the price-list fix will touch, saved as a private file.
# Read only apart from the snapshot file itself. Disable after use.
if not frappe.db.exists("Has Role", {"parent": frappe.session.user, "parenttype": "User", "role": "System Manager"}):
    frappe.throw("Not permitted")

lists = frappe.get_all("Price List", filters={"custom_sage_company": ["in", ["Home", "Ceramics", "Fashion"]]}, pluck="name")
lists = lists + ["Ardmore - Retail", "Ardmore - Wholesale"]
prices = frappe.get_all("Item Price", filters={"price_list": ["in", lists]}, fields=["name", "item_code", "price_list", "price_list_rate", "custom_from_sheet", "modified"], limit_page_length=200000)
items = frappe.get_all("Item", filters={"custom_category": "Ceramics"}, fields=["name", "custom_retail_price_incl_vat", "custom_retail_price_excl_vat", "custom_wholesale_price_incl_vat", "custom_wholesesale_price_ex_vat", "modified"], limit_page_length=200000)

f = frappe.new_doc("File")
f.file_name = "price-snapshot-before-fix-2026-11-10.json"
f.is_private = 1
f.content = json.dumps({"taken": str(frappe.utils.now_datetime()), "lists": lists, "item_prices": prices, "ceramics_items": items}, default=str)
f.insert(ignore_permissions=True)

frappe.response["message"] = {"file": f.file_url, "item_prices": len(prices), "ceramics_items": len(items), "lists": lists}
