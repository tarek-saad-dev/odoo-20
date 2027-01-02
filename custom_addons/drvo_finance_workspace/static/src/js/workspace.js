import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import * as fmt from "./format";
import { DashboardScreen, ProjectsScreen, ProjectScreen } from "./screens_overview";
import { EntryScreen, DocumentsScreen, PartnersScreen } from "./screens_accounting";
import { ReportsScreen, AdjustmentsScreen, PermissionsScreen } from "./screens_admin";

const SERVICE = "drvo.finance.service";

/** Sidebar structure. `perm` hides an entry the server would refuse anyway; `native` opens a standard Odoo screen. */
const NAV = [
    {
        title: "نظرة عامة",
        items: [
            { key: "dashboard", label: "لوحة المؤشرات", icon: "grid" },
            { key: "projects", label: "المشاريع", icon: "building" },
        ],
    },
    {
        title: "المحاسبة",
        items: [
            { key: "accounts", label: "دليل الحسابات", icon: "list", native: "account.action_account_form" },
            { key: "journal", label: "قيود اليومية", icon: "book", native: "account.action_move_journal_line" },
            { key: "entry", label: "الإيرادات والمصروفات", icon: "plus", perm: "view_transactions" },
            { key: "partners", label: "العملاء والموردون", icon: "users", perm: "view_reports" },
            { key: "documents", label: "الفواتير والمدفوعات", icon: "file", perm: "view_transactions" },
        ],
    },
    {
        title: "التحليل",
        items: [{ key: "reports", label: "التقارير المالية", icon: "chart", perm: "view_reports" }],
    },
    {
        title: "الإدارة",
        management: true,
        items: [
            { key: "adjustments", label: "التسويات الإدارية", icon: "scale", management: true },
            { key: "permissions", label: "المستخدمون والصلاحيات", icon: "shield", management: true },
        ],
    },
];

const SCREENS = {
    dashboard: DashboardScreen,
    projects: ProjectsScreen,
    project: ProjectScreen,
    entry: EntryScreen,
    partners: PartnersScreen,
    documents: DocumentsScreen,
    reports: ReportsScreen,
    adjustments: AdjustmentsScreen,
    permissions: PermissionsScreen,
};

const TITLES = {
    dashboard: "لوحة المؤشرات",
    projects: "المشاريع",
    project: "تفاصيل المشروع",
    entry: "الإيرادات والمصروفات",
    partners: "العملاء والموردون",
    documents: "الفواتير والمدفوعات",
    reports: "التقارير المالية",
    adjustments: "التسويات الإدارية",
    permissions: "المستخدمون والصلاحيات",
};

export class FinanceWorkspace extends Component {
    static template = "drvo_finance.Workspace";
    props = useProps();
    fmt = fmt;

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = proxy({
            ctx: null,
            error: null,
            screen: "dashboard",
            params: {},
            navOpen: false,
            drill: null,
            serial: 0,
        });
        const ws = {
            state: this.state,
            fmt,
            call: (method, kwargs = {}) => this.orm.call(SERVICE, method, [], kwargs),
            period: () => this.state.ctx.period,
            can: (perm) => !!this.state.ctx?.permissions?.[perm],
            isManagement: () => !!this.state.ctx?.is_management,
            go: (screen, params = {}) => this.go(screen, params),
            drill: (spec) => (this.state.drill = { ...spec, serial: Date.now() }),
            openMove: (id) => this.openRecord("account.move", id),
            openRecord: (model, id) => this.openRecord(model, id),
            notify: (message, type = "success") => this.notification.add(message, { type }),
            refresh: () => this.state.serial++,
        };
        this.ws = ws;
        onWillStart(async () => {
            try {
                this.state.ctx = await ws.call("get_context");
            } catch (e) {
                this.state.error = fmt.errorText(e);
            }
        });
    }

    get nav() {
        const ctx = this.state.ctx;
        if (!ctx) {
            return [];
        }
        return NAV.filter((g) => !g.management || ctx.is_management)
            .map((g) => ({
                ...g,
                items: g.items.filter((i) => (!i.perm || ctx.permissions[i.perm]) && (!i.management || ctx.is_management)),
            }))
            .filter((g) => g.items.length);
    }

    get activeKey() {
        return this.state.screen === "project" ? "projects" : this.state.screen;
    }

    get screenComponent() {
        return SCREENS[this.state.screen] || DashboardScreen;
    }

    get screenKey() {
        return `${this.state.screen}:${JSON.stringify(this.state.params)}:${this.state.serial}`;
    }

    get title() {
        return TITLES[this.state.screen] || "";
    }

    get roleLabel() {
        return fmt.ROLE_LABEL[this.state.ctx?.role] || "";
    }

    get initials() {
        const name = this.state.ctx?.user?.name || "";
        return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join(" ");
    }

    go(screen, params = {}) {
        this.state.screen = screen;
        this.state.params = params;
        this.state.navOpen = false;
        this.state.drill = null;
        const main = document.querySelector(".o_drvo_ws .ws-main");
        if (main) {
            main.scrollTop = 0;
        }
    }

    onNav(item) {
        if (item.native) {
            this.action.doAction(item.native);
            return;
        }
        this.go(item.key);
    }

    openRecord(model, id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    toggleNav() {
        this.state.navOpen = !this.state.navOpen;
    }

    openOdoo() {
        window.location.href = "/app";
    }

    /** Odoo 20 accepts logout only as a POST with the CSRF token. */
    logout() {
        const form = document.createElement("form");
        form.method = "POST";
        form.action = "/web/session/logout";
        for (const [name, value] of [["csrf_token", odoo.csrf_token], ["redirect", "/web/login"]]) {
            const input = document.createElement("input");
            input.type = "hidden";
            input.name = name;
            input.value = value;
            form.appendChild(input);
        }
        document.body.appendChild(form);
        form.submit();
    }
}

/** Slide-over listing the posted lines behind a figure, each one opening its native document. */
export class DrillDrawer extends Component {
    static template = "drvo_finance.DrillDrawer";
    props = useProps();
    fmt = fmt;

    setup() {
        this.s = proxy({ loading: true, data: null, error: null });
        onWillStart(() => this.load());
    }

    async load() {
        const spec = this.props.spec;
        const period = this.props.ws.period();
        try {
            this.s.data = await this.props.ws.call("get_lines", {
                project_id: spec.project_id || null,
                kind: spec.kind || null,
                account_id: spec.account_id || null,
                partner_id: spec.partner_id || null,
                date_from: period.date_from,
                date_to: period.date_to,
            });
        } catch (e) {
            this.s.error = fmt.errorText(e);
        }
        this.s.loading = false;
    }

    close() {
        this.props.ws.state.drill = null;
    }
}

FinanceWorkspace.components = { DrillDrawer };

registry.category("actions").add("drvo_finance.workspace", FinanceWorkspace);
