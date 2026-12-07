// =============================================================
// Ardmore POS - Quotes (ticket 0128, Russell, 6 Nov 2026)
// Client Script on POS Invoice, run in the till by "POS Till Scripts Loader".
// -------------------------------------------------------------
// * A "Quote" button beside Recent Orders saves the cart as a Quotation for the customer on the
//   cart. The dialog can also add items the till cannot sell (it hides zero stock), such as
//   wallpaper ordered in for a customer.
// * Recent Orders gets a third choice, Quotes: search, open, print, or "Invoice this quote".
// * Invoicing builds a draft till sale at the quoted prices (API Server Script "pos-quote") and the
//   till opens it the way it opens any draft, so stock, payment, VAT and Sage are a normal sale.
// * SALES OTHER (Russell, 7 Dec 2026): "Add Sales Other" puts a line with the item SALES-OTHER on the
//   quote, in the cashier's words (100 characters at most) at a price incl. VAT, quantity 1. A Sales
//   Other line already in the cart comes across the same way. Invoicing turns it back into the till's
//   own Sales Other line, which posts to the Sage account chosen on Company Sage Integration.
// =============================================================
(function () {
	'use strict';
	if (window.__ardmore_pos_quote_v1) return;
	window.__ardmore_pos_quote_v1 = true;

	const API = 'ardmore_pos_quote';
	const BTN = 'ard-pos-quote';
	const PRINT_FORMAT = 'Ardmore Quote';
	const QUOTES = 'Quotes';
	const SALES_OTHER = 'SALES-OTHER';
	const MAX_WORDS = 100;
	const VALID_DAYS = 30;

	function esc(v) {
		return frappe.utils.escape_html(v == null ? '' : String(v));
	}

	// Frappe draws the grid's "R" over the first digit while a price is being typed, so "R 1 575" reads
	// like a rupee sign (Russell, 8 Nov 2026). Make room for it in the quote dialog only.
	function ensure_style() {
		if (document.getElementById('ard-quote-style')) return;
		const st = document.createElement('style');
		st.id = 'ard-quote-style';
		st.textContent = '.ard-quote-dialog .grid-currency-input .grid-currency-prefix + input { padding-left: 24px !important; }';
		document.head.appendChild(st);
	}

	function print_quote(name, letter_head) {
		frappe.utils.print('Quotation', name, PRINT_FORMAT, letter_head, frappe.boot.lang);
	}

	// ---- the Quote button: cart -> Quotation ------------------------------------------

	function start_quote() {
		const pos = window.cur_pos;
		const frm = pos && pos.frm;
		if (!frm || !frm.doc) return;
		if (frm.doc.docstatus === 1 || frm.doc.is_return) {
			frappe.msgprint({ title: __('Start a new invoice'), indicator: 'orange',
				message: __('Tap New Invoice first: a quote starts from an open cart.') });
			return;
		}
		const who = document.getElementById('ard-sales-person');
		if (who && !who.value) {
			frappe.msgprint({ title: __('Sales person missing'), indicator: 'red',
				message: __('Choose who is selling in Select POS User at the top of the till, then try again.') });
			return;
		}
		frappe.db.get_value('POS Profile', pos.pos_profile, 'customer').then(function (r) {
			const walk_in = r.message && r.message.customer;
			if (!frm.doc.customer || frm.doc.customer === walk_in) {
				frappe.msgprint({ title: __('Choose the customer'), indicator: 'orange',
					message: __('A quote needs a customer: choose or add them on the cart, then tap Quote.') });
				return;
			}
			quote_dialog(pos, frm, who ? who.value : '');
		});
	}

	// the same two questions as the till's own Sales Other button
	function ask_sales_other(add) {
		const s = new frappe.ui.Dialog({
			title: __('Sales Other'),
			fields: [
				{ fieldname: 'description', fieldtype: 'Data', label: __('Description'), reqd: 1 },
				{ fieldname: 'price', fieldtype: 'Currency', label: __('Price (incl. VAT)'), reqd: 1 }
			],
			primary_action_label: __('Add to quote'),
			primary_action: function (values) {
				const words = String(values.description || '').replace(/[<>]/g, '').trim();
				const price = flt(values.price);
				if (!words || words.length > MAX_WORDS || price <= 0) {
					frappe.show_alert({ indicator: 'orange', message: __('Type a description of at most {0} characters and a price.', [MAX_WORDS]) });
					return;
				}
				s.hide();
				add(words, price);
			}
		});
		s.fields_dict.description.$input.attr('maxlength', MAX_WORDS);
		s.$wrapper.on('keydown keypress keyup', 'input', function (e) { e.stopPropagation(); });
		s.show();
	}

	function quote_dialog(pos, frm, sales_person) {
		// a till Sales Other line has no item code: it comes across as SALES-OTHER in the cashier's words
		const rows = (frm.doc.items || []).map(function (i) {
			if (!i.item_code) return { item_code: SALES_OTHER, description: i.item_name, qty: 1, rate: i.rate };
			return { item_code: i.item_code, qty: i.qty, rate: i.rate };
		});
		const d = new frappe.ui.Dialog({
			title: __('New quote for {0}', [frm.doc.customer_name || frm.doc.customer]),
			size: 'large',
			fields: [
				{ fieldname: 'valid_till', fieldtype: 'Date', label: __('Valid until'), reqd: 1,
					default: frappe.datetime.add_days(frappe.datetime.get_today(), VALID_DAYS) },
				{ fieldname: 'note', fieldtype: 'HTML',
					options: '<div class="text-muted small">' + __('Prices include VAT. Add any item here, in stock or not.') + '</div>' },
				{ fieldname: 'items', fieldtype: 'Table', label: __('Items'), cannot_add_rows: false, in_place_edit: true, data: rows,
					fields: [
						{ fieldname: 'item_code', fieldtype: 'Link', options: 'Item', label: __('Item'), in_list_view: 1, reqd: 1, columns: 3,
							get_query: function () { return { filters: { disabled: 0, has_variants: 0, is_sales_item: 1 } }; },
							onchange: function () {
								const row = this.doc;
								if (!row || !row.item_code) return;
								if (row.item_code === SALES_OTHER) {
									// no list price: the cashier types the words and the price
									row.qty = 1;
									d.fields_dict.items.grid.refresh();
									return;
								}
								if (!row.qty) row.qty = 1;
								frappe.call({ method: API, args: { action: 'price', pos_profile: pos.pos_profile, item_code: row.item_code } }).then(function (r) {
									row.rate = (r.message && r.message.rate) || 0;
									d.fields_dict.items.grid.refresh();
								});
							} },
						{ fieldname: 'description', fieldtype: 'Data', label: __('Sales Other words'), in_list_view: 1, columns: 3 },
						{ fieldname: 'qty', fieldtype: 'Float', label: __('Qty'), in_list_view: 1, reqd: 1, columns: 1 },
						{ fieldname: 'rate', fieldtype: 'Currency', label: __('Price incl. VAT'), in_list_view: 1, reqd: 1, columns: 3 }
					] }
			],
			secondary_action_label: __('Add Sales Other'),
			secondary_action: function () {
				ask_sales_other(function (words, price) {
					const data = d.fields_dict.items.df.data;
					data.push({ idx: data.length + 1, item_code: SALES_OTHER, description: words, qty: 1, rate: price });
					d.fields_dict.items.grid.refresh();
				});
			},
			primary_action_label: __('Save quote'),
			primary_action: function (values) {
				const items = (values.items || []).filter(function (r) { return r.item_code; }).map(function (r) {
					const line = { item_code: r.item_code, qty: flt(r.qty), rate: flt(r.rate) };
					if (r.item_code === SALES_OTHER) line.description = String(r.description || '').replace(/[<>]/g, '').trim();
					return line;
				});
				if (!items.length) {
					frappe.msgprint({ title: __('Nothing to quote'), indicator: 'orange', message: __('Add at least one item.') });
					return;
				}
				frappe.call({
					method: API,
					freeze: true,
					freeze_message: __('Saving the quote...'),
					args: { action: 'save', pos_profile: pos.pos_profile, customer: frm.doc.customer,
						valid_till: values.valid_till, sales_person: sales_person, items: JSON.stringify(items) }
				}).then(function (r) {
					const q = r.message;
					d.hide();
					pos.load_new_invoice_on_pos();
					frappe.msgprint({
						title: __('Quote saved'),
						indicator: 'green',
						message: __('{0} for {1}. Find it under Recent Orders, Quotes.', [esc(q.name), format_currency(q.grand_total, q.currency)]),
						primary_action: { label: __('Print quote'), action: function () { print_quote(q.name, q.letter_head); } }
					});
				});
			}
		});
		// keep the till's barcode-scanner listener from also typing into the item search
		d.$wrapper.on('keydown keypress keyup', 'input', function (e) { e.stopPropagation(); });
		ensure_style();
		d.$wrapper.addClass('ard-quote-dialog');
		d.show();
	}

	// ---- Recent Orders: find a quote, print it or invoice it --------------------------

	function show_quote(doc) {
		const s = window.cur_pos.order_summary;
		s.doc = doc;
		s.toggle_summary_placeholder(false);
		s.$component.css('grid-column', 'span 6 / span 6');
		s.$upper_section.html('<div class="left-section"><div class="customer-section"><div class="customer-name">' + esc(doc.customer_name) + '</div></div>'
			+ '<div class="cashier">' + __('Prepared by') + ': ' + esc(doc.custom_sales_representative || doc.owner) + '</div>'
			+ '<div class="cashier">' + __('Valid until') + ': ' + esc(frappe.datetime.str_to_user(doc.valid_till)) + '</div></div>'
			+ '<div class="right-section"><div class="paid-amount">' + format_currency(doc.grand_total, doc.currency) + '</div>'
			+ '<div class="invoice-name">' + esc(doc.name) + '</div>'
			+ '<span class="indicator-pill whitespace-nowrap ' + (doc.status === 'Expired' ? 'red' : 'blue') + '"><span>' + esc(__(doc.status === 'Expired' ? 'Expired' : 'Quote')) + '</span></span></div>');
		s.$items_container.html((doc.items || []).map(function (i) {
			return '<div class="item-row-wrapper"><div class="item-row-data">'
				+ '<div class="item-name">' + esc(i.item_name) + '</div>'
				+ '<div class="item-qty">' + esc(i.qty) + ' ' + esc(i.uom) + '</div>'
				+ '<div class="item-rate-disc"><div class="item-rate">' + format_currency(i.rate, doc.currency) + '</div></div>'
				+ '</div></div>';
		}).join(''));
		s.attach_totals_info(doc);
		s.$payment_container.html('').prev('.label').hide();
		s.$summary_btns.html('<div class="summary-btn btn btn-default ard-quote-invoice">' + __('Invoice this quote') + '</div>'
			+ '<div class="summary-btn btn btn-default ard-quote-print">' + __('Print quote') + '</div>');
	}

	function invoice_quote(doc) {
		frappe.call({
			method: API,
			freeze: true,
			freeze_message: __('Starting the sale...'),
			args: { action: 'invoice', quotation: doc.name }
		}).then(function (r) {
			// what the till's own Edit Order button does with a draft
			const s = window.cur_pos.order_summary;
			s.events.edit_order('Sales Invoice', r.message.name);
			s.toggle_component(false);
			s.$component.find('.no-summary-placeholder').css('display', 'flex');
			s.$summary_wrapper.css('display', 'none');
		});
	}

	function patch_list(list) {
		// after "POS Recent Orders Sales Returns" has made it this till's Sales / Returns
		if (!list.__ardmore_v3 || list.__ard_quotes) return;
		list.__ard_quotes = true;

		const refresh = list.refresh_list;
		list.refresh_list = function () {
			if (this.status_field.get_value() !== QUOTES) return refresh.apply(this, arguments);
			const me = this;
			frappe.dom.freeze();
			this.events.reset_summary();
			this.$invoices_container.html('');
			return Promise.resolve(frappe.call({
				method: API,
				args: { action: 'list', pos_profile: window.cur_pos.pos_profile, term: this.search_field.get_value() || '' }
			})).then(function (r) {
				(r.message || []).forEach(function (q) { me.$invoices_container.append(me.get_invoice_html(q)); });
			}).finally(function () { frappe.dom.unfreeze(); });
		};

		const open = list.events.open_invoice_data;
		list.events.open_invoice_data = function (doctype, name) {
			if (doctype !== 'Quotation') return open.apply(this, arguments);
			frappe.db.get_doc('Quotation', name).then(show_quote);
		};

		const sf = list.status_field;
		sf.df.options = ['Sales', 'Returns', QUOTES].join('\n');
		sf.df.placeholder = __('Sales, Returns or Quotes');
		sf.refresh();
	}

	function patch_summary(s) {
		if (s.__ard_quotes) return;
		s.__ard_quotes = true;
		const load = s.load_summary_of;
		s.load_summary_of = function () {
			this.$payment_container.prev('.label').show();
			return load.apply(this, arguments);
		};
		s.$summary_container.on('click', '.ard-quote-invoice', function () { invoice_quote(s.doc); });
		s.$summary_container.on('click', '.ard-quote-print', function () { print_quote(s.doc.name, s.doc.letter_head); });
	}

	// SALES-OTHER is a non-stock sales item, so the till's grid would show it as a tile. On the till,
	// Sales Other is the till's own button: never draw the code as a tile (Russell, 7 Dec 2026). Server
	// Script "Sales Invoice - Block Sales Other Code" refuses it on a sale whatever the screen did.
	function hide_sales_other_tile() {
		const cls = window.erpnext && erpnext.PointOfSale && erpnext.PointOfSale.ItemSelector;
		if (!cls || cls.prototype.__ard_hide_sales_other) return;
		const std_item_html = cls.prototype.get_item_html;
		cls.prototype.get_item_html = function (item) {
			if (item && item.item_code === SALES_OTHER) return '';
			return std_item_html.apply(this, arguments);
		};
		cls.prototype.__ard_hide_sales_other = true;
	}
	hide_sales_other_tile();

	// The till rebuilds its components when the cashier comes back to it, so keep watching.
	setInterval(function () {
		hide_sales_other_tile();
		const pos = window.cur_pos;
		if (!pos) return;
		if (pos.page && pos.page.btn_secondary && pos.page.btn_secondary.length && !document.getElementById(BTN)) {
			// pale blue so it stands apart from the till's own buttons (Russell, 8 Nov 2026)
			$('<button id="' + BTN + '" class="btn btn-default btn-sm ellipsis" style="background-color:#e3eefb;border-color:#b5cdea;color:#1d4f86;">' + __('Quote') + '</button>')
				.insertBefore(pos.page.btn_secondary)
				.on('click', start_quote);
		}
		if (pos.recent_order_list) patch_list(pos.recent_order_list);
		if (pos.order_summary) patch_summary(pos.order_summary);
	}, 1000);
})();
