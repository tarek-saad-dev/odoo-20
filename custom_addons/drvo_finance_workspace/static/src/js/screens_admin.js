import * as fmt from "./format";
import { ProfitBridge } from "./charts";
import { LoadingScreen } from "./screens_overview";

const REPORTS = [
    { key: "project_summary", label: "ملخص المشاريع", perm: "view_reports" },
    { key: "profitability", label: "ربحية المشاريع", perm: "view_profitability", source: "project_summary" },
    { key: "income_expense", label: "الإيرادات والمصروفات", perm: "view_reports" },
    { key: "bridge", label: "جسر الربح الإداري", management: true },
    { key: "consolidated", label: "المجمع الإداري", management: true, source: "project_summary" },
    { key: "partner_balances", label: "أرصدة العملاء والموردين", perm: "view_reports" },
    { key: "trial_balance", label: "ميزان المراجعة", perm: "view_reports" },
];

export class ReportsScreen extends LoadingScreen {
    static template = "drvo_finance.Reports";
    static components = { ProfitBridge };

    initialState() {
        return { report: this.props.params?.report || "project_summary" };
    }

    get reports() {
        return REPORTS.filter((r) => (!r.perm || this.ws.can(r.perm)) && (!r.management || this.ws.isManagement()));
    }

    get current() {
        return REPORTS.find((r) => r.key === this.s.report) || REPORTS[0];
    }

    fetch() {
        return this.ws.call("get_report", {
            name: this.current.source || this.current.key,
            date_from: this.period.date_from,
            date_to: this.period.date_to,
        });
    }

    async pick(key) {
        this.s.report = key;
        this.s.data = null;
        await this.reload();
    }

    sum(rows, field) {
        return (rows || []).reduce((s, r) => s + (r[field] || 0), 0);
    }

    get totals() {
        const rows = this.s.data?.projects || [];
        const revenue = this.sum(rows, "revenue");
        const expenses = this.sum(rows, "expenses");
        const adjustments = this.sum(rows, "adjustments");
        const profit = revenue - expenses;
        return {
            revenue,
            expenses,
            profit,
            margin: revenue ? (profit / revenue) * 100 : 0,
            adjustments,
            adjusted_cost: expenses + adjustments,
            adjusted_profit: profit - adjustments,
            adjusted_margin: revenue ? ((profit - adjustments) / revenue) * 100 : 0,
            collected: this.sum(rows, "collected"),
            receivable: this.sum(rows, "receivable"),
            payable: this.sum(rows, "payable"),
        };
    }

    print() {
        window.print();
    }

    exportCsv() {
        const d = this.s.data;
        if (!d) {
            return;
        }
        const name = `${this.current.key}-${this.period.date_from}-${this.period.date_to}.csv`;
        const key = this.current.key;
        let header;
        let rows;
        if (["project_summary", "profitability", "consolidated", "bridge"].includes(key)) {
            header = ["الكود", "المشروع", "العميل", "الإيرادات", "المصروفات", "الربح المحاسبي", "الهامش %"];
            const mgmt = key === "bridge" || key === "consolidated";
            if (mgmt) {
                header.push("التسويات الإدارية", "التكلفة الإدارية المعدلة", "الربح الإداري المعدل", "الهامش المعدل %");
            } else {
                header.push("المحصل", "المستحق من العملاء", "المستحق للموردين");
            }
            rows = d.projects.map((p) => {
                const base = [p.code, p.name, p.customer, p.revenue, p.expenses, p.profit ?? "", p.margin ?? ""];
                return mgmt
                    ? [...base, p.adjustments ?? "", p.adjusted_cost ?? "", p.adjusted_profit ?? "", p.adjusted_margin ?? ""]
                    : [...base, p.collected, p.receivable, p.payable];
            });
        } else if (key === "income_expense") {
            header = ["النوع", "الكود", "الحساب", "المبلغ"];
            rows = [
                ...d.income.map((r) => ["إيراد", r.code, r.name, r.amount]),
                ...d.expense.map((r) => ["مصروف", r.code, r.name, r.amount]),
            ];
        } else if (key === "partner_balances") {
            header = ["النوع", "الاسم", "الرصيد"];
            rows = [
                ...d.customers.map((r) => ["عميل", r.name, r.balance]),
                ...d.vendors.map((r) => ["مورد", r.name, r.balance]),
            ];
        } else {
            header = ["الكود", "الحساب", "افتتاحي", "مدين", "دائن", "ختامي"];
            rows = d.rows.map((r) => [r.code, r.name, r.opening, r.debit, r.credit, r.closing]);
        }
        fmt.downloadCsv(name, header, rows);
    }
}

/** Management adjustments: management-only figures that never touch the journal. */
export class AdjustmentsScreen extends LoadingScreen {
    static template = "drvo_finance.Adjustments";
    static components = { ProfitBridge };

    initialState() {
        return { form: null, preview: null, confirming: false, saving: false, formError: null, cancelling: null, justDone: null };
    }

    async fetch() {
        const [projects, list] = await Promise.all([
            this.ws.call("get_projects", { date_from: this.period.date_from, date_to: this.period.date_to }),
            this.ws.call("list_adjustments"),
        ]);
        if (!this.s.form) {
            const pid = this.props.params?.project_id || projects.projects[0]?.id || "";
            this.s.form = {
                project_id: pid,
                adjustment_type: "cost_allocation",
                description: "تخصيص تكاليف الإدارة للمشروع",
                amount: "",
                date: fmt.today(),
                token: fmt.newToken("ADJ"),
            };
        }
        return { projects: projects.projects, list };
    }

