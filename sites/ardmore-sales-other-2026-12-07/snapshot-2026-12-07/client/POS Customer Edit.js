// =============================================================
// Ardmore POS - Edit Customer (2026-11-13)
// Client Script on POS Invoice (Form) - run inside the till by POS Till Scripts Loader.
// -------------------------------------------------------------
// Tickets 0157, 0158, 0159 (Brittany): once a customer was created the till showed only the
// name, email and phone, and nothing could be changed - so addresses were never added and the
// tax invoice printed without one.
// * Click the customer on the cart: under the contact fields the till now lists everything
//   held on the customer (VAT number, mobile, email, address) and an "Edit customer" button.
// * Edit customer opens the same boxes as New Customer, filled in. Save writes the Customer,
//   its contact and its address through the Server Script "ardmore_pos_customer_details"
//   (the till logins may not write contacts / addresses themselves).
// * The walk-in customer of a till and Sage account customers get no button.
// 2026-11-16 (Russell): Edit Customer has the same "Paste full address" box as New Customer;
//   a pasted address replaces the lines below it.
// The whole script is wrapped: all till scripts run as one block, so an error here must not
// stop the others.
// =============================================================
;(function () {
	'use strict';
	if (window.__ardmore_cust_edit) return;
	window.__ardmore_cust_edit = true;

	try {
		const BOX_ID = 'ardmore-cust-details';
		const METHOD = 'ardmore_pos_customer_details';
		const ADDRESS_FIELDS = ['address_line1', 'address_line2', 'city', 'state', 'pincode'];
		const PANEL = '#page-point-of-sale .customer-section .customer-fields-container';
		let loading = false;

		// "Paste full address" (Russell, 16 Nov 2026): every address goes in through one box, as on
		// New Customer. The splitter below is the one in "POS Customer UX v4" - keep the two in step.
		const COUNTRY_ALIASES = {
			'south africa': 'South Africa', 'sa': 'South Africa', 'rsa': 'South Africa', 'za': 'South Africa',
			'united kingdom': 'United Kingdom', 'uk': 'United Kingdom', 'england': 'United Kingdom', 'great britain': 'United Kingdom',
			'united states': 'United States', 'us': 'United States', 'usa': 'United States', 'united states of america': 'United States'
		};
		const PROVINCES = {
			'gauteng': 'Gauteng', 'western cape': 'Western Cape', 'eastern cape': 'Eastern Cape',
			'northern cape': 'Northern Cape', 'kwazulu-natal': 'KwaZulu-Natal', 'kwazulu natal': 'KwaZulu-Natal',
			'kzn': 'KwaZulu-Natal', 'free state': 'Free State', 'limpopo': 'Limpopo',
			'mpumalanga': 'Mpumalanga', 'north west': 'North West'
		};
		let countries = null; // lower-case name -> Country record, loaded once per till session

		const on_pos = () => (frappe.get_route() || [])[0] === 'point-of-sale';
		const clean = (v) => (v === null || v === undefined ? '' : String(v)).trim();
		const esc = (v) => frappe.utils.escape_html(clean(v));
		const cart = () => (window.cur_pos && window.cur_pos.cart) || null;

		function selected_customer() {
			const c = cart();
			return (c && c.customer_info && c.customer_info.customer) || '';
		}

		function address_lines(a) {
			a = a || {};
			const town = [a.city, a.state, a.pincode].map(clean).filter(Boolean).join(' ');
			return [a.address_line1, a.address_line2, town, a.country].map(clean).filter(Boolean);
		}

		function load_countries() {
			if (countries) return;
			countries = {};
			frappe.db.get_list('Country', { fields: ['name'], limit: 500 }).then((rows) => {
				(rows || []).forEach((r) => { countries[r.name.toLowerCase()] = r.name; });
			});
		}

		function country_of(text) {
			const key = clean(text).toLowerCase().replace(/\./g, '');
			return COUNTRY_ALIASES[key] || (countries && countries[key]) || '';
		}

		// 2196, 90210, 10001-1234, SW1A 1AA - a digit, no word of four letters or more
		function is_postcode(text) {
			return /^(?=.*\d)[A-Za-z0-9][A-Za-z0-9 -]{2,9}$/.test(text) && !/[A-Za-z]{4,}/.test(text);
		}

		// One pasted address -> the address fields. Read from the end: country, postal code (its own
		// line, or the end of the town line), province, town; the rest is street and address 2.
		// Lines may also arrive comma-separated on a single line.
		function split_address(text) {
			let parts = clean(text).split(/\r?\n/).map((s) => clean(s).replace(/,+$/, '').trim()).filter(Boolean);
			if (parts.length === 1) parts = parts[0].split(',').map(clean).filter(Boolean);
			const out = { address_line1: '', address_line2: '', city: '', state: '', pincode: '', country: '' };
			const last = () => parts[parts.length - 1];
			if (parts.length > 1 && country_of(last())) out.country = country_of(parts.pop());
			if (parts.length > 1 && is_postcode(last())) {
				out.pincode = parts.pop();
			} else if (parts.length > 1) {
				const m = last().match(/^(.*\D)[\s,]+(\d{4,6}(?:-\d{4})?)$/);
				if (m) {
					parts[parts.length - 1] = clean(m[1]);
					out.pincode = m[2];
				}
			}
			if (parts.length > 1 && PROVINCES[last().toLowerCase()]) out.state = PROVINCES[parts.pop().toLowerCase()];
			if (parts.length > 1) out.city = parts.pop();
			out.address_line1 = parts.shift() || '';
			out.address_line2 = parts.join(', ');
			return out;
		}

		function fill_from_paste(dlg) {
			const text = dlg.get_value('paste_address');
			if (!clean(text)) return;
			const a = split_address(text);
			ADDRESS_FIELDS.forEach((f) => dlg.set_value(f, a[f]));
			if (a.country) dlg.set_value('country', a.country);
		}

		function render(box, d) {
			if (!d || d.locked) {
				box.style.display = 'none'; // stays in the page so it is not asked for again
				return;
			}
			const rows = [];
			if (d.tax_id) rows.push([__('VAT No'), esc(d.tax_id)]);
			rows.push([__('Mobile'), esc(d.mobile_no) || '-']);
			rows.push([__('Email'), esc(d.email_id) || '-']);
			const lines = address_lines(d.address);
			rows.push([__('Address'), lines.length ? lines.map(esc).join('<br>') : __('No address saved')]);
			box.innerHTML =
				'<table style="width:100%;border-collapse:collapse;margin-bottom:8px;">' +
				rows.map((r) =>
					'<tr><td style="vertical-align:top;color:var(--text-muted,#7c7c7c);padding:2px 12px 2px 0;white-space:nowrap;width:1%;">' +
					r[0] + '</td><td style="vertical-align:top;padding:2px 0;">' + r[1] + '</td></tr>').join('') +
				'</table>' +
				'<button type="button" class="btn btn-default btn-sm">' + __('Edit customer') + '</button>';
			box.querySelector('button').addEventListener('click', (e) => {
				e.preventDefault();
				e.stopPropagation();
				open_dialog(d);
			});
		}

		// After a save: the sale in progress carries the new details, and the cart shows them.
		function refresh_till(d) {
			const c = cart();
			if (!c) return;
			const frm = c.events && c.events.get_frm ? c.events.get_frm() : null;
			if (frm && frm.doc && frm.doc.customer === d.customer) {
				frm.doc.customer_name = d.customer_name;
				frm.doc.contact_mobile = d.mobile_no;
				frm.doc.contact_email = d.email_id;
				frm.doc.tax_id = d.tax_id;
			}
			if (selected_customer() !== d.customer) return;
			Promise.resolve(c.fetch_customer_details(d.customer)).then(() => c.toggle_customer_info(false));
		}

		function open_dialog(d) {
			if (window.__ardmore_cust_edit_dialog) return;
			load_countries();
			const a = d.address || {};
			const had_address = address_lines(a).length > 0;
			const dlg = new frappe.ui.Dialog({
				title: __('Edit Customer'),
				fields: [
					{ fieldname: 'customer_type', label: __('Customer Type'), fieldtype: 'Select',
						options: 'Individual\nCompany', default: d.customer_type || 'Individual' },
					{ fieldname: 'customer_name', label: __('Customer Name'), fieldtype: 'Data', reqd: 1,
						default: d.customer_name || '' },
					{ fieldname: 'tax_id', label: __('Company VAT Number'), fieldtype: 'Data',
						depends_on: "eval:doc.customer_type=='Company'", default: d.tax_id || '' },
					{ fieldname: 'mobile_no', label: __('Mobile Number'), fieldtype: 'Data', default: d.mobile_no || '' },
					{ fieldname: 'email_id', label: __('Email'), fieldtype: 'Data', options: 'Email', default: d.email_id || '' },
					{ fieldname: 'add_to_mailing_list', label: __('Add to Mailing List'), fieldtype: 'Check',
						default: d.add_to_mailing_list ? 1 : 0 },
					{ fieldname: 'address_section', label: __('Address'), fieldtype: 'Section Break' },
					{ fieldname: 'paste_address', label: __('Paste full address'), fieldtype: 'Small Text',
						description: __('Paste the whole address here (street, address 2, suburb or town, postal code, country). It fills the lines below; check them before you save.'),
						onchange() { fill_from_paste(dlg); } },
					{ fieldname: 'address_line1', label: __('Address Line 1'), fieldtype: 'Data', default: a.address_line1 || '' },
					{ fieldname: 'address_line2', label: __('Address Line 2'), fieldtype: 'Data', default: a.address_line2 || '' },
					{ fieldname: 'city', label: __('Suburb / Town'), fieldtype: 'Data', default: a.city || '' },
					{ fieldname: 'state', label: __('Province'), fieldtype: 'Data', default: a.state || '' },
					{ fieldname: 'pincode', label: __('Postal Code'), fieldtype: 'Data', default: a.pincode || '' },
					{ fieldname: 'country', label: __('Country'), fieldtype: 'Link', options: 'Country',
						default: a.country || 'South Africa' }
				],
				primary_action_label: __('Save'),
				primary_action(v) {
					const name = clean(v.customer_name);
					const email = clean(v.email_id);
					const company = v.customer_type === 'Company';
					const mailing = v.add_to_mailing_list ? 1 : 0;
					const has_address = ADDRESS_FIELDS.some((f) => clean(v[f]));
					const stop = (title, message) => frappe.msgprint({ title: title, indicator: 'red', message: message });
					if (!name) return;
					if (mailing && !email) {
						stop(__('Email needed'), __('Please enter an email address before adding this customer to the mailing list.'));
						return;
					}
					if (has_address && (!clean(v.address_line1) || !clean(v.city))) {
						stop(__('Address incomplete'), __('To save an address, fill in at least Address Line 1 and Suburb / Town.'));
						return;
					}
					if (!has_address && had_address) {
						stop(__('Address needed'), __('An address cannot be removed here. Change it to the right address instead.'));
						return;
					}
					const address = {};
					ADDRESS_FIELDS.forEach((f) => { address[f] = clean(v[f]); });
					address.country = has_address ? (v.country || 'South Africa') : '';
					dlg.get_primary_btn().prop('disabled', true);
					frappe.call({
						method: METHOD,
						args: {
							action: 'save',
							customer: d.customer,
							data: JSON.stringify({
								customer_type: company ? 'Company' : 'Individual',
								customer_name: name,
								tax_id: company ? clean(v.tax_id) : '',
								mobile_no: clean(v.mobile_no),
								email_id: email,
								add_to_mailing_list: mailing,
								address: address
							})
						},
						callback(r) {
							if (!r || !r.message) return;
							dlg.hide();
							frappe.show_alert({
								message: __('Customer {0} saved', [esc(r.message.customer_name)]),
								indicator: 'green'
							}, 4);
							refresh_till(r.message);
						},
						always() {
							dlg.get_primary_btn().prop('disabled', false);
						}
					});
				}
			});
			dlg.onhide = () => { window.__ardmore_cust_edit_dialog = null; };
			window.__ardmore_cust_edit_dialog = dlg;
			// fill the lines as soon as an address is pasted, not only when the box loses focus
			let paste_timer = null;
			dlg.fields_dict.paste_address.$input.on('input', () => {
				clearTimeout(paste_timer);
				paste_timer = setTimeout(() => fill_from_paste(dlg), 250);
			});
			dlg.show();
		}

		// The till redraws the customer panel every time it is opened, so the details block is
		// put back each time; one request per customer per opening.
		function inject() {
			if (loading || !on_pos()) return;
			const fields = document.querySelector(PANEL);
			if (!fields) return;
			const customer = selected_customer();
			if (!customer) return;
			const old = document.getElementById(BOX_ID);
			if (old && old.dataset.customer === customer) return;
			if (old) old.remove();
			const box = document.createElement('div');
			box.id = BOX_ID;
			box.dataset.customer = customer;
			box.style.cssText = 'margin:4px 0 12px;font-size:13px;line-height:1.5;';
			fields.insertAdjacentElement('afterend', box);
			loading = true;
			frappe.call({
				method: METHOD,
				args: { action: 'get', customer: customer },
				callback(r) { render(box, r && r.message); },
				error() { box.style.display = 'none'; },
				always() { loading = false; }
			});
		}

		let timer = null;
		new MutationObserver(() => {
			clearTimeout(timer);
			timer = setTimeout(inject, 200);
		}).observe(document.body, { childList: true, subtree: true });
	} catch (e) {
		console.error('Ardmore POS Customer Edit failed to start', e);
	}
})();
