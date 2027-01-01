"""Idempotent loader for the DRVO Finance sales preview.

Everything goes through the ORM and Odoo's own accounting methods (create, action_post, the payment
register wizard). Each record is keyed by an external id or a client token, so loading twice creates
nothing new. All amounts are tax-free on purpose so that the approved scenario is exact.
"""
import logging

from odoo import api, fields, models
from odoo.fields import Command

_logger = logging.getLogger(__name__)

MODULE = 'drvo_finance_demo'
COMPANY_NAME = 'شركة الأفق للتطوير والمقاولات'
YEAR = 2026

INCOME_ACCOUNT = ('500800', 'إيرادات عقود المشروعات')
EXPENSE_ACCOUNTS = {
    'materials': ('401001', 'مواد ومستلزمات'),
    'labor': ('401002', 'أجور وعمالة مباشرة'),
    'subcontractors': ('401003', 'مقاولو الباطن'),
    'equipment': ('401004', 'إيجار معدات'),
    'transport': ('401005', 'نقل وشحن'),
    'operating': ('401006', 'مصروفات تشغيل المشروع'),
}

CUSTOMERS = {
    'c_marsa': ('شركة المرسى للاستثمار العقاري', 'marsa'),
    'c_nakheel': ('مجموعة النخيل السكنية', 'nakheel'),
    'c_ofoq': ('الأفق للمكاتب الإدارية', 'ofoq'),
}
VENDORS = {
    'v_steel': ('شركة الحديد والصلب المتحدة', 'steel'),
    'v_cement': ('مصنع أسمنت الوادي', 'cement'),
    'v_labor': ('مؤسسة الأيدي الماهرة للعمالة', 'labor'),
    'v_mep': ('شركة النور للأعمال الكهروميكانيكية', 'mep'),
    'v_equip': ('الشركة الحديثة لتأجير المعدات', 'equipment'),
    'v_trans': ('شركة الطريق للنقل والشحن', 'transport'),
    'v_ops': ('خدمات المواقع المتكاملة', 'siteservices'),
}

PROJECTS = [
    ('PRJ-001', 'أبراج المرسى', 'c_marsa'),
    ('PRJ-002', 'مجمع النخيل', 'c_nakheel'),
    ('PRJ-003', 'مكاتب الأفق', 'c_ofoq'),
]

