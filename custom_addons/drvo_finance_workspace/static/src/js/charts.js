import { Component, useProps } from "@odoo/owl";
import * as fmt from "./format";

/** Monthly revenue against expenses for the twelve months of the period year. */
export class TrendChart extends Component {
    static template = "drvo_finance.TrendChart";
    props = useProps();
    fmt = fmt;

    get months() {
        const year = (this.props.year || new Date().getFullYear()).toString();
        const byMonth = Object.fromEntries((this.props.rows || []).map((r) => [r.month, r]));
        const rows = [];
        for (let m = 1; m <= 12; m++) {
            const key = `${year}-${String(m).padStart(2, "0")}`;
            const row = byMonth[key] || { revenue: 0, expenses: 0 };
            rows.push({ key, label: fmt.monthLabel(key), name: fmt.monthName(key), revenue: row.revenue, expenses: row.expenses });
        }
        const max = Math.max(1, ...rows.map((r) => Math.max(r.revenue, r.expenses)));
        const top = niceCeil(max);
        for (const r of rows) {
            r.rh = (r.revenue / top) * 100;
            r.eh = (r.expenses / top) * 100;
        }
        return { rows, top };
    }

    get ticks() {
        const top = this.months.top;
        return [1, 0.75, 0.5, 0.25, 0].map((f) => ({ value: top * f, pos: (1 - f) * 100 }));
    }
}

function niceCeil(value) {
    const exp = Math.pow(10, Math.floor(Math.log10(value)));
    for (const step of [1, 2, 2.5, 5, 10]) {
        if (step * exp >= value) {
            return step * exp;
        }
    }
    return 10 * exp;
}

/** Horizontal share bars, e.g. expenses by category. */
export class ShareBars extends Component {
    static template = "drvo_finance.ShareBars";
    props = useProps();
    fmt = fmt;

    get items() {
        const rows = this.props.rows || [];
        const total = rows.reduce((s, r) => s + (r.amount || 0), 0) || 1;
        const max = Math.max(1, ...rows.map((r) => r.amount || 0));
        return rows.map((r, i) => ({
            ...r,
            share: ((r.amount || 0) / total) * 100,
            width: ((r.amount || 0) / max) * 100,
            tone: i % 6,
        }));
    }

    onPick(row) {
        if (this.props.onPick) {
            this.props.onPick(row);
        }
    }
}

/**
 * Accounting profit to management profit, as a waterfall:
 * revenue, accounting expenses, accounting profit, management adjustments, adjusted profit.
 */
export class ProfitBridge extends Component {
    static template = "drvo_finance.ProfitBridge";
    props = useProps();
    fmt = fmt;

    get steps() {
        const p = this.props.row || {};
        const revenue = p.revenue || 0;
        const expenses = p.expenses || 0;
        const profit = revenue - expenses;
        const adj = this.props.extra !== undefined ? (p.adjustments || 0) + this.props.extra : p.adjustments || 0;
        const adjusted = profit - adj;
        const scale = Math.max(revenue, expenses + adj, 1);
        const span = (from, to) => ({
            start: (Math.min(from, to) / scale) * 100,
            width: Math.max((Math.abs(to - from) / scale) * 100, 0.6),
        });
        return [
            { key: "rev", label: "الإيرادات", value: revenue, tone: "total", ...span(0, revenue) },
            { key: "exp", label: "المصروفات المحاسبية", value: -expenses, tone: "minus", ...span(profit, revenue) },
            { key: "acc", label: "الربح المحاسبي", value: profit, tone: "result", ...span(0, profit) },
            { key: "adj", label: "التسويات الإدارية", value: -adj, tone: "adjust", ...span(adjusted, profit) },
            { key: "mgmt", label: "الربح الإداري المعدل", value: adjusted, tone: "final", ...span(0, adjusted) },
        ];
    }
}
