"""Acceptance tests for the DRVO finance sales preview (TEST-001 .. TEST-030 where automatable).

They run on a database where drvo_finance_demo is installed, against the seeded scenario:
PRJ-001 15,000,000 / 8,000,000, consolidated 29,500,000 / 17,200,000.
"""
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged

from odoo.addons.drvo_finance_demo.models.loader import TRANSACTIONS


@tagged('post_install', '-at_install', 'drvo_finance')
class TestSalesPreview(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = lambda x: cls.env.ref(f'drvo_finance_demo.{x}')  # noqa: E731
        cls.accountant, cls.fm, cls.mgmt = ref('u_accountant'), ref('u_fm'), ref('u_management')
        cls.p1, cls.p2, cls.p3 = ref('project_prj_001'), ref('project_prj_002'), ref('project_prj_003')
        cls.S = cls.env['drvo.finance.service']
        cls.period = {'date_from': '2026-01-01', 'date_to': '2026-12-31'}

    def svc(self, user):
        return self.S.with_user(user).with_company(user.company_id)

    def row(self, user, project):
        return next(p for p in self.svc(user).get_dashboard(**self.period)['projects'] if p['id'] == project.id)

    def adjust(self, amount=2000000, token='TEST-ADJ-1', project=None):
        return self.svc(self.mgmt).create_adjustment({
            'project_id': (project or self.p1).id, 'amount': amount, 'token': token,
            'description': 'تخصيص تكاليف الإدارة للمشروع', 'adjustment_type': 'cost_allocation', 'date': '2026-12-31'})

    # ---------------------------------------------------------------- figures
    def test_001_to_005_seeded_figures(self):
        row = self.row(self.mgmt, self.p1)
        self.assertEqual(row['revenue'], 15000000)            # TEST-001
        self.assertEqual(row['expenses'], 8000000)            # TEST-002
        self.assertEqual(row['profit'], 7000000)              # TEST-003
        self.assertEqual(row['margin'], 46.67)                # TEST-004
        totals = self.svc(self.mgmt).get_dashboard(**self.period)['totals']
        self.assertEqual(totals['profit'], 12300000)          # TEST-005
        self.assertEqual((totals['revenue'], totals['expenses']), (29500000, 17200000))
        split = {r['name']: r['amount'] for r in self.svc(self.mgmt).get_project(self.p1.id, **self.period)['expense_split']}
        self.assertEqual(sorted(split.values()), [400000, 600000, 800000, 1200000, 1800000, 3200000])

    def test_006_to_009_management_adjustment(self):
        moves, lines = self.env['account.move'].search_count([]), self.env['account.move.line'].search_count([])
        preview = self.svc(self.mgmt).preview_adjustment(self.p1.id, 2000000, **self.period)
        self.assertEqual((preview['adjusted_profit'], preview['adjusted_margin']), (5000000, 33.33))
        self.adjust()
        row = self.row(self.mgmt, self.p1)
        self.assertEqual(row['adjusted_profit'], 5000000)     # TEST-006
        self.assertEqual(row['adjusted_margin'], 33.33)       # TEST-007
        self.assertEqual(row['adjusted_cost'], 10000000)
        self.assertEqual(row['profit'], 7000000)
        totals = self.svc(self.mgmt).get_dashboard(**self.period)['totals']
        self.assertEqual(totals['adjusted_profit'], 10300000)  # TEST-008
        self.env.invalidate_all()
        self.assertEqual(self.env['account.move'].search_count([]), moves)       # TEST-009
        self.assertEqual(self.env['account.move.line'].search_count([]), lines)

    def test_010_011_accountant_cannot_see_adjustments(self):
        adj = self.env['drvo.management.adjustment'].browse(self.adjust()['id'])
        for user in (self.accountant, self.fm):
            Adj = self.env['drvo.management.adjustment'].with_user(user)
            with self.assertRaises(AccessError):
                Adj.search([])
            with self.assertRaises(AccessError):
                adj.with_user(user).read(['amount'])
            with self.assertRaises(AccessError):
                Adj.read_group([], [], ['amount:sum'])
            with self.assertRaises(AccessError):
                self.svc(user).list_adjustments()
            row = self.row(user, self.p1)
            self.assertEqual(row['profit'], 7000000)          # TEST-011
            self.assertNotIn('adjustments', row)
            self.assertNotIn('adjusted_profit', row)
            self.assertNotIn('adjusted_profit', self.svc(user).get_dashboard(**self.period)['totals'])

    def test_012_permission_changes_take_effect(self):
        acc = self.svc(self.accountant)
        with self.assertRaises(AccessError):
            acc.get_project(self.p3.id)
        self.svc(self.mgmt).set_accountant_permissions(
            self.accountant.id, ['view_transactions', 'create_expense', 'create_revenue', 'view_reports'],
            [self.p1.id, self.p2.id, self.p3.id])
        self.env.invalidate_all()
        self.assertEqual(acc.get_project(self.p3.id)['project']['code'], 'PRJ-003')
        self.assertTrue(acc.get_context()['permissions']['create_revenue'])
        self.assertNotIn('profit', acc.get_project(self.p1.id)['project'])   # view_profitability revoked
        self.assertTrue(self.env['drvo.permission.log'].search_count([('user_id', '=', self.accountant.id)]))
        # escalation: an accountant cannot grant himself anything
        with self.assertRaises(AccessError):
            acc.set_accountant_permissions(self.accountant.id, ['view_adjustments'], [self.p3.id])
        # management cannot turn a non-accountant into anything through this screen
        with self.assertRaises((AccessError, ValidationError, UserError)):
            self.svc(self.mgmt).set_accountant_permissions(self.fm.id, ['view_reports'], [])

    def _expense(self, token, amount=100000, paid=False, user=None):
        opts = self.svc(self.mgmt).get_entry_options()
        return self.svc(user or self.accountant).create_transaction({
            'kind': 'expense', 'project_id': self.p1.id, 'account_id': opts['expense_accounts'][0]['id'],
            'partner_id': opts['vendors'][0]['id'], 'amount': amount, 'date': '2026-12-15',
            'description': 'اختبار مصروف', 'paid': paid, 'token': token})

    def test_013_014_015_quick_entry(self):
        before = self.row(self.mgmt, self.p1)
        self._expense('TEST-QE-1', paid=True)
        after = self.row(self.mgmt, self.p1)
        self.assertEqual(after['expenses'], before['expenses'] + 100000)          # TEST-013
        self.assertEqual(after['profit'], before['profit'] - 100000)
        self.assertEqual(after['paid'], before['paid'] + 100000)
        self.assertEqual(after['revenue'], before['revenue'])                    # TEST-014 payment adds no cost/revenue
        again = self._expense('TEST-QE-1', paid=True)                             # TEST-015
        self.assertTrue(again['duplicate'])
        self.assertEqual(self.row(self.mgmt, self.p1)['expenses'], after['expenses'])
        first = self.adjust(token='TEST-ADJ-DUP')
        second = self.adjust(token='TEST-ADJ-DUP')
        self.assertEqual(first['id'], second['id'])
        with self.assertRaises(ValidationError):                                  # same adjustment, new token
            self.adjust(token='TEST-ADJ-DUP-2')
        with self.assertRaises(AccessError):                                      # revenue not granted
            self.svc(self.accountant).create_transaction({'kind': 'revenue', 'project_id': self.p1.id, 'token': 'X'})

    def test_016_017_filters(self):
        acc = self.svc(self.accountant)
        self.assertEqual({p['code'] for p in acc.get_context()['projects']}, {'PRJ-001', 'PRJ-002'})   # TEST-016
        self.assertEqual(set(self.env['project.project'].with_user(self.accountant).search([]).mapped('drvo_code')),
                         {'PRJ-001', 'PRJ-002'})
        lines = acc.get_lines(**self.period, limit=500)['lines']
        self.assertTrue(lines and all(line['project_id'] in (self.p1.id, self.p2.id) for line in lines))
        with self.assertRaises(AccessError):
            acc.get_lines(project_id=self.p3.id, **self.period)
        self.assertEqual(acc.get_dashboard(**self.period)['totals']['revenue'], 23500000)
        h1 = self.svc(self.mgmt).get_dashboard(date_from='2026-01-01', date_to='2026-06-30')['totals']  # TEST-017
        h2 = self.svc(self.mgmt).get_dashboard(date_from='2026-07-01', date_to='2026-12-31')['totals']
        self.assertEqual(h1['revenue'] + h2['revenue'], 29500000)
        self.assertEqual(h1['expenses'] + h2['expenses'], 17200000)
        report = self.svc(self.mgmt).get_report('project_summary', date_from='2026-01-01', date_to='2026-06-30')
        self.assertEqual(sum(p['revenue'] for p in report['projects']), h1['revenue'])

    def test_019_direct_access_is_refused(self):
        adj_id = self.adjust()['id']
        p3_lines = self.env['account.analytic.line'].search([('account_id', '=', self.p3.account_id.id)])
        with self.assertRaises(AccessError):
            self.env['drvo.management.adjustment'].with_user(self.accountant).browse(adj_id).read(['amount'])
        with self.assertRaises((AccessError, UserError)):
            self.env['drvo.management.adjustment'].with_user(self.accountant).browse(adj_id).export_data(['amount'])
        with self.assertRaises(AccessError):
            self.svc(self.accountant).get_project(self.p3.id)
        with self.assertRaises(AccessError):
            self.svc(self.accountant).preview_adjustment(self.p1.id, 1)
        with self.assertRaises(AccessError):
            self.svc(self.accountant).get_permissions()
        with self.assertRaises(AccessError):
            self.svc(self.fm).create_adjustment({'project_id': self.p1.id, 'amount': 1, 'token': 'FM', 'description': 'x'})
        self.assertTrue(p3_lines)
        with self.assertRaises(AccessError):
            self.env['project.project'].with_user(self.accountant).browse(self.p3.id).read(['name'])

    def test_021_all_demo_moves_balance(self):
        moves = self.env['account.move'].search([('drvo_client_token', '=like', 'DEMO-%')])
        self.assertEqual(len(moves), len(TRANSACTIONS) + 1)   # every seeded document plus the opening entry
        for move in moves:
            self.assertEqual(move.state, 'posted')
            self.assertAlmostEqual(sum(move.line_ids.mapped('debit')), sum(move.line_ids.mapped('credit')), 2)
        payments = self.env['account.payment'].search([])
        self.assertTrue(all(p.move_id.state == 'posted' for p in payments))

    def test_024_no_outgoing_mail(self):
        self.assertTrue(self.env['ir.config_parameter'].sudo().get_bool('drvo_finance.demo_mode'))
        self.assertFalse(self.env['ir.mail_server'].search([]))
        cron = self.env.ref('mail.ir_cron_mail_scheduler_action', raise_if_not_found=False)
        self.assertFalse(cron and cron.active)
        msg = self.env['ir.mail_server']._build_email__('a@example.com', ['b@example.com'], 'x', 'y')
        self.assertTrue(self.env['ir.mail_server'].send_email(msg))   # suppressed, no network
        with self.assertRaises(ConnectionRefusedError):
            self.env['ir.mail_server'].connect(smtp_server='localhost', smtp_port=25)

    def test_026_reload_does_not_duplicate(self):
        models = ('account.move', 'res.partner', 'project.project', 'res.users', 'account.analytic.line', 'account.account')
        before = [self.env[m].search_count([]) for m in models]
        self.env['drvo.finance.demo.loader'].load()
        self.env['drvo.finance.demo.loader'].load()
        self.assertEqual([self.env[m].search_count([]) for m in models], before)
        self.assertEqual(self.row(self.mgmt, self.p1)['revenue'], 15000000)

    def test_028_consistent_across_views(self):
        self.adjust()
        s = self.svc(self.mgmt)
        dash = self.row(self.mgmt, self.p1)
        proj = s.get_project(self.p1.id, **self.period)['project']
        report = next(p for p in s.get_report('project_summary', **self.period)['projects'] if p['id'] == self.p1.id)
        for key in ('revenue', 'expenses', 'profit', 'margin', 'adjustments', 'adjusted_profit', 'adjusted_margin'):
            self.assertEqual(dash[key], proj[key], key)
            self.assertEqual(dash[key], report[key], key)
        ie = s.get_report('income_expense', **self.period)
        self.assertEqual(sum(r['amount'] for r in ie['income']), 29500000)
        self.assertEqual(sum(r['amount'] for r in ie['expense']), 17200000)
        tb = s.get_report('trial_balance', **self.period)['rows']
        self.assertAlmostEqual(sum(r['debit'] for r in tb), sum(r['credit'] for r in tb), 2)

    def test_029_invalid_values_are_explained(self):
        s = self.svc(self.mgmt)
        with self.assertRaises(ValidationError):
            self.adjust(amount=0, token='T0')
        with self.assertRaises(ValidationError):
            self.adjust(amount=-5, token='T1')
        with self.assertRaises(ValidationError):
            s.create_adjustment({'project_id': self.p1.id, 'amount': 10, 'token': 'T2', 'description': '  '})
        with self.assertRaises(ValidationError):
            s.create_transaction({'kind': 'expense', 'project_id': self.p1.id, 'amount': 'abc', 'token': 'T3'})
        with self.assertRaises(ValidationError):
            s.create_transaction({'kind': 'other', 'token': 'T4'})
        adj = self.env['drvo.management.adjustment'].browse(self.adjust(token='T5')['id'])
        with self.assertRaises(UserError):
            s.cancel_adjustment(adj.id, '')
        s.cancel_adjustment(adj.id, 'اختبار')
        self.assertEqual(adj.state, 'cancelled')
        self.assertEqual(self.row(self.mgmt, self.p1)['adjusted_profit'], 7000000)
        with self.assertRaises(UserError):
            adj.with_user(self.mgmt).unlink()

    def test_031_no_public_signup(self):
        self.assertEqual(self.env['res.users']._get_signup_invitation_scope(), 'b2b')
