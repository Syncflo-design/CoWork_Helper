# EDIT CUSTOMER ON THE TILL (tickets 0157, 0158, 0159 - Brittany, 13 Nov 2026).
# Called by the till script "POS Customer Edit". action=get returns everything held on the
# customer (name, type, VAT number, mobile, email, mailing list, address); action=save writes it
# back: the Customer, its primary Contact (mobile / email) and its Address. The till logins may
# not write Contacts or Addresses they do not own, so those two are saved here on their behalf -
# only after the user is shown to have write permission on the Customer itself.
# Never changed here: a till's own walk-in customer, and a customer that holds a Sage account
# (that one is changed in Sage; the hourly customer sync brings it across).
fd = frappe.form_dict
action = str(fd.get("action") or "get")
name = str(fd.get("customer") or "")
if not name or not frappe.db.exists("Customer", name):
    frappe.throw("Customer not found.")
cust = frappe.get_doc("Customer", name)
if not cust.has_permission("read"):
    frappe.throw("You do not have permission to see this customer.")

locked = ""
if frappe.db.exists("POS Profile", {"customer": name}):
    locked = "This is the till's walk-in customer and cannot be changed."
elif frappe.db.exists("Sage Customer Selection", {"customer": name}):
    locked = "This customer holds a Sage account. Change the details in Sage."

ADDRESS_FIELDS = ["address_line1", "address_line2", "city", "state", "pincode", "country"]
ADDRESS_FILTERS = [["Dynamic Link", "link_doctype", "=", "Customer"], ["Dynamic Link", "link_name", "=", name]]
# the same address the receipt prints: the customer's primary address, else any linked to it
found = frappe.get_all("Address", filters=ADDRESS_FILTERS, fields=["name"], order_by="is_primary_address desc, modified desc", limit_page_length=1)
addr_name = found[0].name if found else None

if action == "save":
    if locked:
        frappe.throw(locked)
    if not cust.has_permission("write"):
        frappe.throw("You do not have permission to change customers.")
    data = json.loads(fd.get("data") or "{}")
    new_name = str(data.get("customer_name") or "").strip()
    if not new_name:
        frappe.throw("Customer Name is needed.")
    ctype = "Company" if str(data.get("customer_type") or "") == "Company" else "Individual"
    vat = str(data.get("tax_id") or "").strip() if ctype == "Company" else ""
    mobile = str(data.get("mobile_no") or "").strip()
    email = str(data.get("email_id") or "").strip()
    mailing = 1 if int(data.get("add_to_mailing_list") or 0) else 0
    if mailing and not email:
        frappe.throw("Enter an email address before adding this customer to the mailing list.")

    # mobile and email live on the customer's primary Contact; the Customer shows them from there
    old_mobile = str(cust.mobile_no or "")
    old_email = str(cust.email_id or "")
    if mobile != old_mobile or email != old_email:
        contact = cust.customer_primary_contact
        if not contact:
            linked = frappe.get_all("Dynamic Link", filters={"link_doctype": "Customer", "link_name": name, "parenttype": "Contact"}, pluck="parent")
            contact = linked[0] if linked else None
        if contact:
            c = frappe.get_doc("Contact", contact)
        else:
            c = frappe.new_doc("Contact")
            c.first_name = new_name
            c.is_primary_contact = 1
            c.append("links", {"link_doctype": "Customer", "link_name": name})
        if email != old_email:
            keep = []
            for row in c.email_ids:
                if not row.is_primary and row.email_id != email:
                    keep.append(row.email_id)
            c.set("email_ids", [])
            if email:
                c.append("email_ids", {"email_id": email, "is_primary": 1})
            for e in keep:
                c.append("email_ids", {"email_id": e, "is_primary": 0})
        if mobile != old_mobile:
            keep = []
            for row in c.phone_nos:
                if not row.is_primary_mobile_no and row.phone != mobile:
                    keep.append({"phone": row.phone, "is_primary_phone": row.is_primary_phone, "is_primary_mobile_no": 0})
            c.set("phone_nos", [])
            if mobile:
                c.append("phone_nos", {"phone": mobile, "is_primary_mobile_no": 1})
            for p in keep:
                c.append("phone_nos", p)
        c.save(ignore_permissions=True)
        cust.customer_primary_contact = c.name

    cust.customer_name = new_name
    cust.customer_type = ctype
    cust.tax_id = vat
    cust.mobile_no = mobile
    cust.email_id = email
    cust.custom_email_address = email
    cust.add_to_mailing_list = mailing
    cust.save()

    # the address: changed in place when there is one, created when there is none. Clearing every
    # box leaves the saved address as it is - an address is never deleted from the till.
    a = data.get("address") or {}
    vals = {}
    for f in ADDRESS_FIELDS:
        vals[f] = str(a.get(f) or "").strip()
    if vals["address_line1"] or vals["address_line2"] or vals["city"] or vals["state"] or vals["pincode"]:
        if not vals["address_line1"] or not vals["city"]:
            frappe.throw("To save an address, fill in at least Address Line 1 and Suburb / Town.")
        if addr_name:
            ad = frappe.get_doc("Address", addr_name)
        else:
            ad = frappe.new_doc("Address")
            ad.address_title = new_name
            ad.address_type = "Shipping"
            ad.is_primary_address = 1
            ad.is_shipping_address = 1
            ad.append("links", {"link_doctype": "Customer", "link_name": name})
        for f in ADDRESS_FIELDS:
            ad.set(f, vals[f])
        if not ad.country:
            ad.country = "South Africa"
        ad.save(ignore_permissions=True)
        addr_name = ad.name

cur = frappe.db.get_value("Customer", name, ["customer_name", "customer_type", "tax_id", "mobile_no", "email_id", "custom_email_address", "add_to_mailing_list"], as_dict=True)
address = {}
if addr_name:
    address = frappe.db.get_value("Address", addr_name, ADDRESS_FIELDS, as_dict=True) or {}
frappe.response["message"] = {
    "customer": name,
    "customer_name": cur.customer_name or name,
    "customer_type": cur.customer_type or "Individual",
    "tax_id": cur.tax_id or "",
    "mobile_no": cur.mobile_no or "",
    "email_id": cur.email_id or cur.custom_email_address or "",
    "add_to_mailing_list": 1 if cur.add_to_mailing_list else 0,
    "address": address,
    "locked": locked,
}
