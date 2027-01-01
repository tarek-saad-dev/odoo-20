import * as fmt from "./format";
import { LoadingScreen } from "./screens_overview";

/** Quick entry: record an expense (vendor bill) or revenue (customer invoice) against a project. */
export class EntryScreen extends LoadingScreen {
    static template = "drvo_finance.Entry";

    initialState() {
        return {
            form: null,
            saving: false,
            formError: null,
            last: null,
            recent: null,
        };
    }

    async fetch() {
        const [options, recent] = await Promise.all([
            this.ws.call("get_entry_options"),
            this.ws.call("get_lines", { date_from: this.period.date_from, date_to: this.period.date_to, limit: 12 }),
        ]);
        this.s.recent = recent;
        if (!this.s.form) {
            this.resetForm(options);
        }
        return options;
    }

    get kinds() {
        const kinds = [];
        if (this.ws.can("create_expense")) {
            kinds.push({ key: "expense", label: "مصروف" });
        }
        if (this.ws.can("create_revenue")) {
            kinds.push({ key: "revenue", label: "إيراد" });
        }
        return kinds;
    }

    resetForm(options = this.s.data) {
        const kind = this.kinds[0]?.key || "expense";
        this.s.form = {
            kind,
            project_id: options?.projects?.[0]?.id || "",
            account_id: "",
            partner_id: "",
            amount: "",
            date: fmt.today(),
            description: "",
            paid: false,
            token: fmt.newToken("QE"),
        };
        this.s.formError = null;
    }

    get accounts() {
        const d = this.s.data;
        if (!d) {
            return [];
        }
        return this.s.form.kind === "expense" ? d.expense_accounts : d.income_accounts;
    }

    get partners() {
        const d = this.s.data;
        if (!d) {
            return [];
        }
        return this.s.form.kind === "expense" ? d.vendors : d.customers;
    }

    setKind(kind) {
        this.s.form.kind = kind;
        this.s.form.account_id = "";
        this.s.form.partner_id = "";
    }

    set(field, ev) {
        const target = ev.target;
        this.s.form[field] = target.type === "checkbox" ? target.checked : target.value;
        this.s.formError = null;
    }

    get amountPreview() {
        const v = parseFloat(this.s.form.amount);
        return Number.isFinite(v) && v > 0 ? fmt.money(v) : "";
    }

    async submit(ev) {
        ev?.preventDefault();
        if (this.s.saving) {
            return;
        }
        const f = this.s.form;
        const missing = [];
        if (!f.project_id) missing.push("المشروع");
        if (!f.account_id) missing.push("التصنيف");
        if (!f.partner_id) missing.push(f.kind === "expense" ? "المورد" : "العميل");
        if (!(parseFloat(f.amount) > 0)) missing.push("المبلغ");
        if (!f.description.trim()) missing.push("البيان");
        if (missing.length) {
            this.s.formError = `أكمل الحقول: ${missing.join("، ")}`;
            return;
        }
        this.s.saving = true;
        try {
            const result = await this.ws.call("create_transaction", {
                vals: {
                    kind: f.kind,
                    project_id: Number(f.project_id),
                    account_id: Number(f.account_id),
                    partner_id: Number(f.partner_id),
                    amount: parseFloat(f.amount),
                    date: f.date,
                    description: f.description.trim(),
                    paid: f.paid,
                    token: f.token,
                },
            });
            this.s.last = { ...result, kind: f.kind, amount: parseFloat(f.amount) };
            this.ws.notify(result.duplicate ? "هذه العملية مسجلة من قبل ولم تتكرر" : `تم ترحيل ${result.name}`);
            this.resetForm();
            this.s.recent = await this.ws.call("get_lines", {
                date_from: this.period.date_from,
                date_to: this.period.date_to,
                limit: 12,
            });
        } catch (e) {
            this.s.formError = fmt.errorText(e);
        }
        this.s.saving = false;
    }
}

/** Invoices and bills across the user's projects. */
export class DocumentsScreen extends LoadingScreen {
    static template = "drvo_finance.Documents";

    initialState() {
        return { kind: "all" };
    }

    fetch() {
        return this.ws.call("get_documents", { date_from: this.period.date_from, date_to: this.period.date_to });
    }

    get rows() {
        const docs = this.s.data?.documents || [];
        return this.s.kind === "all" ? docs : docs.filter((d) => d.kind === this.s.kind);
    }

    setKind(kind) {
        this.s.kind = kind;
    }
}

/** Customer and vendor balances, with drill-down to the partner's posted lines. */
export class PartnersScreen extends LoadingScreen {
    static template = "drvo_finance.Partners";

    fetch() {
        return this.ws.call("get_report", {
            name: "partner_balances",
            date_from: this.period.date_from,
            date_to: this.period.date_to,
        });
    }

    total(rows) {
        return (rows || []).reduce((s, r) => s + (r.balance || 0), 0);
    }

    drill(row, kind) {
        if (this.ws.can("view_transactions")) {
            this.ws.drill({ partner_id: row.partner_id, kind, title: row.name });
        }
    }

    open(row) {
        this.ws.openRecord("res.partner", row.partner_id);
    }
}
