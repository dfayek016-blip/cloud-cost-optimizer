# Cloud Cost Optimizer

A serverless system on AWS that reads the account's bill, finds idle resources that cost money for nothing, forecasts the month-end bill and emails savings tips every week. A signed-in dashboard shows the latest report and its history.

**Live dashboard:** https://d1wp86d061w7w9.cloudfront.net (sign-in required)

SET472 Cloud Computing, project 17.

## Architecture

```
User ──HTTPS──> CloudFront ──> S3 (private bucket: index.html)
  │
  ├──login──> Cognito (managed login, Authorization Code + PKCE)
  │
  └──GET /reports + JWT──> API Gateway (HTTP API, JWT authorizer, CORS)
                              └──> Lambda cost_api ──scan──> DynamoDB cost_reports

EventBridge (every 7 days) ──> Lambda cost_analyzer
                                  ├── Cost Explorer: cost by service + forecast
                                  ├── EC2: unattached EBS volumes, unassociated Elastic IPs
                                  ├── DynamoDB cost_reports: saves the report
                                  └── SNS cost-alerts ──> email

CloudWatch: dashboard + alarm cost-analyzer-errors ──> SNS cost-alerts ──> email
```

Region: `eu-north-1` (Stockholm). Cost Explorer is called in `us-east-1` because it is a global service.

## AWS services

| Service | Role | Service model |
|---|---|---|
| Lambda (2 functions) | Analyzer and API back end | FaaS |
| DynamoDB | Stores one report per day | PaaS (serverless NoSQL) |
| SNS | Weekly report email and alarm email | PaaS |
| EventBridge | Runs the analyzer every 7 days | PaaS |
| API Gateway (HTTP API) | HTTPS API with JWT authorizer | PaaS |
| Cognito | User sign-in | PaaS |
| S3 | Hosts the dashboard page (private) | PaaS / storage |
| CloudFront | HTTPS, CDN, public URL | PaaS |
| CloudWatch | Logs, metrics dashboard, alarm | PaaS |
| Cost Explorer | Bill and forecast data | SaaS-style API |

Deployment model: public cloud.

## Repository layout

```
lambdas/cost_analyzer/lambda_function.py   reads costs, finds idle resources, saves and emails the report
lambdas/cost_api/lambda_function.py        returns the reports to the dashboard
frontend/index.html                        dashboard (Chart.js) with Cognito login
iam/cost-analyzer-permissions.json         least-privilege policy for cost_analyzer
iam/github-deployer-permissions.json       least-privilege policy for the CI/CD user
monitoring/dashboard.json                  CloudWatch dashboard definition
tests/test_cost_api.py                     unit tests run by GitHub Actions
tests/load_test.js                         1000-request load test (browser console)
.github/workflows/deploy.yml               CI/CD pipeline
```

## How to deploy

### Automatic (CI/CD)
Every push to `main` runs `.github/workflows/deploy.yml`:
1. **test**: compiles both Lambdas and runs the unit tests with pytest.
2. **deploy** (only if tests pass): updates both Lambda functions, uploads `frontend/index.html` to S3 and invalidates the CloudFront cache.

The pipeline signs in to AWS with the IAM user `github-deployer`, whose keys are stored as GitHub Secrets `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`. No keys are in the code. The user can only update the two Lambdas, upload to the dashboard bucket and invalidate the one distribution (`iam/github-deployer-permissions.json`).

### First-time setup (one time, in the console)
1. **DynamoDB:** table `cost_reports`, partition key `report_date` (String).
2. **SNS:** standard topic `cost-alerts`, email subscription, confirm it.
3. **IAM:** role `cost-analyzer-least-privilege` for Lambda with `AWSLambdaBasicExecutionRole` + inline policy `iam/cost-analyzer-permissions.json`.
4. **Lambda `cost_analyzer`:** Python 3.13, role above, timeout 30 s, memory 256 MB, environment `TABLE_NAME=cost_reports`, `TOPIC_ARN=<topic ARN>`. Trigger: EventBridge schedule `rate(7 days)`.
5. **Lambda `cost_api`:** Python 3.13, environment `TABLE_NAME=cost_reports`.
6. **API Gateway:** HTTP API, route `GET /reports` -> `cost_api`, stage `$default` auto-deploy. JWT authorizer: issuer `https://cognito-idp.eu-north-1.amazonaws.com/<user pool id>`, audience `<app client id>`. CORS origin = the CloudFront URL, headers `authorization, content-type`, methods `GET, OPTIONS`.
7. **Cognito:** user pool with a single-page-application client (no secret), callback and sign-out URL = the CloudFront URL, grant type Authorization code, scopes `openid email`. Self-registration off; users are created by an admin.
8. **S3 + CloudFront:** private bucket, distribution with origin access control, default root object `index.html`.
9. Put the Cognito domain, client ID and API URL in the `CONFIG` block at the top of `frontend/index.html`.
10. **CloudWatch:** `aws cloudwatch put-dashboard --dashboard-name cost-optimizer-dashboard --dashboard-body file://monitoring/dashboard.json`, and an alarm `cost-analyzer-errors` (Lambda Errors >= 1 in 5 minutes -> SNS `cost-alerts`).
11. **Billing:** zero-spend budget alert.

## Security
- Sign-in with Cognito; the API rejects requests without a valid JWT (`{"message":"Unauthorized"}`).
- HTTPS everywhere (CloudFront, API Gateway). S3 and DynamoDB encrypt data at rest by default.
- The S3 bucket blocks all public access; only CloudFront can read it.
- Least privilege: `cost_analyzer` has 4 read/write actions instead of PowerUserAccess; the CI/CD user can only deploy.
- CORS allows only the dashboard's own origin.
- No secrets in the repository: config values in the page are public identifiers; AWS keys live in GitHub Secrets.

## Monitoring and scaling
- CloudWatch dashboard `cost-optimizer-dashboard`: invocations, errors, throttles, duration, concurrent executions, API requests, 4xx/5xx and latency, alarm status.
- Alarm `cost-analyzer-errors` emails the team through SNS; tested with `aws cloudwatch set-alarm-state`.
- Load test (`tests/load_test.js`): 1000 requests, 10 at a time -> 1000 x HTTP 200, 0 errors, p50 390 ms, p95 962 ms; Lambda concurrency rose from 1 to 10 automatically.

## Clean-up after grading
Delete: CloudFront distribution (disable first), S3 bucket, API, both Lambdas, EventBridge rule, DynamoDB table, SNS topic, Cognito user pool, CloudWatch dashboard and alarm, IAM role and user, the demo EBS volume and Elastic IP.
