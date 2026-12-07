"""cost_analyzer: reads the bill, finds idle resources, saves a report and emails savings tips.

Triggered by EventBridge every 7 days (rule: weekly-cost-report).
"""
import json
import os
import boto3
from decimal import Decimal
from datetime import date, timedelta

ce = boto3.client("ce", region_name="us-east-1")  # Cost Explorer is a global service served from us-east-1
ec2 = boto3.client("ec2")                          # same Region as the Lambda (eu-north-1)
sns = boto3.client("sns")
table = boto3.resource("dynamodb").Table(os.environ.get("TABLE_NAME", "cost_reports"))

# Approximate monthly prices in USD (eu-north-1)
PRICE_VOLUME_PER_GB = 0.08
PRICE_IDLE_IP = 3.65


def lambda_handler(event, context):
    today = date.today()
    start = today.replace(day=1).isoformat()
    end = (today + timedelta(days=1)).isoformat()

    # 1) Cost per service since the start of the month
    res = ce.get_cost_and_usage(
        TimePeriod={"Start": start, "End": end},
        Granularity="MONTHLY",
        Metrics=["UnblendedCost"],
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
    )
    costs = {}
    for g in res["ResultsByTime"][0]["Groups"]:
        costs[g["Keys"][0]] = round(float(g["Metrics"]["UnblendedCost"]["Amount"]), 4)
    total = round(sum(costs.values()), 2)

    # 2) Forecast for the end of the month
    try:
        next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
        f = ce.get_cost_forecast(
            TimePeriod={"Start": end, "End": next_month.isoformat()},
            Metric="UNBLENDED_COST",
            Granularity="MONTHLY",
        )
        forecast = round(float(f["Total"]["Amount"]), 2)
    except Exception as e:
        forecast = "not available yet (" + type(e).__name__ + ")"

    # 3) Idle resources: unattached EBS volumes and unassociated Elastic IPs
    idle = []
    vols = ec2.describe_volumes(Filters=[{"Name": "status", "Values": ["available"]}])
    for v in vols["Volumes"]:
        idle.append({
            "type": "EBS volume",
            "id": v["VolumeId"],
            "detail": str(v["Size"]) + " GiB, not attached to any server",
            "monthly_saving": round(v["Size"] * PRICE_VOLUME_PER_GB, 2),
            "tip": "Delete it, or take a snapshot first if you need the data.",
        })
    for a in ec2.describe_addresses()["Addresses"]:
        if "AssociationId" not in a:
            idle.append({
                "type": "Elastic IP",
                "id": a["PublicIp"],
                "detail": "not associated with anything",
                "monthly_saving": PRICE_IDLE_IP,
                "tip": "Release it if you do not need it.",
            })

    report = {
        "report_date": today.isoformat(),
        "month_to_date_usd": total,
        "forecast_usd": forecast,
        "cost_by_service": costs,
        "idle_resources": idle,
        "potential_monthly_saving_usd": round(sum(i["monthly_saving"] for i in idle), 2),
    }

    # 4) Save the report in DynamoDB (DynamoDB needs Decimal instead of float)
    table.put_item(Item=json.loads(json.dumps(report), parse_float=Decimal))

    # 5) Email the savings tips through SNS
    topic_arn = os.environ.get("TOPIC_ARN")
    if topic_arn:
        lines = [
            "Weekly Cloud Cost Report - " + report["report_date"],
            "",
            "Spent this month so far: $" + str(total),
            "Forecast for end of month: " + str(forecast),
            "",
        ]
        if idle:
            lines.append("We found resources you are paying for but not using:")
            for i in idle:
                lines.append("- " + i["type"] + " " + i["id"] + " (" + i["detail"] + ")")
                lines.append("  Saving: $" + str(i["monthly_saving"]) + "/month. Tip: " + i["tip"])
            lines.append("")
            lines.append("Total potential saving: $" + str(report["potential_monthly_saving_usd"]) + "/month")
        else:
            lines.append("No idle resources found. Nice work!")
        sns.publish(
            TopicArn=topic_arn,
            Subject="Weekly Cloud Cost Report",
            Message="\n".join(lines),
        )

    print(json.dumps(report, indent=2))
    return report
