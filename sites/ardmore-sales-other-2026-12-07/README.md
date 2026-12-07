# Ardmore: Sales Other on quote, stock request and till sale (7 Dec 2026)

Plan approved by Russell on 7 Dec 2026: `C:\Users\User\.claude\plans\prancy-foraging-oasis-of-d6dd49bc-f9bc-44fd-871e-c5d5d82b0ae9.md`.
Nothing here is on Live yet. Each Live step happens only on Russell's word and never during trading hours.

## Design
- There is one ERPNext-only item, **SALES-OTHER** ("Sales Other"): not stock, a sales item, stock UOM `each`.
  - It is never sent to Sage. `post_new_item_to_sage` only queues items with `custom_from_import`.
  - Shopify `upload_erpnext_items` is 0.
  - The Sage item sync only touches item codes that exist in Sage.
- **Quote** (till Quote button): the line carries item SALES-OTHER, quantity 1, the cashier's words in item_name and description, and the price incl. VAT. On the printed quote the item code is hidden for this line.
- **Invoice this quote:** turns a SALES-OTHER line back into the till's existing no-item Sales Other line. That line is unchanged since 8 Nov and proven in Sage. The `Sales Invoice - Sales Other` rules, posting, credit notes, End of Day and Sales History are all untouched.
- **Stock request** (nest_stock_request, still to build): the store can add SALES-OTHER with its words. Head office marks it sent and the store marks it received. No Stock Entry line, no stock and no Sage.
- **Sage account:** Company Sage Integration `custom_sage_sales_other_account_id` = "Sales - NOTE":
  - Home 55363938 (was 2468754 "Sales - Other")
  - Ceramics 55363982 (was 0)
  - Fashion 55363934 (was 0)

  These IDs were read from Sage through `sage_accounts_for_company` on 7 Dec.

## Files
- `snapshot-2026-12-07/`: every Live Server Script and Client Script as of 7 Dec (the rollback).
- `base/`: Live copies of the files changed here. `new/`: the changed versions.
  - Client Script `POS Quote`: "Add Sales Other" button, a "Sales Other words" column, and cart Sales Other lines carried onto the quote.
  - API Server Script `pos-quote`: the save and invoice changes above.
  - Print Format `Ardmore Quote`: hides the item code on a SALES-OTHER line.
  - Server Script `Sales Invoice - Block Sales Other Code` (new, Sales Invoice, Before Validate): refuses
    any sale carrying the SALES-OTHER code. The till lists every non-stock sales item, and the code has no
    Sage item, so it must never be sold. `POS Quote` also hides its tile on the till.

## Apply order (on Russell's word, outside trading hours)
1. Create Item SALES-OTHER.
2. Set the three account IDs.
3. Replace `pos-quote`, `POS Quote` and the `Ardmore Quote` html from `new/`.
4. Deploy the nest_stock_request change.

Rollback: restore from `base/` and `snapshot-2026-12-07/`, delete the block script, and put Home back
to 2468754 ("Sales - Other").

## Applied 7 Dec 2026, 17:45-18:06 (after hours)
- nest_stock_request 0.8.0 deployed by Russell; custom field `custom_sent_by_hand` present.
- Item SALES-OTHER created (category Home, group All Item Groups; Selects took their first options).
- Company Sage Integration Sales Other account: Home 55363938, Ceramics 55363982, Fashion 55363934, all
  "Sales - NOTE", re-read from live Sage. Stock Request Settings `sales_other_item` = SALES-OTHER.
- Scripts replaced only after checking Live still matched `base/`; block script created.
- Clicked through as hdsqpos (Dell Chrome): tile hidden, quote SAL-QTN-2026-00017 (two Sales Other
  lines, printed), request MAT-MR-2026-00027, Invoice this quote -> draft JSSA-00397 with no-item lines on
  Sales - Other - A. Not posted to Sage (Russell: Ardmore test it themselves); draft deleted, test till
  opening POS-OPE-2026-00155 cancelled. Issue and receive were not clicked through.
- The till creates R0.01 Item Prices for items it lists without one (it has since Nov); SALES-OTHER got one.
- 19:27: test quote SAL-QTN-2026-00017 and request MAT-MR-2026-00027 cancelled and deleted (Russell).

## Not in scope (Russell)
Account Sale screen, sales between companies, cost of sales.