# (token, project, kind, partner, category, date, amount, label, paid_amount or None, payment date)
TRANSACTIONS = [
    # PRJ-001 أبراج المرسى — revenue 15,000,000
    ('P1-INV-1', 'PRJ-001', 'revenue', 'c_marsa', None, '02-15', 4500000, 'مستخلص رقم 1 - أعمال الأساسات', 4500000, '03-10'),
    ('P1-INV-2', 'PRJ-001', 'revenue', 'c_marsa', None, '05-20', 4500000, 'مستخلص رقم 2 - الهيكل الخرساني', 4500000, '06-15'),
    ('P1-INV-3', 'PRJ-001', 'revenue', 'c_marsa', None, '08-25', 3750000, 'مستخلص رقم 3 - أعمال التشطيبات', 2000000, '09-30'),
    ('P1-INV-4', 'PRJ-001', 'revenue', 'c_marsa', None, '11-20', 2250000, 'مستخلص رقم 4 - الأعمال الكهروميكانيكية', None, None),
    # PRJ-001 — expenses 8,000,000
    ('P1-BILL-1', 'PRJ-001', 'expense', 'v_steel', 'materials', '02-05', 1400000, 'حديد تسليح للأساسات', 1400000, '02-25'),
    ('P1-BILL-2', 'PRJ-001', 'expense', 'v_cement', 'materials', '03-12', 900000, 'أسمنت وخرسانة جاهزة', 900000, '04-05'),
    ('P1-BILL-3', 'PRJ-001', 'expense', 'v_steel', 'materials', '07-08', 900000, 'حديد تسليح للأدوار العليا', 400000, '08-01'),
    ('P1-BILL-4', 'PRJ-001', 'expense', 'v_labor', 'labor', '03-31', 600000, 'أجور عمالة الربع الأول', 600000, '04-10'),
    ('P1-BILL-5', 'PRJ-001', 'expense', 'v_labor', 'labor', '06-30', 600000, 'أجور عمالة الربع الثاني', 600000, '07-10'),
    ('P1-BILL-6', 'PRJ-001', 'expense', 'v_labor', 'labor', '09-30', 600000, 'أجور عمالة الربع الثالث', None, None),
    ('P1-BILL-7', 'PRJ-001', 'expense', 'v_mep', 'subcontractors', '06-18', 700000, 'أعمال كهرباء وسباكة - دفعة 1', 700000, '07-05'),
    ('P1-BILL-8', 'PRJ-001', 'expense', 'v_mep', 'subcontractors', '10-22', 500000, 'أعمال كهرباء وسباكة - دفعة 2', None, None),
    ('P1-BILL-9', 'PRJ-001', 'expense', 'v_equip', 'equipment', '04-10', 450000, 'إيجار رافعة برجية', 450000, '04-30'),
    ('P1-BILL-10', 'PRJ-001', 'expense', 'v_equip', 'equipment', '08-14', 350000, 'إيجار معدات خلط وصب', 350000, '09-01'),
    ('P1-BILL-11', 'PRJ-001', 'expense', 'v_trans', 'transport', '03-20', 220000, 'نقل مواد للموقع', 220000, '04-02'),
    ('P1-BILL-12', 'PRJ-001', 'expense', 'v_trans', 'transport', '09-05', 180000, 'نقل ومخلفات', 180000, '09-20'),
    ('P1-BILL-13', 'PRJ-001', 'expense', 'v_ops', 'operating', '05-28', 300000, 'حراسة ومرافق الموقع', 300000, '06-10'),
    ('P1-BILL-14', 'PRJ-001', 'expense', 'v_ops', 'operating', '11-26', 300000, 'تشغيل وصيانة الموقع', None, None),
    # PRJ-002 مجمع النخيل — revenue 8,500,000 / expenses 5,200,000
    ('P2-INV-1', 'PRJ-002', 'revenue', 'c_nakheel', None, '04-15', 3000000, 'مستخلص رقم 1 - أعمال الحفر والأساسات', 3000000, '05-05'),
    ('P2-INV-2', 'PRJ-002', 'revenue', 'c_nakheel', None, '07-20', 3000000, 'مستخلص رقم 2 - الهيكل الخرساني', 3000000, '08-12'),
    ('P2-INV-3', 'PRJ-002', 'revenue', 'c_nakheel', None, '10-25', 2500000, 'مستخلص رقم 3 - المباني والتشطيبات', 1000000, '11-30'),
    ('P2-BILL-1', 'PRJ-002', 'expense', 'v_cement', 'materials', '04-02', 1200000, 'أسمنت وطوب', 1200000, '04-20'),
    ('P2-BILL-2', 'PRJ-002', 'expense', 'v_steel', 'materials', '08-10', 900000, 'حديد تسليح', 900000, '08-28'),
    ('P2-BILL-3', 'PRJ-002', 'expense', 'v_labor', 'labor', '05-31', 600000, 'أجور عمالة - دفعة 1', 600000, '06-10'),
    ('P2-BILL-4', 'PRJ-002', 'expense', 'v_labor', 'labor', '09-30', 600000, 'أجور عمالة - دفعة 2', 600000, '10-10'),
    ('P2-BILL-5', 'PRJ-002', 'expense', 'v_mep', 'subcontractors', '07-15', 900000, 'أعمال كهروميكانيكية', 500000, '08-05'),
    ('P2-BILL-6', 'PRJ-002', 'expense', 'v_equip', 'equipment', '06-05', 500000, 'إيجار معدات', 500000, '06-25'),
    ('P2-BILL-7', 'PRJ-002', 'expense', 'v_trans', 'transport', '05-12', 200000, 'نقل مواد', 200000, '05-30'),
    ('P2-BILL-8', 'PRJ-002', 'expense', 'v_ops', 'operating', '10-28', 300000, 'مصروفات تشغيل الموقع', None, None),
    # PRJ-003 مكاتب الأفق — revenue 6,000,000 / expenses 4,000,000
    ('P3-INV-1', 'PRJ-003', 'revenue', 'c_ofoq', None, '06-10', 3500000, 'مستخلص رقم 1 - الهيكل والتشطيب الخارجي', 3500000, '07-01'),
    ('P3-INV-2', 'PRJ-003', 'revenue', 'c_ofoq', None, '11-10', 2500000, 'مستخلص رقم 2 - التشطيبات الداخلية', None, None),
    ('P3-BILL-1', 'PRJ-003', 'expense', 'v_steel', 'materials', '05-15', 1000000, 'حديد ومواد إنشائية', 1000000, '06-01'),
    ('P3-BILL-2', 'PRJ-003', 'expense', 'v_cement', 'materials', '09-12', 600000, 'مواد تشطيب', 600000, '10-01'),
    ('P3-BILL-3', 'PRJ-003', 'expense', 'v_labor', 'labor', '06-30', 450000, 'أجور عمالة - دفعة 1', 450000, '07-10'),
    ('P3-BILL-4', 'PRJ-003', 'expense', 'v_labor', 'labor', '10-31', 450000, 'أجور عمالة - دفعة 2', None, None),
    ('P3-BILL-5', 'PRJ-003', 'expense', 'v_mep', 'subcontractors', '08-20', 800000, 'أعمال تكييف وكهرباء', 800000, '09-10'),
    ('P3-BILL-6', 'PRJ-003', 'expense', 'v_equip', 'equipment', '07-07', 300000, 'إيجار سقالات ومعدات', 300000, '07-25'),
    ('P3-BILL-7', 'PRJ-003', 'expense', 'v_trans', 'transport', '06-22', 150000, 'نقل مواد', 150000, '07-05'),
    ('P3-BILL-8', 'PRJ-003', 'expense', 'v_ops', 'operating', '11-15', 250000, 'مصروفات تشغيل الموقع', 250000, '11-30'),
]

