# TEMPORARY (Russell, 10 Nov 2026): revalue the stock of the items on KSI-00018 at their Item Cost. Friday's stock
# sync loaded them at Sage's average cost (the selling price), before the sheet's cost reached the items.
# Same quantity, new rate, one Stock Reconciliation. Modes: preview, apply. Disable when done.
if not frappe.db.exists("Has Role", {"parent": frappe.session.user, "parenttype": "User", "role": "System Manager"}):
    frappe.throw("Not permitted")

SHEET = "KSI-00018"
COMPANY = "Ardmore"
mode = frappe.form_dict.get("mode") or "preview"

codes = []
for row in json.loads(frappe.db.get_value("Kiln Sheet Importer", SHEET, "sheet_data") or "[]")[2:]:
    code = str(row[0] if len(row) > 0 and row[0] is not None else "").strip()
    if len(code) >= 2 and code not in codes:
        codes.append(code)

cost_of = {}
for r in frappe.get_all("Item", filters={"name": ["in", codes]}, fields=["name", "custom_item_cost"], limit_page_length=1000):
    cost_of[r.name] = float(r.custom_item_cost or 0)

lines = []
change = 0.0
right = 0
no_cost = []
for b in frappe.get_all("Bin", filters={"item_code": ["in", codes], "actual_qty": [">", 0]}, fields=["item_code", "warehouse", "actual_qty", "valuation_rate"], limit_page_length=1000):
    cost = cost_of.get(b.item_code, 0)
    if cost <= 0:
        no_cost.append(b.item_code)
        continue
    if frappe.db.get_value("Warehouse", b.warehouse, "company") != COMPANY:
        continue
    if abs(float(b.valuation_rate or 0) - cost) < 0.01:
        right = right + 1
        continue
    lines.append({"item_code": b.item_code, "warehouse": b.warehouse, "qty": float(b.actual_qty), "valuation_rate": round(cost, 2), "old_rate": float(b.valuation_rate or 0)})
    change = change + (cost - float(b.valuation_rate or 0)) * float(b.actual_qty)

result = {"mode": mode, "to_revalue": len(lines), "already_right": right, "no_cost": no_cost, "value_change": round(change, 2), "lines": lines}

if mode == "apply" and lines:
    sr = frappe.new_doc("Stock Reconciliation")
    sr.company = COMPANY
    sr.purpose = "Stock Reconciliation"
    for ln in lines:
        sr.append("items", {"item_code": ln["item_code"], "warehouse": ln["warehouse"], "qty": ln["qty"], "valuation_rate": ln["valuation_rate"]})
    sr.insert(ignore_permissions=True)
    sr.submit()
    result["stock_reconciliation"] = sr.name
    result["lines"] = len(lines)

frappe.response["message"] = result