    get project() {
        return (this.s.data?.projects || []).find((p) => p.id === Number(this.s.form.project_id));
    }

    get amount() {
        const v = parseFloat(this.s.form.amount);
        return Number.isFinite(v) && v > 0 ? v : 0;
    }

    get after() {
        const p = this.project;
        if (!p) {
            return null;
        }
        const adjustments = (p.adjustments || 0) + this.amount;
        const profit = p.revenue - p.expenses;
        const adjusted = profit - adjustments;
        return {
            adjustments,
            adjusted_cost: p.expenses + adjustments,
            adjusted_profit: adjusted,
            adjusted_margin: p.revenue ? (adjusted / p.revenue) * 100 : 0,
        };
    }

    get consolidated() {
        const rows = this.s.data?.projects || [];
        const profit = rows.reduce((s, p) => s + p.revenue - p.expenses, 0);
        const adj = rows.reduce((s, p) => s + (p.adjustments || 0), 0);
        return { profit, adjusted: profit - adj, after: profit - adj - this.amount };
    }

    set(field, ev) {
        this.s.form[field] = ev.target.value;
        this.s.formError = null;
        this.s.justDone = null;
    }

    askConfirm(ev) {
        ev?.preventDefault();
        const f = this.s.form;
        if (!f.project_id || !this.amount || !f.description.trim()) {
            this.s.formError = "اختر المشروع وأدخل البيان ومبلغاً أكبر من صفر";
            return;
        }
        this.s.confirming = true;
    }

    cancelConfirm() {
        this.s.confirming = false;
    }

    async confirm() {
        if (this.s.saving) {
            return;
        }
        this.s.saving = true;
        const f = this.s.form;
        try {
            const result = await this.ws.call("create_adjustment", {
                vals: {
                    project_id: Number(f.project_id),
                    adjustment_type: f.adjustment_type,
                    description: f.description.trim(),
                    amount: this.amount,
                    date: f.date,
                    token: f.token,
                },
            });
            this.s.confirming = false;
            this.s.justDone = result;
            this.ws.notify(result.duplicate ? "التسوية مسجلة من قبل ولم تتكرر" : `تم اعتماد التسوية ${result.name}`);
            this.s.form = { ...f, amount: "", token: fmt.newToken("ADJ") };
            await this.reload();
        } catch (e) {
            this.s.confirming = false;
            this.s.formError = fmt.errorText(e);
        }
        this.s.saving = false;
    }

    startCancel(adj) {
        this.s.cancelling = { id: adj.id, name: adj.name, reason: "" };
    }

    setReason(ev) {
        this.s.cancelling.reason = ev.target.value;
    }

    async doCancel() {
        const c = this.s.cancelling;
        if (!c.reason.trim()) {
            return;
        }
        try {
            await this.ws.call("cancel_adjustment", { adjustment_id: c.id, reason: c.reason.trim() });
            this.ws.notify(`تم إلغاء ${c.name} مع حفظ السبب في السجل`);
            this.s.cancelling = null;
            this.s.justDone = null;
            await this.reload();
        } catch (e) {
            this.ws.notify(fmt.errorText(e), "danger");
        }
    }

    closeCancel() {
        this.s.cancelling = null;
    }
}

/** Management grants or revokes an accountant's finance permissions and projects. */
export class PermissionsScreen extends LoadingScreen {
    static template = "drvo_finance.Permissions";

    initialState() {
        return { drafts: {}, saving: null };
    }

    async fetch() {
        const data = await this.ws.call("get_permissions");
        const drafts = {};
        for (const u of data.users) {
            drafts[u.id] = { permissions: { ...u.permissions }, project_ids: [...u.project_ids] };
        }
        this.s.drafts = drafts;
        return data;
    }

    describe(summary) {
        return (summary || "").split(", ").map((part) => {
            const on = part.startsWith("+");
            const key = part.slice(1);
            if (key.startsWith("project:")) {
                return `${on ? "إسناد" : "إلغاء إسناد"} ${key.slice(8)}`;
            }
            return `${on ? "منح" : "سحب"}: ${fmt.PERMISSION_LABEL[key] || key}`;
        }).join(" · ");
    }

    get permKeys() {
        return Object.keys(fmt.PERMISSION_LABEL);
    }

    togglePerm(user, key) {
        const d = this.s.drafts[user.id];
        d.permissions[key] = !d.permissions[key];
    }

    toggleProject(user, pid) {
        const d = this.s.drafts[user.id];
        d.project_ids = d.project_ids.includes(pid) ? d.project_ids.filter((x) => x !== pid) : [...d.project_ids, pid];
    }

    dirty(user) {
        const d = this.s.drafts[user.id];
        const samePerms = this.permKeys.every((k) => !!d.permissions[k] === !!user.permissions[k]);
        const a = [...d.project_ids].sort().join(",");
        const b = [...user.project_ids].sort().join(",");
        return !(samePerms && a === b);
    }

    reset(user) {
        this.s.drafts[user.id] = { permissions: { ...user.permissions }, project_ids: [...user.project_ids] };
    }

    async save(user) {
        const d = this.s.drafts[user.id];
        this.s.saving = user.id;
        try {
            await this.ws.call("set_accountant_permissions", {
                user_id: user.id,
                permissions: Object.fromEntries(this.permKeys.map((k) => [k, !!d.permissions[k]])),
                project_ids: d.project_ids,
            });
            this.ws.notify(`تم حفظ صلاحيات ${user.name}`);
            await this.reload();
        } catch (e) {
            this.ws.notify(fmt.errorText(e), "danger");
        }
        this.s.saving = null;
    }
}