OPENING_CAPITAL = 5000000
OPENING_CASH = 500000  # part of the capital kept in the cash box
CASH_PAID = {'P1-BILL-11', 'P3-BILL-7'}  # small bills settled from the cash journal

USERS = [
    # key, name, login, role group, extra DRVO permissions, assigned projects
    ('u_accountant', 'أحمد محمود', 'ahmed.mahmoud@demo.drvotech.com', 'group_drvo_accountant',
     ['group_perm_view_transactions', 'group_perm_create_expense', 'group_perm_view_reports',
      'group_perm_view_profitability'], ['PRJ-001', 'PRJ-002']),
    ('u_fm', 'محمد خالد', 'mohamed.khaled@demo.drvotech.com', 'group_drvo_financial_manager', [], []),
    ('u_management', 'طارق سعد', 'tarek.saad@demo.drvotech.com', 'group_drvo_management', [], []),
]


class DrvoFinanceDemoLoader(models.AbstractModel):
    _name = 'drvo.finance.demo.loader'
    _description = 'DRVO finance demo data loader'

    # ------------------------------------------------------------------ helpers
    def _xmlid_record(self, name, model):
        return self.env.ref(f'{MODULE}.{name}', raise_if_not_found=False)

    def _bind(self, name, record):
        self.env['ir.model.data'].create({
            'module': MODULE, 'name': name, 'model': record._name, 'res_id': record.id, 'noupdate': True,
        })
        return record

    def _get_or_create(self, name, model, vals):
        record = self._xmlid_record(name, model)
        if record:
            return record
        return self._bind(name, self.env[model].create(vals))

    @staticmethod
    def _date(md):
        return fields.Date.to_date(f'{YEAR}-{md}')

    # ------------------------------------------------------------------ steps
    def _setup_company(self):
        company = self.env.company
        egp = self.env.ref('base.EGP')
        if not egp.active:
            egp.active = True
        egypt = self.env.ref('base.eg')
        if company.name != COMPANY_NAME:
            company.write({'name': COMPANY_NAME})
        company.partner_id.write({'country_id': egypt.id, 'city': 'القاهرة', 'email': 'finance@example.com'})
        if company.chart_template != 'eg':
            self.env['account.chart.template'].try_loading('eg', company, install_demo=False)
        # When account is installed in the same run, it schedules the generic chart for the end of the
        # registry load (the company had no country yet). The Egyptian chart is now loaded, so drop that.
        if hasattr(self.env.registry, '_auto_install_template'):
            del self.env.registry._auto_install_template
        if company.currency_id != egp:
            company.currency_id = egp
        return company

    def _accounts(self, company):
        Account = self.env['account.account']
        accounts = {}

        def ensure(key, code, name, account_type):
            record = self._xmlid_record(f'account_{key}', 'account.account')
            if not record:
                record = Account.search([('code', '=', code), ('company_ids', 'in', company.id)], limit=1)
                if not record:
                    record = Account.create({'code': code, 'name': name, 'account_type': account_type,
                                             'company_ids': [Command.link(company.id)], 'drvo_quick_entry': True})
                self._bind(f'account_{key}', record)
            return record

        accounts['income'] = ensure('income', *INCOME_ACCOUNT, 'income')
        for key, (code, name) in EXPENSE_ACCOUNTS.items():
            accounts[key] = ensure(key, code, name, 'expense_direct_cost')
        return accounts

    def _partners(self):
        partners = {}
        for key, (name, slug) in CUSTOMERS.items():
            partners[key] = self._get_or_create(key, 'res.partner', {
                'name': name, 'is_company': True, 'email': f'{slug}@example.com', 'customer_rank': 1,
                'country_id': self.env.ref('base.eg').id, 'city': 'القاهرة'})
        for key, (name, slug) in VENDORS.items():
            partners[key] = self._get_or_create(key, 'res.partner', {
                'name': name, 'is_company': True, 'email': f'{slug}@example.com', 'supplier_rank': 1,
                'country_id': self.env.ref('base.eg').id, 'city': 'القاهرة'})
        return partners

    def _projects(self, partners, company):
        projects = {}
        for code, name, customer in PROJECTS:
            key = 'project_' + code.lower().replace('-', '_')
            project = self._xmlid_record(key, 'project.project')
            if not project:
                project = self._bind(key, self.env['project.project'].create({
                    'name': name, 'drvo_code': code, 'partner_id': partners[customer].id,
                    'company_id': company.id, 'privacy_visibility': 'followers',
                    'date_start': self._date('01-01'),
                }))
            if not project.account_id:
                project._create_analytic_account()
                project.account_id.write({'code': code, 'partner_id': partners[customer].id})
            projects[code] = project
        return projects

    def _journals(self, company):
        Journal = self.env['account.journal']
        bank = Journal.search([('type', '=', 'bank'), ('company_id', '=', company.id)], limit=1)
        cash = Journal.search([('type', '=', 'cash'), ('company_id', '=', company.id)], limit=1)
        if not cash:
            cash = self._get_or_create('journal_cash', 'account.journal', {
                'name': 'الخزينة', 'type': 'cash', 'code': 'CSH1', 'company_id': company.id})
        misc = Journal.search([('type', '=', 'general'), ('company_id', '=', company.id)], limit=1)
        # Payments go straight to the journal's bank or cash account (native setting, no bank statements in the demo).
        for journal in bank | cash:
            lines = journal.inbound_payment_method_line_ids | journal.outbound_payment_method_line_ids
            lines.filtered(lambda l: l.payment_account_id != journal.default_account_id).write(
                {'payment_account_id': journal.default_account_id.id})
        return bank, cash, misc

    def _opening_capital(self, company, bank, cash, misc):
        Move = self.env['account.move']
        if Move.search_count([('drvo_client_token', '=', 'DEMO-OPENING'), ('company_id', '=', company.id)]):
            return
        capital = self.env['account.account'].search(
            [('code', '=', '601000'), ('company_ids', 'in', company.id)], limit=1) or self.env['account.account'].search(
            [('account_type', '=', 'equity'), ('company_ids', 'in', company.id)], limit=1)
        move = Move.create({
            'move_type': 'entry', 'journal_id': misc.id, 'date': self._date('01-01'),
            'ref': 'رأس المال الافتتاحي', 'drvo_client_token': 'DEMO-OPENING',
            'line_ids': [
                Command.create({'name': 'إيداع رأس المال بالبنك', 'account_id': bank.default_account_id.id,
                                'debit': OPENING_CAPITAL - OPENING_CASH, 'credit': 0}),
                Command.create({'name': 'رصيد الخزينة الافتتاحي', 'account_id': cash.default_account_id.id,
                                'debit': OPENING_CASH, 'credit': 0}),
                Command.create({'name': 'رأس المال', 'account_id': capital.id, 'debit': 0, 'credit': OPENING_CAPITAL}),
            ],
        })
        move.action_post()

    def _transactions(self, company, accounts, partners, projects, bank, cash):
        Move = self.env['account.move']
        for key, project_code, kind, partner_key, category, md, amount, label, paid, paid_md in TRANSACTIONS:
            token = f'DEMO-{key}'
            move = Move.search([('drvo_client_token', '=', token), ('company_id', '=', company.id)], limit=1)
            project = projects[project_code]
            if not move:
                account = accounts['income'] if kind == 'revenue' else accounts[category]
                move = Move.create({
                    'move_type': 'out_invoice' if kind == 'revenue' else 'in_invoice',
                    'partner_id': partners[partner_key].id,
                    'invoice_date': self._date(md), 'date': self._date(md),
                    'ref': label if kind == 'expense' else f'{project_code} - {label}',
                    'drvo_client_token': token,
                    'invoice_line_ids': [Command.create({
                        'name': label, 'quantity': 1, 'price_unit': amount, 'account_id': account.id,
                        'tax_ids': [Command.clear()],
                        'analytic_distribution': {str(project.account_id.id): 100},
                    })],
                })
            if move.state == 'draft':
                move.action_post()
            if paid and move.payment_state == 'not_paid':
                self.env['account.payment.register'].with_context(
                    active_model='account.move', active_ids=move.ids,
                ).create({'journal_id': (cash if key in CASH_PAID else bank).id, 'payment_date': self._date(paid_md), 'amount': paid,
                          'payment_difference_handling': 'open'}).action_create_payments()

    def _users(self, projects, company):
        Users = self.env['res.users'].with_context(no_reset_password=True)
        users = {}
        for key, name, login, role, perms, project_codes in USERS:
            user = self._xmlid_record(key, 'res.users')
            groups = [self.env.ref('base.group_user').id, self.env.ref(f'drvo_project_finance.{role}').id]
            groups += [self.env.ref(f'drvo_project_finance.{p}').id for p in perms]
            if not user:
                user = Users.search([('login', '=', login)], limit=1)
                if not user:
                    user = Users.create({
                        'name': name, 'login': login, 'email': login.replace('@demo.drvotech.com', '@example.com'),
                        'lang': 'ar_001' if self.env['res.lang']._lang_get('ar_001') else 'en_US',
                        'tz': 'Africa/Cairo', 'company_id': company.id, 'company_ids': [Command.set(company.ids)],
                        'group_ids': [Command.set(groups)], 'notification_type': 'inbox',
                    })
                self._bind(key, user)
            home = self.env.ref('drvo_finance_workspace.action_drvo_finance_workspace', raise_if_not_found=False)
            if home and user.action_id != home:
                user.action_id = home.id
            for code in project_codes:
                if user not in projects[code].allowed_internal_user_ids:
                    projects[code].allowed_internal_user_ids = [Command.link(user.id)]
            users[key] = user
        return users

    def _settings(self):
        icp = self.env['ir.config_parameter'].sudo()
        icp.set_bool('drvo_finance.demo_mode', True)
        icp.set_str('drvo_finance.default_date_from', f'{YEAR}-01-01')
        icp.set_str('drvo_finance.default_date_to', f'{YEAR}-12-31')
        # Accounts are created by us only: no public sign-up page on the demo.
        icp.set_str('auth_signup.invitation_scope', 'b2b')
        # No outgoing mail from the demo database.
        for xmlid in ('mail.ir_cron_mail_scheduler_action', 'mail.ir_cron_mail_gateway_action'):
            cron = self.env.ref(xmlid, raise_if_not_found=False)
            if cron and cron.active:
                cron.active = False
        self.env['ir.mail_server'].search([]).write({'active': False})

    @api.model
    def apply_settings(self):
        """Re-applied on every upgrade of the module (data/demo_settings.xml); changes no financial data."""
        self.sudo()._settings()
        return True

    # ------------------------------------------------------------------ entry point
    @api.model
    def load(self):
        env = self.with_context(tracking_disable=True, mail_create_nolog=True, mail_notrack=True).sudo()
        company = env._setup_company()
        accounts = env._accounts(company)
        partners = env._partners()
        projects = env._projects(partners, company)
        bank, cash, misc = env._journals(company)
        env._opening_capital(company, bank, cash, misc)
        env._transactions(company, accounts, partners, projects, bank, cash)
        env._users(projects, company)
        env._settings()
        _logger.info('DRVO finance demo data loaded for company %s', company.name)
        return True
