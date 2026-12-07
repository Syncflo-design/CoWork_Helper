# Nightly self-refreshing item-price sync. Per-page commit, resumable within the night,
# and re-pulls fresh once per day (custom_sage_sync_date). Idles once done for the day.
# 10 Nov 2026 (Russell):
#   1. Pharoh sends Sage's VAT-INCLUSIVE price. The incl price is the price, so it is stored as it comes and ex VAT
#      is worked backwards from it. (It used to be grossed up by 1.15 here, which added VAT twice.)
#   2. Pharoh's totalResults shrinks as skipQty grows (it reports what is LEFT), so it cannot mark the end of a list:
#      the old "skip >= total" test stopped every list half way. A list now ends at an empty page.
#   3. PRICES BY LIST NAME. Each company's retail and wholesale lists by name - the same lists the kiln sheet's prices
#      are sent to. When this sync writes one of them for an item that company owns, the item's retail or wholesale
#      follows (and the Ardmore - Retail list for retail). Which list Sage keeps on the item itself (its default) does
#      not matter here: Sage does not send the default list as an additional price, and the item sync handles it.
test_companies = []        # [] = all companies
max_pages = 500            # pages per run (100 rows each)
VAT = 1.15
RETAIL_LIST = {"Home": "Home - Retail Price", "Fashion": "Fashion - Retail - Local", "Ceramics": "Ceramics - Retail"}
WHOLESALE_LIST = {"Home": "Home - Wholesale Price", "Fashion": "Fashion - Wholesale - Local", "Ceramics": "Ceramics - Wholesale"}
TILL_PRICE_LIST = "Ardmore - Retail"

base_url = "https://pharoh.co.za/api/AdditionalItemPricesSync/get-additional-prices-for-erpnext"
today = frappe.utils.nowdate()

created = 0
updated = 0
unchanged = 0
skipped_items = 0
items_retail = 0
items_wholesale = 0
errors = []
pages_done = 0
stop = False

company_rows = frappe.get_all("Company Sage Integration", fields=["name"])

