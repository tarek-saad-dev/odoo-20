/** Number, date and label helpers for the DRVO finance workspace (Arabic text, English digits). */

const whole = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const two = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const dayFmt = new Intl.DateTimeFormat("ar-EG-u-nu-latn", { day: "numeric", month: "short", year: "numeric" });
const monthFmt = new Intl.DateTimeFormat("ar-EG-u-nu-latn", { month: "short" });
const stampFmt = new Intl.DateTimeFormat("ar-EG-u-nu-latn", {
    day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
});

export const CURRENCY = "ج.م";

export function money(value) {
    if (value === null || value === undefined || Number.isNaN(value)) {
        return "—";
    }
    return whole.format(Math.round(value));
}

export function moneyExact(value) {
    if (value === null || value === undefined) {
        return "—";
    }
    return two.format(value);
}

/** 15000000 -> "15 مليون", 12350000 -> "12.35 مليون" */
export function short(value) {
    if (value === null || value === undefined) {
        return "—";
    }
    const abs = Math.abs(value);
    const sign = value < 0 ? "-" : "";
    const trim = (n) => n.toFixed(2).replace(/\.?0+$/, "");
    if (abs >= 1e6) {
        return `${sign}${trim(abs / 1e6)} مليون`;
    }
    if (abs >= 1e3) {
        return `${sign}${trim(abs / 1e3)} ألف`;
    }
    return `${sign}${whole.format(abs)}`;
}

export function pct(value) {
    if (value === null || value === undefined) {
        return "—";
    }
    return `${two.format(value)}%`;
}

export function date(value) {
    if (!value) {
        return "";
    }
    const d = new Date(`${String(value).slice(0, 10)}T00:00:00`);
    return Number.isNaN(d.getTime()) ? String(value) : dayFmt.format(d);
}

export function stamp(value) {
    if (!value) {
        return "";
    }
    const d = new Date(String(value).replace(" ", "T") + "Z");
    return Number.isNaN(d.getTime()) ? String(value) : stampFmt.format(d);
}

const SHORT_MONTHS = ["ينا", "فبر", "مار", "أبر", "ماي", "يون", "يول", "أغس", "سبت", "أكت", "نوف", "ديس"];

/** Compact month label for chart axes ("2026-02" -> "فبر"); full name in tooltips via monthName. */
export function monthLabel(key) {
    const m = Number(String(key).slice(5, 7));
    return SHORT_MONTHS[m - 1] || key;
}

export function monthName(key) {
    const d = new Date(`${key}-01T00:00:00`);
    return Number.isNaN(d.getTime()) ? key : monthFmt.format(d);
}

export function today() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** Client token so that a double click or a retry never records the same thing twice. */
export function newToken(prefix) {
    const rnd = globalThis.crypto?.randomUUID
        ? globalThis.crypto.randomUUID()
        : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
    return `${prefix}-${rnd}`.slice(0, 64);
}

export const PAYMENT_STATE = {
    paid: "مدفوعة",
    in_payment: "قيد السداد",
    partial: "مدفوعة جزئياً",
    not_paid: "غير مدفوعة",
    reversed: "معكوسة",
    blocked: "موقوفة",
};

export const PAYMENT_TONE = {
    paid: "success",
    in_payment: "success",
    partial: "warning",
    not_paid: "danger",
    reversed: "muted",
    blocked: "muted",
};

export const ROLE_LABEL = {
    accountant: "محاسب",
    financial_manager: "مدير مالي",
    management: "الإدارة",
};

export const PERMISSION_LABEL = {
    view_transactions: "عرض المعاملات",
    create_expense: "تسجيل المصروفات",
    create_revenue: "تسجيل الإيرادات",
    view_reports: "عرض التقارير",
    view_profitability: "عرض الربحية",
    view_adjustments: "عرض التسويات الإدارية",
};

export const ADJUSTMENT_TYPE = {
    cost_allocation: "تخصيص تكاليف",
    provision: "مخصص",
    other: "أخرى",
};

export function errorText(error) {
    return error?.data?.message || error?.message || "حدث خطأ غير متوقع";
}

/** Download rows as a CSV file that Excel opens with Arabic intact (UTF-8 with BOM). */
export function downloadCsv(filename, header, rows) {
    const cell = (v) => {
        const s = v === null || v === undefined ? "" : String(v);
        return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const text = [header, ...rows].map((r) => r.map(cell).join(",")).join("\r\n");
    const blob = new Blob(["\ufeff" + text], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}
