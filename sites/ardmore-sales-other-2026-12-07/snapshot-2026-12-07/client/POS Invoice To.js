// =============================================================
// Ardmore POS - Invoice To (2026-11-16)
// Client Script on POS Invoice (Form) - run inside the till by POS Till Scripts Loader.
// -------------------------------------------------------------
// Russell, 16 Nov 2026: a customer buys on her own details and comes back wanting the invoice
// made out to her company. That must be done on the till, not in Sales Invoices.
// * Recent Orders: a submitted sale (or return) gets an "Invoice To" button next to
//   Print Receipt.
// * It opens the three Invoice To boxes of that invoice - name, VAT number and ONE address box
//   that can be pasted into - filled with what the invoice says now.
// * Save writes them to the invoice (the three fields are editable after submit). Print Receipt
//   then prints the new details. The customer record is not changed, and nothing else on the
//   invoice is touched.
// The whole script is wrapped: all till scripts run as one block, so an error here must not
// stop the others.
// =============================================================
;(function () {
	'use strict';
	if (window.__ardmore_invoice_to) return;
	window.__ardmore_invoice_to = true;

	try {
		const BTN = 'ard-invoice-to-btn';
		const NAME = 'custom_invoice_to_name';
		const VAT = 'custom_invoice_to_vat';
		const ADDRESS = 'custom_invoice_to_address';

		const clean = (v) => (v === null || v === undefined ? '' : String(v)).trim();
		// keep the lines of a pasted address, drop stray spaces and empty lines
		const clean_address = (v) => clean(v).split(/\r?\n/).map((s) => s.trim()).filter(Boolean).join('\n');

		function open_dialog(summary, name, current) {
			if (window.__ardmore_invoice_to_dialog) return;
			const dlg = new frappe.ui.Dialog({
				title: __('Invoice To - {0}', [name]),
				fields: [
					{ fieldname: 'to_name', label: __('Name'), fieldtype: 'Data', default: clean(current[NAME]),
						description: __('The person or company the invoice is made out to.') },
					{ fieldname: 'to_vat', label: __('VAT Number'), fieldtype: 'Data', default: clean(current[VAT]) },
					{ fieldname: 'to_address', label: __('Address'), fieldtype: 'Small Text', default: clean(current[ADDRESS]),
						description: __('Type or paste the full address. It prints as it is entered here.') }
				],
				primary_action_label: __('Save'),
				primary_action(v) {
					const values = {};
					values[NAME] = clean(v.to_name);
					values[VAT] = clean(v.to_vat);
					values[ADDRESS] = clean_address(v.to_address);
					if (!values[NAME] && (values[VAT] || values[ADDRESS])) {
						frappe.msgprint({ title: __('Name needed'), indicator: 'red',
							message: __('Enter the name the invoice is made out to.') });
						return;
					}
					dlg.get_primary_btn().prop('disabled', true);
					frappe.call({
						method: 'frappe.client.set_value',
						args: { doctype: 'Sales Invoice', name: name, fieldname: values },
						callback(r) {
							if (!r || !r.message) return;
							// the sale on screen carries the new details too
							if (summary.doc && summary.doc.name === name) Object.assign(summary.doc, values);
							dlg.hide();
							frappe.show_alert({
								message: __('Invoice To saved. Click Print Receipt to print the invoice again.'),
								indicator: 'green'
							}, 6);
						},
						always() {
							dlg.get_primary_btn().prop('disabled', false);
						}
					});
				}
			});
			// keep typing inside the dialog - never let it reach the till's key and scan handlers
			dlg.$wrapper.on('keydown keypress keyup', (e) => e.stopPropagation());
			dlg.onhide = () => { window.__ardmore_invoice_to_dialog = null; };
			window.__ardmore_invoice_to_dialog = dlg;
			// room for a whole address (the theme fixes the box at 60px, so this must win)
			dlg.fields_dict.to_address.$input.get(0).style.setProperty('height', '120px', 'important');
			dlg.show();
		}

		// Ask the server what the invoice says now - another till may have changed it.
		function start(summary) {
			const doc = summary.doc;
			if (!doc || doc.doctype !== 'Sales Invoice' || doc.docstatus !== 1) return;
			frappe.db.get_value('Sales Invoice', doc.name, [NAME, VAT, ADDRESS]).then((r) => {
				if (r && r.message) open_dialog(summary, doc.name, r.message);
			});
		}

		// Recent Orders only: the receipt screen straight after a sale (New Order button) is left alone.
		function add_button(summary) {
			const doc = summary.doc;
			const $btns = summary.$summary_btns;
			if (!doc || !$btns || $btns.find('.' + BTN).length) return;
			if (doc.doctype !== 'Sales Invoice' || doc.docstatus !== 1) return;
			const $print = $btns.find('.print-btn');
			if (!$print.length || $btns.find('.new-btn').length) return;
			const $btn = $('<div class="summary-btn btn btn-default ' + BTN + '">' + __('Invoice To') + '</div>');
			$btn.on('click', (e) => {
				e.preventDefault();
				e.stopPropagation();
				start(summary);
			});
			$print.after($btn);
			// four buttons in the row: keep each label on one line
			$btns.children('.summary-btn').css({ 'white-space': 'nowrap', 'padding-left': '6px', 'padding-right': '6px' });
		}

		setInterval(() => {
			// The till rebuilds its components when the cashier comes back to it, so patch each new summary.
			const summary = window.cur_pos && window.cur_pos.order_summary;
			if (!summary || summary.__ard_invoice_to || !summary.add_summary_btns) return;
			summary.__ard_invoice_to = true;
			const add = summary.add_summary_btns;
			summary.add_summary_btns = function () {
				add.apply(this, arguments);
				try { add_button(this); } catch (e) { console.error('Ardmore POS Invoice To button failed', e); }
			};
			try { add_button(summary); } catch (e) { console.error('Ardmore POS Invoice To button failed', e); }
		}, 1000);
	} catch (e) {
		console.error('Ardmore POS Invoice To failed to start', e);
	}
})();
