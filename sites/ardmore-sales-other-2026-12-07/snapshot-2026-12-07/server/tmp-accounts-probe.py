# TEMPORARY (Russell, 10 Nov 2026): read-only list of one Sage company's accounts, to compare with item categories.
# Param: company. Disable after use.
if not frappe.db.exists("Has Role", {"parent": frappe.session.user, "parenttype": "User", "role": "System Manager"}):
    frappe.throw("Not permitted")

company = frappe.form_dict.get("company") or "Ceramics"
sage = frappe.get_doc("Company Sage Integration", company)
apikey = sage.get_password("api_key")
creds = {"loginName": sage.username, "loginPwd": sage.get_password("password"), "useOAuth": False, "sessionToken": None, "provider": None}

accounts = []
sample = None
skip = 0
total = 1
while skip < total:
    r = frappe.make_post_request("https://pharoh.co.za/api/AccountsSync/get-accounts-for-erpnext?apikey=" + apikey + "&lastDate=1970-01-01&skipQty=" + str(skip), json=creds) or {}
    items = r.get("items") or []
    total = int(r.get("totalResults") or 0)
    if not items:
        break
    if sample is None:
        sample = items[0]
    for a in items:
        accounts.append({"id": a.get("sageacct_idx"), "name": a.get("account_name"), "type": a.get("account_type"), "disabled": a.get("disabled")})
    skip = skip + len(items)

types = {}
for a in accounts:
    t = str(a["type"])
    types[t] = types.get(t, 0) + 1

frappe.response["message"] = {"company": company, "count": len(accounts), "types": types, "sample_row_keys": sorted(list((sample or {}).keys())),
    "not_sales": [a for a in accounts if a["type"] not in ["Sales", "Other Income"]]}
