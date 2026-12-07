# SALES OTHER (Russell, 7 Dec 2026): the item SALES-OTHER is for quotes and store stock requests only. On a
# sale, Sales Other is the till's own no-item line (the Sales Other button, or "Invoice this quote", which
# converts it), and that line posts to the company's Sales - NOTE account in Sage. The code itself has no Sage
# item, so a sale carrying it could never post: refuse it here, whatever the screen did.
for row in doc.items:
    if row.item_code == "SALES-OTHER":
        frappe.throw("Sales Other can't be sold as an item. On the till use the Sales Other button, or open the quote under Recent Orders, Quotes and tap Invoice this quote.", title="Sales Other")
