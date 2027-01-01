"""Read and write service behind the DRVO finance workspace.

Every method runs as the calling user, so Odoo's own access rules decide which projects,
journal items and adjustments are visible. Figures are always computed from posted
accounting records (analytic lines created when journal entries are posted): nothing is
stored, cached or typed in. The only elevated writes are the narrowly checked permission
changes in ``set_accountant_permissions``.
"""
from collections import defaultdict
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tools import float_round

PERMISSIONS = {
    'view_transactions': 'drvo_project_finance.group_perm_view_transactions',
    'create_expense': 'drvo_project_finance.group_perm_create_expense',
    'create_revenue': 'drvo_project_finance.group_perm_create_revenue',
    'view_reports': 'drvo_project_finance.group_perm_view_reports',
    'view_profitability': 'drvo_project_finance.group_perm_view_profitability',
    'view_adjustments': 'drvo_project_finance.group_perm_view_adjustments',
}
ROLE_ACCOUNTANT = 'drvo_project_finance.group_drvo_accountant'
ROLE_FM = 'drvo_project_finance.group_drvo_financial_manager'
ROLE_MGMT = 'drvo_project_finance.group_drvo_management'


def _r(value):
    return float_round(value or 0.0, precision_digits=2)


def _margin(profit, revenue):
    return _r(profit / revenue * 100) if revenue else 0.0


