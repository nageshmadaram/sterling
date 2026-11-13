"""Stdlib-only contract test for the isolated stacked-broker review workflow."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
WORKFLOW=ROOT/'.github/workflows/broker-review-qa.yml'


class BrokerReviewWorkflowTest(unittest.TestCase):
    def test_supports_stacked_review_branches_without_changing_main_ci(self):
        src=WORKFLOW.read_text()
        for marker in ("name: Broker Review QA",'  push:',
                       '  pull_request:',"      - 'feat/broker-*'",
                       "      - 'security/broker-*'", "      - 'ci/broker-*'"):
            self.assertIn(marker,src)
        main=(ROOT/'.github/workflows/ci.yml').read_text()
        self.assertIn('branches: [main]',main)

    def test_runs_backend_grants_and_owner_regressions(self):
        src=WORKFLOW.read_text()
        for required in ('test_kite_active_switch_grant.py',
                         'test_kite_login_preference.py',
                         'test_workspace_access.py',
                         'test_kite_assisted_login.py',
                         'test_active_account_switch_refuses_live_pending_order',
                         'test_active_account_switch_refuses_live_mutual_fund_sip',
                         'test_paper_idempotency_cannot_mask_later_live_order_refusal'):
            self.assertIn(required,src)

    def test_frontend_and_work_record_checks_are_present(self):
        src=WORKFLOW.read_text()
        for required in ('BrokerAccountsStudio.test.tsx',
                         'ConnectPane.saved-login-access.test.tsx',
                         'npx tsc --noEmit','npx vitest run',
                         'npm run build','check_work_record.py',
                         'snapback_secret_scan.sh'):
            self.assertIn(required,src)

    def test_no_repository_write_or_production_side_effect(self):
        src=WORKFLOW.read_text()
        self.assertIn('contents: read',src)
        self.assertIn('persist-credentials: false',src)
        self.assertNotIn('pull_request_target:',src)
        for prohibited in ('secrets.', 'deploy_presentation', 'cloudflared',
                           'gh pr merge', 'kite access_token',
                           'ssh-key', 'broker-live-route'):
            self.assertNotIn(prohibited,src)


if __name__=='__main__':
    unittest.main()
