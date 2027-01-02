/**
 * DRVO ERP branding for the web client.
 *
 * - Addresses show /app instead of /odoo. Odoo's router exposes stateToUrl/urlToState for exactly this
 *   ("state <-> url conversions can be patched if needed in a custom webclient"); the server answers /app
 *   and redirects old /odoo addresses (drvo_branding/controllers/main.py).
 * - No "Help" or "My Subscription" links to odoo.com in the user menu.
 * - Error and warning dialogs say "Error"/"Warning" instead of "Odoo ... Error".
 */
import { t } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { router, startRouter } from "@web/core/browser/router";
import { dialogProps } from "@web/core/dialog/dialog";
import {
    ClientErrorDialog,
    ErrorDialog,
    NetworkErrorDialog,
    odooExceptionTitleMap,
    RPCErrorDialog,
    WarningDialog,
} from "@web/core/errors/error_dialogs";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";

const toApp = (path) => path.replace(/^\/odoo(?=[/?#]|$)/, "/app");
const toOdoo = (path) => path.replace(/^\/app(?=\/|$)/, "/odoo");

patch(router, {
    stateToUrl(state) {
        return toApp(super.stateToUrl(state));
    },
    urlToState(url) {
        const copy = new URL(url);
        copy.pathname = toOdoo(copy.pathname);
        return super.urlToState(copy);
    },
});
// The router read the address once when its module loaded; read it again now that it understands /app.
startRouter();

// Internal links (/app/... or /odoo/...) while on /app: load the state in place, like Odoo does on /odoo.
browser.addEventListener("click", (ev) => {
    if (ev.defaultPrevented || ev.button !== 0 || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) {
        return;
    }
    if (!location.pathname.startsWith("/app") || ev.target.closest("[contenteditable]")) {
        return;
    }
    const a = ev.target.closest("a");
    const href = a?.getAttribute("href");
    if (!href || href.startsWith("#") || a.target === "_blank" || a.hasAttribute("download")) {
        return;
    }
    let url;
    try {
        url = new URL(a.href);
    } catch {
        return;
    }
    const internal = ["/web", "/odoo", "/app"].includes(url.pathname) || /^\/(odoo|app)\//.test(url.pathname);
    if (url.host !== location.host || !internal) {
        return;
    }
    ev.preventDefault();
    const nextState = router.urlToState(url);
    browser.history.pushState({ nextState }, "", toApp(url.pathname) + url.search + url.hash);
    browser.dispatchEvent(new PopStateEvent("popstate", { state: { nextState } }));
});

// User menu entries that lead to odoo.com (help, subscription). Some are added by modules loaded after this one.
const HIDDEN_MENU_ITEMS = ["support", "mysubscription_user_menu"];
const userMenu = registry.category("user_menuitems");
const hideMenuItems = () => HIDDEN_MENU_ITEMS.forEach((key) => userMenu.contains(key) && userMenu.remove(key));
hideMenuItems();
userMenu.addEventListener("UPDATE", ({ detail }) => {
    if (detail.operation === "add" && HIDDEN_MENU_ITEMS.includes(detail.key)) {
        Promise.resolve().then(hideMenuItems);
    }
});

dialogProps.title = t.string().optional("DRVO ERP");
ErrorDialog.title = _t("Error");
ClientErrorDialog.title = _t("Error");
NetworkErrorDialog.title = _t("Error");
patch(RPCErrorDialog.prototype, {
    inferTitle() {
        super.inferTitle();
        if (!(this.props.exceptionName && odooExceptionTitleMap.has(this.props.exceptionName))) {
            this.title = _t("Error").toString();
        }
    },
});
patch(WarningDialog.prototype, {
    inferTitle() {
        const title = super.inferTitle();
        if (this.props.title || (this.props.exceptionName && odooExceptionTitleMap.has(this.props.exceptionName))) {
            return title;
        }
        return _t("Warning");
    },
});