for ci in range(len(company_rows)):
    if stop:
        break
    integ_name = company_rows[ci]["name"]
    try:
        sage = frappe.get_doc("Company Sage Integration", integ_name)
    except Exception as e:
        errors.append("Load " + str(integ_name) + ": " + str(e))
        continue

    company = sage.company
    if test_companies and (company not in test_companies):
        continue

    apikey = sage.get_password("api_key")
    login_name = sage.username
    login_pwd = sage.get_password("password")
    payload = {"loginName": login_name, "loginPwd": login_pwd,
               "useOAuth": False, "sessionToken": None, "provider": None}

    lists = frappe.get_all("Price List",
        filters={"custom_sage_company": company,
                 "custom_sage_pricelist_id": ["is", "set"]},
        fields=["name", "custom_sage_pricelist_id", "custom_sage_sync_done",
                "custom_sage_sync_date", "custom_sage_sync_offset"])

    for li in range(len(lists)):
        if stop:
            break
        pl_name = lists[li]["name"]
        sage_pl_id = str(lists[li]["custom_sage_pricelist_id"] or "").strip()
        if not sage_pl_id:
            continue

        sync_date = str(lists[li].get("custom_sage_sync_date") or "")
        done = lists[li].get("custom_sage_sync_done")

        # already fully refreshed today -> skip
        if sync_date == str(today) and done:
            continue

        # new day -> restart this list from the top
        if sync_date != str(today):
            skip = 0
            frappe.db.set_value("Price List", pl_name, "custom_sage_sync_offset", 0)
            frappe.db.set_value("Price List", pl_name, "custom_sage_sync_done", 0)
            frappe.db.set_value("Price List", pl_name, "custom_sage_sync_date", today)
            frappe.db.commit()
        else:
            skip = int(lists[li].get("custom_sage_sync_offset") or 0)

        kind = None
        if RETAIL_LIST.get(company) == pl_name:
            kind = "retail"
        elif WHOLESALE_LIST.get(company) == pl_name:
            kind = "wholesale"

        while True:
            if pages_done >= max_pages:
                stop = True
                break

            url = (base_url + "?apikey=" + str(apikey) +
                   "&pricelistID=" + sage_pl_id + "&skipQty=" + str(skip))
            try:
                resp = frappe.make_post_request(url, json=payload)
            except Exception as e:
                errors.append("Fetch " + pl_name + " @" + str(skip) + ": " + str(e))
                break

            pages_done = pages_done + 1
            if not resp:
                break
            items = resp.get("items") or []
            returned = resp.get("returnedResults") or len(items)

            for ii in range(len(items)):
                row = items[ii]
                raw = str(row.get("itemCode") or "")
                rate = row.get("priceListRate")
                if rate is None:
                    rate = 0
                # VAT-inclusive, as Sage holds it and as the till rings it.
                rate = round(float(rate), 2)
                sel_id = raw
                if sel_id[:5] == "ITEM-":
                    sel_id = sel_id[5:]
                sel_id = sel_id.strip()
                if not sel_id:
                    skipped_items = skipped_items + 1
                    continue
                # Per-company lookup (2026-10-16): the item-level selection id belongs to the
                # item's own company only; every company's id lives in Sage Item Selection.
                erp_item = frappe.db.get_value("Sage Item Selection",
                    {"selection_id": sel_id, "company": company}, "item_code")
                if not erp_item:
                    skipped_items = skipped_items + 1
                    continue
                existing_ip = frappe.db.get_value("Item Price",
                    {"item_code": erp_item, "price_list": pl_name, "selling": 1}, "name")
                try:
                    if existing_ip and frappe.db.get_value("Item Price", existing_ip, "custom_from_sheet"):
                        # The import sheet owns this price - leave it alone.
                        continue
                    if existing_ip:
                        cur = frappe.db.get_value("Item Price", existing_ip, "price_list_rate")
                        if float(cur or 0) != float(rate):
                            frappe.db.set_value("Item Price", existing_ip, "price_list_rate", rate)
                            updated = updated + 1
                        else:
                            unchanged = unchanged + 1
                    else:
                        ip = frappe.new_doc("Item Price")
                        ip.item_code = erp_item
                        ip.price_list = pl_name
                        ip.price_list_rate = rate
                        ip.selling = 1
                        ip.currency = "ZAR"
                        ip.insert(ignore_permissions=True)
                        created = created + 1

                    # The owner's retail / wholesale list -> the item's own figures (point 3 above).
                    it = None
                    if kind and rate > 0:
                        it = frappe.db.get_value("Item", erp_item, ["custom_category", "disabled", "custom_retail_price_incl_vat", "custom_wholesale_price_incl_vat"], as_dict=True)
                    if it and it.custom_category == company and not it.disabled and kind == "wholesale":
                        if float(it.custom_wholesale_price_incl_vat or 0) != rate:
                            frappe.db.set_value("Item", erp_item, {"custom_wholesale_price_incl_vat": rate, "custom_wholesesale_price_ex_vat": round(rate / VAT, 2)}, update_modified=False)
                            items_wholesale = items_wholesale + 1
                    if it and it.custom_category == company and not it.disabled and kind == "retail":
                        if float(it.custom_retail_price_incl_vat or 0) != rate:
                            frappe.db.set_value("Item", erp_item, {"custom_retail_price_incl_vat": rate, "custom_retail_price_excl_vat": round(rate / VAT, 2)}, update_modified=False)
                            items_retail = items_retail + 1
                        till_rows = frappe.get_all("Item Price", filters={"item_code": erp_item, "price_list": TILL_PRICE_LIST, "selling": 1}, fields=["name", "price_list_rate"])
                        if till_rows:
                            for tr in till_rows:
                                if float(tr.price_list_rate or 0) != rate:
                                    frappe.db.set_value("Item Price", tr.name, "price_list_rate", rate)
                        else:
                            tp = frappe.new_doc("Item Price")
                            tp.item_code = erp_item
                            tp.price_list = TILL_PRICE_LIST
                            tp.price_list_rate = rate
                            tp.selling = 1
                            tp.currency = "ZAR"
                            tp.insert(ignore_permissions=True)
                except Exception as e:
                    errors.append(str(erp_item) + " @ " + pl_name + ": " + str(e))

            skip = skip + returned
            frappe.db.set_value("Price List", pl_name, "custom_sage_sync_offset", skip)
            frappe.db.commit()

            # The end of a list is an empty page (point 2 above).
            if returned == 0:
                frappe.db.set_value("Price List", pl_name, "custom_sage_sync_done", 1)
                frappe.db.commit()
                break

if errors:
    frappe.log_error(message="\n".join(errors[0:50]), title="Sage price sync errors")

frappe.response["message"] = {"created": created, "updated": updated,
    "unchanged": unchanged, "skipped_items": skipped_items, "items_retail": items_retail, "items_wholesale": items_wholesale,
    "pages": pages_done, "errors": errors[0:20]}
