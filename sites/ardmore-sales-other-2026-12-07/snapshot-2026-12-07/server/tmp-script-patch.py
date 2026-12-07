# TEMPORARY (Russell, 10 Nov 2026): replace exactly one passage in a Server Script, leaving the rest untouched.
# Params: name, old, new. Refuses unless "old" occurs exactly once. Disable after use.
if not frappe.db.exists("Has Role", {"parent": frappe.session.user, "parenttype": "User", "role": "System Manager"}):
    frappe.throw("Not permitted")

name = frappe.form_dict.get("name")
old = frappe.form_dict.get("old") or ""
new = frappe.form_dict.get("new") or ""
if not name or not old:
    frappe.throw("name and old are required")

s = frappe.get_doc("Server Script", name)
found = s.script.count(old)
if found != 1:
    frappe.throw("Expected the passage exactly once in " + name + ", found " + str(found))
s.script = s.script.replace(old, new)
s.save(ignore_permissions=True)
frappe.response["message"] = {"patched": name, "modified": str(s.modified)}
