import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import * as fmt from "./format";
import { ProfitBridge, ShareBars, TrendChart } from "./charts";

/** Base for screens that load one payload from the service. */
export class LoadingScreen extends Component {
    props = useProps();
    fmt = fmt;

    setup() {
        this.s = proxy({ loading: true, data: null, error: null, ...this.initialState() });
        onWillStart(() => this.reload());
    }

    initialState() {
        return {};
    }

    get ws() {
        return this.props.ws;
    }

    get period() {
        return this.ws.period();
    }

    get year() {
        return Number((this.period.date_from || "").slice(0, 4)) || new Date().getFullYear();
    }

    async fetch() {
        return null;
    }

    async reload() {
        this.s.loading = true;
        this.s.error = null;
        try {
            this.s.data = await this.fetch();
        } catch (e) {
            this.s.error = fmt.errorText(e);
        }
        this.s.loading = false;
    }
}

export class DashboardScreen extends LoadingScreen {
    static template = "drvo_finance.Dashboard";
    static components = { TrendChart, ShareBars };

    fetch() {
        return this.ws.call("get_dashboard", { date_from: this.period.date_from, date_to: this.period.date_to });
    }

    get t() {
        return this.s.data.totals;
    }

    get collectedPct() {
        const t = this.t;
        return t.invoiced ? (t.collected / t.invoiced) * 100 : 0;
    }

    get paidPct() {
        const t = this.t;
        return t.billed ? (t.paid / t.billed) * 100 : 0;
    }

    drill(kind) {
        if (this.ws.can("view_transactions")) {
            this.ws.drill({ kind, title: kind === "revenue" ? "تفاصيل الإيرادات" : "تفاصيل المصروفات" });
        }
    }

    drillAccount(row) {
        if (this.ws.can("view_transactions")) {
            this.ws.drill({ kind: "expense", account_id: row.account_id, title: row.name });
        }
    }
}

export class ProjectsScreen extends LoadingScreen {
    static template = "drvo_finance.Projects";

    initialState() {
        return { search: "" };
    }

    fetch() {
        return this.ws.call("get_projects", { date_from: this.period.date_from, date_to: this.period.date_to });
    }

    get rows() {
        const q = this.s.search.trim();
        const all = this.s.data?.projects || [];
        if (!q) {
            return all;
        }
        return all.filter((p) => [p.name, p.code, p.customer].some((v) => (v || "").includes(q)));
    }

    collected(p) {
        return p.invoiced ? Math.round((p.collected / p.invoiced) * 100) : 0;
    }

    onSearch(ev) {
        this.s.search = ev.target.value;
    }
}

export class ProjectScreen extends LoadingScreen {
    static template = "drvo_finance.Project";
    static components = { TrendChart, ShareBars, ProfitBridge };

    initialState() {
        return { tab: "summary", lines: null, linesLoading: false };
    }

    fetch() {
        return this.ws.call("get_project", {
            project_id: this.props.params.id,
            date_from: this.period.date_from,
            date_to: this.period.date_to,
        });
    }

    get p() {
        return this.s.data.project;
    }

    get tabs() {
        const tabs = [{ key: "summary", label: "الملخص" }];
        if (this.ws.can("view_transactions")) {
            tabs.push({ key: "lines", label: "المعاملات" }, { key: "documents", label: "المستندات" });
        }
        if (this.s.data?.adjustments_visible) {
            tabs.push({ key: "adjustments", label: "التسويات الإدارية" });
        }
        return tabs;
    }

    async setTab(key) {
        this.s.tab = key;
        if (key === "lines" && !this.s.lines) {
            this.s.linesLoading = true;
            try {
                this.s.lines = await this.ws.call("get_lines", {
                    project_id: this.props.params.id,
                    date_from: this.period.date_from,
                    date_to: this.period.date_to,
                });
            } catch (e) {
                this.ws.notify(fmt.errorText(e), "danger");
            }
            this.s.linesLoading = false;
        }
    }

    drill(kind) {
        if (this.ws.can("view_transactions")) {
            this.ws.drill({ project_id: this.p.id, kind, title: `${this.p.name} — ${kind === "revenue" ? "الإيرادات" : "المصروفات"}` });
        }
    }

    drillAccount(row) {
        if (this.ws.can("view_transactions")) {
            this.ws.drill({ project_id: this.p.id, kind: "expense", account_id: row.account_id, title: `${this.p.name} — ${row.name}` });
        }
    }

    addAdjustment() {
        this.ws.go("adjustments", { project_id: this.p.id });
    }
}