class DrvoFinanceService(models.AbstractModel):
    _name = 'drvo.finance.service'
    _description = 'DRVO finance workspace service'

    # ------------------------------------------------------------------ context and permissions
    @api.model
    def _perms(self):
        user = self.env.user
        return {key: user.has_group(xmlid) for key, xmlid in PERMISSIONS.items()}

    @api.model
    def _require(self, key):
        if not self._perms().get(key):
            raise AccessError(_('You do not have permission for this action.'))

    @api.model
    def _require_management(self):
        if not self.env.user.has_group(ROLE_MGMT):
            raise AccessError(_('Only management can do this.'))

    @api.model
    def _role(self, user=None):
        user = user or self.env.user
        if user.has_group(ROLE_MGMT):
            return 'management'
        if user.has_group(ROLE_FM):
            return 'financial_manager'
        if user.has_group(ROLE_ACCOUNTANT):
            return 'accountant'
        return False

    @api.model
    def _default_period(self):
        icp = self.env['ir.config_parameter'].sudo()
        date_from = icp.get_str('drvo_finance.default_date_from')
        date_to = icp.get_str('drvo_finance.default_date_to')
        if not (date_from and date_to):
            today = fields.Date.context_today(self)
            date_from, date_to = date(today.year, 1, 1).isoformat(), date(today.year, 12, 31).isoformat()
        return date_from, date_to

    @api.model
    def get_context(self):
        """Who the user is and what the workspace may show them."""
        user = self.env.user
        company = self.env.company
        date_from, date_to = self._default_period()
        role = self._role()
        if not role:
            raise AccessError(_('You have no DRVO finance role.'))
        icp = self.env['ir.config_parameter'].sudo()
        return {
            'user': {'id': user.id, 'name': user.name},
            'role': role,
            'permissions': self._perms(),
            'is_management': role == 'management',
            'company': {'id': company.id, 'name': company.name},
            'currency': {'id': company.currency_id.id, 'name': company.currency_id.name,
                         'symbol': company.currency_id.symbol},
            'period': {'date_from': date_from, 'date_to': date_to},
            'demo': icp.get_bool('drvo_finance.demo_mode'),
            'projects': [{'id': p.id, 'name': p.name, 'code': p.drvo_code or ''} for p in self._projects()],
        }

    # ------------------------------------------------------------------ core computation
    @api.model
    def _projects(self, project_ids=None, search=None):
        domain = [('account_id', '!=', False), ('company_id', 'in', [self.env.company.id, False])]
        if project_ids:
            domain.append(('id', 'in', list(project_ids)))
        if search:
            domain += ['|', '|', ('name', 'ilike', search), ('drvo_code', 'ilike', search),
                       ('partner_id.name', 'ilike', search)]
        return self.env['project.project'].search(domain, order='drvo_code, name')

    @api.model
    def _scoped_projects(self, project_id=None):
        """All readable projects, or the one requested; asking for one the user cannot read is refused."""
        if not project_id:
            return self._projects()
        project = self._projects(project_ids=[project_id])
        if not project:
            raise AccessError(_('This project does not exist or you cannot access it.'))
        return project

    @api.model
    def _line_domain(self, accounts, date_from=None, date_to=None):
        domain = [('account_id', 'in', accounts.ids), ('general_account_id', '!=', False),
                  ('company_id', '=', self.env.company.id)]
        if date_from:
            domain.append(('date', '>=', date_from))
        if date_to:
            domain.append(('date', '<=', date_to))
        return domain

    @api.model
    def _adjustments(self, projects):
        """Confirmed adjustments per project, or None when the user may not see them."""
        Adj = self.env['drvo.management.adjustment']
        if not projects or not Adj.has_access('read'):
            return None
        result = defaultdict(float)
        for project, amount in Adj._read_group(
                [('project_id', 'in', projects.ids), ('state', '=', 'confirmed'),
                 ('company_id', '=', self.env.company.id)],
                ['project_id'], ['amount:sum']):
            result[project.id] = amount
        return result

    @api.model
    def _figures(self, projects, date_from=None, date_to=None):
        """Revenue, expenses, invoiced, collected and paid amounts per project from posted records."""
        AAL = self.env['account.analytic.line']
        accounts = projects.account_id
        by_project = {p.id: {'revenue': 0.0, 'expenses': 0.0, 'invoiced': 0.0, 'collected': 0.0,
                             'billed': 0.0, 'paid': 0.0} for p in projects}
        if not accounts:
            return by_project
        project_of_account = {p.account_id.id: p.id for p in projects}
        lines = AAL.search(self._line_domain(accounts, date_from, date_to))
        for line in lines:
            pid = project_of_account.get(line.account_id.id)
            group = line.general_account_id.internal_group
            move = line.move_line_id.move_id
            share = 0.0
            if move and move.is_invoice(include_receipts=True) and move.amount_total:
                share = (move.amount_total - move.amount_residual) / move.amount_total
            if group == 'income':
                by_project[pid]['revenue'] += line.amount
                if move.move_type in ('out_invoice', 'out_refund'):
                    by_project[pid]['invoiced'] += line.amount
                    by_project[pid]['collected'] += line.amount * share
            elif group == 'expense':
                by_project[pid]['expenses'] -= line.amount
                if move.move_type in ('in_invoice', 'in_refund'):
                    by_project[pid]['billed'] -= line.amount
                    by_project[pid]['paid'] -= line.amount * share
        return by_project

    @api.model
    def _project_row(self, project, fig, adjustments, perms):
        row = {
            'id': project.id,
            'name': project.name,
            'code': project.drvo_code or '',
            'customer': project.partner_id.name or '',
            'revenue': _r(fig['revenue']),
            'expenses': _r(fig['expenses']),
            'invoiced': _r(fig['invoiced']),
            'collected': _r(fig['collected']),
            'billed': _r(fig['billed']),
            'paid': _r(fig['paid']),
            'receivable': _r(fig['invoiced'] - fig['collected']),
            'payable': _r(fig['billed'] - fig['paid']),
        }
        if perms['view_profitability']:
            profit = fig['revenue'] - fig['expenses']
            row.update(profit=_r(profit), margin=_margin(profit, fig['revenue']))
            if adjustments is not None:
                adj = adjustments.get(project.id, 0.0)
                row.update(adjustments=_r(adj), adjusted_cost=_r(fig['expenses'] + adj),
                           adjusted_profit=_r(profit - adj), adjusted_margin=_margin(profit - adj, fig['revenue']))
        return row

    @api.model
    def _totals(self, rows):
        keys = ['revenue', 'expenses', 'invoiced', 'collected', 'billed', 'paid', 'receivable', 'payable',
                'profit', 'adjustments', 'adjusted_cost', 'adjusted_profit']
        total = {}
        for key in keys:
            if rows and all(key in row for row in rows):
                total[key] = _r(sum(row[key] for row in rows))
        if 'profit' in total:
            total['margin'] = _margin(total['profit'], total['revenue'])
        if 'adjusted_profit' in total:
            total['adjusted_margin'] = _margin(total['adjusted_profit'], total['revenue'])
        return total

    # ------------------------------------------------------------------ read API
    @api.model
    def get_projects(self, date_from=None, date_to=None, search=None):
        perms = self._perms()
        projects = self._projects(search=search)
        figures = self._figures(projects, date_from, date_to)
        adjustments = self._adjustments(projects)
        rows = [self._project_row(p, figures[p.id], adjustments, perms) for p in projects]
        return {'projects': rows, 'totals': self._totals(rows), 'adjustments_visible': adjustments is not None}

    @api.model
    def get_dashboard(self, date_from=None, date_to=None, project_id=None):
        perms = self._perms()
        projects = self._projects(project_ids=[project_id] if project_id else None)
        figures = self._figures(projects, date_from, date_to)
        adjustments = self._adjustments(projects)
        rows = [self._project_row(p, figures[p.id], adjustments, perms) for p in projects]
        result = {
            'totals': self._totals(rows),
            'projects': rows,
            'adjustments_visible': adjustments is not None,
            'trend': self._trend(projects, date_from, date_to),
            'expense_split': self._expense_split(projects, date_from, date_to),
            'recent': self._recent(projects, date_from, date_to) if perms['view_transactions'] else None,
            'cash': self._cash_position(date_to) if not project_id else None,
        }
        return result

    @api.model
    def _trend(self, projects, date_from, date_to):
        if not projects.account_id:
            return []
        data = defaultdict(lambda: {'revenue': 0.0, 'expenses': 0.0})
        for month, gacc, amount in self.env['account.analytic.line']._read_group(
                self._line_domain(projects.account_id, date_from, date_to),
                ['date:month', 'general_account_id'], ['amount:sum']):
            key = month.strftime('%Y-%m')
            if gacc.internal_group == 'income':
                data[key]['revenue'] += amount
            elif gacc.internal_group == 'expense':
                data[key]['expenses'] -= amount
        return [{'month': k, 'revenue': _r(v['revenue']), 'expenses': _r(v['expenses'])} for k, v in sorted(data.items())]

    @api.model
    def _expense_split(self, projects, date_from, date_to):
        if not projects.account_id:
            return []
        rows = []
        for gacc, amount in self.env['account.analytic.line']._read_group(
                self._line_domain(projects.account_id, date_from, date_to) + [('general_account_id.internal_group', '=', 'expense')],
                ['general_account_id'], ['amount:sum']):
            rows.append({'account_id': gacc.id, 'code': gacc.code, 'name': gacc.name, 'amount': _r(-amount)})
        return sorted(rows, key=lambda r: -r['amount'])

    @api.model
    def _recent(self, projects, date_from, date_to, limit=8):
        lines = self.env['account.analytic.line'].search(
            self._line_domain(projects.account_id, date_from, date_to), order='date desc, id desc', limit=limit * 4)
        project_of_account = {p.account_id.id: p for p in projects}
        seen, rows = set(), []
        for line in lines:
            move = line.move_line_id.move_id
            if not move or move.id in seen:
                continue
            seen.add(move.id)
            row = self._line_dict(line)
            project = project_of_account.get(line.account_id.id)
            row['project_id'] = project.id if project else False
            row['project'] = project.name if project else ''
            rows.append(row)
            if len(rows) >= limit:
                break
        return rows

    @api.model
    def _cash_position(self, date_to=None):
        domain = [('account_id.account_type', '=', 'asset_cash'), ('parent_state', '=', 'posted'),
                  ('company_id', '=', self.env.company.id)]
        if date_to:
            domain.append(('date', '<=', date_to))
        MoveLine = self.env['account.move.line']
        if not MoveLine.has_access('read'):
            return None
        [(balance,)] = MoveLine._read_group(domain, [], ['balance:sum'])
        return _r(balance)

    @api.model
    def _line_dict(self, line):
        move = line.move_line_id.move_id
        group = line.general_account_id.internal_group
        return {
            'id': line.id,
            'date': fields.Date.to_string(line.date),
            'label': line.name or move.ref or '',
            'kind': 'revenue' if group == 'income' else 'expense',
            'amount': _r(abs(line.amount)),
            'account': line.general_account_id.display_name,
            'account_id': line.general_account_id.id,
            'partner': line.partner_id.name or move.partner_id.name or '',
            'move_id': move.id,
            'move_name': move.name or '',
            'move_type': move.move_type,
            'payment_state': move.payment_state if move.is_invoice(include_receipts=True) else False,
            'project_id': False,
        }

    @api.model
    def get_project(self, project_id, date_from=None, date_to=None):
        perms = self._perms()
        project = self._projects(project_ids=[project_id])
        if not project:
            raise AccessError(_('This project does not exist or you cannot access it.'))
        fig = self._figures(project, date_from, date_to)[project.id]
        adjustments = self._adjustments(project)
        row = self._project_row(project, fig, adjustments, perms)
        result = {
            'project': row,
            'adjustments_visible': adjustments is not None,
            'expense_split': self._expense_split(project, date_from, date_to),
            'revenue_split': self._revenue_split(project, date_from, date_to),
            'trend': self._trend(project, date_from, date_to),
            'adjustments': None,
            'documents': self._documents(project, date_from, date_to) if perms['view_transactions'] else None,
        }
        if adjustments is not None:
            adjs = self.env['drvo.management.adjustment'].search([('project_id', '=', project.id)])
            result['adjustments'] = [self._adjustment_dict(a) for a in adjs]
        return result

    @api.model
    def _revenue_split(self, projects, date_from, date_to):
        rows = []
        for partner, amount in self.env['account.analytic.line']._read_group(
                self._line_domain(projects.account_id, date_from, date_to) + [('general_account_id.internal_group', '=', 'income')],
                ['partner_id'], ['amount:sum']):
            rows.append({'partner_id': partner.id, 'name': partner.name or _('Without customer'), 'amount': _r(amount)})
        return sorted(rows, key=lambda r: -r['amount'])

    @api.model
    def _documents(self, project, date_from, date_to):
        """Invoices and bills touching the project, with their payment status."""
        lines = self.env['account.analytic.line'].search(self._line_domain(project.account_id, date_from, date_to))
        moves = lines.move_line_id.move_id.filtered(lambda m: m.is_invoice(include_receipts=True))
        amount_of = defaultdict(float)
        for line in lines:
            amount_of[line.move_line_id.move_id.id] += abs(line.amount)
        docs = []
        for move in moves.sorted(lambda m: (m.invoice_date or m.date, m.id), reverse=True):
            docs.append({
                'move_id': move.id, 'name': move.name, 'date': fields.Date.to_string(move.invoice_date or move.date),
                'partner': move.partner_id.name or '', 'move_type': move.move_type,
                'kind': 'invoice' if move.move_type in ('out_invoice', 'out_refund') else 'bill',
                'project_amount': _r(amount_of[move.id]), 'amount_total': _r(move.amount_total),
                'residual': _r(move.amount_residual), 'payment_state': move.payment_state,
            })
        return docs

    @api.model
    def get_documents(self, kind=None, project_id=None, date_from=None, date_to=None):
        """Invoices and bills across the projects the user can read, for the documents screen."""
        self._require('view_transactions')
        projects = self._scoped_projects(project_id)
        if not projects.account_id:
            return {'documents': [], 'totals': {}}
        docs = self._documents(projects, date_from, date_to)
        lines = self.env['account.analytic.line'].search(self._line_domain(projects.account_id, date_from, date_to))
        project_of_account = {p.account_id.id: p for p in projects}
        names = defaultdict(set)
        for line in lines:
            project = project_of_account.get(line.account_id.id)
            if project:
                names[line.move_line_id.move_id.id].add(project.name)
        for doc in docs:
            doc['projects'] = sorted(names.get(doc['move_id'], []))
        if kind in ('invoice', 'bill'):
            docs = [d for d in docs if d['kind'] == kind]
        totals = {}
        for k in ('invoice', 'bill'):
            subset = [d for d in docs if d['kind'] == k]
            totals[k] = {'count': len(subset), 'amount': _r(sum(d['project_amount'] for d in subset)),
                         'residual': _r(sum(d['residual'] for d in subset))}
        return {'documents': docs, 'totals': totals}

    @api.model
    def get_lines(self, project_id=None, kind=None, account_id=None, date_from=None, date_to=None, partner_id=None,
                  limit=200):
        """Drill-down: the posted analytic lines behind a figure."""
        self._require('view_transactions')
        projects = self._scoped_projects(project_id)
        domain = self._line_domain(projects.account_id, date_from, date_to)
        if kind == 'revenue':
            domain.append(('general_account_id.internal_group', '=', 'income'))
        elif kind == 'expense':
            domain.append(('general_account_id.internal_group', '=', 'expense'))
        if account_id:
            domain.append(('general_account_id', '=', account_id))
        if partner_id:
            domain.append(('partner_id', '=', partner_id))
        lines = self.env['account.analytic.line'].search(domain, order='date desc, id desc', limit=limit)
        project_of_account = {p.account_id.id: p for p in projects}
        rows = []
        for line in lines:
            row = self._line_dict(line)
            project = project_of_account.get(line.account_id.id)
            row['project_id'] = project.id if project else False
            row['project'] = project.name if project else ''
            rows.append(row)
        total = _r(sum(r['amount'] if r['kind'] == 'revenue' else -r['amount'] for r in rows)) if kind is None \
            else _r(sum(r['amount'] for r in rows))
        return {'lines': rows, 'total': total, 'count': len(rows), 'truncated': len(rows) >= limit}

    # ------------------------------------------------------------------ reports
    @api.model
    def get_report(self, name, date_from=None, date_to=None, project_id=None):
        self._require('view_reports')
        projects = self._scoped_projects(project_id)
        scope = {
            'company': self.env.company.name, 'currency': self.env.company.currency_id.name,
            'date_from': date_from, 'date_to': date_to, 'status': 'posted',
            'projects': [p.name for p in projects],
            'generated_at': fields.Datetime.to_string(fields.Datetime.now()),
        }
        if name == 'project_summary':
            data = self.get_projects(date_from, date_to)
            if project_id:
                data['projects'] = [r for r in data['projects'] if r['id'] == project_id]
                data['totals'] = self._totals(data['projects'])
            return {'scope': scope, **data}
        if name == 'income_expense':
            return {'scope': scope,
                    'income': self._account_balances(projects, date_from, date_to, 'income'),
                    'expense': self._account_balances(projects, date_from, date_to, 'expense')}
        if name == 'bridge':
            self._require('view_profitability')
            data = self.get_projects(date_from, date_to)
            rows = [r for r in data['projects'] if not project_id or r['id'] == project_id]
            return {'scope': scope, 'projects': rows, 'totals': self._totals(rows),
                    'adjustments_visible': data['adjustments_visible']}
        if name == 'partner_balances':
            return {'scope': scope, **self._partner_balances(date_to)}
        if name == 'trial_balance':
            return {'scope': scope, 'rows': self._trial_balance(date_from, date_to)}
        raise UserError(_('Unknown report.'))

    @api.model
    def _account_balances(self, projects, date_from, date_to, group):
        rows = []
        if not projects.account_id:
            return rows
        sign = 1 if group == 'income' else -1
        for gacc, amount in self.env['account.analytic.line']._read_group(
                self._line_domain(projects.account_id, date_from, date_to) + [('general_account_id.internal_group', '=', group)],
                ['general_account_id'], ['amount:sum']):
            rows.append({'account_id': gacc.id, 'code': gacc.code, 'name': gacc.name, 'amount': _r(sign * amount)})
        return sorted(rows, key=lambda r: r['code'] or '')

    @api.model
    def _partner_balances(self, date_to=None):
        MoveLine = self.env['account.move.line']
        base = [('parent_state', '=', 'posted'), ('company_id', '=', self.env.company.id), ('partner_id', '!=', False)]
        if date_to:
            base.append(('date', '<=', date_to))
        out = {}
        for key, acc_type in (('customers', 'asset_receivable'), ('vendors', 'liability_payable')):
            rows = []
            for partner, balance, residual in MoveLine._read_group(
                    base + [('account_id.account_type', '=', acc_type)], ['partner_id'],
                    ['balance:sum', 'amount_residual:sum']):
                sign = 1 if key == 'customers' else -1
                rows.append({'partner_id': partner.id, 'name': partner.name, 'balance': _r(sign * balance)})
            out[key] = sorted(rows, key=lambda r: -r['balance'])
        return out

    @api.model
    def _trial_balance(self, date_from=None, date_to=None):
        MoveLine = self.env['account.move.line']
        base = [('parent_state', '=', 'posted'), ('company_id', '=', self.env.company.id)]
        opening = defaultdict(float)
        if date_from:
            for account, balance in MoveLine._read_group(base + [('date', '<', date_from)], ['account_id'], ['balance:sum']):
                opening[account] += balance
        period = base + ([('date', '>=', date_from)] if date_from else []) + ([('date', '<=', date_to)] if date_to else [])
        rows = {}
        for account, debit, credit in MoveLine._read_group(period, ['account_id'], ['debit:sum', 'credit:sum']):
            rows[account] = (debit, credit)
        accounts = set(rows) | {a for a, b in opening.items() if b}
        result = []
        for account in sorted(accounts, key=lambda a: a.code or ''):
            debit, credit = rows.get(account, (0.0, 0.0))
            op = opening.get(account, 0.0)
            result.append({'account_id': account.id, 'code': account.code, 'name': account.name,
                           'group': account.internal_group, 'opening': _r(op), 'debit': _r(debit),
                           'credit': _r(credit), 'closing': _r(op + debit - credit)})
        return result

    # ------------------------------------------------------------------ quick entry
    @api.model
    def get_entry_options(self):
        company = self.env.company
        Account = self.env['account.account']
        cdomain = [('company_ids', 'in', company.id), ('active', '=', True)]
        perms = self._perms()
        return {
            'projects': [{'id': p.id, 'name': p.name, 'code': p.drvo_code or ''} for p in self._projects()],
            'expense_accounts': [{'id': a.id, 'name': a.name, 'code': a.code} for a in
                                 Account.search(cdomain + [('internal_group', '=', 'expense'), ('drvo_quick_entry', '=', True)])],
            'income_accounts': [{'id': a.id, 'name': a.name, 'code': a.code} for a in
                                Account.search(cdomain + [('internal_group', '=', 'income'), ('drvo_quick_entry', '=', True)])],
            'vendors': [{'id': p.id, 'name': p.name} for p in
                        self.env['res.partner'].search([('supplier_rank', '>', 0)], order='name', limit=200)],
            'customers': [{'id': p.id, 'name': p.name} for p in
                          self.env['res.partner'].search([('customer_rank', '>', 0)], order='name', limit=200)],
            'can_expense': perms['create_expense'],
            'can_revenue': perms['create_revenue'],
        }

    @api.model
    def create_transaction(self, vals):
        """Record an expense (vendor bill) or a revenue (customer invoice) for a project.

        ``vals``: kind ('expense'|'revenue'), project_id, account_id, partner_id, amount, date,
        description, paid (bool), post (bool), token (client-generated, prevents double submission).
        """
        kind = vals.get('kind')
        if kind not in ('expense', 'revenue'):
            raise ValidationError(_('Choose revenue or expense.'))
        self._require('create_expense' if kind == 'expense' else 'create_revenue')
        token = (vals.get('token') or '').strip()
        if not token or len(token) > 64:
            raise ValidationError(_('Missing submission token; reload the page and try again.'))
        Move = self.env['account.move']
        existing = Move.search([('drvo_client_token', '=', token), ('company_id', '=', self.env.company.id)], limit=1)
        if existing:
            return {'move_id': existing.id, 'name': existing.name, 'duplicate': True, 'state': existing.state}
        try:
            amount = float(vals.get('amount') or 0)
        except (TypeError, ValueError):
            amount = 0.0
        if amount <= 0:
            raise ValidationError(_('Enter an amount greater than zero.'))
        if amount > 1e11:
            raise ValidationError(_('The amount is too large.'))
        project = self._projects(project_ids=[vals.get('project_id') or 0])
        if not project:
            raise ValidationError(_('Choose a project you have access to.'))
        account = self.env['account.account'].browse(int(vals.get('account_id') or 0)).exists()
        wanted = 'expense' if kind == 'expense' else 'income'
        if not account or account.internal_group != wanted or self.env.company not in account.company_ids:
            raise ValidationError(_('Choose a valid category.'))
        partner = self.env['res.partner'].browse(int(vals.get('partner_id') or 0)).exists()
        if not partner:
            raise ValidationError(_('Choose the customer or vendor.'))
        try:
            when = fields.Date.to_date(vals.get('date')) or fields.Date.context_today(self)
        except ValueError:
            raise ValidationError(_('Enter a valid date.'))
        description = (vals.get('description') or '').strip()
        if not description:
            raise ValidationError(_('Enter a description.'))
        move = Move.create({
            'move_type': 'in_invoice' if kind == 'expense' else 'out_invoice',
            'partner_id': partner.id,
            'invoice_date': when,
            'date': when,
            'ref': description[:64] if kind == 'expense' else False,
            'drvo_client_token': token,
            'invoice_line_ids': [Command.create({
                'name': description,
                'quantity': 1,
                'price_unit': amount,
                'account_id': account.id,
                'tax_ids': [Command.clear()],
                'analytic_distribution': {str(project.account_id.id): 100},
            })],
        })
        if vals.get('post', True):
            move.action_post()
            if vals.get('paid'):
                journal = self.env['account.journal'].search(
                    [('type', '=', 'bank'), ('company_id', '=', self.env.company.id)], limit=1)
                if not journal:
                    raise UserError(_('No bank journal is configured.'))
                self.env['account.payment.register'].with_context(
                    active_model='account.move', active_ids=move.ids,
                ).create({'journal_id': journal.id, 'payment_date': when}).action_create_payments()
        return {'move_id': move.id, 'name': move.name, 'duplicate': False, 'state': move.state,
                'payment_state': move.payment_state}

    # ------------------------------------------------------------------ management adjustments
    @api.model
    def _adjustment_dict(self, adj):
        return {
            'id': adj.id, 'name': adj.name, 'date': fields.Date.to_string(adj.date),
            'project_id': adj.project_id.id, 'project': adj.project_id.name,
            'description': adj.description, 'amount': _r(adj.amount), 'type': adj.adjustment_type,
            'state': adj.state, 'created_by': adj.confirmed_by.name or adj.create_uid.name,
            'created_at': fields.Datetime.to_string(adj.confirmed_at or adj.create_date),
            'cancel_reason': adj.cancel_reason or '', 'cancelled_by': adj.cancelled_by.name or '',
        }

    @api.model
    def preview_adjustment(self, project_id, amount, date_from=None, date_to=None):
        self._require_management()
        project = self._projects(project_ids=[project_id])
        if not project:
            raise ValidationError(_('Choose a project.'))
        amount = float(amount or 0)
        row = self._project_row(project, self._figures(project, date_from, date_to)[project.id],
                                self._adjustments(project), self._perms())
        after = row['adjusted_profit'] - amount
        return {'before': row, 'amount': _r(amount), 'adjusted_profit': _r(after),
                'adjusted_margin': _margin(after, row['revenue'])}

    @api.model
    def list_adjustments(self, project_id=None):
        if not self.env['drvo.management.adjustment'].has_access('read'):
            raise AccessError(_('You cannot see management adjustments.'))
        domain = [('company_id', '=', self.env.company.id)]
        if project_id:
            domain.append(('project_id', '=', project_id))
        return [self._adjustment_dict(a) for a in self.env['drvo.management.adjustment'].search(domain)]

    @api.model
    def create_adjustment(self, vals):
        self._require_management()
        token = (vals.get('token') or '').strip()
        if not token or len(token) > 64:
            raise ValidationError(_('Missing submission token; reload the page and try again.'))
        Adj = self.env['drvo.management.adjustment']
        existing = Adj.search([('client_token', '=', token), ('company_id', '=', self.env.company.id)], limit=1)
        if existing:
            return {**self._adjustment_dict(existing), 'duplicate': True}
        project = self._projects(project_ids=[vals.get('project_id') or 0])
        if not project:
            raise ValidationError(_('Choose a project.'))
        description = (vals.get('description') or '').strip()
        if not description:
            raise ValidationError(_('Enter a description.'))
        try:
            amount = float(vals.get('amount') or 0)
        except (TypeError, ValueError):
            amount = 0.0
        if amount <= 0:
            raise ValidationError(_('Enter an amount greater than zero.'))
        same = Adj.search([('project_id', '=', project.id), ('state', '=', 'confirmed'),
                           ('amount', '=', amount), ('description', '=', description)], limit=1)
        if same and not vals.get('confirm_duplicate'):
            raise ValidationError(_('An identical confirmed adjustment already exists (%s). Cancel it first or change the details.',
                                    same.name))
        adj = Adj.create({
            'project_id': project.id, 'amount': amount, 'description': description,
            'date': vals.get('date') or fields.Date.context_today(self),
            'adjustment_type': vals.get('adjustment_type') or 'cost_allocation',
            'category': vals.get('category') or False, 'client_token': token,
        })
        return {**self._adjustment_dict(adj), 'duplicate': False}

    @api.model
    def cancel_adjustment(self, adjustment_id, reason):
        self._require_management()
        adj = self.env['drvo.management.adjustment'].browse(adjustment_id).exists()
        if not adj:
            raise ValidationError(_('Adjustment not found.'))
        adj.action_cancel(reason)
        return self._adjustment_dict(adj)

    # ------------------------------------------------------------------ permissions
    @api.model
    def _accountants(self):
        """Users whose only DRVO role is accountant: the only users management may configure."""
        role = self.env.ref(ROLE_ACCOUNTANT)
        fm = self.env.ref(ROLE_FM)
        users = self.env['res.users'].sudo().search([('all_group_ids', 'in', role.id), ('share', '=', False)])
        return users.filtered(lambda u: fm not in u.all_group_ids and not u._is_admin() and u != self.env.user)

    @api.model
    def get_permissions(self):
        self._require_management()
        projects = self._projects()
        users = []
        for user in self._accountants():
            groups = user.all_group_ids
            users.append({
                'id': user.id, 'name': user.name, 'login': user.login,
                'permissions': {k: self.env.ref(x) in groups for k, x in PERMISSIONS.items()},
                'project_ids': projects.filtered(lambda p, u=user: u in p.allowed_internal_user_ids).ids,
            })
        logs = self.env['drvo.permission.log'].search([('company_id', '=', self.env.company.id)], limit=20)
        return {
            'users': users,
            'projects': [{'id': p.id, 'name': p.name, 'code': p.drvo_code or ''} for p in projects],
            'log': [{'date': fields.Datetime.to_string(l.create_date), 'by': l.changed_by.name,
                     'user': l.user_id.name, 'summary': l.summary} for l in logs],
        }

    @api.model
    def set_accountant_permissions(self, user_id, permissions, project_ids):
        """Grant or revoke the whitelisted DRVO permissions and project assignments of one accountant.

        Elevated rights are used only for the two writes below, and only after checking that the caller
        is management, the target is a plain accountant (not management, not an administrator, not the
        caller), the permission keys are whitelisted and the projects are visible to the caller.
        """
        self._require_management()
        target = self._accountants().filtered(lambda u: u.id == user_id)
        if not target:
            raise AccessError(_('You can only change the permissions of accountants.'))
        if isinstance(permissions, (list, tuple)):
            # a list means "exactly these are granted"
            permissions = {key: key in permissions for key in PERMISSIONS}
        permissions = permissions or {}
        unknown = set(permissions) - set(PERMISSIONS)
        if unknown:
            raise AccessError(_('Unknown permission.'))
        visible = self._projects()
        wanted_projects = visible.filtered(lambda p: p.id in set(project_ids or []))
        before = target.all_group_ids
        commands, changes = [], []
        for key, xmlid in PERMISSIONS.items():
            if key not in permissions:
                continue
            group = self.env.ref(xmlid)
            on = bool(permissions[key])
            if on and group not in before:
                commands.append(Command.link(group.id))
                changes.append(f'+{key}')
            elif not on and group in target.group_ids:
                commands.append(Command.unlink(group.id))
                changes.append(f'-{key}')
        if commands:
            target.sudo().write({'group_ids': commands})
        for project in visible:
            assigned = target in project.allowed_internal_user_ids
            if project in wanted_projects and not assigned:
                project.sudo().write({'allowed_internal_user_ids': [Command.link(target.id)],
                                      'privacy_visibility': 'followers'})
                changes.append(f'+project:{project.drvo_code or project.id}')
            elif project not in wanted_projects and assigned:
                project.sudo().write({'allowed_internal_user_ids': [Command.unlink(target.id)]})
                changes.append(f'-project:{project.drvo_code or project.id}')
        if changes:
            self.env['drvo.permission.log'].sudo().create({
                'changed_by': self.env.uid, 'user_id': target.id, 'summary': ', '.join(changes),
                'company_id': self.env.company.id,
            })
        return {'changed': changes}
